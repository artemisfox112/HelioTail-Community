"""Owner-only, revision-bound batch proposals with a write-ahead recovery journal."""
import os
import secrets
import time
from pathlib import Path

from agent_teams import digest, validate_draft
from team_clients import DESKTOP, PROVIDERS, TEAM_PROVIDERS, SPLIT_PROVIDERS
from team_parts import MAX_FILE,MAX_FILES,MAX_TOTAL,counts,integration


def assignments(paths, writer, overrides=None):
    if writer == "Split":
        plan = {name: SPLIT_PROVIDERS[i % len(SPLIT_PROVIDERS)] for i, name in enumerate(paths)}
    elif writer in TEAM_PROVIDERS:
        plan = dict.fromkeys(paths, writer)
    else:
        raise ValueError("BAD_WRITER")
    if overrides is not None:
        if type(overrides) is not dict or any(
                k not in plan or (v not in PROVIDERS and not (v==writer==DESKTOP)) for k, v in overrides.items()):
            raise ValueError("BAD_ASSIGNMENT")
        plan.update(overrides)
    return plan


def read_set(ws, paths, revisions=None):
    seen = set()
    originals = {}
    total = 0
    for name in paths:
        if (not isinstance(name, str) or not name or Path(name).is_absolute()
                or name != Path(name).as_posix()
                or Path(name).suffix.lower() not in (".md",".txt",".py",".json",".css",".html",".js",".mjs",".cjs",".ts",".tsx",".jsx")):
            raise ValueError("BAD_BATCH_PATH")
        path = ws.path(name)
        key = os.path.normcase(str(path))
        info = path.stat()
        identity = (info.st_dev, info.st_ino)
        if key in seen or identity in seen:
            raise ValueError("DUPLICATE_FILE")
        seen.update((key, identity))
        raw, text = ws.read(path)
        total += len(raw)
        if len(raw) > MAX_FILE or total > MAX_TOTAL:
            raise ValueError("FILE_LIMIT")
        if revisions is not None and digest(raw) != revisions[name]:
            raise ValueError("STALE_REVISION")
        originals[name] = text
    return originals


def check_tasks(paths, instructions):
    if instructions is None:
        return {}
    if type(instructions) is not dict:
        raise ValueError("BAD_TASK")
    for path, task in instructions.items():
        if (path not in paths or type(task) is not str or not task.strip()
                or len(task)>400 or not task.isprintable()):
            raise ValueError("BAD_TASK")
    return instructions.copy()


def prepare(q, paths, goal, rounds=2, reserve=10, writer="Codex", reviewer="Gemini",
               parallel=2, overrides=None, instructions=None, expected_revisions=None, planning=None,
               tests=None, test_revisions=None, python_runner="unittest", js_runner="node:test", plugins=(), lineup=None, resources=None, npm=None, stronger=None, fallback=None, auto_resume=False):
    if (type(paths) not in (tuple,list) or not 1 <= len(paths) <= MAX_FILES or reviewer not in TEAM_PROVIDERS
            or type(rounds) is not int or not 1 <= rounds <= 3
            or type(parallel) is not int or not 1 <= parallel <= 3
            or type(reserve) is not int or not 1 <= reserve <= 99
            or not isinstance(goal,str) or not goal.strip() or len(goal)>2000):
        raise ValueError("INVALID_REQUEST")
    if (writer==reviewer==DESKTOP or (lineup and DESKTOP in (writer,reviewer))):
        raise ValueError("BAD_ASSIGNMENT")
    originals = read_set(q.ws, paths)
    revisions = {k:digest(v.encode()) for k,v in originals.items()}
    if expected_revisions is not None and expected_revisions != revisions:
        raise ValueError("STALE_REVISION")
    tasks = check_tasks(paths,instructions)
    import team_budget as budget
    from team_local import parse,transform
    local=parse(goal.strip())
    from team_handoff import validate
    stronger=validate(stronger)
    if type(auto_resume) is not bool or (local and auto_resume):
        raise ValueError("BAD_POLICY")
    if fallback is not None and (fallback not in PROVIDERS or local):
        raise ValueError("BAD_FALLBACK")
    if stronger and (local or rounds<2):
        raise ValueError("BAD_HANDOFF")
    if local and (lineup or tasks or planning):
        raise ValueError("LOCAL_CONFLICT")
    options=dict(lineup=lineup,parallel=parallel,writer=writer,reviewer=reviewer,overrides=overrides)
    routing=budget.select(originals,goal,options,resources)
    plan=routing["assignments"]
    if lineup:
        writer=plan[paths[0]]
        overrides=plan
    forecast=budget.forecast(q,originals,goal,routing,rounds)
    if local:
        drafts=transform(goal.strip(),originals)
        verify(dict(paths=paths),drafts)
        forecast=dict(first=0,calls=0,low=0,high=0,extra=0,samples=0)
        routing.update(crew={},integrator=None,parallel=1)
        rounds=1
    from team_tests import typed,preflight,load_tests_for_job
    if npm is not None:
        from team_npm import snapshot
        if not (typed(paths) or tests) or any(
                n.lower() in ("package-lock.json","package.json") or "node_modules" in n.lower().split("/")
                for n in paths):
            raise ValueError("BAD_NPM_SELECTION")
        npm=snapshot(q.ws.root,npm)[0]
    typecheck=bool(typed(paths))
    node_hash=None
    if tests is not None:
        _,test_revisions=load_tests_for_job(q.ws,paths,tests,test_revisions)
        node_hash=preflight(q.ws,tests,python_runner,js_runner,plugins,paths)
    elif test_revisions is not None or python_runner!="unittest" or js_runner!="node:test" or plugins:
        raise ValueError("BAD_TEST_SELECTION")
    elif typecheck:
        node_hash=preflight(q.ws,[],python_runner,sources=paths)
    return dict(job=secrets.token_hex(16), paths=list(paths), revisions=revisions,
                 created=time.time(),stronger=stronger,lineup=lineup,
                 fallback=fallback,failovers=[],auto_resume=auto_resume,original_reviewer=routing["reviewer"],
                 instructions=tasks, planning=planning,
                 checkpoint=1,partial={},tested=False,notes=[],version=0,owner_pid=os.getpid(),
                 typecheck=typecheck,npm=npm,tests=list(tests or []),test_revisions=test_revisions,checks=[],
                 python_runner=python_runner,node_hash=node_hash,js_runner=js_runner,plugins=list(plugins),
                 goal=goal, state="writer", calls=0, limit=forecast["calls"], forecast=forecast,
                 local=bool(local),page_credit=forecast.get("page_credit",0),fragments={},integrated=False,**routing,
                 round=0, rounds=rounds, writer=writer,
                 overrides=dict(overrides or {}), active=list(paths),
                 percent=0, feedback="", drafts={},
                 lease="", expires=0, deadline=time.time()+3600, reserve=reserve,
                 history=[], quotas={}, stage="starting", watch_until=time.time()+300)


