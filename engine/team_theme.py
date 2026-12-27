"""Per-project light palette for Agent Teams, including modal child windows."""
from functools import partial
import tkinter as tk
from tkinter import ttk
from weakref import proxy,ref

from controls import dark_frames

BG="#f5f6fc"
PANEL="#ffffff"
INK="#1c1d36"
MUTED="#515674"
LINE="#b5bad1"
SOFT="#e5e7f7"
ACCENT="#6448d7"
MINT="#006556"
ERROR="#a1243b"
WARN="#854100"
TEXT={
    "#b9b5cf":MUTED,"#bcb8d1":MUTED,"#aaa5bb":MUTED,"#ddd9ff":"#373853",
    "#64e6c6":MINT,"#65e3c2":MINT,"#90efd2":MINT,
    "#ffac94":ERROR,"#ffac9e":ERROR,"#ffb5ad":ERROR,"#ffce88":WARN,
    "#c0aaff":"#5035b6","#c8b7ff":"#5035b6",
}
PRIMARY={"#6349cb":ACCENT,"#6448d7":ACCENT,"#6244d6":ACCENT,
         "#146c60":MINT,"#126759":MINT,"#4b273c":ERROR,"#304d6c":"#315784"}
COLORS={"background","foreground","activebackground","activeforeground",
        "selectbackground","selectforeground","selectcolor","insertbackground",
        "disabledforeground","disabledbackground","readonlybackground",
        "highlightbackground","highlightcolor","buttonbackground","troughcolor"}


def _colors(w,source):
    bg=str(source.get("background","")).lower()
    fg=str(source.get("foreground","")).lower()
    surface=BG if bg in ("#10101e","#100f20") else PANEL
    colors=dict(background=surface,foreground=TEXT.get(fg,INK),selectbackground=ACCENT,
                selectforeground=PANEL,selectcolor=SOFT,insertbackground=INK,
                disabledforeground=MUTED,disabledbackground=BG,
                readonlybackground=BG if str(source.get("readonlybackground"))=="#100f20" else PANEL,
                highlightbackground=LINE,highlightcolor=ACCENT,buttonbackground=SOFT,
                activebackground=SOFT,activeforeground=INK,troughcolor=BG)
    if isinstance(w,tk.Button):
        if bg in PRIMARY:
            colors.update(background=PRIMARY[bg],foreground=PANEL,activeforeground=PANEL,
                          activebackground="#452caa" if PRIMARY[bg]==ACCENT else "#292942",
                          disabledforeground="#efedff")
        else:
            colors.update(background=SOFT,activebackground="#d4d7f0")
    elif isinstance(w,tk.Scrollbar):
        colors.update(background=LINE,activebackground=MUTED)
    return {k:colors[k] for k in source}


def _update(w,cnf=None,**kw):
    """Keep live warnings and status changes when returning to the dark palette."""
    if (cnf is None or isinstance(cnf,dict)) and (cnf or kw):
        options={**(cnf or {}),**kw}
        changed=False
        for key in tuple(options):
            name={"fg":"foreground","bg":"background"}.get(key,key)
            if name in w._ht_original and options[key] is not None:
                w._ht_original[name]=options.pop(key)
                changed=True
        if changed:
            options.update(_colors(w,w._ht_original))
            return tk.Misc.configure(w,options)
    return tk.Misc.configure(w,cnf,**kw)


def _style(s,name):
    """Prefix, rather than replace, the existing style to inherit layout and DPI."""
    key="HTLight."+name
    if name.endswith("Treeview"):
        s.configure(key,background=PANEL,fieldbackground=PANEL,foreground=INK,bordercolor=LINE)
        s.map(key,background=[("selected",ACCENT)],foreground=[("selected",PANEL)])
        s.configure(key+".Heading",background=SOFT,foreground=INK,bordercolor=LINE)
        s.map(key+".Heading",background=[("active",SOFT)])
    elif name.endswith("TScrollbar"):
        s.configure(key,background=LINE,troughcolor=BG,bordercolor=BG,
                    lightcolor=LINE,darkcolor=LINE,arrowcolor=INK)
        s.map(key,background=[("pressed","#9188be"),("active","#aaa2d1")])
    else:
        s.configure(key,background=SOFT,foreground=INK,fieldbackground=PANEL,
                    bordercolor=LINE,lightcolor=LINE,darkcolor=LINE,arrowcolor=INK,
                    insertcolor=INK,selectbackground=ACCENT,selectforeground=PANEL)
        s.map(key,background=[("active","#d4d7f0"),("disabled",BG)],
              foreground=[("disabled",MUTED),("readonly",INK)],
              fieldbackground=[("disabled",BG),("readonly",PANEL)],
              selectbackground=[("readonly",PANEL)],selectforeground=[("readonly",INK)],
              arrowcolor=[("disabled",MUTED),("active",INK)],
              bordercolor=[("focus",ACCENT),("active",ACCENT)])


