"""Private, in-process measurements for the CLI sessions in Agent Teams.

No process names, prompts or PIDs are persisted. A single sampler runs while
there are local sessions. Tk only copies the latest sample under a short lock.
"""
from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
from functools import lru_cache
import os
from subprocess import Popen
import threading
import time


class _Process(c.Structure):
    _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD),
                ("heap", c.c_size_t), ("module", w.DWORD), ("threads", w.DWORD),
                ("parent", w.DWORD), ("priority", w.LONG), ("flags", w.DWORD),
                ("name", w.WCHAR * 260)]


class _Counters(c.Structure):
    # PROCESS_MEMORY_COUNTERS_EX2. PrivateUsage measures commit, not resident RAM.
    _fields_ = [("size", w.DWORD), ("faults", w.DWORD), ("peak", c.c_size_t),
                ("working", c.c_size_t), ("quotas", c.c_size_t * 6),
                ("commit", c.c_size_t), ("resident", c.c_size_t), ("shared", c.c_uint64)]


@lru_cache(maxsize=1)
def _api():
    k = c.WinDLL("kernel32", use_last_error=True)
    ptr = c.POINTER(c.c_uint64)
    for name, args, result in [
        ("GetSystemTimes", (ptr, ptr, ptr), w.BOOL),
        ("GetProcessTimes", (w.HANDLE, ptr, ptr, ptr, ptr), w.BOOL),
        ("CreateToolhelp32Snapshot", (w.DWORD, w.DWORD), w.HANDLE),
        ("Process32FirstW", (w.HANDLE, c.POINTER(_Process)), w.BOOL),
        ("Process32NextW", (w.HANDLE, c.POINTER(_Process)), w.BOOL),
        ("CloseHandle", (w.HANDLE,), w.BOOL),
        ("OpenProcess", (w.DWORD, w.BOOL, w.DWORD), w.HANDLE),
        ("K32GetProcessMemoryInfo", (w.HANDLE, c.POINTER(_Counters), w.DWORD), w.BOOL),
    ]:
        call = getattr(k, name)
        call.argtypes = args
        call.restype = result
    return k


def _clock(k):
    idle, kernel, user = c.c_uint64(), c.c_uint64(), c.c_uint64()
    if k.GetSystemTimes(c.byref(idle), c.byref(kernel), c.byref(user)):
        # Kernel includes idle time. Both counters sum across logical CPUs.
        return kernel.value + user.value, idle.value


def _children(k):
    snap = k.CreateToolhelp32Snapshot(2, 0)
    if snap == c.c_void_p(-1).value:
        return None
    children = {}
    try:
        entry = _Process()
        entry.size = c.sizeof(entry)
        more = k.Process32FirstW(snap, c.byref(entry))
        while more:
            children.setdefault(entry.parent, []).append(entry.pid)
            more = k.Process32NextW(snap, c.byref(entry))
        return children if c.get_last_error() == 18 else None
    finally:
        k.CloseHandle(snap)


def _read(k, handle):
    born, exit_time, kernel, user = [c.c_uint64() for _ in range(4)]
    if not k.GetProcessTimes(handle, c.byref(born), c.byref(exit_time),
                             c.byref(kernel), c.byref(user)) or exit_time.value:
        return None
    counter = _Counters()
    counter.size = c.sizeof(counter)
    counter.resident = c.c_size_t(-1).value
    if (k.K32GetProcessMemoryInfo(handle, c.byref(counter), counter.size)
            and counter.resident <= counter.working):
        resident = counter.resident
    else:
        resident = None
    return born.value, kernel.value + user.value, resident


def _tree(k, proc, children, cutoff):
    # Root identity comes from the actual Popen handle. A descendant must
    # postdate its live parent but predate enumeration to exclude recycled PIDs.
    if children is None:
        return None
    root = _read(k, proc._handle)
    if root is None:
        return None
    nodes = {proc.pid: root}
    todo = [proc.pid]
    while todo:
        pid = todo.pop()
        for child in children.get(pid, ()):
            if child in nodes:
                continue
            handle = k.OpenProcess(0x1000, False, child)  # QUERY_LIMITED_INFORMATION
            if not handle:
                return None  # avoid reporting a misleading partial total
            try:
                row = _read(k, handle)
            finally:
                k.CloseHandle(handle)
            if row is None or row[0] > cutoff:
                return None
            if row[0] >= nodes[pid][0]:
                nodes[child] = row
                todo.append(child)
    return nodes


