"""Owner-enabled input lease. No hooks, blocking or recording key contents."""
import ctypes as C
from ctypes import wintypes as W
import threading
import time
from native_tray import U,sig,create,destroy,default

class Device(C.Structure):
    _fields_=[("page",W.WORD),("usage",W.WORD),("flags",W.DWORD),("target",W.HWND)]
class Header(C.Structure):
    _fields_=[("kind",W.DWORD),("size",W.DWORD),("device",W.HANDLE),("param",W.WPARAM)]
class Packet(C.Structure):
    _fields_=[("header",Header),("flags",W.WORD),("buttons",W.DWORD),("raw",W.DWORD),
              ("dx",W.LONG),("dy",W.LONG),("extra",W.DWORD)]

register_devices=sig(U,"RegisterRawInputDevices",W.BOOL,C.POINTER(Device),W.UINT,W.UINT)
read_raw=sig(U,"GetRawInputData",W.UINT,W.HANDLE,W.UINT,W.LPVOID,C.POINTER(W.UINT),W.UINT)
peek=sig(U,"PeekMessageW",W.BOOL,C.POINTER(W.MSG),W.HWND,W.UINT,W.UINT,W.UINT)
wait_messages=sig(U,"MsgWaitForMultipleObjectsEx",W.DWORD,W.DWORD,W.LPVOID,W.DWORD,W.DWORD,W.DWORD)
exclusive=threading.Lock()

def listen(hwnd):
    flags=0x100 if hwnd else 1  # INPUTSINK or REMOVE. Never suppress normal events.
    devices=(Device*2)(Device(1,2,flags,hwnd),Device(1,6,flags,hwnd))
    if not register_devices(devices,2,C.sizeof(Device)):raise ValueError("INPUT_MONITOR_UNAVAILABLE")

def event_kind(handle):
    from desktop_tools import INPUT_MARK
    # For keyboards request only RID_HEADER. Neither scan codes nor text are read.
    h=Header()
    n=W.UINT(C.sizeof(h))
    if read_raw(handle,0x10000005,C.byref(h),C.byref(n),C.sizeof(h))!=C.sizeof(h):
        return "unknown"
    if h.kind==1:
        # Never inspect physical keystrokes, only identify marked messages.
        extra=sig(U,"GetMessageExtraInfo",C.c_ssize_t)()
        return "agent" if extra==INPUT_MARK else "key"
    if h.kind!=0:return "unknown"
    packet=Packet()
    n=W.UINT(C.sizeof(packet))
    if read_raw(handle,0x10000003,C.byref(packet),C.byref(n),C.sizeof(h))!=C.sizeof(packet):
        return "unknown"
    if packet.extra==INPUT_MARK:return "agent"
    buttons=packet.buttons&0xffff
    if buttons&1:return "left_down"
    if buttons&2:return "left_up"
    if buttons:return "button_or_wheel"
    return "move" if packet.dx or packet.dy or packet.flags&1 else "stationary"

