"""Fixed read-only analysis worker. No shell, external references, or project imports."""
import ast
import json
import logging
from pathlib import Path
import struct
import sys
import wave
MIB=1024*1024

def pdf(op,p,args):
    try:
        from pypdf import PdfReader,__version__
    except ImportError:raise ValueError("PDF_READER_NOT_INSTALLED")
    if __version__!="7.4.0":raise ValueError("PDF_READER_VERSION")
    if p.suffix.lower()!=".pdf" or p.stat().st_size>32*MIB:raise ValueError("PDF_LIMIT_OR_FORMAT")
    logging.disable(logging.CRITICAL)
    with p.open("rb") as f:
        reader=PdfReader(f,strict=False)
        if reader.is_encrypted:
            if op=="pdf_info":return dict(encrypted=True,pages=None)
            raise ValueError("PDF_ENCRYPTED")
        total=len(reader.pages)
        if total>5000:raise ValueError("PDF_PAGE_LIMIT")
        if op=="pdf_info":return dict(encrypted=False,pages=total,bytes=p.stat().st_size)
        n=args["page"]
        if not 1<=n<=total:raise ValueError("PDF_PAGE_RANGE")
        text=reader.pages[n-1].extract_text() or ""
        offset=args.get("offset",0)
        if offset>len(text):raise ValueError("BAD_OFFSET")
        end=min(len(text),offset+args.get("characters",3000))
        result=dict(page=n,pages=total,total_characters=len(text),offset=offset,text=text[offset:end],next_offset=None if end==len(text) else end,no_text=not text.strip())
        # Bound actual serialized result, not only character count.
        while len(json.dumps(result,ensure_ascii=True).encode("ascii"))>12000:
            end=offset+(end-offset)//2
            result.update(text=text[offset:end],next_offset=end)
        return result

def wav_info(p):
    with wave.open(str(p),"rb") as r:
        n,rate,channels,width=r.getnframes(),r.getframerate(),r.getnchannels(),r.getsampwidth()
        if not 1<=channels<=64 or not 1<=rate<=768000 or not 1<=width<=4:raise ValueError("INVALID_AUDIO")
        return dict(format="WAV",duration_seconds=round(n/rate,6),sample_rate=rate,channels=channels,bits_per_sample=width*8,samples=n)
def flac_info(p):
    with p.open("rb") as f:b=f.read(42)
    if len(b)!=42 or b[:4]!=b"fLaC" or b[4]&127 or int.from_bytes(b[5:8],"big")!=34:raise ValueError("INVALID_FLAC")
    v=int.from_bytes(b[18:26],"big")
    rate=v>>44;channels=((v>>41)&7)+1;bits=((v>>36)&31)+1;frames=v&((1<<36)-1)
    if not 1<=rate<=655350:raise ValueError("INVALID_FLAC")
    return dict(format="FLAC",sample_rate=rate,channels=channels,bits_per_sample=bits,samples=frames or None,duration_seconds=round(frames/rate,6) if frames else None)
