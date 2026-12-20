"""Native ConPTY laboratory fixture. Not a remote tool or installable release."""
import ctypes as c
from ctypes import wintypes as w
import os
import subprocess
import sys
import threading
import time

CAP=512*1024
K=c.WinDLL("kernel32",use_last_error=True)
H=w.HANDLE
P=c.c_void_p
D=w.DWORD
S=c.c_size_t
B=w.BOOL
def api(name,restype,*args):
    f=getattr(K,name);f.restype=restype;f.argtypes=args
    return f
class Coord(c.Structure):
    _fields_=[("x",c.c_short),("y",c.c_short)]
class Startup(c.Structure):
    _fields_=[("cb",D),("reserved",w.LPWSTR),("desktop",w.LPWSTR),("title",w.LPWSTR),
              ("x",D),("y",D),("xsize",D),("ysize",D),("xc",D),("yc",D),("fill",D),("flags",D),
              ("show",w.WORD),("reserved2size",w.WORD),("reserved2",P),("stdin",H),("stdout",H),("stderr",H)]
class StartupEx(c.Structure):
    _fields_=[("startup",Startup),("attrs",P)]
class Process(c.Structure):
    _fields_=[("process",H),("thread",H),("pid",D),("tid",D)]
class Limits(c.Structure):
    _fields_=[("processTime",c.c_longlong),("jobTime",c.c_longlong),("flags",D),
              ("min",S),("max",S),("count",D),("affinity",S),("priority",D),
              ("scheduling",D),("io",c.c_ulonglong*6),("memory",S*4)]
pipe=api("CreatePipe",B,c.POINTER(H),c.POINTER(H),P,D)
close=api("CloseHandle",B,H)
create=api("CreatePseudoConsole",c.c_long,Coord,H,H,D,c.POINTER(H))
resize=api("ResizePseudoConsole",c.c_long,H,Coord)
close_pty=api("ClosePseudoConsole",None,H)
init=api("InitializeProcThreadAttributeList",B,P,D,D,c.POINTER(S))
update=api("UpdateProcThreadAttribute",B,P,D,S,P,S,P,c.POINTER(S))
delete=api("DeleteProcThreadAttributeList",None,P)
launch=api("CreateProcessW",B,w.LPCWSTR,w.LPWSTR,P,P,B,D,P,w.LPCWSTR,c.POINTER(StartupEx),c.POINTER(Process))
newjob=api("CreateJobObjectW",H,P,w.LPCWSTR)
setjob=api("SetInformationJobObject",B,H,c.c_int,P,D)
assign=api("AssignProcessToJobObject",B,H,H)
resume=api("ResumeThread",D,H)
terminate=api("TerminateJobObject",B,H,w.UINT)
kill=api("TerminateProcess",B,H,w.UINT)
wait=api("WaitForSingleObject",D,H,D)
exitcode=api("GetExitCodeProcess",B,H,c.POINTER(D))
read=api("ReadFile",B,H,P,D,c.POINTER(D),P)
write=api("WriteFile",B,H,P,D,c.POINTER(D),P)

def check(ok):
    if not ok:raise c.WinError(c.get_last_error())
def hr(value):
    if value:raise OSError("ConPTY HRESULT 0x%08x"%(value&0xffffffff))
def dimensions(cols,rows):
    if type(cols) is not int or type(rows) is not int or not 20<=cols<=240 or not 5<=rows<=100:
        raise ValueError("BAD_DIMENSIONS")
    return Coord(cols,rows)

