"""Limited VT transcript. Never interpret clipboard, title, hyperlink or terminal queries."""
import collections
import re
import unicodedata

# Ordinary log runs cannot contain a terminal control or a wide character.
_PRINTABLE=re.compile(r"[ -~]{8,}")


class Transcript:
    def __init__(self):
        self.rows=collections.deque(maxlen=80)
        self.cells=[]
        self.x=0
        self.mode="text"
        self.param=""
        self.omitted=0
        self.approx=False

    def newline(self):
        if len(self.rows)==self.rows.maxlen:self.omitted+=1
        self.rows.append("".join(self.cells).rstrip())
        self.cells=[]
        self.x=0

    def csi(self,c):
        if c=="m":return
        n=self.param
        if n and (not n.isascii() or not n.isdecimal() or len(n)>4):
            self.approx=True
            return
        i=int(n or 0)
        if c=="K":
            if i==0:del self.cells[self.x:]
            elif i==2:self.cells=[]
            elif i==1:
                end=min(self.x+1,len(self.cells))
                self.cells[:end]=[" "]*end
            else:self.approx=True
        elif c=="G":self.x=min(512,max(0,i-1))
        elif c=="C":self.x=min(512,self.x+(i or 1))
        elif c=="D":self.x=max(0,self.x-(i or 1))
        elif c=="J" and i in (2,3):
            self.omitted+=len(self.rows)+int(bool(self.cells))
            self.rows.clear()
            self.cells=[]
            self.x=0
            self.approx=True
        else:self.approx=True

    def feed(self,text):
        pos=0
        for match in _PRINTABLE.finditer(text):
            start,end=match.span()
            if start>pos:self._parse(text[pos:start])
            pos=end
            if self.mode!="text":
                self._parse(text[start:end])
                continue
            n=min(end-start,512-self.x)
            if n<end-start:self.approx=True
            if n:
                if self.x>len(self.cells):
                    self.cells.extend([" "]*(self.x-len(self.cells)))
                self.cells[self.x:self.x+n]=text[start:start+n]
                self.x+=n
        if pos<len(text):self._parse(text[pos:])

    def _parse(self,text):
        for c in text:
            if self.mode in ("string","string_esc"):
                if c in ("\x07","\x9c") or (self.mode=="string_esc" and c=="\\"):
                    self.mode="text"
                else:self.mode="string_esc" if c=="\x1b" else "string"
                continue
            if c=="\x1b":
                self.mode="esc"
                continue
            if self.mode=="esc":
                if c=="[":self.mode="csi";self.param=""
                elif c in "]P^_X":self.mode="string"
                elif " "<=c<="/":self.mode="esc"
                else:self.mode="text";self.approx=True
                continue
            if c=="\x9b":
                self.mode="csi"
                self.param=""
                continue
            if c in "\x9d\x90\x9e\x9f\x98":
                self.mode="string"
                continue
            if self.mode=="csi":
                if "@"<=c<="~":
                    self.mode="text"
                    self.csi(c)
                elif len(self.param)<32:self.param+=c
                else:self.approx=True
                continue
            if c=="\n":self.newline()
            elif c=="\r":self.x=0
            elif c=="\b":self.x=max(0,self.x-1)
            elif c=="\t":self.x=min(512,8*(self.x//8+1))
            elif c.isprintable():
                if self.x>=512:
                    self.approx=True
                    continue
                if unicodedata.combining(c) or unicodedata.east_asian_width(c) in ("W","F"):
                    self.approx=True
                if self.x>=len(self.cells):
                    self.cells.extend([" "]*(self.x-len(self.cells)))
                    self.cells.append(c)
                else:self.cells[self.x]=c
                self.x+=1

    def result(self):
        rows=list(self.rows)
        if self.cells:rows.append("".join(self.cells).rstrip())
        return dict(text="\n".join(rows[-80:]),approximate=self.approx or bool(self.omitted) or self.mode!="text",
                    omitted_rows=self.omitted+max(0,len(rows)-80),incomplete_escape=self.mode!="text",
                    kind="bounded_transcript_not_screen")

def plain_tail(workspace,job,args):
    if set(args)-{"session","plain_tail","stream"}:
        raise ValueError("PLAIN_TAIL_NO_PAGING")
    # Each ring owns at most one bounded decoder state. Take it exclusively
    # so concurrent readers never mutate the same Transcript. Always ask the
    # job for a fresh page, even at EOF (status, gaps and split UTF-8).
    attr="stderr_spool" if args.get("stream")=="stderr" else "spool"
    ring=getattr(job,attr,None)
    condition=getattr(job,"changed",None)
    cached=None
    if ring is not None and condition is not None:
        with condition:
            begin=ring.begin
            cached=ring.tail_state
            ring.tail_state=None
    vt,pos,lost=cached or (Transcript(),0,0)
    # Recheck retention on every page, including a wrap between two
    # successful reads. Rewind once; on sustained churn serve a fresh
    # first page with the usual more/approximate flags instead of spinning.
    rewound=False
    for _ in range(130):
        page=workspace.output_page(job,dict(args,cursor=pos,max_bytes=65536))
        if ring is not None and condition is not None:
            with condition:
                current=getattr(job,attr,None)
                stale=current is not ring or ring.begin!=begin or ring.expired
                if stale:
                    ring=current
                    if ring is not None:begin=ring.begin
            if stale:
                vt,pos,lost=Transcript(),0,0
                page=workspace.output_page(job,dict(args,cursor=0,max_bytes=65536))
                if rewound:
                    ring=None
                rewound=True
        if page.get("skipped"):
            lost+=page["skipped"]
            vt=Transcript()
        vt.feed(page.pop("output"))
        prev,pos=pos,page["cursor"]
        if not page["more"] or pos==prev or (rewound and ring is None):break
    transcript=vt.result()
    if lost or page["more"] or page.get("pending_utf8_bytes"):transcript["approximate"]=True
    if ring is not None and condition is not None and not page["more"]:
        with condition:
            if (not ring.expired and ring.begin==begin and getattr(job,attr,None) is ring
                    and (ring.tail_state is None or ring.tail_state[1]<=pos)):
                ring.tail_state=(vt,pos,lost)
    page.update(skipped=lost,transcript=transcript)
    return page
