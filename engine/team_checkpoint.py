"""Owner-controlled checkpoints inside the same SQLite transaction as the receipts."""
import os
import secrets
import time

from agent_teams import ROLES,validate_draft
from team_files import read_set
from team_parts import MAX_FILE,per_pass


def lost(j):
    """Check only the recorded local runner. Unknown liveness uses the watchdog."""
    pid=j.get("owner_pid")
    if not pid or pid==os.getpid() or os.name!="nt":
        return False
    import ctypes as c
    api=c.WinDLL("kernel32",use_last_error=True)
    api.OpenProcess.restype=c.c_void_p
    handle=api.OpenProcess(0x100000,False,pid)
    if not handle:
        return c.get_last_error()==87
    try:
        return api.WaitForSingleObject(c.c_void_p(handle),0)==0
    finally:
        api.CloseHandle(c.c_void_p(handle))


def pause(q,job):
    with q.transaction() as j:
        if (j.get("checkpoint")!=1 or j["job"]!=job or
                (j["state"] not in ROLES and not j.get("auto_wait"))):
            raise ValueError("NOT_RUNNING")
        from team_recovery import disarm
        disarm(j)
        j.pop("desktop_turn",None)
        j.update(state="paused",stage="OWNER_PAUSE",runner=None)


def steer(q,job,note):
    note=note.strip()
    with q.transaction() as j:
        if j.get("checkpoint")!=1 or j["job"]!=job or j["state"] not in (*ROLES,"paused"):
            raise ValueError("NOT_RUNNING")
        if j.get("local") or (not note or len(note)>1000 or "\0" in note or len(j["notes"])>=10
                or sum(map(len,j["notes"]))+len(note)>3000):
            raise ValueError("NOTE_LIMIT")
        if j.get("resume_ticket"):
            from team_recovery import disarm
            disarm(j)
        j.update(notes=[*j["notes"],note])


def pending(j):
    return len(j["notes"])!=j["version"]


def allowance(j):
    if j.get("local"):
        return 0
    count=per_pass(j)
    arch=bool(j["crew"].get("architect"))
    remaining=count*(j["rounds"]-max(j["round"],1))
    if pending(j):
        return remaining+count+int(arch)
    todo=set(j["active"])-j["partial"].keys()
    requests=sum(j.get("parts",{}).get(p,1)-len(j.get("fragments",{}).get(p,[])) for p in todo)
    progress=j.get("coverage",{})
    pages=progress.get("total",1)-progress.get("next",1)+j.get("extra_pages",0)
    return remaining+requests+1+pages+int(arch and not j.get("advice"))+int(bool(j.get("integrator")) and not j["integrated"])


def revise(j):
    # Reuse completed work as input, but no old approval can cover new instructions.
    if pending(j):
        j.pop("coverage",None)
        j.pop("extra_pages",None)
        j.update(limit=max(j["limit"],j["calls"]+allowance(j)),
                 version=len(j["notes"]),active=j["paths"],advice="",feedback="",
                 drafts={**j["drafts"],**j["partial"]},partial={},tested=False,percent=0,integrated=False,fragments={})


def resume(run,expected,*,raised_cap=None,automatic=False):
    """Claim the exact paused snapshot the owner saw, before starting any thread."""
    import team_tests
    q=run.queue
    with q.transaction() as j:
        if (j!=expected or j.get("checkpoint")!=1 or j["job"]!=run.job
                or j["state"]!="paused" or j["stage"]=="TESTS_INCOMPLETE"):
            raise ValueError("STALE_CHECKPOINT")
        read_set(q.ws,j["paths"],j["revisions"])
        team_tests.inputs(q.ws,j)
        if j.get("npm"):
            from team_npm import snapshot
            snapshot(q.ws.root,j["npm"])
        if j["tests"] or j.get("typecheck"):
            node=team_tests.preflight(q.ws,j["tests"],j["python_runner"],j["js_runner"],j["plugins"],j["paths"])
            if node!=j.get("node_hash"):
                raise ValueError("TESTS_CHANGED")
        if (j["calls"]!=len(j["history"]) or not set(j["partial"])<=set(j["active"])<=set(j["paths"])
                or not set(j["drafts"])<=set(j["paths"]) or not 0<=j["round"]<=j["rounds"]):
            raise ValueError("BAD_CHECKPOINT")
        for group in (j["drafts"],j["partial"]):
            for name,text in group.items():
                validate_draft(name,text,syntax=not j["tests"],limit=MAX_FILE)
        if j["tested"]:
            team_tests.check_ready(q.ws,j)
        import team_recovery
        if automatic:
            if (raised_cap is not None or not j.get("auto_wait") or not team_recovery.safe(j)
                    or time.time()>=j["auto_until"]):
                raise ValueError("STALE_CHECKPOINT")
            j.pop("auto_wait")
            j.update(auto_count=j["auto_count"]+1,last_auto=j["stage"])
        else:
            team_recovery.disarm(j)
            j.pop("switch_pool",None)  # Only clients reapproved for this run remain available.
            # Lost replies remain unconfirmed in the ledger and count towards
            # the token cap, but they no longer belong to the live runner.
            j["resume_from_call"] = j["calls"]
        if raised_cap is not None:
            if (j["stage"]!="TOKEN_BUDGET" or type(raised_cap) is not int
                    or not 0<j["resources"]["cap"]<raised_cap<=100000000):
                raise ValueError("BAD_POLICY")
            j.update(resources={**j["resources"],"cap":raised_cap})
        if j.get("extra_pages"):
            j.update(page_credit=j.pop("extra_pages"))
        j.pop("desktop_turn",None)
        run.activation=secrets.token_hex(16)
        now=time.time()
        j.update(state="writer",runner=None,stage="starting",activation=run.activation,
                 owner_pid=os.getpid(),watch_until=now+300,deadline=now+3600,
                 limit=j["limit"] if automatic else max(j["limit"],j["calls"]+allowance(j)))
    return run
