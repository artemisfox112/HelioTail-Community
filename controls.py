"""Local review UI. Tk runs in one dedicated thread per stdio process."""
from pathlib import Path
import json
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

HOME=Path(__file__).resolve().parent
BG="#100f20"
PANEL="#1d1932"
INK="#f1f5f8"
MUTED="#b9b5cf"
TEAL="#c0aaff"


def enable_dpi():
    import ctypes
    # Called before creating Tk, including in the standalone stdio server.
    u=ctypes.windll.user32
    try:
        # Windows can otherwise bitmap-stretch a system-aware window on another display.
        context=ctypes.c_void_p(-4)  # PER_MONITOR_AWARE_V2
        if not u.SetProcessDpiAwarenessContext(context):
            u.SetThreadDpiAwarenessContext(context)
    except AttributeError:
        u.SetProcessDPIAware()


def _theme(root):
    """Use one theme for the interpreter, before any view configures its own styles."""
    style=ttk.Style(root)
    style.theme_use("clam")
    line="#493f65"
    accent="#ac95ff"
    selected="#513991"
    for kind in ("Entry","Text","Listbox","Spinbox"):
        for key,value in (("background",PANEL),("foreground",INK),("selectBackground",selected),
                          ("selectForeground",INK),("insertBackground",INK),("highlightColor",accent),
                          ("highlightBackground",line),("relief","flat")):
            root.option_add(f"*{kind}.{key}",value)
    for kind in ("Entry","Spinbox"):
        root.option_add(f"*{kind}.disabledBackground","#231f36")
        root.option_add(f"*{kind}.disabledForeground","#aaa6bd")
        root.option_add(f"*{kind}.readonlyBackground",PANEL)
    root.option_add("*Spinbox.buttonBackground","#453968")
    for kind in ("Button","Radiobutton","Checkbutton"):
        root.option_add(f"*{kind}.activeBackground","#50387e")
        root.option_add(f"*{kind}.activeForeground",INK)
        root.option_add(f"*{kind}.disabledForeground","#a7a1bd")
        root.option_add(f"*{kind}.selectColor","#443573")
        root.option_add(f"*{kind}.cursor","hand2")
    style.configure("TEntry",fieldbackground=PANEL,foreground=INK,insertcolor=INK,lightcolor=line,
                    darkcolor=line,bordercolor=line,selectbackground=selected,selectforeground=INK,padding=3)
    style.map("TEntry",fieldbackground=[("disabled","#282438"),("readonly",PANEL)],
              foreground=[("disabled",MUTED)],bordercolor=[("focus",accent)])
    style.configure("TCombobox",fieldbackground=PANEL,background="#312a49",foreground=INK,
                    darkcolor=line,lightcolor=line,bordercolor=line,arrowcolor=INK,padding=(5,3))
    style.map("TCombobox",fieldbackground=[("disabled","#282438"),("readonly",PANEL)],
              foreground=[("disabled","#a7a1bd"),("readonly",INK)],
              selectbackground=[("readonly",PANEL)],selectforeground=[("readonly",INK)],
              bordercolor=[("focus",accent),("active",accent)],
              arrowcolor=[("disabled",MUTED),("active",INK)])
    style.configure("TScrollbar",background="#51476d",troughcolor="#19162b",
                    bordercolor="#19162b",lightcolor="#51476d",darkcolor="#51476d",arrowcolor=INK,
                    arrowsize=max(13,round(12*scale_for(root))))
    style.map("TScrollbar",background=[("pressed",accent),("active","#766590")])
    style.configure("TProgressbar",background="#65e3c2",troughcolor=PANEL,bordercolor=PANEL,
                    lightcolor="#65e3c2",darkcolor="#65e3c2")


