"""Execution policy is resolved before consent. No task text in shared counters."""
from contextlib import contextmanager
import math
import re
import secrets
from statistics import median
import time
from team_clients import DESKTOP, PROVIDERS, SPLIT_PROVIDERS, ProviderError
from team_parts import counts,integration

MODES=("custom","auto","economy","speed")


def policy(data=None):
    if data is None:
        data={}
    if type(data) is not dict or set(data)-{"mode","cap","floors","alerts"}:
        raise ValueError("BAD_POLICY")
    result=dict(mode=data.get("mode","custom"),cap=data.get("cap",0))
    if result["mode"] not in MODES or type(result["cap"]) is not int or not 0<=result["cap"]<=100000000:
        raise ValueError("BAD_POLICY")
    for key,default in (("floors",0),("alerts",25)):
        values=data.get(key,{})
        if type(values) is not dict or set(values)-set(PROVIDERS):
            raise ValueError("BAD_POLICY")
        row={p:values.get(p,default) for p in PROVIDERS}
        if any(type(n) is not int or not 0<=n<=99 for n in row.values()):
            raise ValueError("BAD_POLICY")
        result[key]=row
    return result


def floor(settings,provider,reserve):
    return (settings or {}).get("floors",{}).get(provider) or reserve


def profile(q):
    with q.transaction(room=True) as data:
        return policy(data.get("resources"))


def store(q,settings):
    with q.transaction(room=True) as data:
        data["resources"]=policy(settings)


def select(sources,goal,options,settings):
    """Keep approved providers and overrides. A named roster always owns its roles."""
    from team_room import member,routes
    from team_files import assignments
    config=policy(settings)
    mode=config["mode"]
    paths=list(sources)
    crew=routes(options["lineup"],paths) if options.get("lineup") else {}
    reviewer=crew["reviewer"]["provider"] if crew else options["reviewer"]
    writers=({k:m["provider"] for k,m in crew["writers"].items()} if crew else
             assignments(paths,options["writer"],options.get("overrides")))
    parts=counts(sources)
    if not crew and mode in ("auto","speed") and options["writer"]=="Split":
        fixed=options.get("overrides") or {}
        load={p:sum(parts[n] for n,v in fixed.items() if v==p) for p in SPLIT_PROVIDERS}
        # Larger files consume multiple CLI sessions. Respect hand-assigned paths.
        for name in sorted(paths,key=lambda n:(-parts[n],-len(sources[n]))):
            if name not in fixed:
                provider=min(load,key=load.get)
                load[provider]+=parts[name]
                writers[name]=provider
    size=sum(map(len,sources.values()))
    large=len(paths)>6 or max(parts.values())>1
    complex_task=bool(re.search(r"архитектур|миграци|рефактор|протокол|гонк[аи]|дедлок|architectur|migrat|refactor|protocol|deadlock|race condition",goal,re.I))
    code=sum(p.lower().endswith((".js",".cjs",".mjs",".py",".html",".ts",".tsx",".jsx")) for p in paths)
    parallel=options["parallel"]
    # Extra planning/integration sessions are CLI work. Never implicitly assign
    # a free chat additional turns, even for complex tasks or large diffs.
    auxiliary=next(iter(writers.values()), reviewer) if reviewer==DESKTOP else reviewer
    integrator=integration(crew,parts,auxiliary)
    if mode!="custom":
        parallel=min(len(paths),{"economy":1,"speed":3,"auto":3 if large or size>14000 else 2}[mode])
        if DESKTOP in writers.values():
            parallel=1
        if not crew:
            people={}
            for i,(name,provider) in enumerate(writers.items()):
                slot=i%parallel+1
                people[name]=member(f"{provider} {slot}","writer",provider,("🦊","🐺","🐧")[slot-1])
            crew=dict(writers=people,reviewer=member("Review","reviewer",reviewer,"🦉"),
                      architect=None,integrator=None)
            if mode!="economy" and (complex_task or len(paths)>12):
                crew["architect"]=member("Architect","architect",auxiliary,"🐼")
            if code>=2 and (complex_task or parallel>1 or code>=4):
                integrator=member("Integrator","integrator",auxiliary,"🐙")
            crew["integrator"]=integrator
    if DESKTOP in writers.values():
        parallel=1
    return dict(parts=parts,parallel=parallel,crew=crew,integrator=integrator,assignments=writers,
                reviewer=reviewer,resources=config)


