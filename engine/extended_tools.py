"""Bounded project tools. No document macros, external links or shell execution."""
import base64
from dataclasses import dataclass
import hashlib
import io
import os
from pathlib import Path
import posixpath
import re
import shutil
import time
import xml.etree.ElementTree as ET
import zipfile

MIB=1024*1024
MAX_TEXT=MIB
MAX_ARCHIVE=16*MIB
MAX_XML=8*MIB
WORD="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SHEET="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL="{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG="{http://schemas.openxmlformats.org/package/2006/relationships}"
NAMES=frozenset({"read_image","read_docx","spreadsheet_info","read_spreadsheet",
                 "edit_file_batch","edit_file_lines","move_file","directory_size","search_file","disk_usage"})
READ=NAMES-{"edit_file_batch","edit_file_lines","move_file"}
EDIT=frozenset({"edit_file_batch","edit_file_lines"})
@dataclass(frozen=True)
class ImageResult:
    metadata: dict
    data: bytes
    mime: str

def register(tool,string,number,path_arg,revision):
    edit=dict(type="object",properties={"old":string(65536,minLength=1),"new":string(65536)},
              required=["old","new"],additionalProperties=False)
    tool("edit_file_batch","Apply up to 12 sequential unique exact text replacements in ONE file and commit only if all match. Requires SHA-256.","path sha256 edits",write=True,path=path_arg,sha256=revision,
         edits=dict(type="array",items=edit,minItems=1,maxItems=12))
    tool("edit_file_lines","Replace an inclusive 1-based line range with exact supplied text (include line endings if needed). Requires SHA-256.","path sha256 start_line end_line text",write=True,path=path_arg,sha256=revision,start_line=number(1,MAX_TEXT),end_line=number(1,MAX_TEXT),text=string(65536))
    tool("move_file","Move a regular file inside the workspace. Requires source SHA-256; max 16 MiB, never overwrites. Individual local approval.","path destination sha256",write=True,path=path_arg,destination=path_arg,sha256=revision)
    tool("search_file","Find a literal string in one UTF-8 file. Returns line and column, excerpt and continuation line.","path query",path=path_arg,query=string(256,minLength=1),start_line=number(1,MAX_TEXT+1),limit=number(1,100),case_sensitive=dict(type="boolean"))
    tool("directory_size","Estimate permitted file bytes and entry counts, with explicit skipped/truncated flags. Bounded scan.",path=path_arg)
    tool("disk_usage","Report total, used and free space of the selected workspace volume.")
    tool("read_image","Read a permitted PNG, JPEG or WebP as MCP image content. Resizes to max dimension (default 1280); strips metadata.","path",path=path_arg,max_dimension=number(256,1600))
    tool("read_docx","Extract text paragraphs in document order from a local .docx. Includes table paragraphs, excludes headers/footers and embedded images. No macro or link execution.","path",path=path_arg,start_paragraph=number(1,1000000),paragraphs=number(1,40))
    tool("spreadsheet_info","List sheet names and visibility in a local .xlsx. No external link or formula evaluation.","path",path=path_arg)
    tool("read_spreadsheet","Read cells from a bounded rectangular region of one .xlsx sheet. Returns formula strings and saved values, not calculated results.","path sheet",path=path_arg,sheet=string(128,minLength=1),start_row=number(1,1048576),rows=number(1,30),start_column=number(1,16384),columns=number(1,12))

def sha(data):
    return hashlib.sha256(data).hexdigest()

def bounded_bytes(path,limit):
    if not path.is_file():
        raise ValueError("NOT_FILE")
    with path.open("rb") as f:
        data=f.read(limit+1)
    if len(data)>limit:
        raise ValueError("TOO_LARGE")
    return data

def image_result(path,dim):
    try:
        from PIL import Image,ImageOps
    except ImportError:
        raise ValueError("IMAGE_READER_NOT_INSTALLED") from None
    data=bounded_bytes(path,MAX_ARCHIVE)
    try:
        with Image.open(io.BytesIO(data),formats=["PNG","JPEG","WEBP"]) as im:
            if im.width*im.height>24000000:
                raise ValueError("IMAGE_TOO_LARGE")
            fmt=im.format
            original_size=list(im.size)
            frames=getattr(im,"n_frames",1)
            im.seek(0)
            im=ImageOps.exif_transpose(im)
            im.thumbnail((dim,dim),Image.Resampling.LANCZOS)
            rgba=im.convert("RGBA")
            clean=Image.new("RGB",rgba.size,"white")
            clean.paste(rgba,mask=rgba.getchannel("A"))
            # Never forward EXIF, ICC, comments or raw source bytes.
            out=io.BytesIO()
            clean.save(out,format="PNG")
            mime="image/png"
            if fmt=="JPEG" or out.tell()>MIB:
                out=io.BytesIO()
                clean.save(out,format="JPEG",quality=86,optimize=True)
                mime="image/jpeg"
                if out.tell()>MIB:
                    clean.thumbnail((1000,1000),Image.Resampling.LANCZOS)
                    out=io.BytesIO()
                    clean.save(out,format="JPEG",quality=78,optimize=True)
            blob=out.getvalue()
            if len(blob)>MIB:
                raise ValueError("IMAGE_OUTPUT_TOO_LARGE")
            return ImageResult(dict(format=fmt,original_size=original_size,returned_size=list(clean.size),first_frame_only=frames>1,sha256=sha(data)),blob,mime)
    except (OSError,Image.DecompressionBombError):
        raise ValueError("INVALID_IMAGE") from None

class Office:
    def __init__(self,path,extension):
        if path.suffix.casefold()!=extension:
            raise ValueError("UNSUPPORTED_DOCUMENT_TYPE")
        self.raw=bounded_bytes(path,MAX_ARCHIVE)
        self.archive=None
    def __enter__(self):
        try:
            self.archive=zipfile.ZipFile(io.BytesIO(self.raw))
            infos=self.archive.infolist()
            if len(infos)>2048 or len({i.filename for i in infos})!=len(infos):
                raise ValueError("ARCHIVE_LIMIT")
            return self
        except (zipfile.BadZipFile,OSError,RuntimeError) as e:
            if self.archive:self.archive.close()
            raise ValueError("INVALID_OFFICE_ARCHIVE") from None
        except BaseException:
            if self.archive:self.archive.close()
            raise
    def __exit__(self,*args):
        self.archive.close()
    def xml(self,name,optional=False):
        try:
            item=self.archive.getinfo(name)
        except KeyError:
            if optional:return None
            raise ValueError("MISSING_OFFICE_PART") from None
        if item.file_size>MAX_XML or item.flag_bits&1:
            raise ValueError("OFFICE_PART_LIMIT")
        try:
            with self.archive.open(item) as f:
                data=f.read(MAX_XML+1)
            if len(data)>MAX_XML:
                raise ValueError("OFFICE_PART_LIMIT")
            # Permit only UTF-8 XML, no DTD or entity declarations; never expand archives to disk.
            text=data.decode("utf-8-sig")
            if re.search(r"<!\s*(?:DOCTYPE|ENTITY)",text,re.IGNORECASE) or "\x00" in text:
                raise ValueError("UNSAFE_OFFICE_XML")
            parser=ET.XMLPullParser(events=("start","end"))
            root=None
            depth=nodes=0
            for offset in range(0,len(text),32768):
                parser.feed(text[offset:offset+32768])
                for event,elem in parser.read_events():
                    if event=="start":
                        if root is None:root=elem
                        depth+=1
                        nodes+=1
                        if depth>128 or nodes>200000:
                            raise ValueError("OFFICE_XML_COMPLEXITY_LIMIT")
                    else:
                        depth-=1
            parser.close()
            if root is None or depth!=0:
                raise ValueError("INVALID_OFFICE_XML")
            return root
        except (ET.ParseError,UnicodeError,zipfile.BadZipFile,RuntimeError,NotImplementedError):
            raise ValueError("INVALID_OFFICE_XML") from None

def docx(path,args):
    with Office(path,".docx") as office:
        doc=office.xml("word/document.xml")
        body=doc.find(WORD+"body")
        if body is None:
            raise ValueError("INVALID_DOCX")
        start=args.get("start_paragraph",1)
        count=args.get("paragraphs",20)
        result=[]
        total=0
        for p in body.iter(WORD+"p"):
            total+=1
            if start<=total<start+count:
                # Text nodes and explicit tabs/breaks in document order.
                chunks=[]
                for x in p.iter():
                    if x.tag==WORD+"t":chunks.append(x.text or "")
                    elif x.tag==WORD+"tab":chunks.append("\t")
                    elif x.tag==WORD+"br":chunks.append("\n")
                text="".join(chunks)
                result.append(dict(paragraph=total,text=text[:2000],truncated=len(text)>2000))
        return dict(paragraphs=result,total_paragraphs=total,next_paragraph=start+len(result) if start+len(result)<=total else None,
                    sha256=sha(office.raw),scope="document body text; no embedded objects")

def workbook(office):
    root=office.xml("xl/workbook.xml")
    rels=office.xml("xl/_rels/workbook.xml.rels")
    targets={}
    for rel in rels.findall(PKG+"Relationship"):
        if rel.get("TargetMode","Internal")!="Internal" or not rel.get("Type","").endswith("/worksheet"):
            continue
        target=rel.get("Target","")
        if "\\" in target or "%" in target or ":" in target:
            continue
        normal=posixpath.normpath(target.lstrip("/") if target.startswith("/") else posixpath.join("xl",target))
        if normal.startswith("xl/worksheets/") and normal.endswith(".xml"):
            targets[rel.get("Id")]=normal
    sheets=[]
    for sheet in root.findall(SHEET+"sheets/"+SHEET+"sheet"):
        name=sheet.get("name","")
        if not name or len(name)>128:
            raise ValueError("INVALID_SHEET_NAME")
        rid=sheet.get(REL+"id")
        sheets.append((dict(name=name,visibility=sheet.get("state","visible"),readable=rid in targets),targets.get(rid)))
        if len(sheets)>512:
            raise ValueError("TOO_MANY_SHEETS")
    return sheets

def column_number(letters):
    n=0
    for ch in letters:
        n=n*26+ord(ch)-64
    return n

def spreadsheet(path,args,info):
    with Office(path,".xlsx") as office:
        sheets=workbook(office)
        if info:
            return dict(sheets=[meta for meta,_ in sheets],sha256=sha(office.raw))
        matches=[target for meta,target in sheets if meta["name"]==args["sheet"]]
        if len(matches)!=1 or not matches[0]:
            raise ValueError("SHEET_NOT_READABLE")
        sheet=office.xml(matches[0])
        shared=office.xml("xl/sharedStrings.xml",optional=True)
        strings=[]
        if shared is not None:
            for si in shared.findall(SHEET+"si"):
                if len(strings)>=100000:
                    raise ValueError("SHARED_STRINGS_LIMIT")
                strings.append("".join(t.text or "" for t in si.iter(SHEET+"t")))
        r0=args.get("start_row",1)
        c0=args.get("start_column",1)
        r1=min(1048576,r0+args.get("rows",20)-1)
        c1=min(16384,c0+args.get("columns",8)-1)
        result=[]
        seen=set()
        for cell in sheet.iter(SHEET+"c"):
            m=re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]{0,6})",cell.get("r",""))
            if not m:continue
            row,col=int(m[2]),column_number(m[1])
            if not (r0<=row<=r1 and c0<=col<=c1):continue
            if (row,col) in seen:raise ValueError("DUPLICATE_CELL")
            seen.add((row,col))
            value=cell.findtext(SHEET+"v",default="")
            kind=cell.get("t","n")
            if kind=="s":
                if not value.isascii() or not value.isdecimal() or len(value)>6 or int(value)>=len(strings):
                    raise ValueError("INVALID_SHARED_STRING")
                value=strings[int(value)]
            elif kind=="inlineStr":
                inline=cell.find(SHEET+"is")
                value="".join(t.text or "" for t in inline.iter(SHEET+"t")) if inline is not None else ""
            formula=cell.findtext(SHEET+"f",default=None)
            result.append(dict(address=cell.get("r"),row=row,column=col,type=kind,value=value[:512],
                               formula=formula[:512] if formula is not None else None,
                               truncated=len(value)>512 or (formula is not None and len(formula)>512)))
        result.sort(key=lambda c:(c["row"],c["column"]))
        return dict(sheet=args["sheet"],start_row=r0,end_row=r1,start_column=c0,end_column=c1,cells=result,
                    missing_cells_are_blank=True,values_are_cached=True,sha256=sha(office.raw))

