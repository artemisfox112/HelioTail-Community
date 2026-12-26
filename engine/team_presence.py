"""Best-effort presence of a local desktop-role MCP server. Never an access check."""
from functools import lru_cache
import hashlib
import os
from pathlib import Path


@lru_cache(maxsize=1)
def _kernel():
    if os.name!="nt":
        return None
    import ctypes
    from ctypes import wintypes as w
    api=ctypes.WinDLL("kernel32",use_last_error=True)
    api.CreateEventW.argtypes=[w.LPVOID,w.BOOL,w.BOOL,w.LPCWSTR]
    api.CreateEventW.restype=w.HANDLE
    api.OpenEventW.argtypes=[w.DWORD,w.BOOL,w.LPCWSTR]
    api.OpenEventW.restype=w.HANDLE
    api.CloseHandle.argtypes=[w.HANDLE]
    api.CloseHandle.restype=w.BOOL
    return api


def _name(q):
    # A queue identity includes the original directory's device and file ID.
    # Include the installation so another checkout cannot report as this one.
    db=os.path.normcase(os.path.abspath(q.db))
    engine=os.path.normcase(str(Path(__file__).resolve().parent))
    key="\0".join((q.root,db,engine)).encode("utf-8")
    return "Local\\HelioTail.Desktop."+hashlib.sha256(key).hexdigest()


def _event(q,create):
    try:
        api=_kernel()
        if api is None or q.identity()!=q.root:
            return None
        if create:
            # Each server holds its own non-inheritable handle. The last close
            # (including process termination) destroys the shared named object.
            return api.CreateEventW(None,True,True,_name(q)) or None
        return api.OpenEventW(0x00100000,False,_name(q)) or None  # SYNCHRONIZE
    except Exception:
        # A missing signal must not interrupt initialization or the owner UI.
        return None


def advertise(q):
    return _event(q,True)


def release(handle):
    if handle is not None:
        try:
            _kernel().CloseHandle(handle)
        except Exception:
            pass


def connected(q):
    handle=_event(q,False)
    release(handle)
    return handle is not None
