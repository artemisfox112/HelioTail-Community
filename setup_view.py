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
MINT="#c0aaff"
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
            y=135+(i-17)*1.32+math.sin(7*t+i*.047)*math.sin(t*math.pi)*48
            points.extend((x,y))
        for j in range(0,len(points)-2,2):
            t=j/(len(points)-2)
            a=math.sin(t*math.pi)**.8*(.18+.31*(i/34)**2)
            color=tuple(round(c+(v-c)*a) for c,v in zip((16,15,32),(255-130*t*t,146-105*t,36+219*t)))
            d.line(xy(points[j:j+4]),color,2)
    for x,y,r in [(541,112,2),(612,160,2.4),(667,89,1.8),(776,154,2.4),(736,114,1.5)]:
        d.ellipse(xy((x-r,y-r,x+r,y+r)),HOT)
    return im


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
        if limit and f.getlength(s)>limit*scale:
            tail=s[-17:]
            s=s[:-17]
            while s and f.getlength(s+"…"+tail)>limit*scale:
                s=s[:-1]
            s+="…"+tail
        labels.append(((round(x*scale),round(y*scale)),s,f,c,anchor))

    def line(*points,c=MINT,w=2):
        d.line(xy(points),c,w*2,joint="curve")

    def hit(key,rect,s):
        if not busy:
            actions[key]=(tuple(round(v*scale) for v in rect),s)

    def tick(x,y):
        d.ellipse(xy((x-9,y-9,x+9,y+9)),MINT)
        line(x-4,y,x-1,y+3,x+4,y-3,c=BG)

    def row(y,selected,key,name,desc):
        rect=(42,y,818,y+76)
        box(rect,"#332456" if selected else PANEL,MINT if selected else LINE)
        if selected:
            tick(70,y+38)
        else:
            d.ellipse(xy((62,y+30,78,y+46)),outline=DIM,width=2)
        label(95,y+23,name,17,INK,True)
        label(95,y+50,desc,15,DIM)
        hit(key,rect,name+"  "+desc)

    label(92,42,"Helio",21,INK,True)
    box((146,30,219,56),"#070713",LINE,6)
    label(152,43,">",18,HOT,True,fixed=True)
    label(164,43,"Tail",18,INK,True,fixed=True)
    line(205,50,214,50,c=MINT,w=2)
    box((230,29,330,58),"#251e3b",None,12)
    label(280,43,"Community",14,"#c0aaff",True,"mm")
    rect=(340,25,446,61)
    title=t.get("processes","Processes")
    box(rect,PANEL,LINE,11)
    label(393,43,title,13 if " " in title else 14,MINT,True,"mm")
    hit("processes",rect,title)
    rect=(454,25,530,61)
    box(rect,BG,LINE,11)
    label(492,43,t.get("tray","To tray"),15,DIM,True,"mm")
    hit("tray",rect,t.get("tray","To tray"))
    rect=(537,25,612,61)
    box(rect,PANEL,LINE,11)
    label(574,43,"Connect",13,MINT,True,"mm")
    hit("connect",rect,"HelioTail Connect")
    rect=(618,25,697,61)
    box(rect,PANEL,LINE,11)
    title=t.get("manage","Manage")
    label(657,43,title,10 if len(title)>8 else 13,MINT if "↑" in title else INK,True,"mm")
    hit("manage",rect,title)
    for key,x,s in [("lang",705,t["switch"]),("help",781,"?" if page=="home" else "×")]:
        rect=(x,25,767 if x==705 else 818,61)
        box(rect,BG,LINE,11)
        label((rect[2]+x)/2,42,s,16 if x==705 else 22,INK,True,"mm")
        if page!="done" or key!="lang":
            hit(key,rect,t["guide"] if s=="?" else t["return"] if s=="×" else s)
    label(42,116,t[page+"Title"],34,INK,True)
    label(43,162,t[page+"Sub"],16,DIM)
    if page=="home":
        for i,y,k in [(1,218,"agent"),(2,371,"project"),(3,492,"access")]:
            label(43,y,"0"+str(i),14,HOT,True)
            label(73,y,t["projectGroup" if k=="project" and group else k],17,INK,True)
        if not group and profile=="read":
            rect=(504,474,818,511)
            box(rect,"#392762" if compact else PANEL,LINE,10)
            title=t["catalogCompact" if compact else "catalogStandard"]
            label(661,492,title,14,MINT,True,"mm")
            hit("catalog",rect,title)
        if group and folder:
            rect=(348,353,536,390)
            box(rect,PANEL,LINE,10)
            title=t["subset" if selection else "groups"]
            label(442,371,title,14,MINT,True,"mm")
            hit("groups",rect,title)
        if profile!="desktop":
            rect=(548,353,818,390)
            box(rect,PANEL,LINE,10)
            for i,key in enumerate(("single","all")):
                x=551+i*132
                if i==int(group):
                    box((x,356,x+132,387),"#392762",None,8)
                label(x+66,371,t[key],14,MINT if i==int(group) else DIM,True,"mm")
                if i!=int(group):hit("scope",(x,353,x+132,390),t[key])
        for i,key in enumerate(("chatgpt","claude","gemini","more")):
            x=42+i*197
            sel=client==key or (key=="more" and client in ("cursor","other"))
            rect=(x,244,x+185,332)
            box(rect,"#332456" if sel else PANEL,MINT if sel else LINE)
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
            label(x+14,308,t["cursor"] if key=="more" and client=="cursor" else t[key],16,INK,True)
            hit(key,rect,t[key])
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
            row(218+i*98,client==k,k,t[k],t["direct" if k=="cursor" else "manual"])
        note=t["local"]
        primary=t["return"]
    elif page=="access":
        for i,p in enumerate(("read","edit","develop","desktop","full")):
            row(187+i*82,profile==p,p,t["mode"+p],t["detail"+p])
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
        primary=t["finish" if page=="done" else "return"]
        if undo:
            hit("undo",(42,608,350,662),note)
    line(42,601,818,601,c=LINE,w=1)
    label(43,635,note,14,MINT if undo else DIM,undo)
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
