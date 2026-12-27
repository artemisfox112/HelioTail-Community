"""Exercise the actual window and separate stdio roles with a synthetic project."""
from contextlib import ExitStack
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import community
import agent_teams
import pro_tools
import team_view


def descendants(w):
    for child in w.winfo_children():
        yield child
        yield from descendants(child)


def button(window, caption):
    return next(w for w in descendants(window)
                if isinstance(w,tk.Button) and w["text"]==caption)


def run(lang,capture=None):
    with ExitStack() as stack:
        base=Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        project=base/"Orion"
        project.mkdir()
        target=project/"demo.json"
        target.write_text('{"score":0}',encoding="utf8")
        stack.enter_context(patch.object(agent_teams,"BASE",base/"LocalCommanderCommunity"))
        stack.enter_context(patch.object(team_view.filedialog,"askopenfilename",return_value=str(target)))
        stack.enter_context(patch.object(team_view.messagebox,"askyesno",return_value=True))
        errors=[]
        stack.enter_context(patch.object(team_view.messagebox,"showerror",
                                         side_effect=lambda *a,**kw:errors.append(str(a))))
        root=tk.Tk()
        root.withdraw()
        stack.callback(root.destroy)
        root.report_callback_exception=lambda t,v,tb:errors.append(str(v))
        center=pro_tools.show_center(root,lang,str(project))
        center.withdraw()
        # Exercise the actual bound callbacks without focusing the user's window
        # or injecting system keystrokes. Keep the real Tk bindings in place.
        shortcuts={}
        bind=tk.Text.bind
        def watch(widget,sequence=None,func=None,add=None):
            if sequence in ("<Control-Return>","<Control-KP_Enter>") and func:
                shortcuts[widget,sequence]=func
            return bind(widget,sequence,func,add)
        with patch.object(tk.Text,"bind",watch):
            button(center,"Agent Teams").invoke()
        win=next(w for w in center.winfo_children() if isinstance(w,tk.Toplevel))
        win.withdraw()
        ru=lang=="ru"
        button(win,"Файл…" if ru else "File…").invoke()
        editor=next(w for w in descendants(win) if isinstance(w,tk.Text) and str(w["state"])=="normal")
        editor.insert("1.0","Set score to 1")
        start=button(win,"Начать" if ru else "Start")
        jump=button(win,"К правкам" if ru else "View edits")
        assert start.winfo_manager() and not jump.winfo_manager()
        for sequence in ("<Control-Return>","<Control-KP_Enter>"):
            assert editor.bind(sequence)
            with patch.object(team_view.messagebox,"askyesno",return_value=False) as confirm:
                assert shortcuts[editor,sequence](None)=="break"
                confirm.assert_called_once()
            assert not win.schedule.board.q.snapshot()
            assert editor.get("1.0","end-1c")=="Set score to 1"
        start.invoke()
        assert not errors,errors

        def client(role):
            p=stack.enter_context(subprocess.Popen(
                [sys.executable,"-I","-B","-X","utf8",str(ROOT/"community.py"),
                 "--root",str(project),"--team-role",role],
                env=dict(os.environ,LOCALAPPDATA=str(base)),
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="utf8"))
            stack.callback(p.kill)
            def request(method,params,ident=1):
                req=dict(jsonrpc="2.0",method=method,params=params)
                if ident:
                    req["id"]=ident
                p.stdin.write(json.dumps(req)+"\n")
                p.stdin.flush()
                if ident:
                    res=json.loads(p.stdout.readline())["result"]
                    assert not res.get("isError"),res
                    return res
            request("initialize",dict(protocolVersion="2025-03-26"))
            request("notifications/initialized",{},None)
            def call(action,task=None,**data):
                if task:
                    data.update(job=task["job"],lease=task["lease"])
                out=request("tools/call",dict(name="delegate_task",arguments=dict(action=action,**data)))
                return json.loads(out["content"][0]["text"])
            return call

        writer=client("writer")
        reviewer=client("reviewer")
        for score in [2,1]:
            task=writer("claim")
            assert task["available"]
            if score==1:
                assert task["feedback"]=="Wrong score"
            writer("progress",task,percent=80)
            writer("draft",task,text=json.dumps({"score":score}))
            task=reviewer("claim")
            correct=json.loads(task["draft"])["score"]==1
            reviewer("approve" if correct else "revise",task,text="OK" if correct else "Wrong score")
        assert writer("status")["state"]=="ready"
        assert json.loads(target.read_text())["score"]==0
        apply=button(win,"Применить" if ru else "Apply")
        deadline=time.monotonic()+4
        while str(apply["state"])!="normal" and time.monotonic()<deadline:
            root.update()
            time.sleep(.025)
        assert str(apply["state"])=="normal" and apply.winfo_manager(),errors
        assert not start.winfo_manager() and jump.winfo_manager()
        with patch.object(start,"invoke") as launch:
            assert shortcuts[editor,"<Control-Return>"](None)=="break"
            launch.assert_not_called()
        preview=next(w for w in descendants(win) if isinstance(w,tk.Text) and "chunk" in w.tag_names())
        assert str(preview["state"])=="disabled"
        for tag,line in (("remove","-"+repr('{"score":0}')),("add","+"+repr(json.dumps({"score":1})))):
            bounds=preview.tag_ranges(tag)
            assert len(bounds)==2 and preview.get(*bounds).strip()==line,(tag,bounds)
        assert preview.get("first_change","first_change lineend")=="--- demo.json"
        with patch.object(preview,"yview",wraps=preview.yview) as scroll:
            jump.invoke()
            scroll.assert_called_once_with("first_change")
        if capture:
            win.deiconify()
            root.update()
            capture(win,"review")
            win.withdraw()
        assert writer("status")["state"]=="ready" and json.loads(target.read_text())["score"]==0
        apply.invoke()
        assert not errors,errors
        assert start.winfo_manager() and not jump.winfo_manager() and not apply.winfo_manager()
        assert json.loads(target.read_text())["score"]==1
        assert reviewer("status")["state"]=="idle"
        print("TEAM_UI_STDIO_OK",lang,flush=True)
        # Reuse the same window and buttons, but never start a vendor CLI in CI.
        from contextlib import contextmanager
        import team_auto
        @contextmanager
        def client(name,binary,stop):
            class Agent:
                model=name
                usage={"totalTokens":400}
                def prepare(self):pass
                def limits(self):
                    return {"week":[85,time.time()+900],"5h":[70,time.time()+600]}
                def ask(self,text):
                    payload=json.loads(text.split("\n",1)[1])
                    if payload.get("goal")=="Fix the score":
                        assert "private test log" not in text
                        if "files" in payload:
                            assert len(attempts)==2
                            return json.dumps(dict(decision="approve",reason="ok"))
                        if attempts:
                            assert "test_score.py" in payload["feedback"]
                            assert "score.test." in payload["feedback"]
                        attempts.append(payload["path"])
                        return json.dumps(dict(content=json.dumps(dict(score=len(attempts)))))
                    if payload.get("goal")=="Plan demo.json":
                        if "paths" in payload:
                            seen.append(payload)
                            return json.dumps(dict(items=[dict(path="demo.json",provider="Gemini",task=instruction)]))
                        if "files" in payload:
                            assert name=="Codex" and len(payload["files"])==1
                            assert payload["files"][0]["task"]==edited
                            return json.dumps(dict(decision="approve",reason="ok"))
                        assert name=="Gemini" and payload["task"]==edited
                        return json.dumps(dict(content='{"planned":true}'))
                    if payload.get("goal")=="Recheck one":
                        if "files" in payload:
                            reviews.append(payload["files"])
                            assert name=="Codex" and len(payload["files"])==2
                            if len(reviews)==1:
                                return json.dumps(dict(decision="revise",reason="change only second",files=["second.json"]))
                            return json.dumps(dict(decision="approve",reason="ok"))
                        writers.append((payload["path"],name))
                        return json.dumps(dict(content=json.dumps(dict(writer=name,updated=bool(payload["feedback"])))))
                    if payload.get("goal")=="Update pair":
                        if "files" in payload:
                            assert name=="Codex" and len(payload["files"])==2
                            return json.dumps({"decision":"approve","reason":"ok"})
                        return json.dumps({"content":json.dumps({"owner":name})})
                    if name=="Codex":
                        return json.dumps({"content":'{"score":2}'})
                    return json.dumps({"decision":"approve","reason":"ok"})
            yield Agent()
        stack.enter_context(patch.dict(os.environ,HELIOTAIL_CODEX=str(base/"codex.exe"),
                                      HELIOTAIL_AGY=str(base/"agy.exe")))
        stack.enter_context(patch.object(team_view,"executable",side_effect=lambda f,n:(f,"mock")))
        stack.enter_context(patch.object(team_view,"Run",
            side_effect=lambda q,j,b:team_auto.Run(q,j,b,client)))
        toggle=next(w for w in descendants(win) if isinstance(w,tk.Checkbutton))
        toggle.invoke()
        editor=next(w for w in descendants(win) if isinstance(w,tk.Text) and str(w["state"])=="normal")
        editor.delete("1.0","end")
        editor.insert("1.0","Set score to 2")
        button(win,"Начать" if ru else "Start").invoke()
        deadline=time.monotonic()+7
        while str(apply["state"])!="normal" and time.monotonic()<deadline:
            root.update()
            time.sleep(.025)
        assert not errors,errors
        assert str(apply["state"])=="normal"
        assert json.loads(target.read_text())["score"]==1
        assert any("800" in str(w["text"]) for w in descendants(win) if isinstance(w,tk.Label))
        apply.invoke()
        assert json.loads(target.read_text())["score"]==2
        print("TEAM_AUTO_UI_OK",lang,flush=True)
        from tkinter import ttk
        extra=project/"second.json"
        extra.write_text("{}")
        stack.enter_context(patch.object(team_view.filedialog,"askopenfilenames",return_value=[str(extra)]))
        button(win,"+ Файлы…" if ru else "+ Files…").invoke()
        options=[w for w in descendants(win) if isinstance(w,ttk.Combobox)]
        # Select by role. Fallback and resource options may precede the role row.
        writers_box=next(w for w in options if "Codex + Gemini" in w["values"])
        review_box=next(w for w in options if "Claude Code" in w["values"] and
                        w.master==writers_box.master and w is not writers_box)
        rounds_label=next(w for w in writers_box.master.winfo_children() if isinstance(w,tk.Label)
                          and w["text"]==("Раунды" if ru else "Rounds"))
        fields=writers_box.master.winfo_children()
        rounds_box=fields[fields.index(rounds_label)+1]
        assert isinstance(rounds_box,ttk.Combobox) and rounds_box.master is writers_box.master
        writers_box.set("Codex + Gemini")
        review_box.set("Codex")
        editor.delete("1.0","end")
        editor.insert("1.0","Update pair")
        button(win,"Начать" if ru else "Start").invoke()
        deadline=time.monotonic()+7
        while str(apply["state"])!="normal" and time.monotonic()<deadline:
            root.update()
            time.sleep(.025)
        assert not errors,errors
        assert str(apply["state"])=="normal"
        text="Файлы 2/2" if ru else "Files 2/2"
        assert any(text in str(w["text"]) for w in descendants(win) if isinstance(w,tk.Label))
        assert json.loads(target.read_text())["score"]==2
        apply.invoke()
        assert json.loads(target.read_text())["owner"]=="Codex"
        assert json.loads(extra.read_text())["owner"]=="Gemini"
        print("TEAM_BATCH_UI_OK",lang,flush=True)
        writers,reviews=[],[]
        rounds_box.current(1)
        route=button(win,"Назначить…" if ru else "Assign…")
        assert str(route["state"])=="normal"
        route.invoke()
        dlg=next(w for w in descendants(win) if isinstance(w,tk.Toplevel))
        boxes=[w for w in descendants(dlg) if isinstance(w,ttk.Combobox)]
        assert len(boxes)==2
        boxes[0].set("Gemini")
        boxes[1].set("Codex")
        button(dlg,"Сохранить" if ru else "Save").invoke()
        editor.delete("1.0","end")
        editor.insert("1.0","Recheck one")
        with patch.object(team_view.messagebox,"askyesno",return_value=True) as confirm:
            button(win,"Начать" if ru else "Start").invoke()
            assert not errors,errors
            shown=confirm.call_args.args[1]
            assert "demo.json   →   Gemini" in shown and "second.json   →   Codex" in shown
        assert str(route["state"])=="disabled"
        deadline=time.monotonic()+9
        while str(apply["state"])!="normal" and time.monotonic()<deadline:
            root.update()
            time.sleep(.025)
        assert not errors,errors
        assert str(apply["state"])=="normal"
        assert sorted(writers[:2])==[("demo.json","Gemini"),("second.json","Codex")]
        assert writers[2:]==[("second.json","Codex")] and len(reviews)==2
        text="Доработка 1/1" if ru else "Rework 1/1"
        assert any(text in str(w["text"]) for w in descendants(win) if isinstance(w,tk.Label))
        apply.invoke()
        assert json.loads(target.read_text())==dict(writer="Gemini",updated=False)
        assert json.loads(extra.read_text())==dict(writer="Codex",updated=True)
        button(win,"Очистить" if ru else "Clear").invoke()
        assert str(route["state"])=="disabled"
        button(win,"Файл…" if ru else "File…").invoke()
        route.invoke()
        dlg=next(w for w in descendants(win) if isinstance(w,tk.Toplevel))
        box=next(w for w in descendants(dlg) if isinstance(w,ttk.Combobox))
        assert box.current()==0 and "Codex" in box.get()
        button(dlg,"Отмена" if ru else "Cancel").invoke()
        print("TEAM_ASSIGN_AND_REWORK_OK",lang,flush=True)

        import team_plan_view,team_planner
        from functools import partial
        seen=[]
        instruction="Поставить флаг" if ru else "Set the flag"
        edited=instruction+"!"
        stack.enter_context(patch.object(team_plan_view,"refine",partial(team_planner.refine,factory=client)))
        def wait(predicate):
            deadline=time.monotonic()+7
            while not predicate() and time.monotonic()<deadline and not errors:
                root.update()
                time.sleep(.025)
            assert not errors,errors
            assert predicate()
        editor.delete("1.0","end")
        editor.insert("1.0","Plan demo.json")
        plan=button(win,"Составить план…" if ru else "Plan…")
        plan.invoke()
        dlg=next(w for w in descendants(win) if isinstance(w,tk.Toplevel))
        tree=next(w for w in descendants(dlg) if isinstance(w,ttk.Treeview))
        wait(lambda:len(tree.get_children())==2)
        assert tree.set("demo.json","use")=="✓"
        assert not seen
        tree.selection_set("second.json")
        root.update()
        def action(caption):
            return next(w for w in descendants(dlg) if isinstance(w,ttk.Button) and w["text"]==caption)
        action("Убрать из списка" if ru else "Remove from list").invoke()
        assert tree.get_children()==("demo.json",)
        refine=action("Уточнить через Codex…" if ru else "Refine with Codex…")
        with patch.object(team_view.messagebox,"askyesno",return_value=False):
            refine.invoke()
        assert not seen
        refine.invoke()
        note=next(w for w in descendants(dlg) if isinstance(w,tk.Text))
        wait(lambda:note.get("1.0","end-1c")==instruction)
        assert seen==[dict(goal="Plan demo.json",paths=["demo.json"])]
        note.insert("end","!")
        action("Использовать план" if ru else "Use plan").invoke()
        assert not errors,errors
        assert writer("status")["state"]=="idle"
        before=target.read_bytes()
        target.write_bytes(before+b" ")
        button(win,"Начать" if ru else "Start").invoke()
        assert len(errors)==1 and writer("status")["state"]=="idle"
        errors.clear()
        target.write_bytes(before)
        button(win,"Начать" if ru else "Start").invoke()
        wait(lambda:str(apply["state"])=="normal")
        assert target.read_bytes()==before
        apply.invoke()
        assert json.loads(target.read_text())=={"planned":True}
        print("TEAM_PLANNER_UI_OK",lang,flush=True)
        attempts=[]
        local=project/"test_score.py"
        local.write_text("import json,unittest\nfrom pathlib import Path\nclass Case(unittest.TestCase):\n"
                         "    def test_score(self):\n        self.assertEqual(json.loads(Path('demo.json').read_text())['score'],2,'private test log')\n")
        editor.delete("1.0","end")
        editor.insert("1.0","Fix the score")
        rounds_box.current(0)
        selection=[str(local)]
        engine=next(w for w in options if "pytest" in w["values"])
        javascript=next(w for w in options if "node:test" in w["values"])
        plugins=[w for w in descendants(win) if isinstance(w,tk.Checkbutton) and w["text"].startswith("pytest-")]
        assert engine.get()=="unittest" and javascript.get()=="node:test"
        assert set(javascript["values"])=={"node:test","Jest","Vitest","Playwright"}
        assert {w["text"] for w in plugins}=={"pytest-asyncio","pytest-mock"}
        assert all(not w.winfo_manager() and str(w["state"])=="disabled" for w in plugins)
        if ru:
            engine.set("pytest")
            js=project/"score.test.cjs"
            js.write_text("test('score',()=>expect(require('./demo.json').score).toBe(2))")
        else:
            js=project/"score.test.mjs"
            js.write_text("import data from './demo.json'; test('score',()=>expect(data.score).toBe(2))")
        selection.append(str(js))
        with patch.object(team_view.filedialog,"askopenfilenames",return_value=selection):
            button(win,"Тесты…" if ru else "Tests…").invoke()
        assert rounds_box.get()=="2",errors
        previous=target.read_bytes()
        if ru:
            for box in plugins:
                assert box.winfo_manager() and str(box["state"])=="normal"
                box.invoke()
            for runner in ("Jest","Vitest"):
                javascript.set(runner)
                with patch.object(team_view.messagebox,"askyesno",return_value=False) as consent:
                    button(win,"Начать").invoke()
                    prompt=consent.call_args.args[1]
                    assert runner in prompt and all(box["text"] in prompt for box in plugins)
                    assert writer("status")["state"]=="idle" and not attempts
            javascript.set("Jest")
        else:
            javascript.set("Vitest")
            assert all(str(box["state"])=="disabled" for box in plugins)
        with patch.object(team_view.messagebox,"askyesno",return_value=True) as confirm:
            button(win,"Начать" if ru else "Start").invoke()
            assert "test_score.py" in confirm.call_args.args[1] and "AppContainer" in confirm.call_args.args[1]
            assert ("pytest + pytest-asyncio + pytest-mock + Jest" if ru else "unittest + Vitest") in confirm.call_args.args[1]
            assert all((box["text"] in confirm.call_args.args[1])==ru for box in plugins)
        assert all(str(w["state"])=="disabled" for w in [engine,javascript,*plugins]),errors
        deadline=time.monotonic()+70
        while str(apply["state"])!="normal" and not errors and time.monotonic()<deadline:
            root.update()
            time.sleep(.025)
        assert not errors,errors
        assert attempts==["demo.json","demo.json"] and target.read_bytes()==previous,attempts
        logs="".join(w.get("1.0","end") for w in descendants(win) if isinstance(w,tk.Text))
        assert "AssertionError" in logs and ("Тесты 2/2" if ru else "Tests 2/2") in logs,logs
        apply.invoke()
        assert json.loads(target.read_text())=={"score":2}
        print("TEAM_AUTOMATIC_TEST_UI_OK",lang,flush=True)


if __name__=="__main__":
    import gc
    import controls
    controls.enable_dpi()
    for language in ("ru","en"):
        run(language)
        gc.collect()
