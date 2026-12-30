"""Set up a local client after an explicit user action."""
import ctypes
import json
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox
import ctypes.wintypes
import threading,queue
from PIL import ImageTk, ImageEnhance, ImageDraw

HOME=Path(__file__).resolve().parent
sys.path[:0]=[str(HOME),str(HOME/'engine')]
from controls import words,enable_dpi,scale_for,dark_frames
from clients import CLIENTS, KEY, locations, preferred, probe, plan
from setup_view import BG, W, H, render

PROFILES=("read","edit","develop","desktop","full")


def configuration(path,profile,language,group=False,selection=None,compact=False):
    if compact and (profile!="read" or group):
        raise ValueError("BAD_CATALOG")
    root=Path(path)
    if (".." in root.parts or profile not in PROFILES or language not in ("en","ru")
        or not root.is_absolute() or root.drive.startswith("\\") or not root.is_dir()
        or root.resolve()!=root or root.parent==root or root.is_relative_to(HOME) or HOME.is_relative_to(root)):
        raise ValueError("INVALID_ROOT")
    if selection:
        import re
        if not group or profile=="desktop" or not re.fullmatch("[a-f0-9]{64}",selection):
            raise ValueError("BAD_SCOPE")
    return {"mcpServers":{"localcommander-"+profile:{
        "command":str(Path(sys.executable).with_name("python.exe")),
        "args":["-I","-B",str(HOME/"community.py"),"--root",str(root),"--profile",profile,"--lang",language]+(["--all-projects"] if group and profile!="desktop" else [])+(["--selection",selection] if selection else [])+(["--compact-catalog"] if compact else [])}}}