class Guard:
    def __init__(self,hwnd,allowed,limit=3,clock=time.monotonic):
        self.hwnd=hwnd
        self.allowed=allowed
        self.limit=limit
        self.clock=clock
        self.frames=self.baseline=None
        self.live_ready=False
        self.native=False
        self.paused=False
        self.panel=None
        self.panel_hwnd=None
        self.panel_down=False
        self.app="Windows"
        self.task="Starting"
        self.engine=""
        self.last_size=None
        self.last_action=0.
        self.sample=None
        self.highlight=self.goal=self.ripple=None
        self.began=time.monotonic()
        self.full=False
        self.front=None
        self.until=clock()+300
        self.lock=threading.RLock()
        self.closed=threading.Event()
        self.ready=threading.Event()
        self.done=threading.Event()
        self.reason=""
        self.on_end=None
        self.active=False
        self.last=clock()
        self.started=None
        self.anchor=None
        self.expected=None
        self.travel=0
        self.changes=0
        self.dragging=False
        self.physical_left=False
        self.dpi=96
        self.pulse=self.last

    def drop_frames(self):
        if self.frames:self.frames.close()
        self.frames=self.baseline=None
    def stop(self,reason="CONTROL_STOPPED"):
        with self.lock:
            if not self.closed.is_set():
                self.reason=reason
                self.closed.set()
                self.drop_frames()
                if self.on_end:self.on_end(reason)

    def toggle_pause(self):
        with self.lock:
            if self.closed.is_set():return
            self.drop_frames()
            self.paused=not self.paused
            self.changes+=1
            self.started=self.anchor=None
            self.active=False
            self.last=self.clock()
            self.task="Pause" if self.paused else "Resume"
    def state(self):
        with self.lock:
            if self.closed.is_set():return "stopped"
            if self.paused:return "paused"
            if not self.active:return "waiting"
            if self.started is not None:return "settling"
            return "active"

    def observe(self,kind,point,child,on_panel=False):
        if kind in ("agent","stationary"):return
        with self.lock:
            now=self.clock()
            if kind=="left_down":self.physical_left=True
            if kind=="left_up":self.physical_left=False
            if self.paused and kind!="move" and not (on_panel and kind in ("left_down","left_up")):
                self.stop("LOCAL_TAKEOVER")
                return
            if self.dragging and on_panel:
                self.stop("LOCAL_TAKEOVER")
                return
            if on_panel and kind in ("left_down","left_up","move"):
                if kind=="left_down":self.panel_down=True
                if kind=="left_up":self.panel_down=False
                self.changes+=1
                self.last=now
                self.expected=point
                self.child=child
                self.started=now
                self.anchor=point
                self.travel=0
                return
            if kind=="left_up" and self.panel_down:
                self.panel_down=False
                self.stop("LOCAL_TAKEOVER")
                return
            if not self.active:
                self.last=now
                return
            self.changes+=1
            if kind!="move" or self.dragging:
                self.stop("LOCAL_TAKEOVER")
                return
            if self.started is None:
                self.started=now
                self.anchor=self.expected
            elif now-self.last>.30:
                # A series of separate nudges is not continuous motion.
                self.started=now
                self.anchor=point
                self.travel=0
            self.last=now
            x,y=self.anchor
            self.travel=max(self.travel,((x-point[0])**2+(y-point[1])**2)**.5*96/self.dpi)
            if now-self.started>=self.limit:self.stop("LOCAL_TAKEOVER")

    def tick(self,focused,point,child):
        with self.lock:
            now=self.clock()
            self.pulse=now
            if (self.until is not None and now>=self.until) or not self.allowed():self.stop("CONTROL_EXPIRED")
            if self.closed.is_set():return
            if self.paused:return
            if not focused:
                if self.active:self.stop("WINDOW_NOT_FOREGROUND")
                self.last=now
                return
            if not self.active:
                if now-self.last>=.6 and not self.physical_left:
                    self.active=True
                    self.expected=point
                    self.child=child
                return
            if self.started is None:return
            if now-self.last<(.4 if self.travel<=8 else .8):return
            self.expected=point
            self.child=child
            self.started=self.anchor=None
            self.travel=0

    def check(self,*,wait=False):
        while True:
            with self.lock:
                if (self.until is not None and self.clock()>=self.until) or not self.allowed():self.stop("CONTROL_EXPIRED")
                if self.clock()-self.pulse>.5:
                    if self.clock()-self.pulse>3:self.stop("INPUT_MONITOR_UNAVAILABLE")
                    elif not self.closed.is_set():raise ValueError("LOCAL_INPUT_ACTIVE")
                if self.closed.is_set():raise ValueError(self.reason)
                if self.paused:raise ValueError("CONTROL_PAUSED")
                if self.panel_down:raise ValueError("LOCAL_INPUT_ACTIVE")
                if not self.active:raise ValueError("FOCUS_SELECTED_WINDOW")
                if self.started is None:return
                if not wait:raise ValueError("LOCAL_INPUT_ACTIVE")
            self.closed.wait(.016)

    def start(self):
        if not exclusive.acquire(False):raise ValueError("CONTROL_BUSY")
        try:threading.Thread(target=self._loop,name="LC-Window-Guard",daemon=True).start()
        except BaseException:
            exclusive.release()
            raise
        if not self.ready.wait(1) or self.closed.is_set():
            self.stop("INPUT_MONITOR_UNAVAILABLE")
            raise ValueError("INPUT_MONITOR_UNAVAILABLE")

    def _loop(self):
        from desktop_tools import physical_coordinates,foreground,cursor_pos,child_at,at_point,normal_desktop
        hwnd=None
        listening=False
        try:
            with physical_coordinates():
                hwnd=create(0,"STATIC","",0,0,0,0,0,W.HWND(-3),None,None,None)
                if not hwnd:raise ValueError("INPUT_MONITOR_UNAVAILABLE")
                listen(hwnd)
                listening=True
                self.dpi=sig(U,"GetDpiForWindow",W.UINT,W.HWND)(self.hwnd) or 96
                msg=W.MSG()
                self.native=True
                self.live_ready=True
                self.ready.set()
                while not self.closed.is_set():
                    for _ in range(128):
                        if not peek(C.byref(msg),hwnd,0,0,1):break
                        try:
                            if msg.message==0xff:
                                what=event_kind(msg.lParam)
                                point=cursor_pos()
                                from desktop_tools import ancestor
                                hit=at_point(W.POINT(*point))
                                panel=self.panel_hwnd
                                own=bool(panel and hit and ancestor(hit,2)==panel)
                                self.observe(what,point,hit if self.full else child_at(self.hwnd,point),own)
                        finally:default(hwnd,msg.message,msg.wParam,msg.lParam)
                        if self.closed.is_set():break
                    with self.lock:
                        point=cursor_pos()
                        if self.full:
                            if not normal_desktop():self.stop("DESKTOP_UNAVAILABLE")
                            front=foreground()
                            if self.front!=front:
                                self.front=front
                                self.changes+=1
                            hit=at_point(W.POINT(*point))
                            self.tick(True,point,hit)
                            if self.started is None:self.child=hit
                        else:self.tick(foreground()==self.hwnd,point,child_at(self.hwnd,point))
                    if wait_messages(0,None,12,0x04ff,4)==0xffffffff:raise OSError()
        except Exception:self.stop("INPUT_MONITOR_UNAVAILABLE")
        finally:
            try:
                if listening:listen(None)
            finally:
                if hwnd:destroy(hwnd)
                self.stop()
                exclusive.release()
                self.ready.set()
                self.done.set()
