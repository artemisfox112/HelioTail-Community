"""Limited VT transcript. Never interpret clipboard, title, hyperlink or terminal queries."""
import collections
import unicodedata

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
    vt=Transcript()
    pos=0
    lost=0
    # One bounded scan; do not spin on an incomplete UTF-8 character.
    for _ in range(130):
        page=workspace.output_page(job,dict(args,cursor=pos,max_bytes=65536))
        if page.get("skipped"):
            lost+=page["skipped"]
            vt=Transcript()
        vt.feed(page.pop("output"))
        prev,pos=pos,page["cursor"]
        if not page["more"] or pos==prev:break
    transcript=vt.result()
    if lost or page["more"] or page.get("pending_utf8_bytes"):transcript["approximate"]=True
    page.update(skipped=lost,transcript=transcript)
    return page
