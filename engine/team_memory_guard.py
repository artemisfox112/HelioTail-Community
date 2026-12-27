"""Sample available physical memory at dispatch boundaries, without a polling thread."""
import ctypes as c
from functools import lru_cache
import os
import time

from team_clients import ProviderError
import team_load


class _Memory(c.Structure):
    # MEMORYSTATUSEX. Only ullAvailPhys is used for scheduling.
    _fields_ = [("length", c.c_uint32), ("load", c.c_uint32),
                ("total", c.c_uint64), ("available", c.c_uint64),
                ("remaining", c.c_uint64 * 5)]


@lru_cache(maxsize=1)
def _reader():
    fn = c.WinDLL("kernel32").GlobalMemoryStatusEx
    fn.argtypes = [c.POINTER(_Memory)]
    fn.restype = c.c_int
    return fn


def available_mib():
    """Return None when the OS cannot provide a reliable physical RAM reading."""
    if os.name != "nt":
        return None
    data = _Memory()
    data.length = c.sizeof(data)
    try:
        if _reader()(c.byref(data)) and data.total and data.available <= data.total:
            return data.available // (1024 * 1024)
    except (AttributeError, OSError):
        pass
    return None


def plan(available_mib, requested):
    """Keep the approved upper bound. Each new worker requires 768 MiB of headroom."""
    if type(requested) is not int or requested < 1:
        raise ValueError("BAD_PARALLEL")
    if available_mib is not None and (type(available_mib) is not int or available_mib < 0):
        raise ValueError("BAD_MEMORY_READING")
    requested = min(requested, 3)
    workers = requested if available_mib is None else min(requested, available_mib // 768)
    return dict(available_mib=available_mib, requested=requested, workers=workers,
                limited=workers < requested)


def _severity(requested, workers):
    # A complete pause takes precedence over any reduction in parallelism.
    return workers == 0, requested - workers, requested


def check(run, requested=1, *, cold_desktop=False):
    """Record the current decision and the strongest reduction across checkpoints."""
    with run.queue.transaction() as job:
        if (not run.key or run.cancel.is_set() or job.get("job") != run.job
                or job.get("runner") != run.key or job.get("state") not in ("writer", "reviewer")
                or time.time() >= min(job["watch_until"], job["deadline"])):
            raise InterruptedError()
        free = available_mib()
        decision = plan(free, requested)
        # Restrict only the next group. RAM and CPU decisions are recorded
        # separately so pressure cannot be mistaken for a low-memory pause.
        workers = decision["workers"]
        cpu, active = team_load.pressure(run)
        prior = job.get("cpu_guard", {})
        if active and workers > 1:
            workers = 1
            job["cpu_guard"] = dict(cpu=cpu, active=True, workers=workers,
                                    requested=decision["requested"],
                                    reductions=prior.get("reductions", 0) + 1)
        elif prior.get("active") and not active:
            job["cpu_guard"] = dict(prior, cpu=cpu, active=False)
        if free is None:
            return workers
        if cold_desktop:
            # An additional ~800 MiB can be required to start Claude Desktop.
            decision["cold_desktop"] = True
            if free < 1536:
                decision.update(workers=0, limited=True)
        previous = job.get("memory", {})
        decision["min_available_mib"] = min(free, previous.get("min_available_mib", free))
        if decision["limited"] or "peak_workers" in previous:
            peak = (previous.get("peak_requested", 1), previous.get("peak_workers", 1))
            current = (decision["requested"], decision["workers"])
            decision["peak_requested"], decision["peak_workers"] = max(
                peak, current, key=lambda pair: _severity(*pair))
        # Ignore small upward fluctuations between identical decisions. Never
        # extend a watchdog just because a memory reading was taken.
        if (not previous or previous.get("cold_desktop", False) != cold_desktop
                or abs(previous["available_mib"] - free) >= 64
                or any(previous.get(k) != v for k, v in decision.items() if k != "available_mib")):
            job["memory"] = decision
    # Commit the reason before the standard runner records its pause.
    if not decision["workers"]:
        raise ProviderError("LOW_MEMORY")
    return workers