def dark_frames(root):
    """Style this interpreter's own decorated windows, including recreated HWNDs."""
    import ctypes as c
    import sys
    if getattr(root,"_ht_frames",False):
        return
    root._ht_frames=True
    def mapped(event):
        w=event.widget
        if not isinstance(w,(tk.Tk,tk.Toplevel)):
            return
        # Child dialogs are separate Tk binding scopes. Look up their owner
        # here, without registering a root-wide callback per project.
        owner=w
        while owner and not hasattr(owner,"_ht_team_theme"):
            owner=owner.master
        if owner:
            owner._ht_team_theme.attach(w)
        if sys.platform=="win32":
            paint(w)
            w.after_idle(lambda:paint(w))
    root.bind("<Map>",mapped,add="+")
    root.bind_class("Toplevel","<Map>",mapped,add="+")
    if sys.platform!="win32":
        return
    contrast=(c.c_uint*4)(16 if c.sizeof(c.c_void_p)==8 else 12)
    high=c.windll.user32.SystemParametersInfoW(66,contrast[0],c.byref(contrast),0) and contrast[1]&1
    if not high:
        _theme(root)
    u=c.windll.user32
    u.GetAncestor.restype=c.c_void_p
    def paint(w):
        try:
            if not w.winfo_exists() or w.overrideredirect():
                return
            # Respect the user's high-contrast palette.
            flags=(c.c_uint*4)(16 if c.sizeof(c.c_void_p)==8 else 12)
            if u.SystemParametersInfoW(66,flags[0],c.byref(flags),0) and flags[1]&1:
                return
            hwnd=c.c_void_p(u.GetAncestor(c.c_void_p(w.winfo_id()),2))
            if not hwnd.value:
                return
            def attr(key,value):
                return c.windll.dwmapi.DwmSetWindowAttribute(hwnd,key,c.byref(c.c_uint(value)),4)
            light=getattr(getattr(w,"_ht_team_theme",None),"light",False)
            if attr(20,int(not light)):
                attr(19,int(not light))
            attr(35,0xFCF6F5 if light else 0x100C09)  # COLORREF, BGR
            attr(36,0x361D1C if light else 0xFFF9F7)
            attr(34,0xD6CDC8 if light else 0x382F28)
            if sys.getwindowsversion().build<22000:
                # Windows 10 caches the light caption even after accepting
                # attribute 20. Refresh only the nonclient paint state.
                u.GetActiveWindow.restype=c.c_void_p
                active=int(u.GetActiveWindow()==hwnd.value)
                u.SendMessageW(hwnd,0x86,1-active,0)  # WM_NCACTIVATE
                u.SendMessageW(hwnd,0x86,active,0)
        except (tk.TclError,AttributeError,OSError):
            pass
    root._ht_paint_frame=paint
    if root.winfo_ismapped():
        paint(root)


def ui_px(root,n):
    return round(n*max(1,scale_for(root)))


def team_geometry(w,width,height):
    x,y=work_area(w)
    w.geometry(f"{min(ui_px(w,width),x-30)}x{min(ui_px(w,height),y-60)}")


def scale_for(root):
    return round(root.winfo_fpixels("1i"))/96


def work_area(root):
    import ctypes as c
    from ctypes.wintypes import RECT
    rect=RECT()
    if c.windll.user32.SystemParametersInfoW(48,0,c.byref(rect),0):
        return rect.right-rect.left,rect.bottom-rect.top
    return root.winfo_screenwidth(),root.winfo_screenheight()


def words(language):
    if language not in ("en","ru"):
        raise ValueError("BAD_LANGUAGE")
    return json.loads((HOME/"locales"/(language+".json")).read_text(encoding="utf-8"))


def label(parent, text, size=11, color=INK, **kw):
    return tk.Label(parent,text=text,bg=BG,fg=color,font=("Segoe UI",size),
                    anchor="w",justify="left",**kw)


def button(parent, text, action, primary=False):
    return tk.Button(parent,text=text,command=action,bg="#6448d7" if primary else "#2b2643",
                     activebackground="#523594",activeforeground=INK,fg=INK,relief="flat",
                     padx=13,pady=7,borderwidth=0,font=("Segoe UI",11,"bold"),cursor="hand2")


