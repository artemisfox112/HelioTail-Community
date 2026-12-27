"""Deterministic setup artwork. Coordinates are logical pixels."""
import os
import math
from functools import lru_cache
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont

W,H=860,678
BG="#100f20"
PANEL="#1d1932"
LINE="#433956"
INK="#f4f7ff"
DIM="#b9b5cf"
LILAC="#c0aaff"
MINT="#65e3c2"
FONTS=Path(os.environ["SystemRoot"])/"Fonts"


@lru_cache(None)
def font(size,bold):
    return ImageFont.truetype(str(FONTS/("seguisb.ttf" if bold else "segoeui.ttf")),size)


HOT="#ffa250"

@lru_cache(12)
def mono(size):
    try:
        return ImageFont.truetype(str(FONTS/"consolab.ttf"),size)
    except OSError:
        return font(size,True)

@lru_cache(1)
def gradient():
    bar=Image.new("RGB",(528,96))
    draw=ImageDraw.Draw(bar)
    for x in range(528):
        t=x/527
        draw.line((x,0,x,95),fill=(round(105+68*t*t),round(53-10*t),round(220-73*t**4)))
    mask=Image.new("L",bar.size)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,527,95),24,255)
    return bar,mask

def xy(points):
    return tuple(round(v*2) for v in points)


@lru_cache(1)
def base():
    im=Image.new("RGB",(2*W,2*H),BG)
    d=ImageDraw.Draw(im)
    for i in range(35):
        points=[]
        for x in range(450,861,2):
            t=(x-450)/410
            y=169+(i-17)*.95+math.sin(7*t+i*.047)*math.sin(t*math.pi)*32
            points.extend((x,y))
        for j in range(0,len(points)-2,2):
            t=j/(len(points)-2)
            a=math.sin(t*math.pi)**.8*(.18+.31*(i/34)**2)
            color=tuple(round(c+(v-c)*a) for c,v in zip((16,15,32),(255-130*t*t,146-105*t,36+219*t)))
            d.line(xy(points[j:j+4]),color,2)
    for x,y,r in [(541,148,2),(612,191,2.4),(667,135,1.8),(776,187,2.4),(736,152,1.5)]:
        d.ellipse(xy((x-r,y-r,x+r,y+r)),HOT)
    return im


def middle_ellipsis(s,face,width):
    """Keep the drive and project name visible without measuring an entire long path."""
    if len(s)<=512 and face.getlength(s)<=width:
        return s
    lo,hi=0,min(len(s)-1,512)
    def candidate(count):
        prefix=count//3
        return s[:prefix]+"…"+s[len(s)-(count-prefix):]
    while lo<hi:
        n=(lo+hi+1)//2
        if face.getlength(candidate(n))<=width:
            lo=n
        else:
            hi=n-1
    return candidate(lo)


