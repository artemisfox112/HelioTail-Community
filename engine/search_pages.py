"""Opt-in resumable workspace search. Bounded memory; no persistent index."""
import io
import os
from pathlib import Path
import secrets
import time
import weakref
from functools import wraps
from threading import RLock

_lock=RLock()

def synchronized(fn):
    @wraps(fn)
    def protected(*args,**kwargs):
        with _lock:
            return fn(*args,**kwargs)
    return protected


MAX_SESSIONS=4
MAX_DEPTH=24
MAX_ENTRIES=3000
MAX_BYTES=16*1024*1024
MAX_FILE=1024*1024
MAX_LINES=20000
MAX_MATCHES=50
TTL=120
ACTIVE=weakref.WeakSet()

class Search:
    def __init__(self,folder,query,mode):
        self.key=(str(folder),query,mode)
        self.stack=[]
        self.pending=None
        self.token=secrets.token_hex(16)
        self.last=time.monotonic()
        self.closed=False
        self.skipped=0
        self.push(folder)
        ACTIVE.add(self)

    def push(self,folder):
        self.stack.append((folder,os.scandir(folder)))

    def close(self):
        for _,it in self.stack:it.close()
        self.stack.clear()
        if self.pending is not None:self.pending[1].close()
        self.pending=None
        self.closed=True
        ACTIVE.discard(self)

    def __del__(self):
        self.close()

    def step(self,workspace,limit=MAX_MATCHES):
        deadline=time.monotonic()+2
        entries=read_bytes=lines=0
        matches=[]
        _,query,mode=self.key
        if self.pending is not None:
            rel,stream,_=self.pending
            try:
                # A previously read snapshot must not survive a path becoming
                # blocked, removed or redirected between requests.
                if not workspace.path(rel).is_file():
                    raise ValueError("MISSING_FILE")
            except (OSError,ValueError):
                stream.close()
                self.pending=None
                self.skipped+=1
        while time.monotonic()<deadline and entries<MAX_ENTRIES and read_bytes<MAX_BYTES and lines<MAX_LINES and len(matches)<limit:
            if self.pending is not None:
                rel,stream,n=self.pending
                line=stream.readline()
                if not line:
                    stream.close()
                    self.pending=None
                    continue
                lines+=1
                n+=1
                self.pending=(rel,stream,n)
                if query in line.casefold():
                    matches.append(dict(path=rel,line=n,text=line.rstrip("\r\n")[:300]))
                continue
            if not self.stack:break
            folder,it=self.stack[-1]
            try:
                # Revalidate the directory on each resumed traversal.
                workspace.path(str(folder.relative_to(workspace.root)))
                item=next(it)
            except StopIteration:
                it.close();self.stack.pop();continue
            except (OSError,ValueError):
                it.close();self.stack.pop();self.skipped+=1;continue
            entries+=1
            rel=str(Path(item.path).relative_to(workspace.root))
            try:
                path=workspace.path(rel)
                if path.is_dir():
                    if item.name.casefold()=="node_modules" or len(self.stack)>=MAX_DEPTH:
                        self.skipped+=1
                    else:self.push(path)
                elif mode=="name":
                    if query in item.name.casefold():matches.append(dict(path=rel))
                else:
                    size=path.stat().st_size
                    if size>MAX_FILE:
                        self.skipped+=1;continue
                    data,text=workspace.read(path)
                    read_bytes+=len(data)
                    self.pending=(rel,io.StringIO(text,newline=None),0)
            except (OSError,ValueError):
                self.skipped+=1
        more=bool(self.pending is not None or self.stack)
        self.last=time.monotonic()
        self.token=secrets.token_hex(16) if more else None
        result=dict(matches=matches,truncated=more or self.skipped>0,next_cursor=self.token,
                    scanned_entries=entries,scanned_bytes=read_bytes,scanned_lines=lines,
                    skipped_entries=self.skipped,complete=not more and not self.skipped,
                    consistency="best_effort_not_snapshot")
        if not more:self.close()
        return result

@synchronized
def close(workspace):
    state=getattr(workspace,"_paged_search",None)
    if state is not None:
        state.close()
        workspace._paged_search=None

@synchronized
def reap_expired():
    now=time.monotonic()
    for state in list(ACTIVE):
        if now-state.last>TTL:state.close()

@synchronized
def search(workspace,folder,query,mode,cursor=None,limit=MAX_MATCHES):
    reap_expired()
    if not 1<=limit<=(200 if mode=="name" else 100):
        raise ValueError("SEARCH_MATCH_LIMIT")
    key=(str(folder),query,mode)
    state=getattr(workspace,"_paged_search",None)
    if cursor is None:
        close(workspace)
        if len(ACTIVE)>=MAX_SESSIONS:raise ValueError("SEARCH_CAPACITY")
        state=Search(folder,query,mode)
        workspace._paged_search=state
    elif state is None or state.closed or state.token!=cursor or state.key!=key:
        raise ValueError("STALE_SEARCH_CURSOR")
    try:
        result=state.step(workspace,limit)
        if state.closed:workspace._paged_search=None
        return result
    except BaseException:
        close(workspace)
        raise
