"""Exercise native setup and manager in an isolated profile, without client access."""
from contextlib import ExitStack
from pathlib import Path
import gc
import sys
import tempfile
import time
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import configure,clients,controls,management,agent_teams,chatgpt_link,team_view
from saved_connection import Settings


def walk(w):
    for child in w.winfo_children():
        if not isinstance(child,tk.Toplevel):
            yield child
            yield from walk(child)


def run(lang,dpi,capture=None):
    with ExitStack() as stack:
        base=Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        project=base/"Orion"
        project.mkdir()
        (project/"note.txt").write_text("Hello")
        stack.enter_context(patch.object(agent_teams,"BASE",base/"state"))
        stack.enter_context(patch.object(management,"BASE",base))
        stack.enter_context(patch.object(management,"data_file",return_value=base/"monitor.sqlite"))
        stack.enter_context(patch.object(management,"Vault",return_value=management.Vault(base)))
        stack.enter_context(patch.object(configure.messagebox,"askyesno",return_value=False))
        stack.enter_context(patch.object(configure.messagebox,"showerror",side_effect=AssertionError))
        errors=[]
        r=tk.Tk()
        r.report_callback_exception=lambda t,v,tb:errors.append(str(v))
        stack.callback(r.destroy)
        if dpi:r.tk.call("tk","scaling",dpi/72)
        app=configure.Setup(r,lang,clients.locations(base,base),Settings(base))

        def inspect(w,kind):
            w.update_idletasks()
            w.update()
            assert not errors,errors
            assert w.winfo_ismapped(),kind
            if capture:capture(w,kind)
            width,height=controls.work_area(w)
            assert w.winfo_width()<=width and w.winfo_height()<=height-30,(kind,w.geometry(),width,height)
            for btn in walk(w):
                if not isinstance(btn,tk.Button) or not btn.winfo_manager():continue
                if btn.winfo_manager()=="place":
                    assert 0<=btn.winfo_x()<=w.winfo_width()-btn.winfo_width()+1,kind
                    assert 0<=btn.winfo_y()<=w.winfo_height()-btn.winfo_height()+1,kind
                else:
                    assert btn.winfo_ismapped() and btn.winfo_width()+1>=btn.winfo_reqwidth(),(kind,btn["text"],btn.winfo_width(),btn.winfo_reqwidth())
        inspect(r,"home")
        app.folder="D:\\Projects\\"+"Научная журналистика\\"*6+"Orion"
        app.process_count=123
        app.available=True
        app.group=True
        app.draw()
        inspect(r,"group")
        app.group=False
        app.process_count=0
        app.available=None
        app.folder=str(project)
        for page in ("access","help","done","home"):
            app.page=page
            app.draw()
            if page!="home":inspect(r,page)
        app.busy=True
        app.draw()
        assert not app.buttons
        inspect(r,"busy")
        app.busy=False
        app.draw()
        app.buttons["teams"].invoke()
        win=app.teams[project]
        inspect(win,"editor")
        app.buttons["teams"].invoke()
        assert list(app.teams.values())==[win]
        win.destroy()
        assert not app.teams
        panel=app.panel=chatgpt_link.Panel(app)
        inspect(panel.r,"connect")
        panel.team.invoke()
        win=app.teams[project]
        assert win.master is panel.r
        win.update()
        win.destroy()
        r.update()
        assert not app.teams and r.grab_current()==panel.r
        panel.close()
        m=management.Manager(app,r,"tasks")
        with m.db:
            for k,proj in (("a","Orion"),("b","HelioTail"),("c","Studio")):
                m.db.execute("INSERT INTO live VALUES(?,?,?,?,0)",(k,int(time.time()),proj,""))
                m.db.execute("INSERT INTO process_info VALUES(?,?,?,?)",(k,"preview",90,5))
        m.show("tasks")
        m.query.set("orioN")
        assert m.view.get_children()==("a",)
        m.clear.invoke()
        m.view.selection_set("a")
        inspect(m.w,"processes")
        assert m.stop_selected["state"]=="normal"
        m.pages["journal"].invoke()
        with m.db:
            for name in ("Run","Read"):
                m.db.execute("INSERT INTO events VALUES(?,?,?)",(int(time.time()),name,"OK"))
        m.refresh()
        m.query.set("run")
        assert len(m.view.get_children())==1
        m.query.set("")
        assert m.view.item(m.view.get_children()[0],"values")[1]=="Read"
        inspect(m.w,"journal")
        m.cycle(-1)
        inspect(m.w,"updates")
        m.show("trash")
        inspect(m.w,"trash")
        assert m.action_button["state"]=="disabled"
        m.show("vault")
        m.add()
        dlg=m.key_window
        inspect(dlg,"key")
        inputs=[c for c in walk(dlg) if isinstance(c,tk.Entry) and not isinstance(c,ttk.Combobox)]
        assert len(inputs)==2 and inputs[-1]["show"]
        save=next(x for x in walk(dlg) if isinstance(x,tk.Button) and x["text"] in ("Save","Сохранить"))
        save.invoke()
        assert dlg.winfo_exists() and not m.keys.metadata()
        inputs[0].insert(0,"demo")
        inputs[1].insert(0,"synthetic-key")
        next(x for x in walk(dlg) if isinstance(x,ttk.Combobox)).current(0)
        save.invoke()
        assert not dlg.winfo_exists() and r.grab_current() is m.w
        assert m.view.get_children()==("demo",)
        m.close()
        assert not any("refresh" in str(r.tk.call("after","info",name))
                       for name in r.tk.call("after","info"))
        assert not errors,errors
        print("SHELL_UI_OK",lang,dpi or "native",flush=True)


if __name__=="__main__":
    controls.enable_dpi()
    for dpi in (0,96,120,144):
        for lang in ("ru","en"):
            run(lang,dpi)
            gc.collect()
    # Stress the layout without changing the owner's display settings.
    with patch.object(controls,"work_area",return_value=(1280,680)), \
         patch.object(team_view,"work_area",return_value=(1280,680)), \
         patch.object(management,"work_area",return_value=(1280,680)):
        for lang in ("ru","en"):
            run(lang,144)
            gc.collect()
