"""Locally approved, ordered pipe commands. No command text in durable receipts."""
import hashlib
import json
import sqlite3
import secrets
import threading
import time

LIMIT = 16384
MUTATE = frozenset(("transfer_file","media_preview","agent_post","create_directory","create_file","edit_file","replace_file","copy_file",
                    "edit_file_batch","edit_file_lines","move_file","recycle_file","recycle_directory",
                    "start_process","start_command_batch","send_input"))

def overlaps(a,b):
    return a.is_relative_to(b) or b.is_relative_to(a)

def scope(root):
    return hashlib.sha256(str(root).lower().encode()).hexdigest()

def validate_plan(args):
    if "steps" not in args:
        if "commands" not in args or {"guards","timeout_s"} & args.keys():
            raise ValueError("BAD_BATCH")
        return
    if "operation_id" not in args or set(args)-{"steps","operation_id","guards","project","timeout_s"}:
        raise ValueError("BAD_PLAN")
    for step in args["steps"]:
        if not step["command"].strip() or not all(c.isprintable() for c in step["command"]+step["cwd"]):
            raise ValueError("PLAN_SINGLE_LINE")
    if len(json.dumps(args,ensure_ascii=False).encode())>24000:
        raise ValueError("PLAN_TOO_LARGE")

def preflight(w,args):
    for step in args["steps"]:
        if not w.path(step["cwd"]).is_dir():
            raise ValueError("PLAN_DIRECTORY")
    for guard in args.get("guards",()):
        if w.perform("file_hash",{"path":guard["path"]})["sha256"]!=guard["sha256"]:
            raise ValueError("PLAN_REVISION_CHANGED")

class Receipts:
    """Single service owner. Persist the reservation before any process starts."""
    def __init__(self,path=None):
        self.instance=secrets.token_hex(16)
        self.last=0
        self.lock=threading.RLock()
        self.db=sqlite3.connect(str(path) if path else ":memory:",check_same_thread=False,timeout=1)
        try:
            with self.db:
                self.db.execute("PRAGMA synchronous=FULL")
                self.db.execute("PRAGMA temp_store=MEMORY")
                self.db.execute("CREATE TABLE IF NOT EXISTS operations (project TEXT, marker TEXT, state TEXT, data TEXT, PRIMARY KEY(project,marker))")
                self.db.execute("CREATE TABLE IF NOT EXISTS leases(instance TEXT PRIMARY KEY,stamp INTEGER)")
                self.db.execute("DELETE FROM leases WHERE stamp<?",(int(time.time())-86400,))
                self.beat()
        except sqlite3.Error:
            self.db.close()
            raise
    def beat(self):
        if time.monotonic()-self.last<2 and self.last:return
        with self.lock,self.db:
            self.db.execute("INSERT OR REPLACE INTO leases VALUES(?,?)",(self.instance,int(time.time())))
            self.last=time.monotonic()
    def reserve(self,root,marker,info):
        with self.lock,self.db:
            if self.db.execute("SELECT COUNT(*) FROM operations").fetchone()[0]>=LIMIT:
                raise ValueError("OPERATION_HISTORY_FULL")
            try:
                self.db.execute("INSERT INTO operations VALUES (?,?,?,?)",(scope(root),marker,"reserved",json.dumps(dict(info,owner=self.instance))))
            except sqlite3.IntegrityError:
                raise ValueError("OPERATION_ALREADY_RESERVED") from None
    def save(self,root,marker,state,info):
        with self.lock,self.db:
            cur=self.db.execute("UPDATE operations SET state=?,data=? WHERE project=? AND marker=?",
                                (state,json.dumps(dict(info,owner=self.instance)),scope(root),marker))
            if cur.rowcount!=1:raise ValueError("OPERATION_MISSING")
    def read(self,root,marker=None):
        sql="SELECT marker,state,data FROM operations WHERE project=?"
        params=[scope(root)]
        if marker is not None:
            sql+=" AND marker=?"
            params.append(marker)
        with self.lock:
            rows=self.db.execute(sql+" ORDER BY rowid DESC LIMIT 24",params).fetchall()
            current=set(row[0] for row in self.db.execute("SELECT instance FROM leases WHERE stamp>=?",(int(time.time())-15,)))
        result=[]
        for m,s,data in rows:
            info=json.loads(data)
            owner=info.pop("owner",None)
            if s in ("reserved","running") and owner not in current:s="unknown"
            result.append(dict(info,operation_id=m,state=s))
        return result
    def close(self):
        with self.lock:
            try:
                with self.db:self.db.execute("DELETE FROM leases WHERE instance=?",(self.instance,))
            finally:self.db.close()

class Unavailable:
    """A broken ledger must neither disable recovery tools nor allow replay."""
    def reserve(self,*args):
        raise ValueError("OPERATION_STORE_UNAVAILABLE")
    def beat(self):pass
    save=read=reserve
    def close(self):
        pass

