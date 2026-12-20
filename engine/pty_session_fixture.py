"""Lab adapter for existing read_output cursor semantics; fixed fixture only."""
import codecs
import queue
import threading
import time
from protocol_host_fixture import Host
from pty_protocol import payload
from terminal_spool import OutputRing

class Session:
    terminal_mode="conpty"
    def __init__(self,cwd,mode="normal",poll_interval=.1,*,command=None):
        if not .05<=poll_interval<=1:raise ValueError("POLL_INTERVAL")
        self.host=Host(cwd,mode,command=command)
        self.changed=threading.Condition()
        self.spool=OutputRing(disk=False)
        self.done=threading.Event()
        self.supervisor_done=threading.Event()
        self.stop_requested=threading.Event()
        self.actions=queue.Queue(1)
        self.action_lock=threading.Lock()
        self.end_time=None
        self.started_monotonic=time.monotonic()
        self.started_at_unix_ms=int(time.time()*1000)
        self.last_output_monotonic=None
        self.target_exit=None
        self.worker_exit=None
        self.failure=None
        self.reader_error=None
        self.poll_interval=poll_interval
        self.poll_count=0
        self.thread=threading.Thread(target=self._run,daemon=True)
        self.thread.start()

    def _accept(self,r):
        with self.changed:
            if r["start"]<self.spool.end:raise ValueError("ADAPTER_CURSOR_REGRESSION")
            if r["start"]>self.spool.end:
                # Missing bytes cannot be reconstructed. Invalidate retained
                # prefix so the public cursor reports the entire missing range.
                self.spool.discard()
                self.spool=OutputRing(disk=False)
                self.spool.begin=self.spool.end=r["start"]
            if r["bytes"]:self.last_output_monotonic=time.monotonic()
            self.spool.append(r["bytes"])
            if self.spool.end!=r["end"]:raise ValueError("ADAPTER_CURSOR_MISMATCH")
            self.reader_error=r["reader_error"]
            if r["state"]=="finished":self.target_exit=r["exit_code"]
            self.changed.notify_all()
        if self.reader_error is not None:raise ValueError("PTY_READ_ERROR")

    def _run(self):
        try:
            delay=self.poll_interval
            while not self.stop_requested.is_set():
                try:op,fields,reply=self.actions.get(timeout=delay)
                except queue.Empty:op,fields,reply="poll",{},None
                if self.stop_requested.is_set():
                    if reply:reply.put((False,"STOP_REQUESTED"))
                    break
                try:
                    r=self.host.call(op,**fields)
                    if op=="poll":self.poll_count+=1
                    self._accept(r)
                    if reply:reply.put((True,None))
                    delay=self.poll_interval if op!="poll" or r["bytes"] or r["skipped"] else min(1.,delay*2)
                except Exception:
                    if reply:reply.put((False,"ACTION_UNCONFIRMED"))
                    raise
                if r["state"]=="finished" and r["end"]==r["latest"]:
                    self._accept(self.host.call("close"))
                    break
                # Drain pending output without a polling sleep, but allow a
                # queued control operation on the next iteration.
                while r["end"]<r["latest"] and self.actions.empty() and not self.stop_requested.is_set():
                    r=self.host.call("poll")
                    self.poll_count+=1
                    self._accept(r)
                    if r["state"]=="finished" and r["end"]==r["latest"]:
                        self._accept(self.host.call("close"))
                        return
        except Exception:
            self.failure=self.host.failure or "ADAPTER_FAILURE"
        finally:
            try:self.host.close()
            except Exception:
                self.failure=self.failure or "STOP_UNCONFIRMED"
            with self.changed:
                self._refresh_terminal_locked()
                if not self.done.is_set():self.failure=self.failure or "STOP_UNCONFIRMED"
                self.supervisor_done.set()
                while True:
                    try:_,_,reply=self.actions.get_nowait();reply.put((False,"SESSION_CLOSED"))
                    except queue.Empty:break
                self.changed.notify_all()
            # The protocol is closed. Keep custody until the existing Job
            # collector confirms termination. No further protocol requests.
            if not self.done.is_set():
                self.host.job.done.wait()
                self.host.close()
                with self.changed:
                    self._refresh_terminal_locked()
                    self.changed.notify_all()

    def _refresh_terminal_locked(self):
        s=self.host.state()
        self.failure=self.failure or s["failure"]
        if self.target_exit is None:self.target_exit=s["target_exit_code"]
        if s["worker_terminal"] and not self.done.is_set():
            self.worker_exit=s["worker_exit_code"]
            self.end_time=time.monotonic()
            self.done.set()

    def _action(self,op,fields):
        with self.action_lock:
            with self.changed:
                if self.stop_requested.is_set() or self.supervisor_done.is_set() or self.target_exit is not None:
                    raise ValueError("SESSION_CLOSED")
                reply=queue.Queue(1)
                self.actions.put_nowait((op,fields,reply))
            try:ok,error=reply.get(timeout=7)
            except queue.Empty:
                self.stop_requested.set()
                raise ValueError("ACTION_UNCONFIRMED")
            if not ok:raise ValueError(error)
            return dict(accepted=True,delivery="worker_acknowledged_not_command_result")

    def send(self,value,eof=False):
        if eof:raise ValueError("PTY_EOF_UNSUPPORTED")
        if type(value) is not str:raise ValueError("BAD_INPUT")
        data=value.encode("utf-8")
        if len(data)>4096:raise ValueError("INPUT_LIMIT")
        return self._action("input",dict(data=payload(data)))

    def resize(self,cols,rows):
        if type(cols) is not int or type(rows) is not int or not 20<=cols<=240 or not 5<=rows<=100:
            raise ValueError("BAD_SIZE")
        return self._action("resize",dict(cols=cols,rows=rows))

    def stop(self):
        retry=self.supervisor_done.is_set() and not self.done.is_set()
        self.stop_requested.set()
        if not self.supervisor_done.wait(7):raise ValueError("STOP_UNCONFIRMED")
        if retry and not self.done.is_set():
            self.host.close()
            self.done.wait(.25)
        if not self.done.is_set():raise ValueError("STOP_UNCONFIRMED")

    def discard_output(self):
        with self.changed:
            if not self.done.is_set():return False
            self.spool.discard()
            return True

    def metadata(self):
        with self.changed:
            now=self.end_time if self.end_time is not None else time.monotonic()
            def elapsed(t):
                return max(0,int((t-self.started_monotonic)*1000)) if t is not None else None
            return dict(started_at_unix_ms=self.started_at_unix_ms,elapsed_ms=elapsed(now),
                        last_output_elapsed_ms=elapsed(self.last_output_monotonic),
                        output_quiet_ms=max(0,int((now-(self.last_output_monotonic or self.started_monotonic))*1000)),
                        target_waiting_for_input=None,stop_issued=self.stop_requested.is_set(),
                        running=not self.done.is_set(),exit_code=self.target_exit,
                        worker_exit_code=self.worker_exit,failure=self.failure,
                        terminal_mode="conpty",output_kind="vt_screen_updates",
                        retained_bytes=self.spool.retained,first_cursor=self.spool.begin,last_cursor=self.spool.end,
                        input_error=False,reader_error=self.reader_error,
                        storage_error=self.spool.storage_error,
                        storage_mode="expired" if self.spool.expired else "memory" if self.spool.capacity else "unavailable",
                        output_expired=self.spool.expired,storage_capacity_bytes=self.spool.capacity)

    def expire_output(self,now=None):
        with self.changed:
            if self.end_time is not None and (time.monotonic() if now is None else now)>=self.end_time+1800:
                self.discard_output()

    def output(self,cursor=0,wait=0,max_bytes=16384,wait_mode="completion"):
        if type(cursor) is not int or cursor<0 or type(wait) is not int or not 0<=wait<=5000:
            raise ValueError("BAD_CURSOR_OR_WAIT")
        if type(max_bytes) is not int or not 4<=max_bytes<=65536:raise ValueError("BAD_OUTPUT_SIZE")
        if wait_mode not in ("completion","output"):raise ValueError("BAD_WAIT_MODE")
        deadline=time.monotonic()+wait/1000
        self.expire_output()
        with self.changed:
            while True:
                start=max(cursor,self.spool.begin)
                if start>self.spool.end:raise ValueError("BAD_CURSOR")
                data=self.spool.read(start,max_bytes)
                dec=codecs.getincrementaldecoder("utf-8")("replace")
                text=dec.decode(data,final=self.done.is_set() and start+len(data)==self.spool.end)
                end=start+len(data)-len(dec.getstate()[0])
                remaining=deadline-time.monotonic()
                if self.done.is_set():reason="finished"
                elif self.supervisor_done.is_set():reason="uncertain"
                elif wait_mode=="output" and start>cursor:reason="gap"
                elif wait_mode=="output" and end>cursor:reason="output"
                elif remaining<=0:reason="timeout" if wait else "poll"
                else:self.changed.wait(remaining);continue
                return dict(running=not self.done.is_set(),exit_code=self.target_exit,
                            worker_exit_code=self.worker_exit,failure=self.failure,
                            output=text,cursor=end,skipped=start-cursor,more=end<self.spool.end,
                            wait_reason=reason,terminal_mode="conpty",output_kind="vt_screen_updates",
                            output_expired=self.spool.expired,retained_bytes=self.spool.retained,
                            storage_capacity_bytes=self.spool.capacity,storage_error=self.spool.storage_error,
                            reader_error=self.reader_error)
    def close(self):
        self.stop()
        self.discard_output()
