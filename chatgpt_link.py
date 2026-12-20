"""Private, foreground ChatGPT connection. No stored credentials."""
import hashlib
import json
import http.client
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
        try:
            url=self.health.read_text("utf8").strip()
            m=re.fullmatch(r"http://127\.0\.0\.1:(\d{1,5})/?",url)
            if not m:
                return False
            conn=http.client.HTTPConnection("127.0.0.1",int(m[1]),timeout=.22)
            try:
                conn.request("GET","/health?details=true")
                response=conn.getresponse()
                if response.status!=200:
                    return False
                data=json.loads(response.read(65536))
                components=data["components"]
                return (data["ready"] is True and components["control-plane"]["status"]=="ok"
                        and components["mcp"]["details"]["child_state"]=="running")
            finally:
                conn.close()
        except (OSError,ValueError,TypeError,KeyError,http.client.HTTPException):
            return False

    def close(self):
        if not self.job.done.is_set():
            self.job.stop()
        self.job.done.wait(1)
        self.tmp.cleanup()


class Panel:
    def __init__(self,app):
        self.app=app
        self.t=t=app.t
        self.conn=None
        self.timer=None
        r=self.r=tk.Toplevel(app.r,bg=BG)
        from controls import scale_for,work_area
        wrap=min(round(560*scale_for(r)),work_area(r)[0]-80)
        r.title("HelioTail · ChatGPT")
        r.transient(app.r)
        r.resizable(False,False)
        r.protocol("WM_DELETE_WINDOW",self.close)
        r.bind("<Escape>",lambda e:self.close())
        body=tk.Frame(r,bg=BG)
        body.pack(padx=22,pady=16)
        heading=tk.Frame(body,bg=BG)
        heading.pack(fill="x")
        label(heading,"ChatGPT   /   Secure MCP Tunnel",14,TEAL).pack(side="left")
        button(heading,t["manage"],app.manage).pack(side="right")
        button(heading,t["tray"],app.minimize).pack(side="right",padx=3)
        label(body,t["private"],10,MUTED,wraplength=wrap).pack(fill="x",pady=8)
        self.inputs=[]
        for title,url,secret in [(t["id"],PLATFORM+"tunnels",False),(t["runtimeKey"],PLATFORM+"api-keys",True)]:
            row=tk.Frame(body,bg=BG)
            row.pack(fill="x",pady=4)
            label(row,title,11,INK).pack(side="left")
            button(row,t["open"],lambda u=url:webbrowser.open(u)).pack(side="right")
            field=tk.Entry(body,width=52,bg=PANEL,fg=INK,insertbackground=TEAL,
                           font=("Segoe UI",11),relief="flat",show="*" if secret else "",exportselection=False)
            field.pack(fill="x",ipady=6)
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
            button(prefs,t["forget"],self.forget).pack(side="right")
        self.status=label(body,t["savedKey" if self.saved else "wait"],10,TEAL,wraplength=wrap)
        self.status.pack(fill="x",pady=12)
        label(body,t["addPlugin"],10,MUTED,wraplength=wrap).pack(fill="x")
        bar=tk.Frame(body,bg=BG)
        bar.pack(fill="x",pady=10)
        button(bar,t["plugins"],lambda:webbrowser.open(CHAT)).pack(side="left")
        self.toggle=button(bar,t["startTunnel"],self.start,True)
        self.toggle.pack(side="right")
        self.inputs[0].focus_set()
        r.grab_set()

    def forget(self):
        self.stop()
        try:
            self.app.settings.forget()
        except (ValueError,OSError):
            self.status.configure(text=self.t["saveError"])
            return
        self.saved=None
        self.remember.set(False)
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
        if self.app.settings:self.check.configure(state="disabled")
        for field in self.inputs:
            field.configure(state="disabled")
        self.toggle.configure(text=self.t["stopTunnel"])
        self.poll()

    def poll(self):
        self.timer=None
        if self.conn.job.done.is_set():
            self.stop()
            self.status.configure(text=self.t["closedTunnel"])
            return
        self.status.configure(text=self.t["ready" if self.conn.ready() else "connecting"])
        self.timer=self.r.after(1600,self.poll)

    def stop(self):
        if self.timer:
            self.r.after_cancel(self.timer)
            self.timer=None
        if self.conn:
            self.conn.close()
            self.conn=None
        self.toggle.configure(text=self.t["startTunnel"])
        if self.app.settings:self.check.configure(state="normal")
        for field in self.inputs:
            field.configure(state="normal")
        self.status.configure(text=self.t["savedKey" if self.saved else "wait"])

    def close(self):
        self.stop()
        self.r.destroy()
        self.app.panel=None
