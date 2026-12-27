"""Project-local queue. SQLite moves one job atomically between the board and active slot."""
import json
import os
import threading
import time

from agent_teams import digest
from team_auto import Run
from team_files import prepare, read_set
import team_tests
import team_metrics
from team_usage import check_totals

LIMIT=32
HISTORY=100
FINISHED=("ready","limit","expired")


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS backlog(
        seq INTEGER PRIMARY KEY AUTOINCREMENT, root TEXT NOT NULL, id TEXT NOT NULL,
        priority INTEGER NOT NULL, state TEXT NOT NULL, archived INTEGER NOT NULL,
        summary TEXT NOT NULL, body TEXT NOT NULL, UNIQUE(root,id))""")


def capacity(db,root,active=False):
    count=db.execute("SELECT COUNT(*) FROM backlog WHERE root=? AND archived=0",(root,)).fetchone()[0]
    if count+bool(active)>=LIMIT:
        raise ValueError("QUEUE_FULL")


def summary(j,active=False,archived=False):
    # Keep routing decisions and RAM counters, never store the transferred context.
    memory={k:v for k,v in (j.get("memory") or {}).items() if k in (
        "available_mib","workers","requested","limited","min_available_mib",
        "peak_requested","peak_workers","cold_desktop")}
    changes=[{k:v for k,v in event.items() if k in (
        "source","target","role","path","round","reason","version","at")} for event in j.get("failovers",())]
    repairs=[{k:v for k,v in event.items() if k in (
        "provider","paths","sources","round","reason","at")} for event in j.get("handoffs",())]
    return dict(job=j["job"],goal=j["goal"],paths=j.get("paths") or [j.get("path","")],
                fallback=j.get("fallback"),memory=memory,failovers=changes,
                cpu_guard=j.get("cpu_guard",{}),repairs=repairs,
                cli_restarts=j.get("cli_restarts",0),last_cli_restart=j.get("last_cli_restart"),
                auto_count=j.get("auto_count",0),
                tests=j.get("tests",[]),stage=j.get("stage",""),state=j["state"],
                metrics=j.get("metrics") or team_metrics.summary(j),
                totals=list(j.get("totals") or check_totals(j.get("checks",()))),
                prior_state=j.get("prior_state",j["state"]),
                priority=j.get("priority",1),created=j.get("created",0),calls=j["calls"],
                handoffs=len(j.get("handoffs",[])),active=active,archived=archived,parkable=bool(j.get("checkpoint")))


def store(db,root,j,archived=False):
    db.execute("INSERT INTO backlog(root,id,priority,state,archived,summary,body) VALUES(?,?,?,?,?,?,?)",
               (root,j["job"],j.get("priority",1),j["state"],int(archived),
                json.dumps(summary(j,archived=archived),ensure_ascii=False),json.dumps(j,ensure_ascii=False)))


def recipe(j):
    # Repeats re-read files and tests and obtain fresh approval. Never replay a
    # runner key, test result, quota receipt, approval, CLI path or draft.
    keys=("paths","goal","rounds","parallel","writer","reviewer","reserve","overrides",
          "instructions","tests","python_runner","js_runner","plugins","resources","lineup","stronger","fallback")
    data={k:j[k] for k in keys if k in j}
    if "original_reviewer" in j:
        data["reviewer"]=j["original_reviewer"]
    data["tests"]=data.get("tests") or None
    if data.get("lineup"):
        data["lineup"]=[{**m,"avatar":"🦊"} for m in data["lineup"]]
    if data.get("stronger"):
        data["stronger"]={**data["stronger"],"avatar":"🦉"}
    return data


def archive(db,root,j,outcome):
    entry=dict(recipe=recipe(j),npm=bool(j.get("npm")),**summary(j,archived=True))
    entry.update(state=outcome,ended=time.time(),handoffs=j.get("handoffs",[]))
    store(db,root,entry,True)
    db.execute("""DELETE FROM backlog WHERE seq IN (SELECT seq FROM backlog
        WHERE root=? AND archived=1 ORDER BY seq DESC LIMIT -1 OFFSET ?)""",(root,HISTORY))


def providers(j):
    if j["local"]:
        return set()
    result=set(j["assignments"].values())|{j["reviewer"]}
    if j.get("fallback"):
        result.add(j["fallback"])
    for m in (j.get("integrator"),j["crew"].get("architect"),j.get("stronger")):
        if m:
            result.add(m["provider"])
    return result


def validate(q,j):
    read_set(q.ws,j["paths"],j["revisions"])
    team_tests.inputs(q.ws,j)
    if j.get("npm"):
        from team_npm import snapshot
        snapshot(q.ws.root,j["npm"])
    if j["tests"] or j.get("typecheck"):
        node=team_tests.preflight(q.ws,j["tests"],j["python_runner"],j["js_runner"],j["plugins"],j["paths"])
        if node!=j.get("node_hash"):
            raise ValueError("TESTS_CHANGED")


def priority(n):
    if type(n) is not int or n not in (0,1,2):
        raise ValueError("BAD_PRIORITY")
    return n


def get(db,root,ident):
    row=db.execute("SELECT body,priority,archived FROM backlog WHERE root=? AND id=?",(root,ident)).fetchone()
    if not row:
        raise ValueError("QUEUE_CHANGED")
    return {**json.loads(row[0]),"priority":row[1]},bool(row[2])


def delete(db,root,ident):
    db.execute("DELETE FROM backlog WHERE root=? AND id=?",(root,ident))


def stamp(j):
    return digest(json.dumps({k:v for k,v in j.items() if k!="priority"},sort_keys=True).encode())


class Board:
    def __init__(self,q):
        self.q=q

    def rows(self):
        with self.q.transaction(board=True) as (active,db):
            rows=[summary(active,active=True)] if active else []
            for data,p in db.execute("""SELECT summary,priority FROM backlog WHERE root=?
                    ORDER BY archived, CASE WHEN archived THEN -seq ELSE 0 END,
                    CASE WHEN state='waiting' THEN 0 ELSE 1 END, priority DESC, seq""",(self.q.root,)):
                rows.append({**json.loads(data),"priority":p})
            return rows

    def enqueue(self,prepared,level=1):
        if prepared["state"]!="writer" or prepared["calls"] or prepared.get("runner"):
            raise ValueError("QUEUE_CHANGED")
        j={**prepared,"state":"waiting","priority":priority(level),"stage":"waiting"}
        with self.q.transaction(board=True) as (active,db):
            capacity(db,self.q.root,active)
            if (active.get("job")==j["job"] or db.execute(
                    "SELECT 1 FROM backlog WHERE root=? AND id=?",(self.q.root,j["job"])).fetchone()):
                raise ValueError("QUEUE_CHANGED")
            store(db,self.q.root,j)
        return j["job"]

    def repeat(self,ident):
        with self.q.transaction(board=True) as (_,db):
            j,archived=get(db,self.q.root,ident)
        options=j["recipe"].copy() if archived else recipe(j)
        if j.get("npm"):
            from team_npm import snapshot
            options["npm"]=snapshot(self.q.ws.root)[0]
        return prepare(self.q,**options)

    def set_priority(self,ident,level):
        with self.q.transaction(board=True) as (_,db):
            if not db.execute("UPDATE backlog SET priority=? WHERE root=? AND id=? AND state='waiting'",
                              (priority(level),self.q.root,ident)).rowcount:
                raise ValueError("QUEUE_CHANGED")

    def remove(self,ident):
        with self.q.transaction(board=True) as (_,db):
            get(db,self.q.root,ident)
            delete(db,self.q.root,ident)

    def clear_history(self):
        with self.q.transaction(board=True) as (_,db):
            db.execute("DELETE FROM backlog WHERE root=? AND archived=1",(self.q.root,))

    def park(self,ident):
        with self.q.transaction(board=True) as (j,db):
            if j.get("job")!=ident or j["state"] not in FINISHED or not j.get("checkpoint"):
                raise ValueError("QUEUE_CHANGED")
            store(db,self.q.root,j)
            j.clear()

    def inspect(self,ident):
        with self.q.transaction(board=True) as (active,db):
            j,archived=get(db,self.q.root,ident)
            if active or archived or j["state"] not in FINISHED:
                raise ValueError("QUEUE_CHANGED")
            if j["state"]=="ready" and time.time()>=j["deadline"]:
                j.update(state="expired")
            delete(db,self.q.root,ident)
            active.update(j)

    def waiting(self):
        with self.q.transaction(board=True) as (active,db):
            if active:
                raise ValueError("CLEAR_PREVIOUS_JOB")
            return [{**json.loads(data),"priority":p} for data,p in db.execute(
                "SELECT body,priority FROM backlog WHERE root=? AND state='waiting' ORDER BY priority DESC,seq",
                (self.q.root,))]

    def take(self,approved,pause):
        with self.q.transaction(board=True) as (active,db):
            if active or pause.is_set():
                return None
            for data,p in db.execute("SELECT body,priority FROM backlog WHERE root=? AND state='waiting' ORDER BY priority DESC,seq",
                                     (self.q.root,)):
                j=json.loads(data)
                if j["job"] in approved:
                    if stamp(j)!=approved[j["job"]]:
                        raise ValueError("QUEUE_CHANGED")
                    now=time.time()
                    active.update(j)
                    active.update(priority=p,state="writer",stage="starting",owner_pid=os.getpid(),
                                  watch_until=now+300,deadline=now+3600)
                    delete(db,self.q.root,j["job"])
                    return dict(active)


class Session:
    """One explicit, in-memory run permit. A restart never silently restores consent."""
    def __init__(self,board,jobs,binaries,factory=None):
        self.board=board
        self.approved={j["job"]:stamp(j) for j in jobs}
        self.binaries=dict(binaries)
        self.factory=factory
        self.pause=threading.Event()
        self.thread=threading.Thread(target=self.run,name="HelioTail-Queue",daemon=True)
        self.error=None
        self.completed=0
        self.current=None

    def start(self):
        self.thread.start()
        return self

    def run(self):
        q=self.board.q
        try:
            while self.approved and not self.pause.is_set():
                j=self.board.take(self.approved,self.pause)
                if not j:
                    return
                ident=j["job"]
                self.approved.pop(ident)
                try:
                    validate(q,j)
                    if providers(j)-self.binaries.keys():
                        raise ValueError("CHECK_CLI_PATH")
                except Exception as exc:
                    code=str(exc)
                    if code not in ("STALE_REVISION","TESTS_CHANGED","NPM_UNAVAILABLE","NPM_CHANGED",
                                    "NODE_UNAVAILABLE","EDGE_UNAVAILABLE","CHECK_CLI_PATH"):
                        code="QUEUE_CHANGED"
                    with q.transaction() as active:
                        if active.get("job")==ident and active["state"]=="writer" and not active.get("runner"):
                            active.update(state="paused",stage=code)
                    return
                args={} if self.factory is None else {"factory":self.factory}
                self.current=Run(q,ident,self.binaries,**args)
                self.current.run()
                result=q.snapshot()
                # Only this task can wake. The rest of the approved queue remains
                # scoped to the current session, even after an application restart.
                while (result.get("job")==ident and result.get("auto_wait") and
                       not self.pause.wait(3)):
                    from team_recovery import resume_due
                    run=resume_due(q,result,**args)
                    if run:
                        self.current=run
                        run.run()
                    result=q.snapshot()
                if result.get("job")!=ident or result["state"] not in FINISHED:
                    return
                self.board.park(ident)
                self.completed+=1
        except Exception as exc:
            self.error="QUEUE_CHANGED" if isinstance(exc,ValueError) else "QUEUE_ERROR"
        finally:
            self.current=None