class Owner:
    def __init__(self,lang,folder,profile):
        self.tr=words(lang)
        self.folder=folder
        self.profile=profile
        self.sharing=threading.Event()
        self.on_revoke=None
        self.closed=threading.Event()
        self.ready=threading.Event()
        self.requests=queue.Queue()
        self.thread=threading.Thread(target=self._loop,daemon=True)
        self.thread.start()
        if not self.ready.wait(6):
            raise RuntimeError("UI_UNAVAILABLE")

    def active(self):
        return self.sharing.is_set() and not self.closed.is_set() and self.thread.is_alive()

    def stop(self):
        was=self.sharing.is_set()
        self.sharing.clear()
        if was and self.on_revoke:
            threading.Thread(target=self.on_revoke,daemon=True).start()

    def close(self):
        self.stop()
        self.closed.set()
        self.thread.join(2)

    def review(self,action,args):
        if self.closed.is_set() or not self.thread.is_alive():
            return False
        reply=queue.Queue()
        self.requests.put((action,args,reply,time.monotonic()+45))
        while self.thread.is_alive() and not self.closed.is_set():
            try:
                return reply.get(timeout=.25)
            except queue.Empty:
                pass
        return False

    def _loop(self):
        import gc
        try:
            self._run_ui()
        finally:
            # Release Tk callback cycles on the thread that owns the Tcl interpreter.
            gc.collect()

    def _run_ui(self):
        t=self.tr
        enable_dpi()
        r=tk.Tk()
        dark_frames(r)
        scale=scale_for(r)
        width,height=work_area(r)
        def geometry(w,h,margin):
            w=min(round(w*scale),width-2*margin)
            h=min(round(h*scale),height-2*margin-40)
            r.geometry(f"{w}x{h}+{margin}+{margin}")
            return w
        r.withdraw()
        r.configure(bg=BG)
        r.title("HelioTail Community")
        r.attributes("-topmost", True)
        pending=None
        windows=[]
        scope=None

        def reset():
            r.withdraw()
            for child in r.winfo_children():
                child.destroy()

        def decide(ok=False):
            nonlocal pending
            if pending is None:
                self.stop()
                reset()
                return
            action,args,reply,until=pending
            pending=None
            chosen=True
            if action=="desktop_request" and ok and scope is not None:
                idx=scope.current()
                if idx<0:ok=False
                elif idx:chosen=windows[idx-1]
            reset()
            allowed=ok and time.monotonic()<until and not self.closed.is_set()
            if allowed and action in ("desktop_request","full_request"):
                geometry(490,76,12)
                r.resizable(False,False)
                button(r,t["stop"],decide).pack(side="right",padx=6,pady=6)
                label(r,t["full_active" if self.profile=="full" else "active"],11,TEAL).pack(side="left",padx=12,pady=8)
                r.deiconify()
                r.update_idletasks()
                self.sharing.set()
            reply.put(chosen if allowed else False)

        def ask():
            nonlocal scope,windows
            scope=None
            action,args,reply,until=pending
            reset()
            r.resizable(True,True)
            wrap=geometry(690,540,16)-54
            # Reserve the decision row before looking at variable-length content.
            bottom=tk.Frame(r,bg=BG)
            bottom.pack(side="bottom",fill="x",padx=18,pady=12)
            deny=button(bottom,t["deny"],decide)
            deny.pack(side="left")
            button(bottom,t["full_allow" if action=="full_request" else "share" if action=="desktop_request" else "allow"],
                   lambda:decide(True),True).pack(side="right")
            label(r,t["full_title" if self.profile=="full" else "review"],17,TEAL).pack(fill="x",padx=20,pady=(14,4))
            label(r,t[self.profile+"_note"],11,INK,wraplength=wrap).pack(fill="x",padx=20)
            label(r,str(self.folder),10,MUTED,wraplength=wrap).pack(fill="x",padx=20,pady=6)
            label(r,t["details"],10,MUTED,wraplength=wrap).pack(fill="x",padx=20)
            if action=="desktop_request":
                from desktop_tools import list_local_windows,suggest_window
                windows=list_local_windows()
                hint=suggest_window(windows,args.get("reason",""),args.get("application",""),args.get("title_hint",""))
                items=[t["whole"]]+[t["oneWindow"]+" · "+w.exe+" · "+w.title[:82] for w in windows]
                scope=ttk.Combobox(r,state="readonly",values=items)
                scope.pack(fill="x",padx=20,pady=4)
                scope.current(windows.index(hint)+1 if hint else 0)
            area=tk.Frame(r,bg=PANEL)
            area.pack(fill="both",expand=True,padx=18,pady=8)
            box=tk.Text(area,bg=PANEL,fg=INK,wrap="char",font=("Consolas",11),relief="flat")
            bar=ttk.Scrollbar(area,command=box.yview)
            box.configure(yscrollcommand=bar.set)
            bar.pack(side="right",fill="y")
            box.pack(fill="both",expand=True)
            data=json.dumps(args,ensure_ascii=False,indent=2)
            safe="".join(ch if ch.isprintable() or ch=="\n" else ascii(ch)[1:-1] for ch in data)
            box.insert("1.0",action+"\n"+safe)
            box.configure(state="disabled")
            r.deiconify()
            deny.focus_set()

        def tick():
            nonlocal pending
            if self.closed.is_set():
                r.quit()
                return
            if pending and time.monotonic()>=pending[-1]:
                decide(False)
            if not pending and not self.active():
                if r.state()!="withdrawn":
                    reset()
                try:
                    pending=self.requests.get_nowait()
                    ask()
                except queue.Empty:
                    pass
            r.after(80,tick)

        r.protocol("WM_DELETE_WINDOW",decide)
        r.bind("<Escape>",lambda event:decide(False))
        r.report_callback_exception=lambda *a:r.quit()
        r.after(50,tick)
        self.ready.set()
        try:
            r.mainloop()
        finally:
            self.stop()
            self.closed.set()
            r.destroy()
