"""Local, edge-triggered owner alerts. Never put task data into window titles."""
import ctypes
import os
from tkinter import TclError

import team_chat


def _flash(win, start):
    """Flash the taskbar button three times without raising the window."""
    if os.name != "nt":
        return
    from ctypes import wintypes as w

    class Flash(ctypes.Structure):
        _fields_ = [("size", w.UINT), ("hwnd", w.HWND), ("flags", w.DWORD),
                    ("count", w.UINT), ("timeout", w.DWORD)]
    try:
        api = ctypes.WinDLL("user32")
        api.GetAncestor.argtypes = [w.HWND, w.UINT]
        api.GetAncestor.restype = w.HWND
        api.FlashWindowEx.argtypes = [ctypes.POINTER(Flash)]
        api.FlashWindowEx.restype = w.BOOL
        hwnd = api.GetAncestor(win.winfo_id(), 2)  # GA_ROOT, Tk's frame
        if hwnd:
            data = Flash(ctypes.sizeof(Flash), hwnd, 2 if start else 0, 3 if start else 0, 0)
            api.FlashWindowEx(ctypes.byref(data))  # FLASHW_TRAY / FLASHW_STOP
    except (AttributeError, OSError, TclError):
        pass  # The title remains available if Windows cannot flash the button.


def _event(job, session):
    """Coalesce parked results. A scheduled wait or follow-up needs no input."""
    state, stage = job.get("state"), job.get("stage")
    if session is not None:
        if not session.thread.is_alive():
            if not job and session.error:
                return ("queue_error", session.thread)
            if not job and getattr(session, "completed", 0):
                return ("queue", session.thread)
        if state in ("ready", "expired", "limit"):
            return None
    if state == "ready":
        return ("ready", job.get("job"))
    if state in ("expired", "limit", "recovery", "error", "failed") or (
            state == "paused" and not job.get("auto_wait") and stage != "OWNER_PAUSE"):
        return ("attention", job.get("job"), state, stage)
    if team_chat.waiting(job) and not job["desktop_turn"].get("followup"):
        return ("chat", job["job"], job["runner"], job.get("desktop_epoch"))
    return None


class Notifier:
    def __init__(self, win, tr):
        self.win, self.title = win, win.title()
        self.labels = {
            "ready": tr("Результат готов", "Result ready"),
            "attention": tr("Нужно ваше внимание", "Action needed"),
            "chat": tr("Ожидание Claude Desktop", "Waiting for Claude Desktop"),
            "queue": tr("Проверьте очередь", "Check the queue"),
        }
        self.labels["queue_error"] = self.labels["attention"]
        self.last = None
        self.initial = True
        self.shown = False
        self.closed = False
        win.bind("<FocusIn>", self.clear, add="+")
        win.bind("<Destroy>", self._destroy, add="+")

    def _destroy(self, event):
        if event.widget is self.win:
            self.closed = True
            self.shown = False

    def clear(self, event=None):
        if self.shown:
            self.shown = False
            self.win.title(self.title)
            _flash(self.win, False)

    def update(self, job, enabled=True, *, session=None):
        if self.closed:
            return
        event = _event(job, session)
        # A finished queue leaves no active SQLite row. Keep its title until read.
        if not job and session is None and self.last and self.last[0] in ("queue", "queue_error"):
            event = self.last
        changed = not self.initial and event != self.last
        self.last, self.initial = event, False
        focus = str(self.win.tk.call("focus"))
        if not enabled or not event or focus == str(self.win) or focus.startswith(str(self.win)+"."):
            self.clear()
        elif changed:
            self.win.title(self.labels[event[0]] + " · " + self.title)
            self.shown = True
            _flash(self.win, True)
