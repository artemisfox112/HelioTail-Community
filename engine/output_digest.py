"""Read-only, bounded diagnostics over the retained part of one output stream."""
import re
import collections
SIGNAL=re.compile(r"\b(?:errors?|failed|failure[s]?|fatal|exception|traceback|warnings?|warn|ошиб\w*|предупреждени\w*|сбой)\b",re.I)
RESULT=re.compile(r"^(?:Ran \d+ tests?|OK\b|FAILED\b|# (?:tests|pass|fail|skipped)\b|Tests?:|Test Suites?:)|(?<!\d)\d+ (?:passed|failed|skipped)\b",re.I)
def scan(workspace,job,args,*,with_tail=False):
    if any(k in args for k in ("max_bytes","wait_ms","wait_mode")):raise ValueError("SCAN_NO_WAIT_OR_SIZE")
    pos=args.get("cursor",0)
    query=args.get("contains","").casefold()
    tail=collections.deque(maxlen=20)
    totals=collections.deque(maxlen=6)
    recent=collections.deque(maxlen=5)
    count=lost=lines=0
    partial=""
    def record(line):
        nonlocal lines,count
        lines+=1
        if with_tail and line.strip():recent.append(line if len(line)<=380 else line[:377]+"...")
        if RESULT.search(line):totals.append(line[:380])
        if query in line.casefold() if query else SIGNAL.search(line):
            count+=1
            tail.append(dict(line_in_scan=lines,text=line[:380],clipped=len(line)>380))
    for _ in range(130):
        page=workspace.output_page(job,dict(args,cursor=pos,max_bytes=65536))
        if page.get("skipped"):
            lost+=page["skipped"]
            partial=""
        content=partial+page.pop("output")
        chunks=content.split("\n")
        partial=chunks.pop()
        for line in chunks:record(line.rstrip("\r"))
        prev,pos=pos,page["cursor"]
        if not page["more"] or pos==prev:break
    if partial:record(partial)
    page.update(skipped=lost,scan=dict(complete_retained_range=not lost and not page["more"] and not page.get("output_expired",False),
                line_fragments=lines,matched=count,last_matches=list(tail),
                test_summary_lines=list(totals),partial_last_line=bool(partial),
                scope="retained output only; line numbers relative to scan"))
    if with_tail:
        page["scan"]["last_lines"]=list(recent)
        page["scan"]["output_still_running"]=bool(page.get("running"))
        page["scan"]["scope"]="retained output only; use read_output from cursor 0 to inspect raw text"
    return page
