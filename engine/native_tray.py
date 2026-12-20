"""Small native Windows notification-area icon; all menu actions run locally."""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import uuid
import threading
import queue

U=C.WinDLL("user32",use_last_error=True)
K=C.WinDLL("kernel32",use_last_error=True)
S=C.WinDLL("shell32",use_last_error=True)
LRESULT=C.c_ssize_t
WNDPROC=C.WINFUNCTYPE(LRESULT,W.HWND,W.UINT,W.WPARAM,W.LPARAM)
class WindowClass(C.Structure):
    _fields_=[("style",W.UINT),("lpfnWndProc",WNDPROC),("cbClsExtra",C.c_int),
              ("cbWndExtra",C.c_int),("hInstance",W.HINSTANCE),("hIcon",W.HICON),
              ("hCursor",W.HANDLE),("hbrBackground",W.HBRUSH),("lpszMenuName",W.LPCWSTR),("lpszClassName",W.LPCWSTR)]
class Notify(C.Structure):
    _fields_=[("cbSize",W.DWORD),("hWnd",W.HWND),("uID",W.UINT),("uFlags",W.UINT),
              ("uCallbackMessage",W.UINT),("hIcon",W.HICON),("szTip",W.WCHAR*128),
              ("dwState",W.DWORD),("dwStateMask",W.DWORD),("szInfo",W.WCHAR*256),
              ("uTimeoutOrVersion",W.UINT),("szInfoTitle",W.WCHAR*64),("dwInfoFlags",W.DWORD),
              ("guidItem",C.c_ubyte*16),("hBalloonIcon",W.HICON)]
def sig(lib,name,restype,*types):
    f=getattr(lib,name);f.restype=restype;f.argtypes=list(types);return f
register=sig(U,"RegisterClassW",W.WORD,C.POINTER(WindowClass))
unregister=sig(U,"UnregisterClassW",W.BOOL,W.LPCWSTR,W.HINSTANCE)
create=sig(U,"CreateWindowExW",W.HWND,W.DWORD,W.LPCWSTR,W.LPCWSTR,W.DWORD,C.c_int,C.c_int,C.c_int,C.c_int,W.HWND,W.HMENU,W.HINSTANCE,W.LPVOID)
destroy=sig(U,"DestroyWindow",W.BOOL,W.HWND)
default=sig(U,"DefWindowProcW",LRESULT,W.HWND,W.UINT,W.WPARAM,W.LPARAM)
register_message=sig(U,"RegisterWindowMessageW",W.UINT,W.LPCWSTR)
module=sig(K,"GetModuleHandleW",W.HINSTANCE,W.LPCWSTR)
load=sig(U,"LoadImageW",W.HANDLE,W.HINSTANCE,W.LPCWSTR,W.UINT,C.c_int,C.c_int,W.UINT)
destroy_icon=sig(U,"DestroyIcon",W.BOOL,W.HICON)
notify=sig(S,"Shell_NotifyIconW",W.BOOL,W.DWORD,C.POINTER(Notify))
menu_create=sig(U,"CreatePopupMenu",W.HMENU)
menu_append=sig(U,"AppendMenuW",W.BOOL,W.HMENU,W.UINT,C.c_size_t,W.LPCWSTR)
menu_track=sig(U,"TrackPopupMenu",W.BOOL,W.HMENU,W.UINT,C.c_int,C.c_int,C.c_int,W.HWND,W.LPVOID)
menu_destroy=sig(U,"DestroyMenu",W.BOOL,W.HMENU)
cursor=sig(U,"GetCursorPos",W.BOOL,C.POINTER(W.POINT))
foreground=sig(U,"SetForegroundWindow",W.BOOL,W.HWND)
post=sig(U,"PostMessageW",W.BOOL,W.HWND,W.UINT,W.WPARAM,W.LPARAM)

get_message=sig(U,'GetMessageW',C.c_int,C.POINTER(W.MSG),W.HWND,W.UINT,W.UINT)
translate=sig(U,'TranslateMessage',W.BOOL,C.POINTER(W.MSG))
dispatch=sig(U,'DispatchMessageW',LRESULT,C.POINTER(W.MSG))
quit_message=sig(U,'PostQuitMessage',None,C.c_int)

