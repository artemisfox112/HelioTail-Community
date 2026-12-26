"""Actual Tk controls and local queue, offline CLI substitutes."""
from contextlib import ExitStack
from pathlib import Path
import os
import sys
import time
import tkinter as tk
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import community
import controls
import agent_teams
import team_auto
import team_room
from PIL import Image
import team_view
import test_team_room as fixtures

def button(w,caption):
    for child in w.winfo_children():
        if isinstance(child,tk.Button) and child["text"]==caption:
            return child
        found=button(child,caption)
        if found is not None:
            return found



def run(lang):
    tr=lambda ru,en:ru if lang=="ru" else en
    with ExitStack() as stack:
        case=fixtures.Rooms()
        case.setUp()
        stack.callback(case.doCleanups)
        target=case.project/"x.txt"
        target.write_text("unchanged")
        errors=[]
        stack.enter_context(patch.object(agent_teams,"BASE",case.project.parent))
        stack.enter_context(patch.object(team_view.filedialog,"askopenfilename",return_value=str(target)))
        stack.enter_context(patch.object(team_view.messagebox,"askyesno",return_value=True))
        stack.enter_context(patch.object(team_view.messagebox,"showerror",side_effect=lambda *a,**kw:errors.append(str(a))))
        stack.enter_context(patch.dict(os.environ,HELIOTAIL_CODEX="codex.exe",HELIOTAIL_AGY="agy.exe"))
        stack.enter_context(patch.object(team_view,"executable",side_effect=lambda f,n:(f,"mock")))
        stack.enter_context(patch.object(team_view,"Run",side_effect=lambda *a:team_auto.Run(*a,factory=case.client)))
        discuss=team_room.discuss
        stack.enter_context(patch.object(team_room,"discuss",side_effect=lambda *a,**kw:discuss(*a,**kw,factory=case.client)))
        controls.enable_dpi()
        root=tk.Tk()
        root.withdraw()
        stack.callback(root.destroy)
        root.report_callback_exception=lambda t,v,tb:errors.append(str(v))
        win=team_view.show(root,case.q.ws,lang)
        def wait(predicate):
            end=time.monotonic()+8
            while not predicate():
                root.update()
                assert not errors,errors
                assert time.monotonic()<end,"timeout"
                time.sleep(.02)
        root.update()
        button(win,tr("Файл…","File…")).invoke()
        button(win,tr("Комната","Room")).invoke()
        root.update()
        assert not errors,errors
        room=win.room
        room.team=case.team
        room.populate()
        picture=case.project.parent/"фото.jpg"
        Image.new("RGB",(158,284),"orangered").save(picture)
        def click(ru,en):
            button(room.window,tr(ru,en)).invoke()
            root.update()
            assert not errors,errors
        click("Изменить","Edit")
        with patch.object(team_view.filedialog,"askopenfilename",return_value=str(picture)):
            click("Загрузить…","Upload…")
        click("Применить","Apply")
        picture.unlink()
        assert room.photos[0].width()==controls.ui_px(room.window,34)
        uploaded=room.team.copy()
        room.groups.set("Beta")
        button(room.window,tr("Сохранить","Save")).invoke()
        pin=tr("Сохранить доступность","Keep accessibility")
        room.entry.insert("1.0",pin)
        click("Закрепить","Pin")
        assert room.entry.get("1.0","end-1c")=="" and not case.sent
        room.window.destroy()
        button(win,tr("Комната","Room")).invoke()
        room=win.room
        root.update()
        assert room.team==uploaded and room.photos[0].height()==controls.ui_px(room.window,34)
        assert room.goal_view.get("1.0","end-1c")==pin
        assert room.start.winfo_ismapped()
        button(room.window,tr("Изменить","Edit")).invoke()
        root.update()
        button(room.window,tr("Применить","Apply")).invoke()
        assert not errors,errors
        room.entry.insert("1.0","chat-only-sample-37")
        button(room.window,tr("Отправить","Send")).invoke()
        wait(lambda:not room.busy and "reply-gpt-a" in room.chat.get("1.0","end"))
        assert len(room.chat.image_names())==1
        assert len(case.sent)==3 and all(pin in prompt for prompt in case.sent)
        room.entry.insert("1.0","task")
        room.start.invoke()
        assert not errors,errors
        wait(lambda:room.q.snapshot().get("state")=="ready")
        assert room.q.snapshot()["goal"]==pin+"\n\ntask"
        assert all("chat-only-sample-37" not in p for p in case.sent[3:])
        wait(lambda:"plan-99" in room.chat.get("1.0","end"))
        assert len(room.chat.image_names())==2
        click("Очистить чат","Clear chat")
        assert team_room.history(room.q)["pinned_goal"]==pin
        click("Снять","Unpin")
        assert "pinned_goal" not in team_room.history(room.q)
        assert room.q.snapshot()["goal"]==pin+"\n\ntask"
        click("Изменить","Edit")
        click("Сбросить","Reset")
        click("Применить","Apply")
        assert room.team[0]==dict(case.team[0],avatar=team_room.AVATARS[0]) and not room.photos
        assert target.read_text()=="unchanged"
        assert not errors,errors
        print("ROOM_UI_OK",lang,flush=True)


if __name__=="__main__":
    import gc
    run("ru")
    gc.collect()
    run("en")