class Plan:
    def __init__(self,w,args,epoch):
        self.w=w
        self.args=args
        self.marker=args["operation_id"]
        self.epoch=epoch
        self.cancel=threading.Event()
        self.info=dict(total=len(args["steps"]),steps=[],created=int(time.time()))
        self.job=None
        self.step=0
        self.started=time.monotonic()

class Runner:
    def __init__(self,service,path=None):
        self.service=service
        try:self.log=Receipts(path)
        except sqlite3.Error:
            self.log=Unavailable()
            service.audit("controller","OPERATION_STORE_UNAVAILABLE")
        self.lock=threading.RLock()
        self.live={}
        self.threads=set()

    def busy(self):
        with self.lock:return bool(self.live)

    def check(self,root,name):
        if name in MUTATE:
            with self.lock:
                if any(overlaps(root,r) for r in self.live):
                    raise ValueError("PROJECT_TASK_ACTIVE")

    def snapshot(self):
        with self.lock:
            return [(str(r),p.marker,p.step,len(p.args["steps"]),int(time.monotonic()-p.started),
                     p.cancel.is_set()) for r,p in self.live.items()]

    def cancel(self,marker=None,root=None):
        with self.lock:
            for r,p in self.live.items():
                if marker is None or (p.marker==marker and str(r)==root):
                    p.cancel.set()

    def close(self):
        self.cancel()
        with self.lock:threads=list(self.threads)
        for t in threads:t.join(5)
        if any(t.is_alive() for t in threads):raise RuntimeError("TASK_STOP_UNCONFIRMED")
        self.log.close()

    def submit(self,w,args,epoch,workspaces):
        # Caller holds shared gate, project lane and results_lock.
        s=self.service
        if s.authorization_current is None:raise ValueError("TASK_AUTH_REQUIRED")
        self.check(w.root,"start_command_batch")
        with self.lock:
            if len(self.live)>=6:raise ValueError("SIX_PROCESSES_RUNNING")
        if any(not j.done.is_set() for other in workspaces if overlaps(w.root,other.root)
               for j in other.sessions.values()):
            raise ValueError("PROJECT_ACTIVE_PROCESSES")
        preflight(w,args)
        s.require_current(epoch)
        p=Plan(w,args,epoch)
        self.log.reserve(w.root,p.marker,p.info)
        thread=threading.Thread(target=self._run,args=(p,),daemon=True)
        with self.lock:
            self.live[w.root]=p
            self.threads.add(thread)
            try:thread.start()
            except RuntimeError:
                del self.live[w.root]
                self.threads.remove(thread)
                self.log.save(w.root,p.marker,"failed",p.info)
                raise
        return dict(operation_id=p.marker,accepted=True,total=p.info["total"])

    def _reason(self,p):
        if p.cancel.is_set() or self.service.closed.is_set():return "cancelled"
        if not self.service.task_current(p.epoch,p.w.root):return "revoked"
        if time.monotonic()-p.started>=p.args.get("timeout_s",1800):return "timeout"

    def _launch(self,p,step):
        s=self.service
        while not self._reason(p):
            with s.results_lock:
                preflight(p.w,p.args)
                s.collect()
                if not s.at_limit():
                    if self._reason(p):return
                    key,job=p.w.launch_command("start_process",step)
                    p.job=job
                    job.operation_id=p.marker
                    p.info["steps"].append(dict(session=key,exit_code=None))
                    return job
            p.cancel.wait(.1)

    def _execute(self,p):
        for i,step in enumerate(p.args["steps"],1):
            with self.lock:p.step=i
            j=self._launch(p,step)
            if j is None:return self._reason(p) or "unknown"
            self.log.save(p.w.root,p.marker,"running",p.info)
            while not j.done.wait(.1):
                if self._reason(p):
                    j.stop()
                    if not j.done.is_set():return "unknown"
                    break
            code=j.proc.returncode
            p.info["steps"][-1]["exit_code"]=code
            p.job=None
            if type(code) is not int or not j.diagnostics()["job_empty_confirmed"]:return "unknown"
            reason=self._reason(p)
            if reason:return reason
            if j.stop_issued:return "cancelled"
            if code!=0 or j.pipe_error:return "failed"
            self.log.save(p.w.root,p.marker,"running",p.info)
        return "completed"

    def _run(self,p):
        state="unknown"
        try:
            state=self._execute(p)
        except ValueError as ex:
            if str(ex)=="PLAN_REVISION_CHANGED":state="revision_changed"
            elif p.job is None:state="blocked"
        except Exception:
            state="unknown"
        finally:
            try:
                if p.job is not None and not p.job.done.is_set():
                    state="unknown"
                    p.job.stop()
                self.log.save(p.w.root,p.marker,state,p.info)
                self.service.audit("start_command_batch","PLAN_"+state.upper())
            except Exception:
                self.service.audit("start_command_batch","PLAN_UNCONFIRMED")
            finally:
                # Never drop a project lease while a failed stop still owns a live job.
                if p.job is not None and not p.job.done.is_set():
                    while not p.job.done.wait(.25):
                        if self.service.closed.is_set():break
                with self.lock:
                    self.live.pop(p.w.root,None)
                    self.threads.discard(threading.current_thread())
