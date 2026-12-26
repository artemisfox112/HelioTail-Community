"""Synthetic owner windows. Check native rendering and layout without real prompts."""
from contextlib import ExitStack
from pathlib import Path
import ctypes
import os
import sys
import tempfile
import tkinter as tk
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import agent_teams
import controls
import team_view
import team_auto


def walk(parent):
    for w in parent.winfo_children():
        if not isinstance(w,tk.Toplevel):
            yield w
            yield from walk(w)


def btn(parent,title):
    return next(w for w in walk(parent) if isinstance(w,tk.Button) and w["text"]==title)


def run(lang,dpi,capture=None):
    tr=lambda ru,en:ru if lang=="ru" else en
    with ExitStack() as stack:
        base=Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        project=base/"Orion"
        project.mkdir()
        (project/"demo.txt").write_text("demo")
        stack.enter_context(patch.object(agent_teams,"BASE",base/"state"))
        stack.enter_context(patch.object(team_view,"executable",side_effect=lambda f,n:(f,"mock")))
        stack.enter_context(patch.dict(os.environ,HELIOTAIL_CODEX="codex.exe",HELIOTAIL_AGY="agy.exe"))
        errors=[]
        stack.enter_context(patch.object(team_view.messagebox,"showerror",
                                         side_effect=lambda *a,**kw:errors.append(str(a))))
        root=tk.Tk()
        root.withdraw()
        stack.callback(root.destroy)
        root.report_callback_exception=lambda t,v,tb:errors.append(str(v))
        if dpi:
            root.tk.call("tk","scaling",dpi/72)
        def inspect(w,kind,sample):
            w.update_idletasks()
            w.update()
            assert w.winfo_ismapped(),kind
            u=ctypes.windll.user32
            hwnd=u.GetParent(w.winfo_id())
            u.GetWindowDpiAwarenessContext.restype=ctypes.c_void_p
            ctx=u.GetWindowDpiAwarenessContext(hwnd)
            assert u.GetAwarenessFromDpiAwarenessContext(ctypes.c_void_p(ctx))==2,kind
            if capture:
                capture(w,kind,hwnd,sample)
            for button in walk(w):
                if not isinstance(button,tk.Button) or not button.winfo_manager():
                    continue
                if not button.winfo_ismapped() or button.winfo_width()+1<button.winfo_reqwidth():
                    errors.append((kind,button["text"],button.winfo_width(),button.winfo_reqwidth()))
                if button.winfo_rootx()+button.winfo_width()>w.winfo_rootx()+w.winfo_width()+1:
                    errors.append((kind,"clipped",button["text"]))
        ws=community.Workspace(project)
        q=agent_teams.Queue(ws)
        ident=q.start_many(["demo.txt"],"Update demo")
        win=team_view.show(root,ws,lang)
        win.update()
        inspect(win,"task",btn(win,tr("Пауза","Pause")))
        btn(win,tr("Пауза","Pause")).invoke()
        win.update()
        assert q.snapshot()["state"]=="paused"
        btn(win,tr("Уточнить…","Update…")).invoke()
        dlg=win.grab_current()
        send=btn(dlg,tr("Передать команде","Send to team"))
        next(c for c in walk(dlg) if isinstance(c,tk.Text)).insert("1.0","Extra")
        inspect(dlg,"update",send)
        send.invoke()
        assert q.snapshot()["notes"]==["Extra"],errors
        win.destroy()
        win=team_view.show(root,ws,lang)
        win.update()
        def decline():
            modal=win.grab_current()
            try:
                inspect(modal,"resume",btn(modal,tr("Продолжить","Resume")))
            finally:
                modal.destroy()
        win.after(100,decline)
        btn(win,tr("Продолжить","Resume")).invoke()
        assert q.snapshot()["state"]=="paused"
        btn(win,tr("Комната","Room")).invoke()
        room=win.room
        inspect(room.window,"room",room.amend)
        btn(room.window,tr("Изменить","Edit")).invoke()
        editor=room.window.grab_current()
        inspect(editor,"profile",btn(editor,tr("Загрузить…","Upload…")))
        editor.destroy()
        room.window.destroy()
        # Accept the prompt as well. Never start a real CLI in a UI check.
        def accept():
            modal=win.grab_current()
            btn(modal,tr("Продолжить","Resume")).invoke()
        with patch.object(team_auto.Run,"start",autospec=True) as start:
            win.after(100,accept)
            btn(win,tr("Продолжить","Resume")).invoke()
            assert start.call_count==1 and q.snapshot()["state"]=="writer",errors
        q.stop(ident)
        win.destroy()
        win=team_view.show(root,ws,lang)
        win.update()
        plan=team_view.PlanWindow(win,ws,tr,lang,"demo",dict(writer="Codex",reviewer="Gemini",parallel=1,rounds=1,
                                  overrides={}),10,None,None,{}).window
        inspect(plan,"plan",plan)
        plan.destroy()
        assert not errors,errors
        print("DPI_UI_OK",lang,dpi or "native",flush=True)


if __name__=="__main__":
    controls.enable_dpi()
    import gc
    for dpi in (0,96,120,144):
        for lang in ("ru","en"):
            run(lang,dpi)
            gc.collect()
