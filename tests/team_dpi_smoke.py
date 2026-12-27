"""Synthetic owner windows. Check native rendering and layout without real prompts."""
from contextlib import ExitStack
from pathlib import Path
import ctypes
import os
import sys
import tempfile
import time
import tkinter as tk
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import agent_teams
import controls
import team_view
import team_auto
import team_room_view


def walk(parent):
    for w in parent.winfo_children():
        if not isinstance(w,tk.Toplevel):
            yield w
            yield from walk(w)


def btn(parent,title):
    return next(w for w in walk(parent) if isinstance(w,tk.Button) and w["text"]==title)


def run(lang,dpi,capture=None,*,light_session=False):
    tr=lambda ru,en:ru if lang=="ru" else en
    with ExitStack() as stack:
        base=Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        project=base/"Orion"
        project.mkdir()
        (project/"demo.txt").write_text("demo")
        stack.enter_context(patch.object(agent_teams,"BASE",base/"state"))
        stack.enter_context(patch.object(team_view,"executable",side_effect=lambda f,n:(f,"mock")))
        stack.enter_context(patch.dict(os.environ,HELIOTAIL_CODEX="codex.exe",HELIOTAIL_AGY="agy.exe",HELIOTAIL_CLAUDE="claude.exe"))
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
            if sys.getwindowsversion().build>=19041:
                mode=ctypes.c_int()
                result=ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd,20,ctypes.byref(mode),4)
                flags=(ctypes.c_uint*4)(16 if ctypes.sizeof(ctypes.c_void_p)==8 else 12)
                u.SystemParametersInfoW(66,flags[0],ctypes.byref(flags),0)
                if not flags[1]&1:
                    light=getattr(getattr(w,"_ht_team_theme",None),"light",False)
                    assert result==0 and mode.value==int(not light),kind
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
        # First use, including a project with no active team and no CLI approved.
        import team_connections as clients
        from threading import Event
        win=team_view.show(root,ws,lang)
        start=btn(win,tr("Начать","Start"))
        quick=btn(win,tr("Быстрый старт","Quick start"))
        inspect(win,"first",quick)
        assert str(start["state"])=="disabled" and quick.winfo_ismapped()
        editor=next(w for w in walk(win) if isinstance(w,tk.Text) and str(w["state"])=="normal")
        editor.insert("1.0",tr("Добавьте проверку ввода","Validate user input"))
        quick.invoke()
        inspect(win,"quick",start)
        assert not quick.winfo_ismapped() and not q.snapshot()
        assert btn(win,tr("Составить план…","Plan…")).winfo_ismapped()
        switch=btn(win,tr("Светлая","Light"))
        switch.invoke()
        inspect(win,"light",switch)
        assert win.team_theme.light and str(win["bg"])!=controls.BG,errors
        assert editor.get("1.0","end-1c")==tr("Добавьте проверку ввода","Validate user input")
        assert not q.snapshot()
        # A long CLI path must be readable in full. Discovery alone must run nothing.
        mock_path=str(base/("Very-long-version-directory-"*4)/"codex.exe")
        paths=lambda project,p:[mock_path,str(base/"other"/"codex.exe")] if p=="Codex" else []
        with patch.object(clients,"client_candidates",side_effect=paths), \
             patch.object(team_view.team_connections,"approved",return_value=(mock_path,"fixture")) as approve, \
             patch("team_discovery.client_candidates",side_effect=paths):
            open_clients=btn(win,tr("Подключение","Clients"))
            open_clients.invoke()
            dialog=win.clients
            open_clients.invoke()
            assert dialog is win.clients
            inspect(dialog.window,"client_found",dialog.action)
            assert dialog.details.get("1.0","end-1c")==mock_path
            assert len(dialog.path["values"])==2 and not approve.called and not dialog.binaries
            dialog.path.current(1)
            dialog.path.event_generate("<<ComboboxSelected>>")
            win.update()
            assert dialog.details.get("1.0","end-1c")==str(base/"other"/"codex.exe")
            dialog.path.current(0)
            dialog.changed()
            assert dialog.details.winfo_height()>controls.ui_px(win,16) and dialog.notice.winfo_height()>=dialog.notice.winfo_reqheight()
            dialog.tabs["Gemini"].invoke()
            inspect(dialog.window,"client_missing",dialog.action)
            assert str(dialog.action["state"])=="disabled"
            dialog.tabs["Claude Desktop"].invoke()
            inspect(dialog.window,"client_desktop",dialog.action)
            assert not dialog.path.winfo_ismapped() and not approve.called
            dialog.tabs["Codex"].invoke()
            ready=Event()
            def local_check(*args,**kwargs):
                assert kwargs["probe"] and kwargs["binary"]==(mock_path,"fixture")
                ready.wait(2)
                return dict(state="ok",label=tr("Совместим","Compatible"),hint="0.178.0 · app-server")
            with patch.object(clients,"client_status",side_effect=local_check):
                dialog.action.invoke()
                inspect(dialog.window,"client_busy",dialog.action)
                assert str(dialog.browse["state"])=="disabled"
                ready.set()
                until=time.monotonic()+4
                while dialog.timer:
                    root.update()
                    assert time.monotonic()<until,errors
                    time.sleep(.01)
            inspect(dialog.window,"client_checked",dialog.action)
            assert dialog.binaries.pop("Codex")== (mock_path,"fixture")
            switch.invoke()
            inspect(dialog.window,"client_dark",dialog.action)
            assert str(win["bg"])==controls.BG and str(dialog.window["bg"])==controls.BG
            dialog.tabs["Claude"].invoke()
            with patch.object(clients.filedialog,"askopenfilename",return_value=str(base/"claude.exe")):
                dialog.browse.invoke()
            with patch.object(clients,"client_status",return_value=dict(state="attention",
                     label=tr("Войдите","Sign in"),hint=tr("Для Free выберите Claude Desktop.",
                                                        "For Free, choose Claude Desktop."))):
                dialog.action.invoke()
                until=time.monotonic()+4
                while dialog.timer:
                    root.update()
                    assert time.monotonic()<until,errors
                    time.sleep(.01)
            inspect(dialog.window,"client_auth",dialog.action)
            assert not dialog.binaries and "Claude" in dialog.pending
            assert dialog.reset.winfo_ismapped()
            dialog.reset.invoke()
            assert "Claude" not in dialog.pending
            dialog.window.destroy()
        btn(win,tr("Комната","Room")).invoke()
        room=win.room
        inspect(room.window,"welcome",room.start)
        assert str(room.start["state"])=="disabled" and str(room.remove_button["state"])=="disabled",errors
        assert str(room.group_buttons["load"]["state"])=="disabled"
        assert str(room.group_buttons["save"]["state"])=="disabled"
        room.groups.set("Demo")
        assert str(room.group_buttons["save"]["state"])=="normal"
        room.groups.set("")
        room.team[0].update(name="Long Profile Name",provider="Claude")
        room.populate()
        assert room.list.set("0","client")=="Claude Code"
        assert room.list.column("client","width")>=room.lineup_font.measure("Claude Code")
        assert tr("Начните с команды","Start with your team") in room.chat.get("1.0","end")
        switch.invoke()
        inspect(room.window,"welcome_light",room.start)
        assert str(room.window["bg"])!=controls.BG
        room.window.destroy()
        if not light_session:
            switch.invoke()
        assert not q.snapshot() and not errors,errors
        win.destroy()
        ident=q.start_many(["demo.txt"],"Update demo",fallback="Claude")
        win=team_view.show(root,ws,lang)
        win.update()
        assert win.team_theme.light == light_session
        inspect(win,"task",btn(win,tr("Пауза","Pause")))
        original=q.snapshot()
        with q.transaction() as j:
            j.update(round=1,state="writer",runner="synthetic",stage="asking",
                     watch_until=time.time()+180,switch_pool=["Codex","Gemini","Claude"],
                     calls=1,history=[dict(role="writer",provider="Codex",path="demo.txt",
                     started=time.time()-15,model="coding-model",round=1,version=0)],
                     quotas={"Codex":{"week":[82,time.time()+900]}},
                     cpu_guard=dict(active=True,reductions=1),
                     failovers=[dict(role="writer",path="deep/folder/"+"long_name_"*10+".py",
                                source="Gemini",target="Codex",at=time.time(),reason="RESERVE_REACHED",round=1)])
        sample=[dict(role="writer",path="demo.txt",cpu=9,mib=324,provider="Codex")]
        with patch("team_load.snapshot",return_value=sample),patch("team_load.system_cpu",return_value=94), \
                patch("team_memory_guard.available_mib",return_value=2476):
            btn(win,tr("Монитор","Monitor")).invoke()
            monitor=win.monitor
            dialog=monitor.window
            inspect(dialog,"monitor_busy",monitor.switch)
            assert str(monitor.switch["state"])=="disabled",errors
            assert monitor.tree.set("0","ram")=="324" and monitor.tree.set("0","left")=="82%"
            assert monitor.alert_toggle.winfo_width()>=monitor.alert_toggle.winfo_reqwidth()
            monitor.alert_toggle.invoke()
            assert not monitor.enabled.get()
            monitor.alert_toggle.invoke()
            monitor.tree.selection_set(monitor.tree.get_children()[-1])
            dialog.update()
            assert str(monitor.switch["state"])=="normal",errors
            monitor.target.set("Claude Code")
            inspect(dialog,"monitor_assign",monitor.switch)
            assert monitor.target.current()>=0 and monitor.tree.bbox("0","ram")
            def reassign():
                modal=dialog.grab_current()
                try:
                    action=btn(modal,tr("Передать","Reassign"))
                    inspect(modal,"monitor_confirm",action)
                    assert "Claude Code" in next(w for w in walk(modal) if isinstance(w,tk.Text)).get("1.0","end")
                    action.invoke()
                finally:
                    if modal and modal.winfo_exists():
                        modal.destroy()
            dialog.after(100,reassign)
            monitor.switch.invoke()
            assert q.snapshot()["reviewer"]=="Claude",errors
            assert "Gemini → Claude Code" in monitor.log.get("1.0","end")
            inspect(dialog,"monitor_done",monitor.switch)
            dialog.destroy()
        with q.transaction() as j:
            j.clear()
            j.update(original)
        win.schedule.refresh()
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
                prompt=next(w for w in walk(modal) if isinstance(w,tk.Text)).get("1.0","end")
                assert tr("Автозамена · Claude Code","Fallback · Claude Code") in prompt
                assert tr("файлы и контекст","files and context") in prompt
            finally:
                modal.destroy()
        win.after(100,decline)
        btn(win,tr("Продолжить","Resume")).invoke()
        assert q.snapshot()["state"]=="paused"
        btn(win,tr("Комната","Room")).invoke()
        room=win.room
        inspect(room.window,"room",room.amend)
        pinned=tr("Проверить бюджет проекта. ","Check the project budget. ")*8
        room.entry.insert("1.0",pinned)
        room.pin_button.invoke()
        assert room.pinned==pinned.strip(),errors
        inspect(room.window,"pinned",room.unpin_button)
        assert room.goal_view.get("1.0","end-1c")==room.pinned
        assert tr("закреплённой","pinned") in room.info["text"]
        goal=room.goal_view
        bar=room.goal_scroll
        assert goal.winfo_rootx()+goal.winfo_width()<=bar.winfo_rootx()
        assert bar.winfo_rootx()+bar.winfo_width()<=room.pin_button.winfo_rootx()
        assert goal.dlineinfo("1.0 +1 displaylines")
        assert not goal.dlineinfo("1.0 +2 displaylines")
        goal.yview_moveto(1)
        goal.update_idletasks()
        assert goal.yview()[1]==1 and goal.yview()[0]>0
        goal.yview_moveto(0)
        btn(room.window,tr("Изменить","Edit")).invoke()
        editor=room.window.grab_current()
        inspect(editor,"profile",btn(editor,tr("Загрузить…","Upload…")))
        probe=btn(editor,tr("Проверить CLI","Check CLI"))
        def check_cli():
            probe.invoke()
            assert room.busy and str(probe["state"])=="disabled",errors
            deadline=time.monotonic()+4
            while room.busy:
                root.update()
                assert not errors and time.monotonic()<deadline,errors
                time.sleep(.01)
            assert str(probe["state"])=="normal",errors
        def check_notice(notice):
            import tkinter.font
            font=tkinter.font.Font(root=editor,font=notice["font"])
            maximum=min(notice.winfo_width()-2,int(notice["wraplength"]))
            lines=0
            for paragraph in notice["text"].splitlines():
                row=""
                lines+=1
                for word in paragraph.split():
                    if font.measure((row+" "+word).strip())>maximum:
                        lines+=1
                        row=""
                    row=(row+" "+word).strip()
            assert lines<=int(notice["height"]),(lang,dpi,notice["text"],maximum)
        with patch.object(team_room_view,"check_codex") as check, \
                patch.object(team_room_view,"check_claude") as claude, \
                patch.object(team_room_view.messagebox,"askyesno",return_value=False) as consent, \
                patch.object(team_room_view,"connect") as connect:
            probe.invoke()
            check.assert_not_called()
            consent.return_value=True
            for native in (False,True,None):
                check.return_value=dict(version="0.179.0" if native else "0.178.0-alpha.5",native_log=native)
                check.side_effect=team_room_view.ProviderError("CODEX_UNSUPPORTED") if native is None else None
                check_cli()
                expected=tr("не поддерживает","lacks") if native is None else "--log-dir" if native else "log_dir"
                notice=next(w for w in walk(editor) if isinstance(w,tk.Label) and expected in w["text"])
                if native is not None:
                    assert "stdio" in notice["text"] and check.return_value["version"] in notice["text"]
                    assert tr("Параметры подходят","Compatible options") in notice["text"]
                check_notice(notice)
                inspect(editor,"cli_error" if native is None else "cli_native" if native else "cli_config",notice)
            connect.assert_not_called()
            provider=next(w for w in walk(editor) if w.winfo_class()=="TCombobox" and "Gemini" in w["values"])
            provider.set("Gemini")
            provider.event_generate("<<ComboboxSelected>>")
            editor.update()
            assert str(probe["state"])=="disabled" and not notice["text"]
            probe.invoke()
            assert check.call_count==3
            assert "Claude Code" in provider["values"] and "Claude Desktop" not in provider["values"]
            provider.set("Claude Code")
            provider.event_generate("<<ComboboxSelected>>")
            editor.update()
            assert str(probe["state"])=="normal" and not notice["text"]
            consent.return_value=False
            probe.invoke()
            claude.assert_not_called()
            assert "Claude Code" in consent.call_args.args[1] and "claude.exe" in consent.call_args.args[1]
            consent.return_value=True
            for signed_in in (False,True):
                claude.return_value=dict(version="2.1.358",authenticated=signed_in)
                check_cli()
                assert "Claude Code" in notice["text"]
                if signed_in:
                    assert "2.1.358" in notice["text"] and tr("Вход подтверждён","Signed in") in notice["text"]
                else:
                    assert "claude auth login" in notice["text"]
                    assert "Free · Claude Desktop" in notice["text"]
                check_notice(notice)
                inspect(editor,"claude_ready" if signed_in else "claude_login",notice)
            assert claude.call_count==2 and check.call_count==3
            connect.assert_not_called()
            provider.set("Codex")
            provider.event_generate("<<ComboboxSelected>>")
            editor.update()
            assert str(probe["state"])=="normal" and not notice["text"]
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
            assert set(start.call_args.args[0].binaries)=={"Codex","Gemini","Claude"}
        with q.transaction() as job:
            job.update(calls=3,state="paused",stage="LOW_MEMORY",
                memory=dict(available_mib=512,limited=True,workers=0,requested=2),
                failovers=[dict(role="reviewer",path="",source="Gemini",target="Claude",
                                reason="RESERVE_REACHED",round=1,version=0)],history=[
                dict(provider=p,role=role,started=a,finished=b,round=1,effort="low",
                     path="demo.txt",usage={"totalTokens":n})
                for p,role,a,b,n in [("Gemini","writer",1,9,18000),
                                     ("Codex","writer",3,10,17000),
                                     ("Codex","reviewer",11,15,16230)]],
                checks=[dict(ran=6,skipped=0,errors=0,failures=0,duration_ms=825,
                             round=1,passed=True,issues=[])])
        win.schedule.refresh()
        inspect(win,"memory",btn(win,tr("Продолжить","Resume")))
        details=next(w for w in walk(win) if isinstance(w,tk.Text) and "512" in w.get("1.0","end"))
        assert "Gemini → Claude Code" in details.get("1.0","end")
        assert tr("Освободите память","Free up RAM") in details.get("1.0","end")
        with q.transaction() as j:
            j.update(auto_resume=True,auto_wait=dict(at=time.time()+180,reason="LOW_MEMORY"))
        win.schedule.refresh()
        halt=btn(win,tr("Оставить на паузе","Stay paused"))
        inspect(win,"auto_wait",halt)
        assert tr("Продолжим автоматически","Will resume") in details.get("1.0","end")
        halt.invoke()
        assert "auto_wait" not in q.snapshot() and q.snapshot()["stage"]=="OWNER_PAUSE"
        with q.transaction() as j:
            j.update(stage="LOW_MEMORY")
        win.schedule.refresh()
        btn(win,tr("Статистика","Statistics")).invoke()
        stats=win.stats_window
        inspect(stats,"stats",stats.report)
        assert "51 230" in stats.report.get("1.0","end"),errors
        assert "Gemini → Claude Code" in stats.report.get("1.0","end"),errors
        stats.destroy()
        q.stop(ident)
        win.destroy()
        win=team_view.show(root,ws,lang)
        win.update()
        import gc
        gc.collect()
        btn(win,"Claude Desktop…").invoke()
        dlg=win.grab_current()
        inspect(dlg,"desktop_mcp",btn(dlg,tr("Копировать JSON","Copy JSON")))
        dlg.destroy()
        planner=team_view.PlanWindow(win,ws,tr,lang,"demo",dict(writer="Split",reviewer="Claude",parallel=1,rounds=1,
                                     overrides={}),10,None,None,{})
        assert "Claude Code" in planner.owner["values"] and "Claude Code" in planner.ask["text"]
        assert planner.pool==("Codex","Gemini")
        plan=planner.window
        inspect(plan,"plan",plan)
        plan.destroy()
        toggle=next(w for w in walk(win) if isinstance(w,tk.Checkbutton) and w["text"]==tr("Автоматически","Automatic"))
        toggle.invoke()
        win.update()
        options=[w for w in walk(win) if w.winfo_class()=="TCombobox" and "Claude Desktop" in w["values"]]
        assert len(options)==2 and "Codex + Gemini" in options[0]["values"]
        assert all(w.winfo_ismapped() and w.winfo_width()>=w.winfo_reqwidth()-1 for w in options)
        writer,reviewer=options
        assert all("Claude Code" in w["values"] and "Claude" not in w["values"] for w in options)
        # A saved CLI key must not accidentally enable the separate desktop-role controls.
        from team_panel import ProviderVar
        restored=ProviderVar(win,value="Claude")
        assert restored.get()=="Claude" and win.getvar(str(restored))=="Claude Code"
        win.setvar(str(restored),"Claude Desktop")
        assert restored.get()=="Claude Desktop"
        win.setvar(str(restored),"Claude Code")
        assert restored.get()=="Claude"
        writer.set("Claude Code")
        writer.event_generate("<<ComboboxSelected>>")
        win.update()
        assert not btn(win,"Claude Desktop · MCP…").winfo_ismapped()
        writer.set("Codex")
        writer.event_generate("<<ComboboxSelected>>")
        reviewer.set("Claude Desktop")
        reviewer.event_generate("<<ComboboxSelected>>")
        inspect(win,"desktop_hybrid",btn(win,"Claude Desktop · MCP…"))
        assert "Claude Desktop" not in writer["values"]
        assert btn(win,tr("Копировать запрос","Copy prompt")).winfo_ismapped()
        chat=btn(win,tr("Открыть чат","Open chat"))
        assert chat.winfo_ismapped() and str(chat["state"])=="disabled"
        auto_chat=next(w for w in walk(win) if isinstance(w,tk.Checkbutton)
                       and w["text"]==tr("Авточат","Auto-open"))
        assert auto_chat.winfo_ismapped() and not win.getboolean(win.getvar(auto_chat["variable"]))
        def check_chat_row():
            for entry in chat.master.winfo_children():
                assert entry.winfo_ismapped() and entry.winfo_width()+1>=entry.winfo_reqwidth(),(
                    lang,dpi,entry["text"],entry.winfo_width(),entry.winfo_reqwidth())
        check_chat_row()
        with patch.object(team_view.team_chat,"open_chat") as opened, \
                patch.object(team_view.team_presence,"connected",return_value=True) as connected:
            trial=q.start_many(["demo.txt"],"Update demo",writer="Codex",reviewer="Claude Desktop")
            with q.transaction() as j:
                record=dict(provider="Claude Desktop",round=1,version=0,role="reviewer",path="")
                j.update(state="reviewer",runner="synthetic",stage="DESKTOP_WAITING",
                         provider="Claude Desktop",round=1,calls=1,history=[record],
                         desktop_turn=dict(runner="synthetic",job=trial,until=time.time()+540,
                                           index=0,token="test",**record))
            win.schedule.refresh()
            inspect(win,"desktop_waiting",chat)
            assert str(chat["state"])=="normal",errors
            check_chat_row()
            opened.assert_not_called()
            chat.invoke()
            chat.invoke()
            assert str(chat["state"])=="disabled"
            opened.assert_called_once()
            inspect(win,"prompt_hint",chat)
            check_chat_row()
            def guidance_contains(text):
                return any(text in w.get("1.0","end") for w in walk(win)
                           if isinstance(w,tk.Text) and w.winfo_ismapped())
            assert guidance_contains(tr("Ссылка передана Windows","The link was sent to Windows"))
            assert guidance_contains("team_turn")
            # Server presence changes do not mutate the queue.
            connected.return_value=False
            win.schedule.refresh()
            inspect(win,"link_offline",chat)
            assert guidance_contains("heliotail-desktop")
            check_chat_row()
            connected.return_value=True
            win.schedule.refresh()
            assert guidance_contains("team_turn") and not guidance_contains("heliotail-desktop")
            opened.assert_called_once()
            with q.transaction() as j:
                j.update(stage="DESKTOP_WORKING",desktop_turn=dict(j["desktop_turn"],lease="first"))
            connected.return_value=False
            win.schedule.refresh()
            inspect(win,"desktop_offline",chat)
            check_chat_row()
            assert chat["text"]==tr("Новый чат…","New chat…") and str(chat["state"])=="normal"
            assert any(tr("Нет связи с MCP","MCP offline") in w["text"]
                       for w in chat.master.winfo_children() if isinstance(w,tk.Label))
            def cancel_retry():
                modal=win.grab_current()
                try:
                    inspect(modal,"desktop_retry",btn(modal,tr("Новый чат","New chat")))
                    lines=[w for w in walk(modal) if isinstance(w,tk.Label)]
                    assert len(lines)==2 and "Claude" in lines[1]["text"]
                    assert all(w.winfo_height()>=w.winfo_reqheight() for w in lines)
                    assert not any(isinstance(w,tk.Scrollbar) for w in walk(modal))
                finally:
                    modal.destroy()
            win.after(100,cancel_retry)
            chat.invoke()
            assert "retry" not in q.snapshot()["desktop_turn"]
            opened.assert_called_once()
            win.after(100,lambda:btn(win.grab_current(),tr("Новый чат","New chat")).invoke())
            chat.invoke()
            assert q.snapshot()["desktop_turn"]["retry"]
            with q.transaction() as j:
                j.update(stage="DESKTOP_WAITING",desktop_turn=dict(runner="synthetic",job=trial,
                         until=time.time()+540,token="next",index=0,**record))
            win.schedule.refresh()
            win.schedule.refresh()
            assert opened.call_count==2
            # A second queued job with Auto-open on gets exactly one fresh link.
            with patch.object(win.schedule,"session",Mock()) as session:
                session.current.key="next-run"
                auto_chat.invoke()
                with q.transaction() as j:
                    j.update(runner="next-run",desktop_turn=dict(j["desktop_turn"],runner="next-run"))
                with patch("team_memory_guard.available_mib",return_value=2000):
                    win.schedule.refresh()
                    inspect(win,"deferred_chat",chat)
                    check_chat_row()
                    assert str(chat["state"])=="normal" and opened.call_count==2
                    assert any(tr("Ждём ОЗУ","Waiting for RAM") in w["text"]
                               for w in chat.master.winfo_children() if isinstance(w,tk.Label))
                assert guidance_contains("2816")
                connected.return_value=True
                with patch("team_memory_guard.available_mib",return_value=2000):
                    win.schedule.refresh()
                    win.schedule.refresh()
                    assert opened.call_count==3
                chat.invoke()
                assert opened.call_count==3
                auto_chat.invoke()
            q.stop(trial)
            win.schedule.board.remove(trial)
            win.schedule.refresh()
            # The editor retains the last task's files. Start the 48-file case empty.
            btn(win,tr("Очистить","Clear")).invoke()
        with patch("clients.locations",side_effect=AssertionError("setup requires explicit action")):
            btn(win,"Claude Desktop · MCP…").invoke()
            dlg=win.grab_current()
            inspect(dlg,"desktop_setup",btn(dlg,tr("Подключить","Connect")))
            assert btn(dlg,tr("Отключить","Disconnect")).winfo_ismapped()
            preview=next(w for w in walk(dlg) if isinstance(w,tk.Text))
            assert "heliotail-desktop" in preview.get("1.0","end")
            next(w for w in walk(dlg) if isinstance(w,tk.Radiobutton) and w["value"]=="prompt").invoke()
            inspect(dlg,"desktop_prompt",btn(dlg,tr("Копировать запрос","Copy prompt")))
            assert "team_turn" in preview.get("1.0","end")
            dlg.destroy()
        plan=team_view.PlanWindow(win,ws,tr,lang,"demo",dict(writer="Codex",reviewer="Claude Desktop",
                                  parallel=1,rounds=1,overrides={}),10,None,None,{})
        inspect(plan.window,"desktop_plan",plan.use)
        plan.update()
        assert str(plan.ask["state"])=="disabled" and not plan.ask.winfo_ismapped()
        plan.window.destroy()
        reviewer.set("Gemini")
        writer.set("Claude Desktop")
        writer.event_generate("<<ComboboxSelected>>")
        win.update()
        workers=next(w for w in writer.master.winfo_children() if w.winfo_class()=="TCombobox"
                     and tuple(w["values"])==("1","2","3"))
        assert workers.get()=="1" and str(workers["state"])=="disabled"
        assert "Claude Desktop" not in reviewer["values"]
        writer.set("Codex")
        writer.event_generate("<<ComboboxSelected>>")
        win.update()
        assert not btn(win,"Claude Desktop · MCP…").winfo_ismapped()
        btn(win,tr("Свой режим…","Custom…")).invoke()
        dlg=win.grab_current()
        inspect(dlg,"budget",btn(dlg,tr("Сохранить","Save")))
        from tkinter import ttk
        claude_label=next(w for w in walk(dlg) if isinstance(w,tk.Label) and w["text"]=="Claude Code")
        assert claude_label.winfo_ismapped()
        for column,value in ((1,13),(2,26)):
            entry,=claude_label.master.grid_slaves(row=claude_label.grid_info()["row"],column=column)
            assert entry.winfo_ismapped()
            entry.set(value)
        choice=next(w for w in walk(dlg) if isinstance(w,ttk.Combobox))
        choice.current(2)
        choice.event_generate("<<ComboboxSelected>>")
        dlg.update()
        assert all(w.winfo_rooty()+w.winfo_height()<=dlg.winfo_rooty()+dlg.winfo_height()+1 for w in walk(dlg) if w.winfo_ismapped())
        btn(dlg,tr("Сохранить","Save")).invoke()
        saved=team_view.budget.profile(q)
        assert saved["mode"]=="economy" and saved["floors"]["Claude"]==13 and saved["alerts"]["Claude"]==26
        assert btn(win,tr("Экономия…","Economy…")).winfo_ismapped()
        btn(win,tr("Усиление…","Expert…")).invoke()
        dlg=win.grab_current()
        model=next(w for w in walk(dlg) if w.winfo_class()=="TEntry")
        provider=next(w for w in walk(dlg) if isinstance(w,ttk.Combobox) and "Claude Code" in w["values"])
        provider.set("Claude Code")
        model.insert(0,"claude-sonnet-4-6")
        next(w for w in walk(dlg) if isinstance(w,tk.Checkbutton)).invoke()
        inspect(dlg,"expert",model)
        btn(dlg,tr("Сохранить","Save")).invoke()
        with q.transaction(room=True) as data:
            assert data["stronger"]["provider"]=="Claude"
        assert btn(win,tr("Усиление ✓","Expert ✓")).winfo_ismapped()
        btn(win,tr("Усиление ✓","Expert ✓")).invoke()
        dlg=win.grab_current()
        assert next(w for w in walk(dlg) if isinstance(w,ttk.Combobox) and "Claude Code" in w["values"]).get()=="Claude Code"
        next(w for w in walk(dlg) if isinstance(w,tk.Checkbutton)).invoke()
        btn(dlg,tr("Сохранить","Save")).invoke()
        from team_backlog import Session
        from team_files import prepare
        backup=next(w for w in walk(win) if isinstance(w,ttk.Combobox) and tr("Выкл.","Off") in w["values"])
        assert backup.current()==0 and "Claude Desktop" not in backup["values"]
        backup.set("Claude Code")
        backup.event_generate("<<ComboboxSelected>>")
        resume_flag=next(w for w in walk(win) if isinstance(w,tk.Checkbutton)
                         and w["text"]==tr("Автопродолжение","Auto-resume"))
        assert not win.getboolean(win.getvar(resume_flag["variable"]))
        resume_flag.invoke()
        inspect(win,"fallback",resume_flag)
        assert resume_flag.winfo_ismapped() and resume_flag.winfo_width()+1>=resume_flag.winfo_reqwidth()
        resume_flag.invoke()
        assert backup.winfo_ismapped() and backup.winfo_width()+1>=backup.winfo_reqwidth()
        board=win.schedule.board
        draft=board.enqueue(prepare(q,["demo.txt"],'Replace exactly ["demo","ready"]'))
        Session(board,board.waiting(),{}).run()
        wait=board.enqueue(prepare(q,["demo.txt"],tr("Проверить длинное название задачи ","Check a long task name ")*8),2)
        btn(win,tr("Очередь","Queue")).invoke()
        dlg=win.schedule.window
        tree=dlg.backlog_tree
        assert set(tree.get_children())=={ident,draft,wait}
        tree.selection_set(ident)
        dlg.update()
        btn(dlg,tr("Статистика","Statistics")).invoke()
        assert "51 230" in dlg.stats_window.report.get("1.0","end"),errors
        assert "Gemini → Claude Code" in dlg.stats_window.report.get("1.0","end"),errors
        dlg.stats_window.destroy()
        tree.selection_set(draft)
        inspect(dlg,"queue",tree)
        assert str(btn(dlg,tr("Открыть","Open"))["state"])=="normal"
        dlg.backlog_search.insert(0,"ready")
        assert tree.get_children()==(draft,)
        dlg.backlog_search.delete(0,"end")
        tree.selection_set(wait)
        dlg.update()
        assert str(btn(dlg,tr("Открыть","Open"))["state"])=="disabled"
        inspect(dlg,"priority",tree)
        dlg.destroy()
        board.remove(wait)
        board.remove(draft)
        sample_names=[]
        for i in range(48):
            path=project/("example47.tsx" if i==47 else f"example{i}.txt")
            path.write_text("demo")
            sample_names.append(str(path))
        with patch.object(team_view.filedialog,"askopenfilenames",return_value=sample_names):
            btn(win,tr("+ Файлы…","+ Files…")).invoke()
        win.update()
        btn(win,tr("Назначить…","Assign…")).invoke()
        dlg=win.grab_current()
        inspect(dlg,"assignment",btn(dlg,"›"))
        assert any(isinstance(w,ttk.Combobox) and "Claude Code" in w["values"] for w in walk(dlg))
        for _ in range(4):
            btn(dlg,"›").invoke()
        dlg.update()
        assert any(isinstance(w,tk.Label) and w["text"]=="5 / 5" for w in walk(dlg))
        assert any(w.winfo_ismapped() and w.winfo_class()=="TEntry" and w.get()=="example47.tsx" for w in walk(dlg))
        btn(dlg,tr("Сохранить","Save")).invoke()
        next(w for w in walk(win) if isinstance(w,tk.Text) and str(w["state"])=="normal").insert("1.0","demo")
        spec=project/"check.pw.json"
        spec.write_text('{"entry":"example47.tsx","steps":[["visible","output"]]}')
        with patch.object(team_view.filedialog,"askopenfilenames",return_value=[str(spec)]):
            btn(win,tr("Тесты…","Tests…")).invoke()
        win.update()
        def cancel_large():
            modal=win.grab_current()
            try:
                inspect(modal,"start",btn(modal,tr("Начать","Start")))
                prompt=next(w for w in walk(modal) if isinstance(w,tk.Text)).get("1.0","end")
                assert tr("Прогноз на первый раунд","First round estimate") in prompt and tr("Экономия","Economy") in prompt
                assert tr("Автозамена · Claude Code","Fallback · Claude Code") in prompt
                assert "example47.tsx" in prompt and "Integrator" in prompt
                assert "Playwright" in prompt[:180] and "TypeScript" in prompt[:250] and "check.pw.json" in prompt
                assert "50" in prompt or "100" in prompt
            finally:
                modal.destroy()
        win.after(100,cancel_large)
        btn(win,tr("Начать","Start")).invoke()
        assert not q.snapshot()
        native=project/"click.spec.ts"
        native.write_text("import {test} from '@playwright/test';")
        with patch.object(team_view.filedialog,"askopenfilenames",return_value=[str(native)]):
            btn(win,tr("Тесты…","Tests…")).invoke()
        npm=next(w for w in walk(win) if isinstance(w,tk.Checkbutton) and "npm" in w["text"])
        runner=next(w for w in walk(win) if w.winfo_class()=="TCombobox" and "Playwright" in w["values"])
        runner.set("Playwright")
        runner.event_generate("<<ComboboxSelected>>")
        win.update()
        assert str(npm["state"])=="normal" and npm.winfo_width()>=npm.winfo_reqwidth()-1
        assert runner.winfo_width()>=runner.winfo_reqwidth()-1
        inspect(win,"webtests",npm)
        def cancel_specs():
            modal=win.grab_current()
            try:
                inspect(modal,"specs",btn(modal,tr("Начать","Start")))
                prompt=next(w for w in walk(modal) if isinstance(w,tk.Text)).get("1.0","end")
                assert prompt.startswith("Playwright Test") and "AppContainer" in prompt[:200]
                assert "click.spec.ts" in prompt[:350]
            finally:
                modal.destroy()
        win.after(100,cancel_specs)
        btn(win,tr("Начать","Start")).invoke()
        assert not q.snapshot()
        import chatgpt_link
        from saved_connection import Settings
        from types import SimpleNamespace
        words=controls.words(lang)["setup"]
        words.update(manage=tr("Управление","Manage"),tray=tr("В трей","To tray"))
        app=SimpleNamespace(r=win,t=words,lang=lang,manage=lambda:None,minimize=lambda:None,
                            settings=Settings(base))
        panel=chatgpt_link.Panel(app)
        panel.journal.start()
        healthy=dict(state="ok",ready=True,control=True,mcp=True,age=5,errors=0,route=True)
        panel.journal.observe(healthy)
        panel.journal.observe(dict(healthy,state="control",control=False,ready=False,age=51,errors=1))
        panel.journal.observe(dict(healthy,errors=1))
        panel.status.configure(text=panel.journal.status(lang))
        inspect(panel.r,"tunnel",panel.diagnostic)
        panel.diagnostic.invoke()
        inspect(panel.details,"health",panel.details.report)
        assert tr("Связь восстановлена","Connection restored") in panel.details.report.get("1.0","end")
        panel.details.destroy()
        panel.close()
        assert not errors,errors
        print("DPI_UI_OK",lang,dpi or "native","light" if light_session else "dark",flush=True)


if __name__=="__main__":
    controls.enable_dpi()
    import gc
    for dpi in (0,96,120,144):
        for lang in ("ru","en"):
            for light in (False,True):
                run(lang,dpi,light_session=light)
                gc.collect()
