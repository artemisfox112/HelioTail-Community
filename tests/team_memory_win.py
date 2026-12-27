"""Opt-in Windows sampling for the Agent Teams QA harness.

Call sample(os.getpid()) from a dedicated runner every 0.4 seconds. Add the
elapsed time as 'ms' to each record and write one JSON object per line. If
Claude Desktop runs outside the runner tree, pass its known main PID as
desktop_pid. Keep the runner alive for the entire sampling period. No process
identifiers, paths, command lines or prompts are included in the output.
"""
import ctypes as c
from ctypes import wintypes as w
from functools import lru_cache


class Memory(c.Structure):
    _fields_ = [("size", w.DWORD), ("load", w.DWORD), ("total", c.c_uint64),
                ("free", c.c_uint64), ("rest", c.c_uint64 * 5)]


class Process(c.Structure):
    _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD),
                ("heap", c.c_size_t), ("module", w.DWORD), ("threads", w.DWORD),
                ("parent", w.DWORD), ("priority", w.LONG), ("flags", w.DWORD),
                ("name", w.WCHAR * 260)]


class Counters(c.Structure):
    # PROCESS_MEMORY_COUNTERS_EX2. PrivateUsage measures commit, not resident RAM.
    _fields_ = [("size", w.DWORD), ("faults", w.DWORD), ("peak", c.c_size_t),
                ("working", c.c_size_t), ("quotas", c.c_size_t * 6),
                ("commit", c.c_size_t), ("resident", c.c_size_t), ("shared", c.c_uint64)]


@lru_cache(maxsize=1)
def _api():
    k = c.WinDLL("kernel32", use_last_error=True)
    for name, args, result in [
        ("CreateToolhelp32Snapshot", (w.DWORD, w.DWORD), w.HANDLE),
        ("Process32FirstW", (w.HANDLE, c.POINTER(Process)), w.BOOL),
        ("Process32NextW", (w.HANDLE, c.POINTER(Process)), w.BOOL),
        ("CloseHandle", (w.HANDLE,), w.BOOL),
        ("OpenProcess", (w.DWORD, w.BOOL, w.DWORD), w.HANDLE),
        ("K32GetProcessMemoryInfo", (w.HANDLE, c.POINTER(Counters), w.DWORD), w.BOOL),
        ("GlobalMemoryStatusEx", (c.POINTER(Memory),), w.BOOL),
    ]:
        call = getattr(k, name)
        call.argtypes = args
        call.restype = result
    return k


def _processes(k):
    snap = k.CreateToolhelp32Snapshot(2, 0)  # TH32CS_SNAPPROCESS
    if snap == c.c_void_p(-1).value:
        raise c.WinError(c.get_last_error())
    rows = {}
    try:
        p = Process()
        p.size = c.sizeof(p)
        more = k.Process32FirstW(snap, c.byref(p))
        while more:
            rows[p.pid] = (p.parent, p.name.lower())
            more = k.Process32NextW(snap, c.byref(p))
        if c.get_last_error() != 18:  # ERROR_NO_MORE_FILES
            raise c.WinError(c.get_last_error())
    finally:
        k.CloseHandle(snap)
    return rows


def _group(pid, rows, runner_pid, desktop_pid):
    original = pid
    seen = set()
    group = "runner"
    while pid in rows and pid not in seen:
        if pid == runner_pid:
            return group
        parent, name = rows[pid]
        if name == "claude.exe":
            group = "client" if rows[original][1] == "claude.exe" else "helpers"
            if pid == desktop_pid:
                return group
        elif name == "codex.exe":
            group = "codex"
        elif name == "agy.exe":
            group = "gemini"
        seen.add(pid)
        pid = parent
    return None


def sample(runner_pid, desktop_pid=None):
    """Use a private working set counter. Flag partial samples if processes exit."""
    k = _api()
    rows = _processes(k)
    if not runner_pid or runner_pid not in rows:
        raise ProcessLookupError("Runner exited")
    if desktop_pid is not None and rows.get(desktop_pid, (0, ""))[1] != "claude.exe":
        raise ProcessLookupError("Claude Desktop exited")
    groups = {}
    miss = 0
    for pid in rows:
        group = _group(pid, rows, runner_pid, desktop_pid)
        if not group:
            continue
        handle = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            miss += 1
            continue
        try:
            v = Counters()
            v.size = c.sizeof(v)
            v.resident = c.c_size_t(-1).value
            if (not k.K32GetProcessMemoryInfo(handle, c.byref(v), v.size)
                    or v.resident > v.working):
                miss += 1
            else:
                groups[group] = groups.get(group, 0) + v.resident
        finally:
            k.CloseHandle(handle)
    memory = Memory()
    memory.size = c.sizeof(memory)
    if not k.GlobalMemoryStatusEx(c.byref(memory)):
        raise c.WinError(c.get_last_error())
    return dict(free=memory.free, groups=groups, miss=miss)
