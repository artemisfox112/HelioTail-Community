"""Private, foreground ChatGPT connection. No stored credentials."""
import hashlib
import queue
import threading
from tkinter import messagebox
import os
from pathlib import Path
import re
import sys
import tempfile
import tkinter as tk
import webbrowser

from controls import BG, INK, PANEL, TEAL, MUTED, label, button
HOME=Path(__file__).resolve().parent
sys.path.insert(0,str(HOME/"engine"))
from winhost import Job,environment
import link_health
import owner_report

PIN="a247a5b2fb67c18ea9633932ef61d001c451e73a49af51aaf164a0b77d24bc72"
RUNTIME=HOME/"tunnel"/"tunnel-client-runtime.exe"
PLATFORM="https://platform.openai.com/settings/organization/"
CHAT="https://chatgpt.com/#settings/Connectors"


def command(entry,tunnel_id,health):
    if not re.fullmatch(r"tunnel_[a-zA-Z0-9_-]{8,100}",tunnel_id):
        raise ValueError("invalid id")
    parts=[entry["command"],*entry["args"]]
    if any(any(c in s for c in '"\r\n\x00') for s in parts):
        raise ValueError("invalid path")
    # Quote each argument for the runtime's stdio parser. No shell is involved.
    cmd=" ".join('"'+s.replace("\\","/")+'"' for s in parts)
    return [str(RUNTIME),"run","--control-plane.tunnel-id",tunnel_id,
            "--control-plane.api-key","env:LC_TUNNEL_RUNTIME_KEY",
            "--mcp.command",cmd,"--mcp.stdio-send-initialized-notification",
            "--mcp.stdio-failure-policy","exit","--mcp.max-concurrent-requests","1",
            "--health.listen-addr","127.0.0.1:0","--health.url-file",str(health),
            "--log.format","json","--log.level","warn"]


class Connection:
    def __init__(self,entry,tunnel_id,key):
        if not key.isascii() or not key.startswith("sk-") or len(key)<20 or any(c.isspace() for c in key):
            raise ValueError("invalid key")
        if RUNTIME.resolve()!=RUNTIME or hashlib.sha256(RUNTIME.read_bytes()).hexdigest()!=PIN:
            raise OSError("runtime")
        self.tmp=tempfile.TemporaryDirectory(prefix="community-status-")
        self.health=Path(self.tmp.name)/"health"
        env=environment()
        env["LC_TUNNEL_RUNTIME_KEY"]=key
        self.job=Job(command(entry,tunnel_id,self.health),HOME,env=env,capture=False)

    def ready(self):
        return link_health.probe(self.health)["ready"]


    def close(self):
        if not self.job.done.is_set():
            self.job.stop()
        self.job.done.wait(1)
        self.tmp.cleanup()


def _sample(health,out):
    # No Tk objects or credentials enter this worker. Each attempt owns its
    # own queue so a late answer cannot be attributed to a later connection.
    try:
        out.put(link_health.probe(health))
    except Exception:
        out.put(dict(state="status",ready=False))