class Tray:
    CALLBACK=0x8001
    UPDATE=0x8002
    EXIT=0x8003
    def __init__(self,root,icon_path,show,exit_action,pause_action=None,revoke_action=None,lang="en"):
        self.lang=lang
        self.root=root
        self.show=show
        self.exit_action=exit_action
        self.pause_action=pause_action
        self.revoke_action=revoke_action
        self.icon_path=icon_path
        self.available=False
        self.hwnd=None
        self.icon=None
        self.atom=0
        self.closed=False
        self.hinst=module(None)
        self.classname="LCTray_"+uuid.uuid4().hex
        self.actions=queue.SimpleQueue()
        self.ready=threading.Event()
        self.tip="LocalCommander"
        self.thread=threading.Thread(target=self._run,name="LC notification area",daemon=True)
        self.thread.start()
        self.ready.wait(1.0)
    def _run(self):
        try:
            self.taskbar=register_message("TaskbarCreated")
            self.proc=WNDPROC(self._window_proc)
            self.icon=load(None,str(Path(self.icon_path)),1,0,0,0x10|0x40)
            if not self.icon:raise OSError("TRAY_ICON")
            wc=WindowClass()
            wc.lpfnWndProc=self.proc
            wc.hInstance=self.hinst
            wc.lpszClassName=self.classname
            self.atom=register(C.byref(wc))
            if not self.atom:raise OSError("TRAY_CLASS")
            self.hwnd=create(0,self.classname,"LocalCommander notification area",0,0,0,0,0,None,None,self.hinst,None)
            if not self.hwnd:raise OSError("TRAY_WINDOW")
            self.nid=Notify()
            self.nid.cbSize=C.sizeof(Notify)
            self.nid.hWnd=self.hwnd
            self.nid.uID=1
            self.nid.uFlags=1|2|4
            self.nid.uCallbackMessage=self.CALLBACK
            self.nid.hIcon=self.icon
            self.nid.szTip=self.tip
            self.available=bool(notify(0,C.byref(self.nid)))
            self.ready.set()
            if not self.available:return
            if self.closed:return
            msg=W.MSG()
            while get_message(C.byref(msg),None,0,0)>0:
                translate(C.byref(msg))
                dispatch(C.byref(msg))
        except Exception:
            self.actions.put("show")
        finally:
            self._cleanup()
            self.ready.set()
    def _window_proc(self,hwnd,msg,wparam,lparam):
        # Never call Tk from a Windows callback. Even on this separate thread.
        try:
            if msg==self.EXIT:
                quit_message(0)
                return 0
            if not self.closed and self.taskbar and msg==self.taskbar and hasattr(self,"nid"):
                self.available=bool(notify(0,C.byref(self.nid)))
                if not self.available:self.actions.put("show")
                return 0
            if not self.closed and msg==self.UPDATE and hasattr(self,"nid"):
                self.nid.szTip=self.tip
                if not notify(1,C.byref(self.nid)):
                    self.available=False
                    self.actions.put("show")
                return 0
            if not self.closed and msg==self.CALLBACK and wparam==1:
                if lparam in (0x0202,0x0203):
                    self.actions.put("show")
                elif lparam==0x0205:
                    self._menu()
                return 0
        except Exception:
            self.actions.put("show")
        return default(hwnd,msg,wparam,lparam)
    def _menu(self):
        menu=menu_create()
        if not menu:return
        try:
            menu_append(menu,0,1,"Открыть LocalCommander" if self.lang=="ru" else "Open LocalCommander")
            if self.pause_action:menu_append(menu,0,3,"Приостановить доступ" if self.lang=="ru" else "Pause access")
            if self.revoke_action:menu_append(menu,0,4,"Отозвать разрешения" if self.lang=="ru" else "Revoke access")
            menu_append(menu,0x800,0,None)
            menu_append(menu,0,2,"Остановить и выйти" if self.lang=="ru" else "Stop and exit")
            pt=W.POINT()
            if cursor(C.byref(pt)):
                foreground(self.hwnd)
                choice=menu_track(menu,0x100|0x80|2,pt.x,pt.y,0,self.hwnd,None)
                if choice==1:self.actions.put("show")
                elif choice==2:self.actions.put("exit")
                elif choice==3:self.actions.put("pause")
                elif choice==4:self.actions.put("revoke")
                post(self.hwnd,0,0,0)
        finally:
            menu_destroy(menu)
    def poll(self):
        while not self.closed:
            try:action=self.actions.get_nowait()
            except queue.Empty:return
            if action=="show":self.show()
            elif action=="exit":self.exit_action()
            elif action=="pause" and self.pause_action:self.pause_action()
            elif action=="revoke" and self.revoke_action:self.revoke_action()
    def tooltip(self,text):
        self.tip=text[:120]
        if self.available and not self.closed and self.hwnd:
            post(self.hwnd,self.UPDATE,0,0)
    def close(self):
        if self.closed:return
        self.closed=True
        if self.hwnd:post(self.hwnd,self.EXIT,0,0)
        if self.thread.is_alive():self.thread.join(1.5)
    def _cleanup(self):
        if hasattr(self,"nid"):
            notify(2,C.byref(self.nid))
        self.available=False
        if self.hwnd:
            destroy(self.hwnd)
            self.hwnd=None
        if self.atom:
            unregister(self.classname,self.hinst)
            self.atom=0
        if self.icon:
            destroy_icon(self.icon)
            self.icon=None
