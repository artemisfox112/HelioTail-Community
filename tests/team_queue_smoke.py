"""Run a local edit via the actual owner controls. Never start a provider."""
from contextlib import ExitStack
from pathlib import Path
import gc
import sys
import tempfile
import time
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
from team_dpi_smoke import walk,btn,team_view,agent_teams,community,controls


def run(lang):
    tr=lambda ru,en:ru if lang=="ru" else en
    with ExitStack() as stack:
        base=Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        project=base/"Orion"
        project.mkdir()
        target=project/"demo.txt"
        target.write_text("before")
        stack.enter_context(patch.object(agent_teams,"BASE",base/"state"))
        stack.enter_context(patch.object(team_view.filedialog,"askopenfilename",return_value=str(target)))
        stack.enter_context(patch.object(team_view.messagebox,"askyesno",return_value=True))
        errors=[]
        stack.enter_context(patch.object(team_view.messagebox,"showerror",
                                         side_effect=lambda *a,**kw:errors.append(str(a))))
        root=tk.Tk()
        root.withdraw()
        stack.callback(root.destroy)
        root.report_callback_exception=lambda t,v,tb:errors.append(str(v))
        win=team_view.show(root,community.Workspace(project),lang)
        win.withdraw()
        schedule=win.schedule
        board=schedule.board
        def press(window,ru,en):
            root.update()
            button=btn(window,tr(ru,en))
            assert str(button["state"])=="normal",(en,errors)
            button.invoke()
            root.update()
            assert not errors,errors

        press(win,"Файл…","File…")
        goal=next(w for w in walk(win) if isinstance(w,tk.Text) and str(w["state"])=="normal")
        goal.insert("1.0",'Replace exactly ["before","before after"]')
        press(win,"Очередь","Queue")
        dlg=schedule.window
        press(dlg,"В очередь","Add to queue")
        pending,=board.waiting()
        assert pending["local"] and pending["priority"]==1
        next(w for w in walk(dlg) if isinstance(w,ttk.Combobox)).current(2)
        press(dlg,"Изменить","Change")
        assert board.waiting()[0]["priority"]==2
        with patch("team_run_view.confirm_text",side_effect=[False,True,True]) as consent:
            press(dlg,"Запустить очередь","Run queue")
            assert schedule.session is None and board.waiting() and target.read_text()=="before"
            assert "demo.txt" in consent.call_args.args[1]
            press(dlg,"Запустить очередь","Run queue")
            end=time.monotonic()+10
            while schedule.session and time.monotonic()<end:
                root.update()
                time.sleep(.025)
            assert not errors and not schedule.session,errors
            assert board.rows()[0]["state"]=="ready" and not board.q.snapshot()
            assert target.read_text()=="before"
            press(dlg,"Открыть","Open")
            press(win,"Очередь","Queue")
            press(schedule.window,"Отложить","Put back")
            assert not board.q.snapshot()
            press(schedule.window,"Открыть","Open")
            press(win,"Применить","Apply")
            assert target.read_text()=="before after"
            press(win,"Очередь","Queue")
            dlg=schedule.window
            assert board.rows()[0]["archived"]
            press(dlg,"Повторить","Repeat")
            repeat,=board.waiting()
            assert repeat["job"]!=pending["job"] and repeat["revisions"]!=pending["revisions"]
            assert not repeat["drafts"] and not repeat["calls"]
            press(dlg,"Очистить историю","Clear history")
            assert len(board.rows())==1 and board.waiting()
            press(dlg,"Удалить","Remove")
            assert not board.rows() and consent.call_count==3
            assert target.read_text()=="before after"
        print("TEAM_QUEUE_UI_OK",lang,flush=True)


if __name__=="__main__":
    controls.enable_dpi()
    for lang in ("ru","en"):
        run(lang)
        gc.collect()