class Panel:
    def __init__(self,app):
        self.app=app
        self.t=t=app.t
        self.conn=None
        self.timer=self.pending=self.details=None
        base=app.settings.path.parent if app.settings else None
        self.journal=link_health.Journal(base)
        r=self.r=tk.Toplevel(app.r,bg=BG)
        from controls import scale_for,work_area
        scale=scale_for(r)
        width,height=work_area(r)
        compact=height<round(650*scale)
        gap=3 if compact else 7
        wrap=min(round(578*scale),width-80)
        r.title("HelioTail · ChatGPT")
        r.transient(app.r)
        r.resizable(False,False)
        r.protocol("WM_DELETE_WINDOW",self.close)
        r.bind("<Escape>",lambda e:self.close())
        body=tk.Frame(r,bg=BG)
        body.pack(padx=18,pady=gap+3)
        heading=tk.Frame(body,bg=BG)
        heading.pack(fill="x")
        label(heading,"ChatGPT",15,INK).pack(side="left")
        def tool(row,title,command):
            b=button(row,title,command)
            b.configure(font=("Segoe UI",10,"bold"),padx=9,pady=4)
            return b
        tool(heading,t["tray"],app.minimize).pack(side="right")
        tool(heading,t["manage"],app.manage).pack(side="right",padx=5)
        if hasattr(app,"open_team"):
            self.team=tool(heading,"Agent Teams",lambda:app.open_team(parent=r))
            self.team.configure(fg=TEAL)
            self.team.pack(side="right")
        label(body,t["private"],10,MUTED,wraplength=wrap).pack(fill="x",pady=gap)
        self.inputs=[]
        for title,url,secret in [(t["id"],PLATFORM+"tunnels",False),(t["runtimeKey"],PLATFORM+"api-keys",True)]:
            row=tk.Frame(body,bg=BG)
            row.pack(fill="x",pady=gap//2)
            label(row,title,11,INK).pack(side="left")
            tool(row,t["open"],lambda u=url:webbrowser.open(u)).pack(side="right")
            field=tk.Entry(body,width=52,bg=PANEL,fg=INK,insertbackground=TEAL,
                           font=("Segoe UI",11),relief="flat",show="*" if secret else "",exportselection=False)
            field.pack(fill="x",ipady=gap+2)
            self.inputs.append(field)
        self.saved=None
        self.remember=tk.BooleanVar(master=r,value=False)
        if app.settings:
            try:self.saved=app.settings.load()
            except (OSError,ValueError,RecursionError):self.saved=None
            if self.saved:
                self.inputs[0].insert(0,self.saved["tid"])
                self.inputs[1].configure(show="*")
                self.remember.set(True)
            prefs=tk.Frame(body,bg=BG)
            prefs.pack(fill="x",pady=4)
            self.check=tk.Checkbutton(prefs,text=t["remember"],variable=self.remember,
                bg=BG,fg=INK,selectcolor=PANEL,activebackground=BG,activeforeground=TEAL,
                font=("Segoe UI",10))
            self.check.pack(side="left")
            self.forget_button=tool(prefs,t["forget"],self.forget)
            self.forget_button.configure(state="normal" if self.saved else "disabled")
            self.forget_button.pack(side="right")
        line=tk.Frame(body,bg=BG)
        line.pack(fill="x",pady=gap)
        self.diagnostic=button(line,"Диагностика" if app.lang=="ru" else "Diagnostics",self.diagnostics)
        self.diagnostic.pack(side="right",padx=(8,0))
        self.status=label(line,t["savedKey" if self.saved else "wait"],10,TEAL,
                          wraplength=max(180,wrap-self.diagnostic.winfo_reqwidth()-12))
        self.status.pack(side="left",fill="x",expand=True)
        label(body,t["addPlugin"],10,MUTED,wraplength=wrap).pack(fill="x")
        bar=tk.Frame(body,bg=BG)
        bar.pack(fill="x",pady=gap)
        button(bar,t["plugins"],lambda:webbrowser.open(CHAT)).pack(side="left")
        self.toggle=button(bar,t["startTunnel"],self.start,True)
        self.toggle.pack(side="right")
        self.inputs[0].focus_set()
        r.grab_set()

    def diagnostics(self):
        if self.details and self.details.winfo_exists():
            self.details.lift()
            return
        lang=self.app.lang
        ru=lang=="ru"
        def sections():
            lines=self.journal.describe(lang).splitlines()
            result=[(lines[0],[])]
            for line in lines[1:]:
                if not line:
                    result.append(("",[]))
                elif not result[-1][0]:
                    result[-1]=(line,[])
                else:
                    result[-1][1].append(line)
            return result
        def clear():
            prompt="Очистить локальную историю подключений?" if ru else "Clear local connection history?"
            if not messagebox.askyesno("HelioTail",prompt,parent=self.details,default="no"):
                return False
            if not self.journal.clear():
                messagebox.showerror("HelioTail","Не удалось удалить журнал." if ru else
                                     "Could not delete the log.",parent=self.details)
            return True
        self.details=owner_report.show(self.r,"Диагностика связи" if ru else "Connection diagnostics",
                                       lang,sections,clear)

    def forget(self):
        self.stop()
        try:
            self.app.settings.forget()
        except (ValueError,OSError):
            self.status.configure(text=self.t["saveError"])
            return
        self.saved=None
        self.remember.set(False)
        self.forget_button.configure(state="disabled")
        for field in self.inputs:field.delete(0,"end")
        self.status.configure(text=self.t["forgotten"])

    def start(self):
        if self.conn:
            self.stop()
            return
        tid,key=self.inputs
        try:
            identity=tid.get().strip()
            secret=key.get().strip()
            if not secret and self.saved and identity==self.saved["tid"]:
                secret=self.saved["key"]
            self.conn=Connection(self.app.entry,identity,secret)
        except ValueError:
            self.status.configure(text=self.t["invalidKey"])
            return
        except Exception:
            self.status.configure(text=self.t["runtimeError"])
            return
        finally:
            key.delete(0,"end")
        if self.app.settings:
            try:
                if self.remember.get():
                    self.app.settings.save(self.app.folder,self.app.profile,self.app.lang,self.app.group,identity,secret,self.app.selection,self.app.compact)
                    self.saved=self.app.settings.load()
                elif self.saved:
                    self.app.settings.forget()
                    self.saved=None
            except (OSError,ValueError):
                self.stop()
                self.status.configure(text=self.t["saveError"])
                return
        if self.app.settings:
            self.check.configure(state="disabled")
            self.forget_button.configure(state="normal" if self.saved else "disabled")
        for field in self.inputs:
            field.configure(state="disabled")
        self.toggle.configure(text=self.t["stopTunnel"],bg="#5b2848",fg="#ffd5dc")
        self.journal.start()
        self.status.configure(text=self.t["connecting"])
        self.poll()

    def poll(self):
        self.timer=None
        if not self.conn:
            return
        if self.conn.job.done.is_set():
            self.stop(unexpected=True)
            return
        if self.pending is None:
            self.pending=queue.SimpleQueue()
            threading.Thread(target=_sample,args=(self.conn.health,self.pending),
                             daemon=True,name="HelioTail-Health").start()
        try:
            sample=self.pending.get_nowait()
        except queue.Empty:
            self.timer=self.r.after(125,self.poll)
            return
        self.pending=None
        self.journal.observe(sample)
        text=self.t["ready"] if sample["state"]=="ok" else self.journal.status(self.app.lang)
        if self.status["text"]!=text:
            self.status.configure(text=text)
        self.timer=self.r.after(1600,self.poll)

    def stop(self,unexpected=False):
        self.pending=None
        if self.timer:
            self.r.after_cancel(self.timer)
            self.timer=None
        if self.conn:
            self.journal.stop(unexpected)
            self.conn.close()
            self.conn=None
        self.toggle.configure(text=self.t["startTunnel"],bg="#6448d7",fg=INK)
        if self.app.settings:self.check.configure(state="normal")
        for field in self.inputs:
            field.configure(state="normal")
        self.status.configure(text=self.journal.status(self.app.lang) if unexpected else
                              self.t["savedKey" if self.saved else "wait"])

    def close(self):
        self.stop()
        self.r.destroy()
        self.app.panel=None