class Setup:
    def __init__(self,r,language,paths,settings=None):
        dark_frames(r)
        self.r=r
        self.lang=language
        self.paths=paths
        self.available=None
        self.tray=None
        self.client="chatgpt"
        self.group=False
        self.selection=None
        self.settings=settings
        self.restore=None
        self.panel=None
        self.folder=""
        self.profile="read"
        self.compact=False
        self.page="home"
        self.change=None
        self.busy=False
        self.buttons={}
        self.teams={}
        self.result=queue.Queue()
        r.title("HelioTail Community")
        if sys.platform=="win32":
            r.iconbitmap(default=str(HOME/"branding"/"App.ico"))
        r.configure(bg=BG)
        r.resizable(False,False)
        from controls import work_area
        width,height=work_area(r)
        self.scale=min(max(1,scale_for(r)),(width-24)/W,(height-46)/H)
        w,h=round(W*self.scale),round(H*self.scale)
        r.geometry(f"{w}x{h}+{(width-w)//2}+{max(0,(height-h-40)//2)}")
        self.bg=tk.Label(r,bd=0,highlightthickness=0)
        self.bg.place(x=0,y=0,width=w,height=h)
        r.bind("<Escape>",lambda e:self.act("help") if self.page!="home" else None)
        r.protocol("WM_DELETE_WINDOW",self.close)
        self.draw()
        if settings:
            try:
                saved=settings.load()
                if saved:
                    configuration(saved["folder"],saved["profile"],saved["lang"],saved["group"],saved.get("selection"),saved.get("catalog")=="compact")
                    self.folder=saved["folder"]
                    self.lang=saved["lang"]
                    self.profile=saved["profile"]
                    self.group=saved["group"]
                    self.selection=saved.get("selection")
                    self.compact=saved.get("catalog")=="compact"
                    self.restore=saved
                    self.act("primary")
            except (OSError,ValueError,RecursionError):
                if self.alert("resetSaved",True):
                    settings.forget()

    def minimize(self):
        if not self.tray:
            from native_tray import Tray
            self.tray=Tray(self.r,HOME/"branding"/"Tray.ico",self.show_window,self.close,lang=self.lang)
            self.tray_poll()
        if self.tray.available:
            if self.panel:
                self.panel.r.grab_release()
                self.panel.r.withdraw()
            self.r.withdraw()
        else:self.r.iconify()

    def tray_poll(self):
        if self.tray:self.tray.poll()
        if self.tray:self.r.after(180,self.tray_poll)

    def show_window(self):
        self.r.deiconify()
        self.r.lift()
        if self.panel:
            self.panel.r.deiconify()
            self.panel.r.lift()
            self.panel.r.grab_set()

    def manage(self,mode=None):
        from management import Manager
        Manager(self,self.panel.r if self.panel else self.r,mode)

    def open_team(self,parent=None,*,project_path=None):
        # A local team is scoped to one workspace. Opening it never grants
        # access to an MCP client or changes a saved project group.
        from workspace import Workspace
        import team_view
        owner=parent or self.r
        path=project_path if project_path is not None else (self.folder if not self.group else "")
        if not path:
            path=filedialog.askdirectory(parent=owner,mustexist=True,title=self.t["teamProject"])
            if not path:
                return
        try:
            configuration(path,self.profile,self.lang)
            project=Path(path)
            window=self.teams.get(project)
            if window and window.winfo_exists():
                window.deiconify()
                window.lift()
                if parent and window.master is not parent:
                    # The window can predate the modal ChatGPT panel.
                    window.grab_set()
                window.focus_set()
                return window
            workspace=Workspace(project)
        except (ValueError,OSError):
            if project_path is None:
                return messagebox.showerror("HelioTail",self.t["invalid"],parent=owner)
            return
        window=None
        try:
            window=team_view.show(owner,workspace,self.lang)
        finally:
            if not window:
                workspace.close()
        if not window:
            return
        self.teams[project]=window
        def cleanup(event):
            if event.widget is window:
                self.teams.pop(project,None)
                workspace.close()
                if self.panel and self.panel.r.winfo_viewable() and not self.r.grab_current():
                    self.panel.r.grab_set()
        window.bind("<Destroy>",cleanup,add="+")
        return window

    def close(self):
        if self.tray:
            self.tray.close()
            self.tray=None
        if self.panel:
            self.panel.close()
        self.r.destroy()

    def draw(self,focus=None):
        # Process-count or update changes can redraw while a keyboard user
        # navigates setup. Do not lose their position or steal a dialog's focus.
        if focus is None:
            current=self.r.focus_get()
            focus=next((k for k,b in self.buttons.items() if b is current),None)
        self.t=words(self.lang)["setup"]
        count=getattr(self,"process_count",0)
        if count:self.t["processes"]+=" "+(str(count) if count<100 else "99+")
        if self.available:self.t["manage"]+=" ↑"
        page="copied" if self.page=="done" and self.client=="other" else self.page
        im,actions=render(self.t,self.client,self.folder,self.profile,page,self.busy,
                          self.change is not None,self.scale,self.group,self.selection,self.compact)
        self.photo=ImageTk.PhotoImage(im,master=self.r)
        self.bg.configure(image=self.photo)
        for b in self.buttons.values():
            b.destroy()
        self.buttons.clear()
        def highlight(event,state,enabled):
            widget=event.widget
            if enabled:widget.hot.add(state)
            else:widget.hot.discard(state)
            widget.configure(image=widget.images[bool(widget.hot)])
        def activate(event):
            event.widget.invoke()
            return "break"
        # Tk's default tab order follows widget creation, not screen coordinates.
        def reading_order(item):
            x,y,*_=item[1][0]
            return y,x
        for key,(rect,name) in sorted(actions.items(),key=reading_order):
            x,y,x2,y2=rect
            crop=im.crop(rect)
            over=ImageEnhance.Brightness(crop).enhance(1.19)
            ImageDraw.Draw(over).rounded_rectangle((0,0,x2-x-1,y2-y-1),
                radius=int(12*self.scale),outline="#c0aaff",width=2)
            normal,hot=[ImageTk.PhotoImage(a,master=self.r) for a in (crop,over)]
            b=tk.Button(self.r,image=normal,text=name,borderwidth=0,highlightthickness=0,
                        relief="flat",padx=0,pady=0,cursor="hand2",takefocus=True,
                        command=lambda k=key:self.act(k))
            b.images=(normal,hot)
            b.hot=set()
            b.bind("<Enter>",lambda e:highlight(e,"hover",True))
            b.bind("<Leave>",lambda e:highlight(e,"hover",False))
            b.bind("<FocusIn>",lambda e:highlight(e,"focus",True))
            b.bind("<FocusOut>",lambda e:highlight(e,"focus",False))
            b.bind("<Return>",activate)
            b.bind("<KP_Enter>",activate)
            b.place(x=x,y=y,width=x2-x,height=y2-y)
            self.buttons[key]=b
        if focus in self.buttons:
            self.buttons[focus].focus_set()

    def alert(self,key,ask=False):
        fn=messagebox.askyesno if ask else messagebox.showerror
        return fn("HelioTail Community",self.t[key],parent=self.r)

    def act(self,key):
        if self.busy or self.panel:
            return
        if key=="teams":return self.open_team()
        if key=="connect":
            from pro_tools import show_connect
            return show_connect(self.r,self.lang,self.folder if not self.group else "")
        if key=="tray":return self.minimize()
        if key=="processes":return self.manage("tasks")
        if key=="manage":return self.manage()
        if key=="lang":
            self.lang="en" if self.lang=="ru" else "ru"
        elif key=="groups":
            from subsets import choose
            try:choose(self)
            except (OSError,ValueError):self.alert("groupError")
            return
        elif key=="scope":
            if not self.group and not self.alert("groupConfirm",True):
                return
            self.selection=None
            self.compact=False
            self.group=not self.group
            self.folder=""
        elif key=="catalog" and not self.group and self.profile=="read":
            self.compact=not self.compact
        elif key=="more":
            self.page="more"
            key=self.client if self.client in ("cursor","other") else "cursor"
        elif key in CLIENTS:
            self.client=key
            self.page="home"
            if key in ("cursor","other"):key="more"
        elif key in PROFILES:
            self.profile=key
            if key!="read":self.compact=False
            if key=="desktop":self.group=False;self.selection=None
            self.page="home"
            key="access"
        elif key=="undo":
            try:
                self.change.undo()
            except (ValueError,OSError):
                return self.alert("changed")
            self.change=None
            self.page="home"
            key="primary"
        elif self.page=="done":
            if key=="primary":
                return self.close()
            self.change=None
            self.page="home"
            key="primary"
        elif key=="help" or (key=="primary" and self.page!="home"):
            key={"more":"more","access":"access","help":"help"}.get(self.page,"primary")
            self.page="help" if self.page=="home" else "home"
        elif key=="access":
            self.page="access"
            key=self.profile
        elif key=="choose" or not self.folder:
            path=filedialog.askdirectory(parent=self.r,mustexist=True,title=self.t["chooseGroup" if self.group else "choose"])
            if not path:
                return
            try:
                configuration(path,self.profile,self.lang)
            except (OSError,ValueError):
                return self.alert("invalid")
            self.folder=str(Path(path))
            self.selection=None
        elif key=="primary":
            try:
                config=configuration(self.folder,self.profile,self.lang,self.group,self.selection,self.compact)
            except (OSError,ValueError):
                return self.alert("invalid")
            self.entry=next(iter(config["mcpServers"].values()))
            self.busy=True
            self.draw()
            threading.Thread(target=self.verify,daemon=True).start()
            self.r.after(60,self.poll)
            return
        self.draw(key)

    def verify(self):
        try:
            probe(self.entry,self.profile)
        except Exception:
            self.result.put(False)
        else:
            self.result.put(True)

    def poll(self):
        try:
            ok=self.result.get_nowait()
        except queue.Empty:
            self.r.after(60,self.poll)
            return
        self.busy=False
        try:
            if not ok:
                self.restore=None
                if self.settings and self.settings.path.exists() and self.client=="chatgpt" and self.alert("resetSaved",True):
                    self.settings.forget()
                return self.alert("groupError" if self.group else "failure")
            if self.client=="chatgpt":
                from chatgpt_link import Panel
                self.panel=Panel(self)
                if self.restore:
                    self.restore=None
                    self.panel.start()
                return
            if self.client=="other":
                try:
                    self.r.clipboard_clear()
                    self.r.clipboard_append(json.dumps({"mcpServers":{KEY:self.entry}},ensure_ascii=False,indent=2))
                except tk.TclError:
                    return self.alert("clipError")
            else:
                path=self.paths[self.client]
                if not path.parent.is_dir() and not self.alert("missing",True):
                    return
                change=plan(path,self.entry)
                if change.conflict and not self.alert("conflict",True):
                    return
                change.apply(replace=change.conflict)
                if change.old!=change.new:
                    self.change=change
            self.page="done"
        except (ValueError,OSError,RecursionError) as exc:
            self.alert(str(exc) if str(exc) in ("legacy","changed") else "problem")
        finally:
            self.draw(None if self.panel else "primary")


def restore_teams(app):
    # Discover only approved active jobs. Never change configured project groups.
    from team_recovery import projects
    results=queue.Queue()
    def scan():
        try:
            for path in projects():
                results.put(path)
        except Exception:
            pass  # Failure leaves checkpoints available for manual recovery.
        finally:
            results.put(None)
    def poll():
        try:
            path=results.get_nowait()
        except queue.Empty:
            app.r.after(250,poll)
            return
        if path is not None:
            app.r.after(400,poll)
            app.open_team(app.panel.r if app.panel else None,project_path=str(path))
    threading.Thread(target=scan,daemon=True,name="HelioTail-Checkpoints").start()
    app.r.after(250,poll)


def main():
    enable_dpi()
    lang="ru" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 1023 == 25 else "en"
    r=tk.Tk()
    from saved_connection import Settings
    app=Setup(r,lang,locations(),Settings())
    from management import startup
    startup(app)
    restore_teams(app)
    import privacy_view,usage_stats
    usage_stats.launch()
    r.after(450,lambda:privacy_view.offer(app))
    r.mainloop()


if __name__=="__main__":
    main()