def start_many(q,*args,**kwargs):
    from team_backlog import capacity
    proposal=prepare(q,*args,**kwargs)
    with q.transaction(board=True) as (j,db):
        if j:
            raise ValueError("CLEAR_PREVIOUS_JOB")
        capacity(db,q.root)
        j.update(proposal)
        return j["job"]


def verify(j, drafts, *, syntax=True):
    if type(drafts) is not dict or set(drafts)!=set(j["paths"]):
        raise ValueError("INCOMPLETE_BATCH")
    if sum(len(s.encode()) for s in drafts.values()) > MAX_TOTAL:
        raise ValueError("BATCH_TOO_LARGE")
    for name, text in drafts.items():
        validate_draft(name, text, syntax=syntax,limit=MAX_FILE)


def restore(q, j, paths):
    conflicts = []
    for name in reversed(paths):
        try:
            old = j["backup"][name].encode()
            current = q.ws.read(q.ws.path(name))[0]
            if current != old:
                # The precondition protects later user edits during rollback.
                q.ws.commit_text(name, old, j["drafts"][name].encode())
        except Exception:
            conflicts.append(name)
    if conflicts:
        j.update(state="recovery", conflicts=conflicts)
    else:
        j.pop("backup", None)
        j.pop("conflicts", None)
        j.update(state="ready")
    return conflicts


def recover(q, job):
    with q.transaction() as j:
        if j.get("job")!=job or j["state"] not in ("applying","recovery"):
            raise ValueError("NO_RECOVERY")
        conflicts = restore(q, j, j.get("conflicts",j["paths"]))
    if conflicts:
        raise ValueError("ROLLBACK_CONFLICT")


def apply_many(q, job, expected):
    with q.transaction() as j:
        if (j.get("job")!=job or "paths" not in j or j["state"]!="ready"
                or time.time() >= j["deadline"] or expected != j["drafts"]):
            raise ValueError("NOT_READY")
        verify(j, j["drafts"])
        if j.get("tests") or j.get("typecheck"):
            from team_tests import check_ready
            check_ready(q.ws,j)
        old = read_set(q.ws, j["paths"], j["revisions"])
        # Commit the backup separately, before the first file can change.
        j.update(state="applying", backup=old)
    error = None
    with q.transaction(finish="applied") as j:
        if j.get("job")!=job or j["state"]!="applying":
            raise ValueError("NOT_READY")
        written = []
        try:
            read_set(q.ws, j["paths"], j["revisions"])
            if j.get("tests") or j.get("typecheck"):
                check_ready(q.ws,j)
            for name in j["paths"]:
                new = j["drafts"][name]
                if old[name]!=new:
                    # A post-write verification error may occur after replacement.
                    written.append(name)
                    q.ws.commit_text(name, new.encode(), old[name].encode())
            final = {k:digest(v.encode()) for k,v in j["drafts"].items()}
            read_set(q.ws, j["paths"], final)
            if j.get("tests") or j.get("typecheck"):
                check_ready(q.ws,j)
        except Exception as exc:
            conflicts = restore(q,j,written)
            error = ValueError("ROLLBACK_CONFLICT") if conflicts else exc
        else:
            j.clear()
    if error is not None:
        raise error