def directory_size(w,path):
    todo=[path]; count=files=folders=size=skipped=0
    deadline=time.monotonic()+3
    while todo:
        try:
            with os.scandir(todo.pop()) as items:
                for item in items:
                    count+=1
                    if count>3000 or time.monotonic()>deadline:
                        return dict(bytes=size,files=files,directories=folders,skipped=skipped,truncated=True)
                    try:
                        p=w.path(str(Path(item.path).relative_to(w.root)))
                        if p.is_dir():
                            folders+=1
                            if item.name.casefold()=="node_modules":
                                skipped+=1
                            else:todo.append(p)
                        elif p.is_file():
                            files+=1
                            size+=p.stat().st_size
                    except (OSError,ValueError):
                        skipped+=1
        except OSError:
            skipped+=1
    return dict(bytes=size,files=files,directories=folders,skipped=skipped,truncated=skipped>0)

def perform(w,name,args):
    path=w.path(args.get("path","."))
    if name=="read_image":return image_result(path,args.get("max_dimension",1280))
    if name=="read_docx":return docx(path,args)
    if name in ("spreadsheet_info","read_spreadsheet"):
        return spreadsheet(path,args,name=="spreadsheet_info")
    if name=="disk_usage":
        total,used,free=shutil.disk_usage(w.root)
        return dict(total_bytes=total,used_bytes=used,free_bytes=free)
    if name=="directory_size":
        if not path.is_dir():raise ValueError("NOT_DIRECTORY")
        return directory_size(w,path)
    if name=="move_file":
        data=bounded_bytes(path,MAX_ARCHIVE)
        if sha(data)!=args["sha256"]:raise ValueError("STALE_REVISION")
        dest=w.path(args["destination"])
        if dest.exists() or dest==path:raise ValueError("DESTINATION_EXISTS")
        if sha(bounded_bytes(w.path(args["path"]),MAX_ARCHIVE))!=args["sha256"]:
            raise ValueError("STALE_REVISION")
        # Windows rename does not overwrite; both endpoints pass existing path checks.
        path.rename(w.path(args["destination"]))
        return dict(path=args["destination"],sha256=sha(data),bytes=len(data))
    original,text=w.read(path)
    if name=="search_file":
        start=args.get("start_line",1)
        limit=args.get("limit",50)
        pattern=re.compile(re.escape(args["query"]),0 if args.get("case_sensitive",False) else re.IGNORECASE)
        rows=[]
        lines=text.splitlines()
        for n,line in enumerate(lines[start-1:],start):
            m=pattern.search(line)
            if m:
                begin=max(0,m.start()-80)
                rows.append(dict(line=n,column=m.start()+1,text=line[begin:begin+512],excerpt_start_column=begin+1))
                if len(rows)>=limit:
                    return dict(matches=rows,next_line=n+1 if n<len(lines) else None,sha256=sha(original))
        return dict(matches=rows,next_line=None,sha256=sha(original))
    if sha(original)!=args["sha256"]:raise ValueError("STALE_REVISION")
    if name=="edit_file_batch":
        for edit in args["edits"]:
            if text.count(edit["old"])!=1:raise ValueError("MATCH_MUST_BE_UNIQUE")
            text=text.replace(edit["old"],edit["new"],1)
            if len(text.encode("utf-8"))>MAX_TEXT:raise ValueError("TOO_LARGE")
    elif name=="edit_file_lines":
        lines=text.splitlines(keepends=True)
        first,last=args["start_line"],args["end_line"]
        if not 1<=first<=last<=len(lines):raise ValueError("BAD_LINE_RANGE")
        text="".join(lines[:first-1])+args["text"]+"".join(lines[last:])
    else:raise ValueError("BAD_CALL")
    return w.commit_text(args["path"],text.encode("utf-8"),original)