class Fixture:
    """Fixed local Python test program, bounded output. No arbitrary MCP command path."""
    def __init__(self,script,cwd,cols=80,rows=24,kind='python',*,command=None):
        size=dimensions(cols,rows)
        if kind=="command":
            from pty_launch import native
            application,command_line=native(command)
        elif command is not None:raise ValueError("BAD_FIXTURE_KIND")
        self.lock=threading.Condition()
        self.output=bytearray()
        self.dropped=0
        self.reader_error=None
        self.done=False
        self.code=None
        self.reader=None
        self.pty=H()
        self.ir,self.iw,self.orr,self.ow=H(),H(),H(),H()
        self.pi=Process()
        self.job=None
        self.assigned=False
        self.attrs=None
        try:
            check(pipe(c.byref(self.ir),c.byref(self.iw),None,0))
            check(pipe(c.byref(self.orr),c.byref(self.ow),None,0))
            hr(create(size,self.ir,self.ow,0,c.byref(self.pty)))
            count=S()
            init(None,1,0,c.byref(count))
            if not count.value:raise c.WinError(c.get_last_error())
            buf=c.create_string_buffer(count.value)
            check(init(buf,1,0,c.byref(count)))
            self.attrs=buf
            check(update(buf,0,0x00020016,self.pty,c.sizeof(H),None,None))
            self.job=newjob(None,None);check(self.job)
            lim=Limits();lim.flags=0x2000
            check(setjob(self.job,9,c.byref(lim),c.sizeof(lim)))
            si=StartupEx();si.startup.cb=c.sizeof(si);si.attrs=c.cast(buf,P)
            si.startup.flags=0x100 # Explicit null standard handles: let ConPTY supply them.
            if kind=="python":
                argv=[sys.executable,"-I","-S","-u","-c",script]
            elif kind=="cmd":
                argv=[os.path.join(os.environ["SystemRoot"],"System32","cmd.exe"),"/d","/q","/k"]
            elif kind=="powershell":
                argv=[os.path.join(os.environ["SystemRoot"],"System32","WindowsPowerShell","v1.0","powershell.exe"),"-NoLogo","-NoProfile","-Command","[Console]::WriteLine('PS_READY'); $line=[Console]::ReadLine(); [Console]::WriteLine('PS_ECHO:'+$line); exit 7"]
            elif kind!="command":raise ValueError("BAD_FIXTURE_KIND")
            if kind!="command":application,command_line=argv[0],subprocess.list2cmdline(argv)
            env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","TEMP","TMP","PATH","USERPROFILE","LOCALAPPDATA","APPDATA",
                 "PROGRAMFILES","PROGRAMFILES(X86)","PROGRAMW6432","PROGRAMDATA","SYSTEMDRIVE","COMSPEC","PATHEXT","USERNAME","HOMEDRIVE","HOMEPATH")}
            block=c.create_unicode_buffer("\0".join(k+"="+v for k,v in sorted(env.items(),key=lambda x:x[0].upper()))+"\0\0")
            check(launch(application,c.create_unicode_buffer(command_line),None,None,False,
                         0x00080000|0x4|0x400,c.cast(block,P),str(cwd),c.byref(si),c.byref(self.pi)))
            check(assign(self.job,self.pi.process));self.assigned=True
            self.close_handle("ir");self.close_handle("ow")
            self.reader=threading.Thread(target=self.drain,daemon=True);self.reader.start()
            if resume(self.pi.thread)==0xffffffff:raise c.WinError(c.get_last_error())
            self.close_process_thread()
        except BaseException:
            self.finish(force=True)
            raise
        finally:
            if self.attrs is not None:delete(self.attrs);self.attrs=None

    def close_handle(self,name):
        h=getattr(self,name)
        if h:close(h);setattr(self,name,H())
    def close_process_thread(self):
        if self.pi.thread:close(self.pi.thread);self.pi.thread=None
    def drain(self):
        buf=c.create_string_buffer(8192);n=D()
        while read(self.orr,buf,len(buf),c.byref(n),None) and n.value:
            with self.lock:
                self.output.extend(buf.raw[:n.value])
                extra=max(0,len(self.output)-CAP)
                if extra:del self.output[:extra];self.dropped+=extra
                self.lock.notify_all()
        err=c.get_last_error()
        with self.lock:
            if err not in (0,109,232):self.reader_error=err
            self.lock.notify_all()
    def expect(self,token,seconds=5):
        with self.lock:
            ok=self.lock.wait_for(lambda:token in self.output,timeout=seconds)
            if not ok:raise AssertionError("missing fixture marker: "+repr(token)+"; tail="+repr(bytes(self.output[-500:])))
            return bytes(self.output)
    def send(self,data):
        if not isinstance(data,bytes) or len(data)>4096:raise ValueError("INPUT_LIMIT")
        n=D();check(write(self.iw,data,len(data),c.byref(n),None))
        if n.value!=len(data):raise OSError("short write")
    def resize(self,cols,rows):
        hr(resize(self.pty,dimensions(cols,rows)))
    def finish(self,force=False):
        if self.done:return self.code
        if self.pi.process:
            if force:
                if self.assigned:check(terminate(self.job,130))
                else:check(kill(self.pi.process,130))
            if wait(self.pi.process,5000)!=0:raise RuntimeError("PROCESS_NOT_TERMINAL")
            code=D();check(exitcode(self.pi.process,c.byref(code)));self.code=code.value
        # Closing the Job first also stops any remaining descendants.
        if self.job:close(self.job);self.job=None
        self.close_process_thread()
        self.close_handle("ir");self.close_handle("ow");self.close_handle("iw")
        if self.pty:
            # Keep draining during ClosePseudoConsole on pre-24H2 Windows.
            if self.reader is None:self.close_handle("orr")
            close_pty(self.pty);self.pty=H()
        if self.reader:
            self.reader.join(5)
            if self.reader.is_alive():raise RuntimeError("DRAIN_NOT_TERMINAL")
            self.reader=None
        self.close_handle("orr")
        if self.pi.process:close(self.pi.process);self.pi.process=None
        self.done=True
        return self.code
