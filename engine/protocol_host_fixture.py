"""Local supervisor fixture. Fail closed, never replay a request."""
import sys
import math
import time
import threading
from pathlib import Path
LAB=Path(__file__).resolve().parent
sys.path.insert(0,str(LAB))
from winhost import Job
from pty_protocol import *

class Host:
    def __init__(self,cwd,mode="normal",*,command=None):
        argv=[sys.executable,"-I","-S","-B","-u",str(LAB/"protocol_worker_fixture.py")]
        if command is None:
            if mode not in ("normal","stall","crash"):raise ValueError("BAD_FIXTURE_MODE")
            argv.append(mode)
        else:
            if mode!="normal":raise ValueError("BAD_FIXTURE_MODE")
            from pty_launch import pack
            argv.extend(("command",pack(command)))
        from pty_integrity import verify_worker_sources
        verify_worker_sources(LAB)
        self.job=Job(argv,cwd,output_disk=False,confirm_tree_exit=True)
        self.lock=threading.Lock()
        self.seq=1
        self.transport_cursor=0
        self.pending=b""
        self.cursor=0
        self.latest=0
        self.target_exit=None
        self.failure=None
        self.closed=False
    def abort(self,reason):
        self.failure=reason
        self.closed=True
        if not self.job.done.is_set():self.job.stop()
    def state(self):
        return dict(target_exit_code=self.target_exit,worker_exit_code=self.job.proc.returncode if self.job.done.is_set() else None,
                    failure=self.failure,worker_terminal=self.job.done.is_set() and self.job.tree_exit_confirmed,closed=self.closed)
    def call(self,op,timeout=3,**fields):
        if type(timeout) not in (int,float) or not math.isfinite(timeout) or not .05<=timeout<=5:raise ValueError("BAD_TIMEOUT")
        with self.lock:
            if self.closed:raise ValueError("HOST_CLOSED")
            req=dict(v=1,id=self.seq,op=op,cursor=self.cursor,**fields)
            request(req,self.seq)
            raw=encode(req,REQUEST_CAP)
            try:
                deadline=time.monotonic()+timeout
                self.job.send(raw.decode("ascii"),False)
                while True:
                    # Include time spent in the bounded Job.send handoff.
                    # Never accept a response after the request deadline.
                    if time.monotonic()>=deadline:raise TimeoutError("REQUEST_TIMEOUT")
                    if b"\n" in self.pending:
                        line,_,rest=self.pending.partition(b"\n")
                        if rest:raise ValueError("UNSOLICITED_FRAME")
                        obj=decode(line+b"\n",RESPONSE_CAP)
                        data=response(obj,self.seq,self.cursor)
                        if obj["latest"]<self.latest:raise ValueError("OUTPUT_REGRESSION")
                        if self.target_exit is not None and obj["latest"]!=self.latest:raise ValueError("TERMINAL_OUTPUT_CHANGED")
                        if self.target_exit is not None and (obj["state"]!="finished" or obj["exit_code"]!=self.target_exit):
                            raise ValueError("TERMINAL_CONTRADICTION")
                        if time.monotonic()>=deadline:raise TimeoutError("REQUEST_TIMEOUT")
                        self.pending=b""
                        gap=obj["start"]-self.cursor
                        self.cursor=obj["end"];self.latest=obj["latest"];self.seq+=1
                        if obj["state"]=="finished":self.target_exit=obj["exit_code"]
                        if op=="close":
                            if obj["state"]!="finished":raise ValueError("BAD_CLOSE")
                            if not self.job.done.wait(max(0,deadline-time.monotonic())):raise TimeoutError("CLOSE_TIMEOUT")
                            if self.job.proc.returncode!=0:raise ValueError("WORKER_EXIT")
                            self.closed=True
                        return dict(obj,bytes=data,skipped=gap)
                    if len(self.pending)>=RESPONSE_CAP:raise ValueError("FRAME_LIMIT")
                    remaining=deadline-time.monotonic()
                    if remaining<=0:raise TimeoutError("REQUEST_TIMEOUT")
                    r=self.job.output(self.transport_cursor,min(200,max(1,int(remaining*1000))),wait_mode="output")
                    if r["skipped"] or r["storage_error"]:raise ValueError("TRANSPORT_GAP")
                    if r.get("input_error"):raise ValueError("TRANSPORT_WRITE_ERROR")
                    self.transport_cursor=r["cursor"]
                    self.pending+=r["output"].encode("ascii")
                    if not r["running"] and not r["more"] and b"\n" not in self.pending:raise ValueError("WORKER_EXIT")
            except Exception as e:
                self.abort("TIMEOUT" if isinstance(e,TimeoutError) else "PROTOCOL_OR_WORKER_FAILURE")
                raise
    def close(self):
        with self.lock:
            if not self.closed:self.abort("LOCAL_STOP")
            elif not self.job.done.is_set():self.job.stop()
            if self.job.done.is_set():self.job.discard_output()
