"""Owner-approved recovery for one active task. No daemon, scheduler or OS autostart."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import threading
import time

from agent_teams import ROLES
import team_clients
import team_memory_guard as memory

TTL = 24 * 3600
MAX_RESUMES = 12
WAIT = {"LOW_MEMORY", "QUOTA_BUSY", "RESERVE_REACHED", "RUN_INTERRUPTED"}
# These are the approval inputs, not the evolving partial drafts and role assignments.
FIXED = ("job","created","goal","paths","revisions","writer","original_reviewer","overrides",
         "lineup","instructions","tests","test_revisions","python_runner","js_runner","node_hash",
         "typecheck","plugins","npm","resources","rounds","parallel","reserve","fallback","stronger")


def _binding(root, db, j):
    scope = [root, os.path.normcase(str(db)), os.path.normcase(str(Path(__file__).resolve().parent)),
             {k:j.get(k) for k in FIXED}]
    return hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()


def arm(run, j):
    """Called only for the first approved run, never as a result of a status query."""
    from credential_vault import dpapi
    from team_backlog import providers
    if not j.get("auto_resume") or j.get("resume_ticket") or j.get("local"):
        return
    q = run.queue
    bins = {p:run.binaries[p] for p in providers(j)}
    until = time.time() + TTL
    grant = dict(scope=_binding(q.root,q.db,j), until=until, bins=bins)
    j.update(resume_ticket=base64.b64encode(dpapi(json.dumps(grant).encode())).decode(),
             auto_until=until, auto_count=0)


def _grant(root, db, j):
    from credential_vault import dpapi
    grant = json.loads(dpapi(base64.b64decode(j["resume_ticket"],validate=True),True))
    if (grant["scope"] != _binding(root,db,j) or grant["until"] != j["auto_until"]
            or time.time() >= grant["until"]):
        raise ValueError("RECOVERY_CHANGED")
    return grant


def disarm(j):
    j.pop("resume_ticket",None)
    j.pop("auto_wait",None)
    if j.get("auto_resume"):
        j["auto_resume"]=False


def safe(j):
    return (j.get("checkpoint")==1 and j.get("auto_resume") is True
            and j.get("resume_ticket") and not j.get("local")
            and not j.get("extra_pages") and not j.get("desktop_turn")
            and j["calls"]==len(j["history"]) and j["calls"]<j["limit"]
            and all(row.get("decision") for row in j["history"])
            and len(j["notes"])==j["version"] and j.get("auto_count",0)<MAX_RESUMES)


def schedule(j, windows=None):
    """Persist a wake time only for a safe boundary, never for a lost reply."""
    reason=j["stage"]
    if not safe(j) or reason not in WAIT or j["state"]!="paused":
        disarm(j)
        return
    now=time.time()
    delay=min(300, 5*2**min(6,j.get("auto_count",0)))
    at=now+delay
    if reason=="RESERVE_REACHED":
        from team_budget import floor
        provider=j.get("provider")
        readings=windows or j["quotas"].get(provider,{})
        reserve=floor(j["resources"],provider,j["reserve"])
        resets=[reset for left,reset in readings.values() if left<=reserve
                and type(reset) in (float,int) and reset>now]
        if not resets:
            disarm(j)
            return
        at=max(at,max(resets)+2)
    if reason=="QUOTA_BUSY":
        at=now+max(30,delay)
    if at>=j["auto_until"]:
        disarm(j)
        return
    j.update(auto_wait={"at":at,"reason":reason},runner=None)


def interrupted(j, *, dead):
    """Called under the queue lock. A silent but possibly live runner is unsafe."""
    retry=dead and j.get("stage")!="testing" and not j.get("desktop_turn")
    j.update(state="paused",stage="RUN_INTERRUPTED",lease="",runner=None)
    if retry:
        schedule(j)
    else:
        disarm(j)
    j.pop("desktop_turn",None)


def close(q, ident, key=None):
    # Closing a window only interrupts this process's explicitly resumable task.
    with q.transaction() as j:
        if (j.get("job")==ident and (key is None or j.get("runner")==key) and j.get("owner_pid")==os.getpid() and
                j.get("resume_ticket") and j["state"] in ROLES):
            interrupted(j,dead=True)


def _blocked(q,expected,code):
    with q.transaction() as j:
        if j==expected:
            disarm(j)
            j.update(stage=code)


def due(j, now):
    wait=j.get("auto_wait")
    return bool(wait and j.get("state")=="paused" and j.get("stage")==wait["reason"]
                and wait["reason"] in WAIT and now>=wait["at"])


def resume_due(q,expected,*,factory=None,now=None):
    """Validate first, then claim the exact SQLite snapshot. No requests here."""
    import team_checkpoint
    from team_auto import Run
    from team_backlog import providers
    now=time.time() if now is None else now
    if not due(expected,now) or not safe(expected):
        return
    if now>=expected["auto_until"]:
        _blocked(q,expected,"AUTO_EXPIRED")
        return
    if expected.get("memory",{}).get("cold_desktop"):
        import team_presence
        cold=not team_presence.connected(q)
    else:
        cold=False
    free=memory.available_mib()
    if free is None or free<(1536 if cold else 768):
        return
    try:
        grant=_grant(q.root,q.db,expected)
        bins={}
        for p in providers(expected):
            approved=tuple(grant["bins"][p])
            if p==team_clients.DESKTOP:
                if approved!=team_clients.DESKTOP_BIN:
                    raise ValueError("DESKTOP_SETUP")
            elif (Path(approved[0]).resolve().is_relative_to(q.ws.root)
                  or team_clients.executable(approved[0],p)!=approved):
                raise ValueError("CLI_CHANGED")
            bins[p]=approved
        options={"factory":factory} if factory is not None else {}
        run=Run(q,expected["job"],bins,**options)
        return team_checkpoint.resume(run,expected,automatic=True)
    except Exception as exc:
        known={"STALE_REVISION","TESTS_CHANGED","NPM_CHANGED","NODE_CHANGED","CLI_CHANGED",
               "CHECK_CLI_PATH","EDGE_UNAVAILABLE","NODE_UNAVAILABLE","NPM_UNAVAILABLE"}
        _blocked(q,expected,str(exc) if str(exc) in known else "RECOVERY_CHANGED")


class Supervisor:
    """The UI timer only checks eligibility. Hashing and preflight stay off Tk."""
    def __init__(self,q):
        self.q=q
        self.worker=None
        self.current=None
        self.closed=threading.Event()
        self.next_poll=0

    def poll(self,j):
        if (self.closed.is_set() or not due(j,time.time()) or time.monotonic()<self.next_poll
                or self.worker and self.worker.is_alive()):
            return
        self.next_poll=time.monotonic()+5
        def start():
            try:
                run=resume_due(self.q,j)
                if run:
                    self.current=run
                    if self.closed.is_set():
                        close(self.q,run.job)
                    else:
                        run.start()
            except (OSError,ValueError,sqlite3.Error):
                # A closed workspace or competing owner can invalidate the claim.
                return
        self.worker=threading.Thread(target=start,daemon=True,name="HelioTail-Resume")
        self.worker.start()


def projects(db=None):
    """Discover only scoped active jobs on startup. Never claim queued submissions."""
    from agent_teams import BASE
    from team_checkpoint import lost
    db=db or BASE/"teams16.sqlite"
    if (not db.is_file() or db.resolve()!=db or db.stat().st_nlink!=1):
        return
    conn=sqlite3.connect(db.as_uri()+"?mode=ro",uri=True,timeout=1)
    try:
        for root,body in conn.execute("SELECT root,payload FROM jobs"):
            try:
                j=json.loads(body)
                if (not j.get("resume_ticket") or not j.get("auto_resume") or
                    not (j.get("auto_wait") and j["state"]=="paused" or
                         j["state"] in ROLES and lost(j))):
                    continue
                _grant(root,db,j)
                yield Path(json.loads(root)[0])
            except (ValueError,OSError,KeyError,TypeError,IndexError):
                continue
    finally:
        conn.close()