def _popup(w,light):
    # Tk owns the drop-down list and scrollbar. They aren't Python widgets,
    # and changing the option database would affect unrelated projects.
    try:
        box=w.tk.call("ttk::combobox::PopdownWindow",w._w)
        lb=f"{box}.f.l"
        if not w.tk.call("winfo","exists",lb):
            return
        bar=f"{box}.f.sb"
        if light:
            values={"-background":PANEL,"-foreground":INK,
                    "-selectbackground":ACCENT,"-selectforeground":PANEL}
            w._ht_popup=({k:w.tk.call(lb,"cget",k) for k in values},w.tk.call(bar,"cget","-style"))
            style="HTLight.Vertical.TScrollbar"
        else:
            values,style=w._ht_popup
            del w._ht_popup
        w.tk.call(lb,"configure",*(v for pair in values.items() for v in pair))
        w.tk.call(bar,"configure","-style",style)
    except tk.TclError:
        # Some Tk distributions use native drop-down controls.
        pass


def _tags(w,light):
    if light:
        w._ht_tags={}
        names=w.tag_names() if isinstance(w,tk.Text) else w.tk.splitlist(w.tk.call(w._w,"tag","names"))
        for name in names:
            if name=="sel":
                continue
            saved={}
            for key in ("foreground","background"):
                value=str(w.tag_cget(name,key) if isinstance(w,tk.Text) else w.tag_configure(name,key))
                if value.lower() in TEXT or value in ("#143232","#3a2032"):
                    saved[key]=value
            if saved:
                w._ht_tags[name]=saved
                palette={**TEXT,"#143232":"#def7ed","#3a2032":"#ffe6e9"}
                w.tag_configure(name,**{k:palette[v.lower()] for k,v in saved.items()})
    else:
        for name,options in w._ht_tags.items():
            w.tag_configure(name,**options)
        del w._ht_tags


class Theme:
    """One independent theme for a team window and its descendant dialogs."""
    def __init__(self,win):
        self.win=ref(win)
        self.light=False
        self.styles=set()
        dark_frames(win._root())
        self.attach(win)

    def attach(self,win):
        if not hasattr(win,"_ht_team_theme"):
            win._ht_team_theme=self
            win.bind("<Map>",self._mapped,add="+")
            if self.light:
                self._walk(win)

    def _mapped(self,event):
        if self.light and isinstance(event.widget,tk.Misc):
            self._apply(event.widget)

    def _use(self,w,name):
        if name not in self.styles:
            _style(ttk.Style(w),name)
            self.styles.add(name)
        return "HTLight."+name

    def _apply(self,w):
        if hasattr(w,"_ht_original")==self.light:
            return
        if isinstance(w,ttk.Widget):
            if self.light:
                w._ht_original=w.cget("style")
                name=str(w._ht_original or w.winfo_class())
                if isinstance(w,ttk.Scrollbar) and not w._ht_original:
                    name=str(w.cget("orient")).title()+"."+name
                w.configure(style=self._use(w,name))
                if isinstance(w,ttk.Combobox):
                    self._use(w,"Vertical.TScrollbar")
                    _popup(w,True)
            else:
                w.configure(style=w._ht_original)
                del w._ht_original
                if hasattr(w,"_ht_popup"):
                    _popup(w,False)
        elif self.light:
            w._ht_original={k:w.cget(k) for k in COLORS.intersection(w.keys())}
            w.configure(**_colors(w,w._ht_original))
            # Only this instance. Avoid retaining the project through a bound
            # method or modifying the Tk classes shared by other windows.
            w.configure=w.config=partial(_update,proxy(w))
        else:
            del w.configure,w.config
            w.configure(**w._ht_original)
            del w._ht_original
        if isinstance(w,(tk.Text,ttk.Treeview)):
            _tags(w,self.light)

    def _walk(self,w):
        if isinstance(w,tk.Toplevel):
            if getattr(w,"_ht_team_theme",self) is not self:
                return
            paint=getattr(w._root(),"_ht_paint_frame",None)
            if paint and w.winfo_ismapped():
                paint(w)
        self._apply(w)
        for child in list(w.children.values()):
            self._walk(child)

    def toggle(self):
        self.light=not self.light
        self._walk(self.win())
        return self.light
