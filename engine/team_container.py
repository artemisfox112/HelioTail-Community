"""One disposable, capability-free Windows AppContainer per test pass."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import ExitStack, contextmanager
import msvcrt
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import time

from winhost import Limits

kernel=c.WinDLL("kernel32",use_last_error=True)
security=c.WinDLL("advapi32",use_last_error=True)
userenv=c.WinDLL("userenv",use_last_error=True)
HANDLE=w.HANDLE
PTR=c.c_void_p
SIZE=c.c_size_t


def api(library,name,ret,*args):
    method=getattr(library,name)
    method.restype=ret
    method.argtypes=args
    return method


def require(result):
    if not result:
        raise c.WinError(c.get_last_error())
    return result


class Capabilities(c.Structure):
    _fields_=[("sid",PTR),("capabilities",PTR),("count",w.DWORD),("reserved",w.DWORD)]


class Startup(c.Structure):
    _fields_=[("size",w.DWORD),("reserved",PTR),("desktop",PTR),("title",PTR),
              ("geometry",w.DWORD*7),("flags",w.DWORD),("show",w.WORD),("reserved2",w.WORD),
              ("reserved3",PTR),("stdin",HANDLE),("stdout",HANDLE),("stderr",HANDLE),
              ("attrs",PTR)]


class Process(c.Structure):
    _fields_=[("process",HANDLE),("thread",HANDLE),("pid",w.DWORD),("tid",w.DWORD)]


close=api(kernel,"CloseHandle",w.BOOL,HANDLE)
create_job=api(kernel,"CreateJobObjectW",HANDLE,PTR,PTR)
set_job=api(kernel,"SetInformationJobObject",w.BOOL,HANDLE,c.c_int,PTR,w.DWORD)
initialize=api(kernel,"InitializeProcThreadAttributeList",w.BOOL,PTR,w.DWORD,w.DWORD,PTR)
attribute=api(kernel,"UpdateProcThreadAttribute",w.BOOL,PTR,w.DWORD,SIZE,PTR,SIZE,PTR,PTR)
create=api(kernel,"CreateProcessW",w.BOOL,w.LPCWSTR,w.LPWSTR,PTR,PTR,w.BOOL,w.DWORD,
           PTR,w.LPCWSTR,PTR,PTR)
wait=api(kernel,"WaitForSingleObject",w.DWORD,HANDLE,w.DWORD)


def _cleanup_folder(folder):
    # A terminated process can release its image after the process handle
    # signals. Retry only removal of the private directory, never test code.
    for delay in (.05,.15,.4,1):
        try:
            folder.cleanup()
            return
        except OSError as exc:
            if exc.winerror not in (5,32,33,145):
                raise
            time.sleep(delay)
    folder.cleanup()


@contextmanager
def container():
    # A separate disposable profile. Never grant access to the project or installed runtime.
    sid=PTR()
    name="HelioTail.Check."+secrets.token_hex(16)
    profile=api(userenv,"CreateAppContainerProfile",c.c_long,w.LPCWSTR,w.LPCWSTR,w.LPCWSTR,PTR,w.DWORD,PTR)
    remove=api(userenv,"DeleteAppContainerProfile",c.c_long,w.LPCWSTR)
    def cleanup():
        if remove(name)!=0:
            raise OSError("TEST_PROFILE_CLEANUP")
    if profile(name,name,name,None,0,c.byref(sid))!=0:
        raise OSError("TEST_CONTAINER_UNAVAILABLE")
    with ExitStack() as stack:
        stack.callback(cleanup)
        stack.callback(api(security,"FreeSid",PTR,PTR),sid)
        label=w.LPWSTR()
        require(api(security,"ConvertSidToStringSidW",w.BOOL,PTR,PTR)(sid,c.byref(label)))
        stack.callback(api(kernel,"LocalFree",PTR,PTR),label)
        scratch=tempfile.TemporaryDirectory(prefix="ht-check-")
        stack.callback(_cleanup_folder,scratch)
        folder=Path(scratch.name).resolve()
        tool=Path(os.environ["SystemRoot"])/"System32"/"icacls.exe"
        subprocess.run([str(tool),str(folder),"/grant","*"+label.value+":(OI)(CI)(RX)"],
                       stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                       check=True,timeout=10,creationflags=subprocess.CREATE_NO_WINDOW)
        yield folder,sid


def verify_container(proc):
    token=HANDLE()
    require(api(security,"OpenProcessToken",w.BOOL,HANDLE,w.DWORD,PTR)(proc,8,c.byref(token)))
    try:
        flag=w.DWORD()
        size=w.DWORD()
        require(api(security,"GetTokenInformation",w.BOOL,HANDLE,c.c_int,PTR,w.DWORD,PTR)(
            token,29,c.byref(flag),c.sizeof(flag),c.byref(size)))
        if flag.value!=1:
            raise OSError("TEST_CONTAINER_REQUIRED")
    finally:
        close(token)


def profile_temp(sid):
    """Use only the disposable container profile for pytest temporary files."""
    label=w.LPWSTR()
    require(api(security,"ConvertSidToStringSidW",w.BOOL,PTR,PTR)(sid,c.byref(label)))
    try:
        folder=w.LPWSTR()
        get=api(userenv,"GetAppContainerFolderPath",c.c_long,w.LPCWSTR,PTR)
        if get(label,c.byref(folder))!=0:
            raise OSError("TEST_PROFILE_PATH")
        try:
            return str(Path(folder.value)/"Temp")
        finally:
            api(c.WinDLL("ole32"),"CoTaskMemFree",None,PTR)(folder)
    finally:
        api(kernel,"LocalFree",PTR,PTR)(label)


def launch(sid,argv,cwd,stop,timeout=30,*,use_temp=False):
    """No shell. Inherit just the result pipe and NUL, never the owner's handles."""
    with ExitStack() as stack:
        job=require(create_job(None,None))
        stack.callback(close,job)
        limits=Limits()
        limits.flags=0x2000|0x8|0x200  # kill on close, active process limit, job memory
        limits.count=1
        limits.memory[1]=256*1024*1024
        require(set_job(job,9,c.byref(limits),c.sizeof(limits)))
        read,write=HANDLE(),HANDLE()
        require(api(kernel,"CreatePipe",w.BOOL,PTR,PTR,PTR,w.DWORD)(
            c.byref(read),c.byref(write),None,65536))
        stack.callback(close,read)
        stack.callback(close,write)
        null=stack.enter_context(open(os.devnull,"r+b",buffering=0))
        null_handle=msvcrt.get_osfhandle(null.fileno())
        handles=(HANDLE*2)(null_handle,write.value)
        caps=Capabilities(sid,None,0,0)
        jobs=(HANDLE*1)(job)
        size=SIZE()
        initialize(None,3,0,c.byref(size))
        attrs=c.create_string_buffer(size.value)
        require(initialize(attrs,3,0,c.byref(size)))
        stack.callback(api(kernel,"DeleteProcThreadAttributeList",None,PTR),attrs)
        for key,value in ((0x20009,caps),(0x20002,handles),(0x2000D,jobs)):
            require(attribute(attrs,0,key,c.byref(value),c.sizeof(value),None,None))
        info=Startup()
        info.size=c.sizeof(info)
        info.flags=0x100
        info.stdin=info.stderr=null_handle
        info.stdout=write.value
        info.attrs=c.cast(attrs,PTR)
        proc=Process()
        cmd=c.create_unicode_buffer(subprocess.list2cmdline(argv))
        values={"LOCALAPPDATA":str(cwd),"SystemRoot":os.environ["SystemRoot"],"WINDIR":os.environ["SystemRoot"]}
        if use_temp:
            values["HT_TEST_TEMP"]=profile_temp(sid)
        env=c.create_unicode_buffer("".join(f"{key}={values[key]}\0" for key in sorted(values)))
        flags=subprocess.CREATE_NO_WINDOW|0x80000|0x400|4  # extended, unicode, suspended
        if stop.is_set():
            raise InterruptedError()
        try:
            for h in handles:
                os.set_handle_inheritable(h,True)
            require(create(str(argv[0]),cmd,None,None,True,flags,env,str(cwd),c.byref(info),c.byref(proc)))
        finally:
            for h in handles:
                os.set_handle_inheritable(h,False)
        stack.callback(close,proc.thread)
        stack.callback(close,proc.process)
        try:
            verify_container(proc.process)
            if api(kernel,"ResumeThread",w.DWORD,HANDLE)(proc.thread)!=1:
                raise OSError("TEST_START_FAILED")
            end=time.monotonic()+timeout
            while True:
                result=wait(proc.process,60)
                if result==0:
                    break
                if result!=258:
                    raise c.WinError(c.get_last_error())
                if stop.is_set():
                    raise InterruptedError()
                if time.monotonic()>=end:
                    raise TimeoutError("TEST_TIMEOUT")
            code=w.DWORD()
            require(api(kernel,"GetExitCodeProcess",w.BOOL,HANDLE,PTR)(proc.process,c.byref(code)))
            available=w.DWORD()
            require(api(kernel,"PeekNamedPipe",w.BOOL,HANDLE,PTR,w.DWORD,PTR,PTR,PTR)(
                read,None,0,None,c.byref(available),None))
            if not 0<available.value<=16384 or code.value:
                raise OSError("TEST_EXECUTION_FAILED",code.value)
            data=c.create_string_buffer(available.value)
            count=w.DWORD()
            require(api(kernel,"ReadFile",w.BOOL,HANDLE,PTR,w.DWORD,PTR,PTR)(
                read,data,available.value,c.byref(count),None))
            return data.raw[:count.value].decode("utf8")
        finally:
            if wait(proc.process,0)!=0:
                api(kernel,"TerminateJobObject",w.BOOL,HANDLE,w.UINT)(job,1)
                wait(proc.process,3000)
