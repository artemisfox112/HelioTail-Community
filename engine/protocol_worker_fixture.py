"""One fixed fixture per disposable worker. Only lab actions, no remote access."""
import os
import sys
import time
import threading
import queue
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from conpty_fixture import Fixture,wait
from pty_protocol import *

SCRIPT="import os,sys; print('READY',flush=True); x=input(); print('ECHO:'+x,flush=True); input(); print('SIZE:'+str(os.get_terminal_size()),flush=True); sys.exit(7)"

def main(mode,command=None):
    p=Fixture(SCRIPT,os.getcwd()) if command is None else Fixture(None,os.getcwd(),kind="command",command=command)
    inbox=queue.Queue(1)
    advance=threading.Event()
    stopping=threading.Event()
    def read_requests():
        try:
            while True:
                raw=sys.stdin.buffer.readline(REQUEST_CAP+1)
                inbox.put(raw)
                if not raw or len(raw)>REQUEST_CAP or not raw.endswith(b"\n"):return
                advance.wait();advance.clear()
                if stopping.is_set():return
        except OSError:inbox.put(b"")
    reader=threading.Thread(target=read_requests,daemon=True);reader.start()
    seq=1
    expected_cursor=0
    try:
        while True:
            if not p.done and wait(p.pi.process,0)==0:p.finish()
            try:raw=inbox.get(timeout=.05)
            except queue.Empty:continue
            if not raw:return 76
            req=decode(raw,REQUEST_CAP)
            op=request(req,seq)
            cursor=req["cursor"]
            # The host must acknowledge exactly the last delivered page.
            # Validate BEFORE any input, resize, or injected fixture action.
            with p.lock:
                if cursor!=expected_cursor or cursor>p.dropped+len(p.output):
                    raise ValueError("BAD_CURSOR")
            if mode=="stall" and op=="input":time.sleep(60)
            if mode=="crash" and op=="input":os._exit(73)
            if op in ("input","resize") and p.done:raise ValueError("ALREADY_FINISHED")
            if op=="input":p.send(unpayload(req["data"],4096))
            if op=="resize":p.resize(req["cols"],req["rows"])
            if op=="close" and not p.done:raise ValueError("STILL_RUNNING")
            with p.lock:
                latest=p.dropped+len(p.output)
                if cursor>latest:raise ValueError("BAD_CURSOR")
                start=max(cursor,p.dropped)
                data=bytes(p.output[start-p.dropped:start-p.dropped+PAGE])
                obj=dict(v=1,id=seq,state="finished" if p.done else "running",start=start,end=start+len(data),latest=latest,data=payload(data),exit_code=p.code if p.done else None,reader_error=p.reader_error)
            sys.stdout.buffer.write(encode(obj,RESPONSE_CAP));sys.stdout.buffer.flush()
            seq+=1
            expected_cursor=obj["end"]
            if op=="close":return 0
            advance.set()
    finally:
        stopping.set();advance.set()
        if not p.done:p.finish(force=True)
        reader.join(.5)

if __name__=="__main__":
    try:
        if len(sys.argv)==3 and sys.argv[1]=="command":
            from pty_launch import unpack
            sys.exit(main("command",unpack(sys.argv[2])))
        if len(sys.argv)!=2 or sys.argv[1] not in ("normal","stall","crash"):sys.exit(77)
        sys.exit(main(sys.argv[1]))
    except Exception:sys.exit(75)