def forecast(q,sources,goal,plan,rounds):
    sizes={p:len(v) for p,v in sources.items()}
    total=sum(sizes.values())
    context=8000 if plan["resources"]["mode"]=="economy" else 48000
    chars=0
    units=0
    for p,n in plan["parts"].items():
        units+=n
        chars+=2*sizes[p]+n*(min(total-sizes[p],12000 if n>1 else context)+len(p)+len(goal)+900)
    chars+=2*min(total,48000)+len(goal)+1400
    integrate=int(bool(plan["integrator"]))
    architect=int(bool(plan["crew"].get("architect")))
    chars+=integrate*(min(total,64000)+len(goal)+1000)
    calls=units+1+integrate
    first=calls+architect
    chars+=architect*(min(total,48000)+len(goal)+600)
    providers=set(plan["assignments"].values())|{plan["reviewer"]}
    providers.update(m["provider"] for m in (plan["crew"].get("architect"),plan["integrator"]) if m)
    key=f'{plan["resources"]["mode"]}:{first}:'+','.join(sorted(providers))
    with q.transaction(room=True) as data:
        samples=data.get("calibration",{}).get(key,[])
    base=17000*first+chars//3
    scale=median(samples) if len(samples)>=3 else 1
    center=round(base*scale)
    from team_changes import credit
    return dict(page_credit=credit(sources,rounds,integrate),low=max(1,round(center*.55)),high=round(center*1.65),base=base,
                samples=len(samples),key=key,first=first,calls=calls*rounds+architect,
                extra=round((17000*calls+(chars+total)//3)*scale*1.65))


def record(q,j):
    f=j.get("forecast")
    if not f or j.get("failovers") or j["round"]!=1 or j["notes"] or j["calls"]!=f["first"] or j["state"]!="ready":
        return
    used=[(r.get("usage") or {}).get("totalTokens") for r in j["history"]]
    if not used or not all(type(x) is int and x>0 for x in used):
        return
    with q.transaction(room=True) as data:
        rows=data.get("calibration",{}).copy()
        key=f["key"]
        ratios=rows.pop(key,[])
        rows[key]=(ratios+[max(.1,min(5,sum(used)/f["base"]))])[-20:]
        data["calibration"]=dict(list(rows.items())[-64:])


def book(j):
    """Called under the job transaction. Pending and unmetered calls retain an estimate."""
    f=j.get("forecast")
    if not f:
        return 0
    estimate=math.ceil(f["high"]/f["first"])
    cap=j["resources"]["cap"]
    if cap:
        spent=0
        for row in j["history"]:
            used=(row.get("usage") or {}).get("totalTokens")
            spent+=used if type(used) is int and used>0 else row.get("reserved_tokens",estimate)
        if spent+estimate>cap:
            raise ProviderError("TOKEN_BUDGET")
    return estimate


@contextmanager
def slot(q,provider,windows,reserve):
    """Reserve one percentage point per simultaneous call in the same local queue DB."""
    from team_auto import quota_check
    quota_check(provider,windows,reserve)
    key=secrets.token_hex(16)
    with q.transaction(shared=True) as data:
        now=time.time()
        active={k:v for k,v in data.get(provider,{}).items() if v[0]>now}
        floor=max([reserve]+[v[1] for v in active.values()])
        if min(v[0] for v in windows.values())-len(active)<=floor:
            raise ProviderError("QUOTA_BUSY")
        data[provider]={**active,key:[now+240,reserve]}
    try:
        yield
    finally:
        with q.transaction(shared=True) as data:
            data[provider]={k:v for k,v in data.get(provider,{}).items() if k!=key}
