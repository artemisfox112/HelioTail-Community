"""Session-local process custody and per-user history without command text."""
import os
from pathlib import Path
import sqlite3
import threading
import time

from task_runner import Runner
from credential_vault import BASE


def data_file():
    path=BASE/"history.sqlite"
    BASE.mkdir(exist_ok=True)
    if path.resolve()!=path or (path.exists() and (path.stat().st_nlink!=1 or not path.is_file())):
        raise ValueError("UNSAFE_HISTORY")
    return path


# Only these category identifiers cross the process boundary, never command lines.
def process_kind(args):
    import re
    if "commands" in args or "steps" in args:return "batch"
    text=(args.get("command") or args.get("script") or "").casefold()
    if any(x in text for x in ("http.server","vite","run dev","preview","localhost","127.0.0.1","next dev","npm start","ng serve")):return "preview"
    if "blender" in text:return "blender"
    if "ffmpeg" in text:return "media"
    if re.search(r"\b(pytest|unittest|vitest|test)\b",text):return "test"
    if "build" in text:return "build"
    if "python" in text:return "python"
    return "powershell" if args.get("shell")=="powershell" else "cmd"


def connect(path):
    db=sqlite3.connect(str(path) if path else ":memory:",timeout=3,check_same_thread=False)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS events(stamp INTEGER,action TEXT,state TEXT);
    CREATE TABLE IF NOT EXISTS live(token TEXT PRIMARY KEY,stamp INTEGER,project TEXT,operation TEXT,stop INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS process_info(token TEXT PRIMARY KEY,kind TEXT,age INTEGER,quiet INTEGER);
    CREATE TRIGGER IF NOT EXISTS forget_process AFTER DELETE ON live
    BEGIN DELETE FROM process_info WHERE token=OLD.token; END;
    """)
    return db


class Execution:
    def __init__(self,service,path=None):
        self.service=service
        self.closed=threading.Event()
        self.results_lock=threading.RLock()
        self.db_lock=threading.RLock()
        self.db=connect(path)
        self.authorization_current=self.task_current
        self.tasks=Runner(self,path)
        self.thread=threading.Thread(target=self.monitor,daemon=True)
        self.thread.start()

    def audit(self,action,state):
        if getattr(self.service,"persistent",False):
            import usage_stats
            if action=="command" and state=="completed:0":
                usage_stats.record("commands")
            elif state in ("MONITOR_ERROR","FAILED"):
                usage_stats.record("errors")
            elif state=="OK" and action not in ("system_info","list_processes","process_info","read_output","desktop_request_status"):
                usage_stats.record()
        try:
            with self.db_lock,self.db:
                self.db.execute("INSERT INTO events VALUES(?,?,?)",(int(time.time()),action,state))
                self.db.execute("DELETE FROM events WHERE rowid<=(SELECT max(rowid)-2000 FROM events)")
        except sqlite3.Error:
            pass

    def diagnostic_counts(self):
        counts=dict(program_nonzero=0,command_unknown=0,owner_denied=0,tool_rejected=0,internal_error=0,events=0)
        try:
            with self.db_lock:
                rows=self.db.execute("SELECT action,state FROM events ORDER BY rowid DESC LIMIT 2000").fetchall()
        except sqlite3.Error:return {"available":False}
        for action,state in rows:
            counts["events"]+=1
            if action=="command":
                if state.startswith("failed:") and state!="failed:0":counts["program_nonzero"]+=1
                elif not state.startswith("completed:"):counts["command_unknown"]+=1
            elif state=="OWNER_DENIED":counts["owner_denied"]+=1
            elif state in ("MONITOR_ERROR","FAILED"):counts["internal_error"]+=1
            elif state!="OK":counts["tool_rejected"]+=1
        return counts

    def task_current(self,epoch,root=None):
        if self.closed.is_set():return False
        service=self.service
        if service.full and not service.owner.active():return False
        if root and service.projects:
            try:return service.projects.resolve(root.name).root==root
            except (ValueError,OSError):return False
        return True

    def require_current(self,epoch):
        if not self.task_current(epoch):raise ValueError("CONTROL_REVOKED")

    def at_limit(self):
        return sum(not job.done.is_set() for w in self.service.workspaces() for job in list(w.sessions.values()))>=6

    def monitor(self):
        while not self.closed.wait(.6):
            try:
                with self.results_lock:self.collect()
            except Exception:
                self.audit("controller","MONITOR_ERROR")

    def collect(self):
        import search_pages
        search_pages.reap_expired()
        self.tasks.log.beat()
        for w in self.service.workspaces():
            w.expire_output()
            for key,job in list(w.sessions.items()):
                if getattr(job,"_reported",False):continue
                if not job.done.is_set():
                    with self.db_lock,self.db:
                        self.db.execute("INSERT OR IGNORE INTO live(token,stamp,project,operation) VALUES(?,?,?,?)",
                            (key,int(time.time()),w.root.name,getattr(job,"operation_id","")))
                        self.db.execute("UPDATE live SET stamp=? WHERE token=?",(int(time.time()),key))
                        now=time.monotonic()
                        start=getattr(job,"started_monotonic",now)
                        quiet=getattr(job,"last_output_monotonic",None) or start
                        self.db.execute("INSERT OR REPLACE INTO process_info VALUES(?,?,?,?)",
                            (key,getattr(job,"local_kind","batch"),max(0,int(now-start)),max(0,int(now-quiet))))
                        row=self.db.execute("SELECT stop FROM live WHERE token=?",(key,)).fetchone()
                    if row and row[0]:
                        if getattr(job,"operation_id",None):self.tasks.cancel(job.operation_id,str(w.root))
                        job.stop()
                    continue
                if getattr(type(job),"terminal_mode",None)=="conpty":
                    info=job.metadata()
                    code=info["exit_code"]
                    error=info["failure"]
                else:
                    code=job.proc.returncode
                    error=job.pipe_error
                state="unknown" if type(code)!=int else "failed" if code or error else "completed"
                if getattr(job,"_single",False):
                    self.tasks.log.save(w.root,job.operation_id,state,dict(total=1,steps=[dict(session=key,exit_code=code)]))
                with self.db_lock,self.db:self.db.execute("DELETE FROM live WHERE token=?",(key,))
                self.audit("command",state+":"+str(code))
                job._reported=True

    def perform(self,w,name,args):
        self.tasks.check(w.root,name)
        if name in ("recycle_file","recycle_directory") and any(not j.done.is_set() for j in w.sessions.values()):
            raise ValueError("PROJECT_ACTIVE_PROCESSES")
        if name in ("start_process","start_command_batch"):
            with self.results_lock:
                self.collect()
                self.require_current(None)
                if self.at_limit():raise ValueError("SIX_PROCESSES_RUNNING")
                if "steps" in args:return self.tasks.submit(w,args,1,self.service.workspaces())
                marker=args.get("operation_id")
                if marker:self.tasks.log.reserve(w.root,marker,dict(total=1,steps=[]))
                try:
                    key,job=w.launch_command(name,args,allow_conpty=True)
                    job.local_kind=process_kind(args)
                    if marker:
                        job.operation_id=marker
                        job._single=True
                        self.tasks.log.save(w.root,marker,"running",dict(total=1,steps=[dict(session=key,exit_code=None)]))
                except Exception:
                    if marker:self.tasks.log.save(w.root,marker,"unknown",dict(total=1,steps=[]))
                    raise
                w.pin_output(key)
            try:
                result=w.initial_output(key,job,args)
                if marker:result["operation_id"]=marker
                return result
            finally:
                with self.results_lock:
                    w.unpin_output(key,job)
                    self.collect()
        if name=="read_output":
            key=args["session"]
            with self.results_lock:job=w.pin_output(key)
            try:
                if args.get("plain_tail"):
                    from terminal_text import plain_tail
                    return plain_tail(w,job,args)
                if args.get("scan") or "contains" in args:
                    from output_digest import scan
                    return scan(w,job,args)
                return w.output_page(job,args)
            finally:
                with self.results_lock:w.unpin_output(key,job)
        if name=="system_info":
            result=w.perform(name,args)
            result["localcommander"]=dict(version="1.0.0-beta.18.1",conpty=True,resize=True,plain_tail=True,screen_named_edit=True,screen_batch=True,screen_compact=True,screen_timing=True,screen_history_seconds=5,window_elements=True,native_capture=True,local_ocr=True,monitor_region=True,ctrl_c=True,powershell_limit=96000,
                receipts=True,steps=12,output_scan=True,screen_default="compact",screen_steps=7)
            if args.get("diagnostics"):
                result["diagnostics"]=dict(available=True,transport="stdio",upstream_tunnel="not_observable",recent_events=self.diagnostic_counts(),processes=sum(not j.done.is_set() for ws in self.service.workspaces() for j in list(ws.sessions.values())),plans=len(self.tasks.snapshot()))
            return result
        if name=="list_processes":
            with self.results_lock:
                self.collect()
                result=w.perform(name,args)
                if args.get("recent") or args.get("operation_id"):
                    result["operations"]=self.tasks.log.read(w.root,args.get("operation_id"))
                return result
        if name=="stop_process":
            job=w.sessions.get(args["session"])
            if job and getattr(job,"operation_id",None):self.tasks.cancel(job.operation_id,str(w.root))
        return w.perform(name,args)

    def close(self):
        self.closed.set()
        self.thread.join(6)
        self.tasks.cancel()
        try:
            self.service.stop_jobs()
            with self.results_lock:self.collect()
        finally:
            self.tasks.close()
            self.db.close()
