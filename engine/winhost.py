"""Windows process custody."""
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import threading
import time

K = c.WinDLL("kernel32", use_last_error=True)
K.CreateJobObjectW.restype = w.HANDLE
K.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
K.CloseHandle.argtypes = [w.HANDLE]
K.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
K.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, w.LPVOID, w.DWORD]
K.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
K.QueryInformationJobObject.argtypes = [w.HANDLE, c.c_int, w.LPVOID, w.DWORD, c.POINTER(w.DWORD)]
K.QueryInformationJobObject.restype = w.BOOL


class Accounting(c.Structure):
    _fields_ = [("total_user",c.c_longlong),("total_kernel",c.c_longlong),
                ("period_user",c.c_longlong),("period_kernel",c.c_longlong),
                ("page_faults",w.DWORD),("total_processes",w.DWORD),
                ("active_processes",w.DWORD),("terminated_processes",w.DWORD)]


def active_job_processes(handle):
    data=Accounting()
    if not K.QueryInformationJobObject(handle,1,c.byref(data),c.sizeof(data),None):
        raise c.WinError(c.get_last_error())
    return int(data.active_processes)



class Limits(c.Structure):
    _fields_ = [("processTime", c.c_longlong), ("jobTime", c.c_longlong),
                ("flags", w.DWORD), ("min", c.c_size_t), ("max", c.c_size_t),
                ("count", w.DWORD), ("affinity", c.c_size_t), ("priority", w.DWORD),
                ("scheduling", w.DWORD), ("io", c.c_ulonglong * 6),
                ("memory", c.c_size_t * 4)]


def resource_sample(handle):
    """Observe only our retained Job handle; never enumerate system PIDs."""
    data=Accounting()
    if not K.QueryInformationJobObject(handle,1,c.byref(data),c.sizeof(data),None):
        return None
    limits=Limits()
    peak=None
    if K.QueryInformationJobObject(handle,9,c.byref(limits),c.sizeof(limits),None):
        peak=int(limits.memory[3])
    return dict(active_processes=int(data.active_processes),
                total_processes=int(data.total_processes),
                cpu_user_ms=int(data.total_user)//10000,
                cpu_kernel_ms=int(data.total_kernel)//10000,
                peak_job_memory_bytes=peak)


K.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]
K.OpenProcess.restype=w.HANDLE
K.IsProcessInJob.argtypes=[w.HANDLE,w.HANDLE,c.POINTER(w.BOOL)]
K.IsProcessInJob.restype=w.BOOL
K.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD]
K.WaitForSingleObject.restype=w.DWORD


def snapshot_job_members(handle):
    # Fixed experimental workers only: bound the snapshot and retain exact
    # process handles, never kill by PID or trust a reused PID.
    class Pids(c.Structure):
        _fields_=[("assigned",w.DWORD),("count",w.DWORD),("ids",c.c_size_t*64)]
    p=Pids()
    if not K.QueryInformationJobObject(handle,3,c.byref(p),c.sizeof(p),None):
        raise c.WinError(c.get_last_error())
    if p.assigned!=p.count or p.count>64:raise OSError("MEMBERSHIP_UNCONFIRMED")
    handles=[]
    try:
        for pid in p.ids[:p.count]:
            h=K.OpenProcess(0x100000|0x1000,False,pid)
            if not h:raise c.WinError(c.get_last_error())
            handles.append(h)
            inside=w.BOOL()
            if not K.IsProcessInJob(h,handle,c.byref(inside)) or not inside.value:
                raise OSError("MEMBER_IDENTITY_UNCONFIRMED")
        return handles
    except BaseException:
        for h in handles:K.CloseHandle(h)
        raise


def environment():
    keys = "SYSTEMROOT WINDIR TEMP TMP PATH PATHEXT COMSPEC USERPROFILE LOCALAPPDATA APPDATA PROGRAMDATA PROGRAMFILES PROGRAMFILES(X86) PROGRAMW6432 HOMEDRIVE HOMEPATH USERNAME SYSTEMDRIVE NUMBER_OF_PROCESSORS PROCESSOR_ARCHITECTURE PSModulePath".upper().split()
    return {k:v for k,v in os.environ.items() if k.upper() in keys}