def _usage(nodes, previous, period):
    if not nodes:
        return None, None
    resident = [r[2] for r in nodes.values()]
    mib = None if None in resident else sum(resident) // (1024 * 1024)
    cpu = None
    if period and previous:
        # Don't count an old lifetime for a new PID, or subtract a departed
        # child's entire lifetime from this interval.
        used = sum(max(0, ticks - previous[pid][1])
                   for pid, (born, ticks, _) in nodes.items()
                   if pid in previous and previous[pid][0] == born)
        cpu = min(100, round(100 * used / period))
    return cpu, mib


class _Pressure:
    """Three high intervals to enter economy, two low intervals to leave."""
    def __init__(self):
        self.last = self.cpu = None
        self.high = self.low = 0
        self.active = False

    def observe(self, counters):
        before, self.last = self.last, counters
        if before and counters:
            total, idle = counters[0] - before[0], counters[1] - before[1]
            if total > 0 and 0 <= idle <= total:
                self.cpu = round(100 * (total - idle) / total)
                self.high = self.high + 1 if self.cpu >= 90 else 0
                self.low = self.low + 1 if self.cpu <= 70 else 0
                if self.high >= 3 or self.low >= 2:
                    self.active = self.high >= 3
                return total
        self.cpu = None
        self.high = self.low = 0
        self.active = False
        return None


_lock = threading.Lock()
_sessions = {}
_sampler = None
_system = (0, None, False)  # monotonic timestamp, percent, pressure


def _sample():
    global _sampler, _system
    pressure = _Pressure()
    previous = {}
    while True:
        with _lock:
            live = {idx: row["proc"] for idx, row in _sessions.items() if row["proc"] is not None}
            if not live:
                _system = (0, None, False)
                _sampler = None
                return
        try:
            k = _api()
            period = pressure.observe(_clock(k))
            # Windows FILETIME ticks since 1601.
            cutoff = time.time_ns() // 100 + 116444736000000000
            children = _children(k)
            current = {key: _tree(k, proc, children, cutoff) for key, proc in live.items()}
        except (OSError, ValueError, AttributeError, TypeError, c.ArgumentError):
            period = pressure.observe(None)
            current = {}
        with _lock:
            _system = (time.monotonic(), pressure.cpu, pressure.active)
            for idx in live.keys() & _sessions.keys():
                _sessions[idx]["values"] = _usage(current.get(idx), previous.get(idx), period)
        previous = current
        live.clear()
        time.sleep(1.0)


@contextmanager
def track(run, client, provider, role, path=""):
    """Register only for the lifetime of the client within this run."""
    global _sampler
    key = object()
    proc = getattr(client, "proc", None)
    if os.name != "nt" or not isinstance(proc, Popen):
        proc = None  # Desktop is an external MCP peer, not an owned process.
    with _lock:
        _sessions[key] = dict(job=run.job, runner=run.key, proc=proc, provider=provider,
                              role=role, path=path, start=time.monotonic(), values=(None, None))
        if proc is not None and _sampler is None:
            _sampler = threading.Thread(target=_sample, name="HelioTail-Load", daemon=True)
            try:
                _sampler.start()
            except RuntimeError:
                _sampler = None
    try:
        yield
    finally:
        with _lock:
            _sessions.pop(key, None)


def system_cpu():
    stamp, cpu, _ = _system
    return cpu if time.monotonic() - stamp <= 3 else None


def pressure(run):
    with _lock:
        stamp, cpu, active = _system
        if time.monotonic() - stamp <= 3 and any(
                row["job"] == run.job and row["runner"] == run.key for row in _sessions.values()):
            return cpu, active
    return None, False


def snapshot(job):
    """No OS calls on the UI thread, no handles or identifiers in the response."""
    if not job.get("runner") or job.get("state") not in ("writer", "reviewer"):
        return []
    with _lock:
        now = time.monotonic()
        result = []
        for row in _sessions.values():
            if row["job"] != job["job"] or row["runner"] != job["runner"]:
                continue
            cpu, mib = row["values"] if now - _system[0] <= 3 else (None, None)
            result.append(dict(provider=row["provider"], role=row["role"], path=row["path"],
                               elapsed=int(now - row["start"]), cpu=cpu, mib=mib,
                               system_cpu=system_cpu()))
        return result