def mp4_info(p):
    # Read only bounded ISO BMFF headers; skip media payload and unknown atoms.
    limit=p.stat().st_size;count=0
    with p.open("rb") as f:
        def boxes(start,end):
            nonlocal count
            pos=start
            while pos<end:
                count+=1
                if count>4096 or end-pos<8:raise ValueError("MEDIA_BOX_LIMIT_OR_INVALID")
                f.seek(pos);b=f.read(8)
                if len(b)!=8:raise ValueError("INVALID_MP4")
                size,kind=struct.unpack(">I4s",b);head=8
                if size==1:
                    b=f.read(8)
                    if len(b)!=8:raise ValueError("INVALID_MP4")
                    size=int.from_bytes(b,"big");head=16
                elif size==0:size=end-pos
                if size<head or size>end-pos:raise ValueError("INVALID_MP4")
                yield kind,pos+head,pos+size
                pos+=size
        def data(a,b,n=128):
            f.seek(a);return f.read(min(b-a,n))
        def duration(b):
            if len(b)<20:raise ValueError("INVALID_MP4_HEADER")
            if b[0]==0:rate,t=struct.unpack_from(">II",b,12);unknown=0xffffffff
            elif b[0]==1 and len(b)>=32:rate,t=struct.unpack_from(">IQ",b,20);unknown=0xffffffffffffffff
            else:raise ValueError("INVALID_MP4_HEADER")
            return round(t/rate,6) if rate and t!=unknown else None
        def sample_headers(start,end,tr):
            for name,begin,stop in boxes(start,end):
                if name!=b"stbl":continue
                for field,left,right in boxes(begin,stop):
                    if field==b"stsz":
                        d=data(left,right,12)
                        if len(d)<12:raise ValueError("INVALID_MP4_SAMPLES")
                        unit,n=struct.unpack_from(">II",d,4)
                        if unit==0 and n>(right-left-12)//4:raise ValueError("INVALID_MP4_SAMPLES")
                        tr["sample_count"]=n
                    elif field==b"stsd":
                        d=data(left,right,8)
                        if len(d)!=8:raise ValueError("INVALID_MP4_DESCRIPTION")
                        total=int.from_bytes(d[4:],"big")
                        if total>64:raise ValueError("MEDIA_DESCRIPTION_LIMIT")
                        tags=[]
                        for tag,u,v in boxes(left+8,right):
                            if len(tags)>=total:raise ValueError("INVALID_MP4_DESCRIPTION")
                            tags.append(tag.decode("ascii") if all(32<=x<=126 for x in tag) else "unknown")
                            if len(tags)==1 and tag in (b"mp4a",b"alac",b"ac-3",b"ec-3",b"Opus"):
                                entry=data(u,v,28)
                                if len(entry)>=28 and entry[8:10]==bytes(2):
                                    rate=int.from_bytes(entry[24:28],"big")/65536
                                    if rate>0:tr["sample_entry_rate_hz"]=rate
                        if len(tags)!=total:raise ValueError("INVALID_MP4_DESCRIPTION")
                        if tags:tr["sample_entries"]=tags
        tracks=[];length=None;found=False;has_brand=False
        movie=payload=None
        fragmented=False
        for kind,a,b in boxes(0,limit):
            if kind==b"ftyp":has_brand=True
            if kind==b"mdat" and payload is None:payload=a
            if kind==b"moof":fragmented=True
            if kind!=b"moov":continue
            movie=a
            if found:raise ValueError("MULTIPLE_MOVIE_HEADERS")
            found=True
            for k,x,y in boxes(a,b):
                if k==b"mvex":fragmented=True
                if k==b"mvhd":length=duration(data(x,y))
                if k!=b"trak":continue
                if len(tracks)>=64:raise ValueError("MEDIA_TRACK_LIMIT")
                tr={"type":"unknown"}
                for tk,ta,tb in boxes(x,y):
                    if tk==b"tkhd":
                        d=data(ta,tb);off=76 if d and d[0]==0 else 88 if d and d[0]==1 else -1
                        if off>=0 and len(d)>=off+8:
                            width,height=struct.unpack_from(">II",d,off)
                            if width and height:tr.update(display_width=width/65536,display_height=height/65536)
                    elif tk==b"mdia":
                        for mk,ma,mb in boxes(ta,tb):
                            d=data(ma,mb,64)
                            if mk==b"hdlr" and len(d)>=12:tr["type"]={b"vide":"video",b"soun":"audio",b"subt":"subtitle",b"text":"subtitle"}.get(d[8:12],"other")
                            elif mk==b"mdhd":tr["duration_seconds"]=duration(d)
                            elif mk==b"minf":sample_headers(ma,mb,tr)
                tracks.append(tr)
        if not found or not tracks:raise ValueError("MP4_METADATA_UNAVAILABLE")
        if not fragmented:
            for tr in tracks:
                span=tr.get("duration_seconds")
                if tr.get("type")=="video" and span and tr.get("sample_count"):
                    tr["average_fps"]=round(tr["sample_count"]/span,4)
        return dict(format="ISO BMFF",duration_seconds=length,tracks=tracks,brand_box=has_brand,
                    fragmented=fragmented,moov_before_mdat=None if payload is None else movie<payload,header_only=True)
def media(p):
    if p.stat().st_size>16*1024*MIB:raise ValueError("MEDIA_FILE_LIMIT")
    ext=p.suffix.lower()
    result=wav_info(p) if ext==".wav" else flac_info(p) if ext==".flac" else mp4_info(p) if ext in (".mp4",".m4a",".mov") else None
    if result is None:raise ValueError("UNSUPPORTED_MEDIA_FORMAT")
    result["bytes"]=p.stat().st_size
    if result.get("duration_seconds"):
        result["average_bitrate_bps"]=round(8*result["bytes"]/result["duration_seconds"])
    return result
def check_source(p):
    if p.suffix.lower() not in (".py",".pyw",".json"):raise ValueError("UNSUPPORTED_SOURCE_FORMAT")
    with p.open("rb") as f:raw=f.read(512*1024+1)
    if len(raw)>512*1024:raise ValueError("SOURCE_LIMIT")
    try:
        if p.suffix.lower()==".json":json.loads(raw.decode("utf-8-sig"),parse_constant=lambda _:(_ for _ in ()).throw(ValueError("JSON_CONSTANT")))
        else:compile(raw,"<source>","exec",dont_inherit=True)
        return dict(valid=True,format="JSON" if p.suffix.lower()==".json" else "Python",executed=False)
    except (SyntaxError,json.JSONDecodeError) as e:
        return dict(valid=False,line=e.lineno,column=getattr(e,"offset",getattr(e,"colno",None)),error=type(e).__name__,executed=False)
    except (UnicodeError,ValueError):
        return dict(valid=False,error="INVALID_ENCODING_OR_VALUE",executed=False)
def main():
    op,p,args=sys.argv[1:]
    p=Path(p);args=json.loads(args)
    try:
        result=pdf(op,p,args) if op in ("pdf_info","read_pdf") else media(p) if op=="media_info" else check_source(p) if op=="check_source" else None
        if result is None:raise ValueError("UNKNOWN_ANALYSIS")
        out=dict(result=result)
    except (ValueError,OSError,RuntimeError,EOFError,struct.error,wave.Error) as e:
        s=str(e)
        out=dict(error=s if type(e) is ValueError and s.isupper() and len(s)<48 and s.replace("_","").isalnum() else "ANALYSIS_FAILED")
    except Exception:out=dict(error="ANALYSIS_FAILED")
    print(json.dumps(out,ensure_ascii=True,separators=(",",":")))
if __name__=="__main__":main()