def render(t,client,folder,profile,page="home",busy=False,undo=False,scale=1,group=False,selection=None,compact=False):
    im=base().copy()
    d=ImageDraw.Draw(im)
    actions={}
    labels=[]

    def box(rect,fill=PANEL,line=LINE,r=13):
        d.rounded_rectangle(xy(rect),r*2,fill,line,width=2)

    def label(x,y,s,size=15,c=INK,b=False,anchor="lm",limit=None,fixed=False):
        pixels=max(1,round(size*scale))
        f=mono(pixels) if fixed else font(pixels,b)
        if limit:
            s=middle_ellipsis(s,f,limit*scale)
        labels.append(((round(x*scale),round(y*scale)),s,f,c,anchor))

    def line(*points,c=LILAC,w=2):
        d.line(xy(points),c,w*2,joint="curve")

    def hit(key,rect,s):
        if not busy:
            actions[key]=(tuple(round(v*scale) for v in rect),s)

    def tick(x,y):
        d.ellipse(xy((x-9,y-9,x+9,y+9)),MINT)
        line(x-4,y,x-1,y+3,x+4,y-3,c=BG)

    def row(y,selected,key,name,desc):
        rect=(42,y,818,y+68)
        box(rect,"#332456" if selected else PANEL,LILAC if selected else LINE)
        if selected:
            tick(70,y+34)
        else:
            d.ellipse(xy((62,y+26,78,y+42)),outline=DIM,width=2)
        label(95,y+21,name,17,INK,True)
        label(95,y+46,desc,15,DIM)
        hit(key,rect,name+"  "+desc)

    label(92,42,"Helio",21,INK,True)
    box((146,30,219,56),"#070713",LINE,6)
    label(152,43,">",18,HOT,True,fixed=True)
    label(164,43,"Tail",18,INK,True,fixed=True)
    line(205,50,214,50,c=LILAC,w=2)
    box((230,29,330,58),"#251e3b",None,12)
    label(280,43,"Community",14,"#c0aaff",True,"mm")
    for key,x,right,s in (("help",542,651,t["help"] if page=="home" else t["return"]),
                          ("tray",662,751,t["tray"]),("lang",762,818,t["switch"])):
        if key=="help" and page not in ("home","done","copied"):
            continue
        rect=(x,25,right,61)
        box(rect,BG,LINE,11)
        label((right+x)/2,42,s,15,DIM if key=="tray" else INK,True,"mm")
        hit(key,rect,t["guide"] if key=="help" and page=="home" else s)

    # Keep shortcuts in a separate row with fixed slots. A changing process
    # count or update indicator must not move any adjacent action.
    for i,(key,title) in enumerate((("teams",t["teamTitle"]),("connect","Connect"),
                                    ("processes",t["processes"]),("manage",t["manage"]))):
        x=42+i*197
        rect=(x,77,x+185,121)
        box(rect,"#163032" if key=="teams" else PANEL,"#397472" if key=="teams" else None,11)
        cx=x+25
        if key=="teams":
            line(cx,95,cx-7,103,cx+7,103,cx,95,c=MINT)
            for dx,dy in ((0,92),(-8,104),(8,104)):
                d.ellipse(xy((cx+dx-3,dy-3,cx+dx+3,dy+3)),MINT)
        elif key=="connect":
            for dx,dy in ((-9,-8),(-2,-2)):
                box((cx+dx,99+dy,cx+dx+11,99+dy+10),None,LILAC,2)
        elif key=="processes":
            line(cx-10,99,cx-6,99,cx-3,92,cx+2,106,cx+5,99,cx+10,99)
        else:
            for y,dx in ((95,4),(103,-4)):
                line(cx-9,y,cx+9,y)
                d.ellipse(xy((cx+dx-3,y-3,cx+dx+3,y+3)),LILAC)
        label(x+46,98,title,15,MINT if key=="teams" else INK,True)
        hit(key,rect,t["teamShortcut"] if key=="teams" else title)
    label(42,150,t[page+"Title"],29,INK,True)
    label(43,185,t[page+"Sub"],16,DIM)
    if page=="home":
        for i,y,k in [(1,223,"agent"),(2,371,"project"),(3,492,"access")]:
            label(43,y,"0"+str(i),14,HOT,True)
            label(73,y,t["projectGroup" if k=="project" and group else k],17,INK,True)
        if not group and profile=="read":
            rect=(504,474,818,511)
            box(rect,"#392762" if compact else PANEL,LINE,10)
            title=t["catalogCompact" if compact else "catalogStandard"]
            label(661,492,title,14,LILAC,True,"mm")
            hit("catalog",rect,title)
        if group and folder:
            rect=(348,353,536,390)
            box(rect,PANEL,LINE,10)
            title=t["subset" if selection else "groups"]
            label(442,371,title,14,LILAC,True,"mm")
            hit("groups",rect,title)
        if profile!="desktop":
            rect=(548,353,818,390)
            box(rect,PANEL,LINE,10)
            for i,key in enumerate(("single","all")):
                x=551+i*132
                if i==int(group):
                    box((x,356,x+132,387),"#392762",None,8)
                label(x+66,371,t[key],14,LILAC if i==int(group) else DIM,True,"mm")
                if i!=int(group):hit("scope",(x,353,x+132,390),t[key])
        for i,key in enumerate(("chatgpt","claude","gemini","more")):
            x=42+i*197
            sel=client==key or (key=="more" and client in ("cursor","other"))
            rect=(x,244,x+185,332)
            box(rect,"#332456" if sel else PANEL,LILAC if sel else LINE)
            cx=x+25
            if i==0:
                for j in range(6):
                    a=j*math.pi/3
                    pts=[]
                    for u,v in ((-4,-3),(-4,-10),(2,-14),(9,-10),(9,-3)):
                        pts.extend((cx+u*math.cos(a)-v*math.sin(a),272+u*math.sin(a)+v*math.cos(a)))
                    line(*pts,c=INK,w=2)
            elif i==1:
                for j in range(12):
                    a=j*math.pi/6+.19
                    line(cx,272,cx+math.cos(a)*13,272+math.sin(a)*13,c="#ff976f",w=3)
            elif i==2:
                d.polygon(xy(tuple(v for j in range(100) for v in
                    (cx+16*math.cos(j*math.pi/50)**3,272+16*math.sin(j*math.pi/50)**3))),"#94a5ff")
                d.polygon(xy((cx+9,258,cx+12,262,cx+15,263,cx+12,265,cx+9,269,cx+7,265,cx+4,263,cx+7,262)),MINT)
            else:
                for a in (cx-6,cx+6):
                    for y in (266,278):
                        box((a-4,y-4,a+4,y+4),DIM,None,2)
            if sel:
                tick(x+162,267)
            title=t[client] if key=="more" and sel else t[key]
            label(x+14,308,title,16,INK,True)
            hit(key,rect,title)
        for y,key,title,desc in [(396,"choose",folder or t["chooseGroup" if group else "choose"],""),(517,"access",t["mode"+profile],t["hint"+profile])]:
            rect=(42,y,818,y+62)
            box(rect)
            mid=y+31
            if key=="choose":
                line(60,mid+9,60,mid-9,69,mid-9,73,mid-5,83,mid-5,83,mid+9,60,mid+9)
                line(61,mid-2,82,mid-2)
            else:
                line(71,mid-11,81,mid-7,80,mid+2,77,mid+7,71,mid+11,65,mid+7,62,mid+2,61,mid-7,71,mid-11)
                line(67,mid,70,mid+3,75,mid-3)
            label(98,mid,title,16,INK,True,limit=645,fixed=key=="choose" and bool(folder))
            if desc:
                label(315,mid,desc,15,DIM)
            line(779,mid-5,784,mid,779,mid+5,c=DIM)
            hit(key,rect,title+" "+desc)
        note=t["tunnelNote" if client=="chatgpt" else "manual" if client=="other" else "direct"]
        primary=t["testing"] if busy else t["chooseGroup" if group else "choose"] if not folder else t["tunnelNext"] if client=="chatgpt" else t["copySetup"] if client=="other" else t["saveSetup"]
    elif page=="more":
        for i,k in enumerate(("cursor","other")):
            row(220+i*98,client==k,k,t[k],t["direct" if k=="cursor" else "manual"])
        note=t["local"]
        primary=t["return"]
    elif page=="access":
        for i,p in enumerate(("read","edit","develop","desktop","full")):
            row(212+i*78,profile==p,p,t["mode"+p],t["detail"+p])
        note=t["minimum"]
        primary=t["return"]
    else:
        keys=["step1","step2","step3"] if page=="help" else ["passed","paste" if client=="other" else "restart","try"]
        for i,k in enumerate(keys):
            y=214+i*110
            box((42,y,818,y+94))
            tick(76,y+47) if k=="passed" else label(76,y+47,str(i+1),22,MINT,True,"mm")
            label(109,y+30,t[k],18,INK,True)
            label(109,y+61,t["tryScreen" if k=="try" and profile=="desktop" else "tryProjects" if k=="try" and group else k+"Info"].replace("{}",t[client]),15,DIM)
        note=t["undo"] if undo else t["local"]
        primary=t["finish" if page in ("done","copied") else "return"]
        if undo:
            hit("undo",(42,608,350,662),note)
    line(42,601,818,601,c=LINE,w=1)
    label(43,622 if page=="home" else 635,note,14,MINT if undo else DIM,undo)
    if page=="home":
        label(43,648,"by Artemis Fox",13,LILAC,True)
    rect=(554,611,818,659)
    if busy:
        box(rect,LINE,None,12)
    else:
        bar,mask=gradient()
        im.paste(bar,xy(rect[:2]),mask)
    label(686,635,primary,17,INK,True,"mm")
    hit("primary",rect,primary)
    # Downsample artwork only. Rasterize text and the transparent mark at final pixel size.
    im=im.resize((round(W*scale),round(H*scale)),Image.Resampling.LANCZOS)
    d=ImageDraw.Draw(im)
    for position,text,face,color,anchor in labels:
        d.text(position,text,font=face,fill=color,anchor=anchor)
    with Image.open(Path(__file__).parent/"branding"/"Mark.png") as source:
        side=round(42*scale)
        logo=source.convert("RGBA").resize((side,side),Image.Resampling.LANCZOS)
    im.paste(logo,(round(40*scale),round(22*scale)),logo)
    return im,actions