class Job:
    """An isolated interpreter waits on a pipe until it belongs to a kill-on-close Job.
    Only then may it start the actual process. No PID-based tree termination."""
    def __init__(self, argv, cwd, env=None, capture=True, *, memory_limit=None, output_disk=None, confirm_tree_exit=False, separate_output=False):
        self.lock = threading.RLock()
        self.changed = threading.Condition(self.lock)
        from terminal_spool import OutputRing, disk_enabled
        if type(separate_output) is not bool or (separate_output and not capture):raise ValueError("BAD_OUTPUT_MODE")
        self.separate_output=separate_output
        disk=capture and memory_limit is None and (disk_enabled() if output_disk is None else output_disk)
        self.spool=OutputRing(disk=disk,capture=capture,half=separate_output)
        self.stderr_spool=None
        try:
            if separate_output:self.stderr_spool=OutputRing(disk=disk,half=True)
        except BaseException:
            self.spool.discard()
            raise
        self.done = threading.Event()
        self.end_time = None
        self.started_at_unix_ms=time.time_ns()//1000000
        self.started_monotonic=time.monotonic()
        self.last_output_monotonic=None
        self.last_input_request_monotonic=None
        self.stop_issued=False
        self.pipe_error=False
        self.last_resource_sample=None
        self.confirm_tree_exit=confirm_tree_exit
        self.custody_error=None
        self.tree_exit_confirmed=False
        self.job_empty_confirmed=False
        self.tree_members=[]
        self.tree_stop_sent=False
        self.job = K.CreateJobObjectW(None, None)
        if not self.job:
            error=c.WinError(c.get_last_error())
            self._discard_spools()
            raise error
        self.proc = None
        try:
            limits = Limits()
            limits.flags = 0x2000
            if confirm_tree_exit:
                # Match the bounded custody snapshot capacity. The outer
                # Job includes wrapper, worker, console and descendants.
                limits.flags |= 0x8
                limits.count = 64
            if memory_limit is not None:
                if type(memory_limit) is not int or not 64*1024*1024<=memory_limit<=512*1024*1024:raise ValueError('INVALID_MEMORY_LIMIT')
                limits.flags |= 0x200
                limits.memory[1] = memory_limit
            if not K.SetInformationJobObject(self.job, 9, c.byref(limits), c.sizeof(limits)):
                raise c.WinError(c.get_last_error())
            python = Path(sys.executable).with_name("python.exe")
            self.proc = sp.Popen([python, "-I", "-S", str(Path(__file__).resolve())],
                                 cwd=cwd, stdin=sp.PIPE, stdout=sp.PIPE if capture else sp.DEVNULL,
                                 stderr=sp.PIPE if separate_output else sp.STDOUT, env=env if env is not None else environment(),
                                 bufsize=0, creationflags=sp.CREATE_NO_WINDOW)
            if not K.AssignProcessToJobObject(self.job, int(self.proc._handle)):
                raise c.WinError(c.get_last_error())
            packet=json.dumps(argv).encode("ascii") + b"\n"
            if self.proc.stdin.write(packet)!=len(packet):
                raise OSError("INCOMPLETE_LAUNCH_PACKET")
            threading.Thread(target=self._collect, daemon=True).start()
        except BaseException:
            if self.proc:
                self.proc.kill()
                self.proc.wait()
                for pipe in (self.proc.stdin,self.proc.stdout,self.proc.stderr):
                    if pipe is not None:pipe.close()
            K.CloseHandle(self.job)
            self._discard_spools()
            raise

    def _discard_spools(self):
        self.spool.discard()
        if self.stderr_spool is not None:self.stderr_spool.discard()

    def _collect(self):
        def failed(pipe,spool):
            # A failed reader must not strand a producer blocked on a full pipe.
            with self.changed:
                self.pipe_error=spool.storage_error=True
                self.changed.notify_all()
            try:pipe.close()
            except OSError:pass
        def read(pipe,spool):
            try:
                with pipe:
                    while data := pipe.read(8192):
                        with self.changed:
                            spool.append(data)
                            self.last_output_monotonic=time.monotonic()
                            self.changed.notify_all()
            except (OSError,ValueError,RuntimeError,MemoryError):
                failed(pipe,spool)
        readers=[]
        for pipe,spool in ((self.proc.stdout,self.spool),(self.proc.stderr,self.stderr_spool)):
            if pipe is not None:
                reader=threading.Thread(target=read,args=(pipe,spool),daemon=True)
                try:reader.start()
                except RuntimeError:failed(pipe,spool)
                else:readers.append(reader)
        self.proc.wait()
        if not self.confirm_tree_exit:
            # A wrapper exit code alone is insufficient. Confirm that the
            # job is empty before releasing it. Unlike ConPTY, ordinary builds
            # do not require a fixed-size member snapshot or a 64-child cap.
            while True:
                with self.lock:
                    try:
                        active=active_job_processes(self.job)
                        if not active:
                            self.job_empty_confirmed=True
                            self.custody_error=None
                            break
                        if not self.tree_stop_sent:
                            if not K.TerminateJobObject(self.job,130):
                                raise c.WinError(c.get_last_error())
                            self.tree_stop_sent=True
                        self.custody_error="JOB_NOT_EMPTY"
                    except OSError:
                        self.custody_error="JOB_QUERY_UNCONFIRMED"
                time.sleep(.05)
        if self.confirm_tree_exit:
            # The wrapper exiting does not prove that its descendants exited.
            # Retain the job handle until Windows reports no active members.
            # Kill remaining members, as kill-on-close did previously, but
            # never report done while the membership count is uncertain.
            while True:
                with self.lock:
                    try:
                        active=active_job_processes(self.job)
                        if active and not self.tree_stop_sent:
                            self._terminate_confirmed_tree()
                        if active==0 and all(K.WaitForSingleObject(h,0)==0 for h in self.tree_members):
                            for h in self.tree_members:K.CloseHandle(h)
                            self.tree_members.clear()
                            self.tree_exit_confirmed=True
                            self.job_empty_confirmed=True
                            self.custody_error=None
                            break
                        self.custody_error="TREE_EXIT_UNCONFIRMED"
                    except OSError:
                        self.custody_error="TREE_EXIT_UNCONFIRMED"
                time.sleep(.05)
        with self.lock:
            self.last_resource_sample=self._sample_resources("before_job_close")
            K.CloseHandle(self.job)
            self.job = None
            writer=getattr(self,"writer",None)
        for reader in readers:reader.join()
        if writer is not None:writer.join()
        self.proc.stdin.close()
        # Popen retains a native process handle even after wait(). The
        # registry needs returncode only. CPython Windows Handle.Close is
        # idempotent and marks this particular handle as closed.
        handle=getattr(self.proc,"_handle",None)
        if getattr(handle,"Close",None) is not None:
            try:handle.Close()
            except OSError:self.custody_error="PROCESS_HANDLE_CLOSE"
        with self.changed:
            self.end_time = time.monotonic()
            self.done.set()
            self.changed.notify_all()

    def send(self, value, eof):
        def write():
            try:
                data=value.encode("utf-8")
                if data and self.proc.stdin.write(data)!=len(data):
                    raise OSError("SHORT_STDIN_WRITE")
                if eof:self.proc.stdin.close()
            except (OSError,ValueError):
                with self.lock:self.input_error=True
        with self.lock:
            if self.proc.poll() is not None or self.proc.stdin.closed:
                raise ValueError("STDIN_CLOSED")
            if getattr(self,"writer",None) and self.writer.is_alive():
                raise ValueError("INPUT_PENDING")
            self.last_input_request_monotonic=time.monotonic()
            writer=threading.Thread(target=write,daemon=True)
            writer.start()
            self.writer=writer
        writer.join(.15)

    def _terminate_confirmed_tree(self):
        # Caller holds the Job lock. One retained snapshot; termination may
        # be retried if the native call fails. Handles survive until verified.
        if self.tree_stop_sent:return
        if not self.tree_members:
            self.tree_members=snapshot_job_members(self.job)
        if not K.TerminateJobObject(self.job,130):
            raise c.WinError(c.get_last_error())
        self.tree_stop_sent=True

    def stop(self):
        with self.lock:
            if self.job:
                if self.confirm_tree_exit:
                    self._terminate_confirmed_tree()
                elif not K.TerminateJobObject(self.job, 130):
                    raise c.WinError(c.get_last_error())
                self.stop_issued=True
        self.done.wait(3)

    def _sample_resources(self,kind):
        if not self.job:return None
        try:sample=resource_sample(self.job)
        except OSError:return None
        if sample is not None:
            sample["kind"]=kind
            sample["sample_elapsed_ms"]=max(0,int((time.monotonic()-self.started_monotonic)*1000))
        return sample

    def diagnostics(self):
        with self.lock:
            running=not self.done.is_set()
            now=self.end_time if self.end_time is not None else time.monotonic()
            def elapsed(t):
                return None if t is None else max(0,int((t-self.started_monotonic)*1000))
            resource=self._sample_resources("live") if self.job else self.last_resource_sample
            writer=getattr(self,"writer",None)
            if writer is not None and writer.is_alive():stdin="write_pending"
            elif getattr(self,"input_error",False):stdin="write_error"
            elif self.proc.stdin.closed or self.proc.returncode is not None:stdin="closed"
            else:stdin="open"
            return dict(started_at_unix_ms=self.started_at_unix_ms,
                        elapsed_ms=elapsed(now),
                        last_output_elapsed_ms=elapsed(self.last_output_monotonic),
                        last_input_request_elapsed_ms=elapsed(self.last_input_request_monotonic),
                        output_quiet_ms=max(0,int((now-(self.last_output_monotonic or self.started_monotonic))*1000)),
                        stdin_state=stdin, target_waiting_for_input=None,
                        stop_issued=self.stop_issued,pipe_error=self.pipe_error,
                        custody_error=self.custody_error,job_empty_confirmed=self.job_empty_confirmed,
                        terminal_state=("stop_issued" if self.stop_issued else "running") if running else
                            ("finished_after_stop_issued" if self.stop_issued else "wrapper_exited"),
                        resources=resource,
                        resource_scope="windows_job_including_wrapper_and_descendants",
                        tree_exit_confirmed=self.tree_exit_confirmed if self.confirm_tree_exit else None)

    def discard_output(self):
        with self.lock:
            if not self.done.is_set():return False
            self._discard_spools()
            return True

    def _select_stream(self,stream):
        if self.separate_output:
            if stream=="stdout":return self.spool
            if stream=="stderr":return self.stderr_spool
        elif stream in (None,"combined"):return self.spool
        raise ValueError("OUTPUT_STREAM_UNAVAILABLE")

    def stream_metadata(self):
        if not self.separate_output:return {}
        with self.lock:
            return dict(output_mode="separate",streams={
                name:dict(first_cursor=ring.begin,last_cursor=ring.end,retained_bytes=ring.retained,
                          storage_capacity_bytes=ring.capacity,output_expired=ring.expired,
                          storage_error=ring.storage_error,
                          storage_mode="expired" if ring.expired else "disk" if ring.file is not None else "memory" if ring.capacity else "unavailable")
                for name,ring in (("stdout",self.spool),("stderr",self.stderr_spool))})

    def _output_locked(self,cursor,max_bytes,stream):
        import codecs
        spool=self._select_stream(stream)
        start=max(cursor,spool.begin)
        if start>spool.end:raise ValueError("BAD_CURSOR")
        # A wrap can evict the leading byte of a UTF-8 scalar. Count
        # orphaned continuation bytes as lost and refill the whole page.
        if spool.begin and start==spool.begin:
            for byte in spool.read(start,3):
                if byte & 0xc0 != 0x80:break
                start+=1
        data=spool.read(start,max_bytes)
        decoder=codecs.getincrementaldecoder("utf-8")("replace")
        text=decoder.decode(data,final=self.done.is_set() and start+len(data)==spool.end)
        end=start+len(data)-len(decoder.getstate()[0])
        running=not self.done.is_set()
        result=dict(running=running,exit_code=None if running else self.proc.returncode,
                    pipe_error=self.pipe_error,
                    output=text,cursor=end,skipped=start-cursor,more=start+len(data)<spool.end,
                    pending_utf8_bytes=start+len(data)-end,
                    input_error=getattr(self,"input_error",False),
                    storage_error=spool.storage_error,retained_bytes=spool.retained,
                    storage_mode="expired" if spool.expired else "disk" if spool.file is not None else "memory" if spool.capacity else "unavailable",
                    output_expired=spool.expired,storage_capacity_bytes=spool.capacity)
        if self.separate_output:
            result.update(output_mode='separate',stream=stream,streams=self.stream_metadata()['streams'])
        return result

    def output(self,cursor=0,wait=0,max_bytes=16384,wait_mode="completion",*,stream=None):
        if type(max_bytes) is not int or not 4<=max_bytes<=65536:raise ValueError("BAD_OUTPUT_SIZE")
        if wait_mode not in ("completion","output"):raise ValueError("BAD_WAIT_MODE")
        self._select_stream(stream)
        deadline=time.monotonic()+wait/1000
        if wait_mode=="completion":
            self.done.wait(wait/1000)
            with self.lock:
                result=self._output_locked(cursor,max_bytes,stream)
                result["wait_reason"]="finished" if not result["running"] else "timeout" if wait else "poll"
                return result
        with self.changed:
            while True:
                result=self._output_locked(cursor,max_bytes,stream)
                remaining=deadline-time.monotonic()
                if not result["running"]:reason="finished"
                elif result["skipped"]:reason="gap"
                elif result["cursor"]>cursor:reason="output"
                elif remaining<=0:reason="timeout" if wait else "poll"
                else:
                    self.changed.wait(remaining)
                    continue
                result["wait_reason"]=reason
                return result


if __name__ == "__main__":
    # Unbuffered reads leave subsequent stdin bytes available to the child.
    raw = bytearray()
    while len(raw) < 400000:
        ch = os.read(0, 1)
        if not ch:
            sys.exit(125)
        if ch == b"\n":
            break
        raw += ch
    try:
        K.SetConsoleCP(65001)
        K.SetConsoleOutputCP(65001)
        sys.exit(sp.call(json.loads(raw), stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr))
    except (OSError, ValueError):
        sys.exit(126)
