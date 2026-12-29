"""Bounded ephemeral terminal output. No persistent history or project files."""
import tempfile
import threading
import weakref
from contextlib import contextmanager
from contextvars import ContextVar

_adaptive=ContextVar("adaptive_capture",default=False)

@contextmanager
def combined_capture():
    token=_adaptive.set(True)
    try:yield
    finally:_adaptive.reset(token)


MIB = 1024 * 1024
DISK_CAP = 200 * MIB
SESSION_CAP = 8 * MIB
RAM_CAP = 512 * 1024
RAM_TOTAL_CAP = 32 * MIB
_gate = threading.Lock()
_reserved = 0
_ram_reserved = 0
_disk_enabled = False

def configure_disk(enabled):
    global _disk_enabled
    if type(enabled) is not bool:raise ValueError("STORAGE_PREFERENCE")
    with _gate:_disk_enabled=enabled

def disk_enabled():
    with _gate:return _disk_enabled

def reservation_bytes():
    with _gate:return _reserved



def ram_reservation_bytes():
    with _gate:return _ram_reserved

def _release_ram(capacity):
    global _ram_reserved
    with _gate:_ram_reserved-=capacity

def _release(file, capacity):
    global _reserved
    try:
        file.close()
    finally:
        with _gate:
            _reserved -= capacity


class OutputRing:
    """Absolute byte cursors; oldest bytes expire only at the retained limit."""
    def __init__(self, disk=True, capture=True, *, half=False):
        global _reserved
        self.tail_state = None
        self.end = 0
        self.begin = 0
        self.capacity = 0
        self.memory = bytearray()
        self.file = None
        self.cleanup = None
        self.ram_cleanup = None
        self.storage_error = False
        self.expired = False
        self.extra=[]
        self.growable=_adaptive.get() and not half and not disk
        self.ram_limit=RAM_CAP//2 if half else RAM_CAP
        disk_limit=SESSION_CAP//2 if half else SESSION_CAP
        if not capture:return
        if disk:
            with _gate:
                available = _reserved + disk_limit <= DISK_CAP
                if available:_reserved += disk_limit
            if available:
                try:
                    self.file = tempfile.TemporaryFile(mode="w+b", buffering=0)
                except OSError:
                    with _gate:_reserved -= disk_limit
                    self.storage_error = True
                else:
                    self.capacity = disk_limit
                    self.cleanup = weakref.finalize(self, _release, self.file, disk_limit)
                    return
        self._reserve_ram()

    def _reserve_ram(self):
        global _ram_reserved
        with _gate:
            capacity = min(self.ram_limit, max(0,RAM_TOTAL_CAP-_ram_reserved))
            _ram_reserved += capacity
        self.capacity = capacity
        if capacity:self.ram_cleanup = weakref.finalize(self,_release_ram,capacity)

    def _grow(self,needed):
        # Extend only for high-volume combined jobs. Reserve headroom for
        # short commands. The first allocation and each increment have
        # separate finalizers, even if a session gets garbage collected.
        global _ram_reserved
        if not self.growable or not self.capacity or self.capacity>=4*MIB:return
        target=min(4*MIB,((needed+RAM_CAP-1)//RAM_CAP)*RAM_CAP)
        with _gate:
            amount=min(target-self.capacity,RAM_TOTAL_CAP-8*MIB-_ram_reserved)
            if amount<=0:return
            _ram_reserved+=amount
        self.extra.append(weakref.finalize(self,_release_ram,amount))
        self.capacity+=amount

    @property
    def retained(self):
        return self.end - self.begin

    def close(self):
        self.tail_state = None
        if self.cleanup is not None:
            self.cleanup()
        self.file = None
        if self.ram_cleanup is not None:self.ram_cleanup()
        for release in self.extra:release()
        self.extra.clear()
        self.growable=False

    def discard(self):
        self.close()
        self.memory.clear()
        self.begin = self.end
        self.capacity = 0
        self.expired = True

    def append(self, data):
        if self.expired:raise ValueError("OUTPUT_EXPIRED")
        if not data:
            return
        if self.tail_state is not None and self.retained+len(data)>self.capacity:
            # Drop parsed history before an eviction (also safe on RAM growth).
            self.tail_state=None
        if self.file is not None:
            try:
                tail = data[-self.capacity:]
                offset = (self.end + len(data) - len(tail)) % self.capacity
                first = min(len(tail), self.capacity - offset)
                self.file.seek(offset)
                if self.file.write(tail[:first]) != first:
                    raise OSError("short spool write")
                if first < len(tail):
                    self.file.seek(0)
                    if self.file.write(tail[first:]) != len(tail)-first:
                        raise OSError("short spool write")
                self.end += len(data)
                self.begin = max(self.begin, self.end - self.capacity)
                return
            except OSError:
                # Partial overwrite makes the prior disk range uncertain.
                # Explicitly discard that range, continue draining the pipe.
                self.close()
                self.storage_error = True
                self._reserve_ram()
                self.begin = self.end
        if not self.capacity:
            self.end += len(data)
            self.begin = self.end
            return
        needed=len(self.memory)+len(data)
        if needed>self.capacity:self._grow(needed)
        self.memory.extend(data)
        self.end += len(data)
        drop = max(0, len(self.memory) - self.capacity)
        del self.memory[:drop]
        self.begin += drop

    def read(self, start, count):
        if not self.begin <= start <= self.end:
            raise ValueError("BAD_CURSOR")
        count = min(count, self.end-start)
        if self.file is None:
            return bytes(self.memory[start-self.begin:start-self.begin+count])
        offset = start % self.capacity
        first = min(count, self.capacity-offset)
        self.file.seek(offset)
        data = self.file.read(first)
        if first < count:
            self.file.seek(0)
            data += self.file.read(count-first)
        if len(data) != count:
            raise OSError("short spool read")
        return data
