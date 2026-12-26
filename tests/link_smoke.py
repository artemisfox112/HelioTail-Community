"""Exercise the actual Tk session and HTTP sampler with a loopback-only fake runtime."""
from pathlib import Path
import sys
import threading
import time
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parent)]
import controls
import chatgpt_link as link
from saved_connection import Settings
import test_link_health as fixture


def run():
    controls.enable_dpi()
    root=tk.Tk()
    root.withdraw()
    errors=[]
    root.report_callback_exception=lambda t,v,tb:errors.append(str(v))
    f=fixture.LocalServer()
    release=threading.Event()
    def wait(predicate):
        deadline=time.monotonic()+7
        while True:
            root.update()
            assert not errors,errors
            if predicate():
                return
            assert time.monotonic()<deadline, (panel.journal.rows,f.paths)
            time.sleep(.015)

    def fake(*args):
        return SimpleNamespace(job=SimpleNamespace(done=threading.Event()),
                               health=f.file,close=lambda:None)

    try:
        f.setUp()
        words=controls.words("en")["setup"]
        words.update(manage="Manage",tray="To tray")
        app=SimpleNamespace(r=root,t=words,lang="en",manage=lambda:None,minimize=lambda:None,
                            settings=Settings(f.file.parent),entry={})
        panel=app.panel=link.Panel(app)
        panel.r.withdraw()
        with patch.object(link,"Connection",side_effect=fake):
            # A stale failure from a previous connection cannot change this session.
            started=threading.Event()
            def delayed(path):
                started.set()
                release.wait(5)
                return dict(state="local",ready=False)
            with patch.object(link.link_health,"probe",side_effect=delayed):
                panel.start()
                assert started.wait(2)
                panel.stop()
            panel.start()
            release.set()
            wait(lambda:panel.journal.current["state"]=="ok")
            assert "local" not in [r["state"] for r in panel.journal.rows]
            assert panel.status["text"]==words["ready"]
            panel.diagnostic.invoke()
            f.responses["/health?details=true"]=(503,fixture.body("bad"))
            wait(lambda:panel.journal.current["state"]=="control")
            assert "unavailable" in panel.status["text"]
            f.responses["/health?details=true"]=(200,fixture.body())
            wait(lambda:"Connection restored" in panel.details.report.get("1.0","end"))
            panel.conn.job.done.set()
            wait(lambda:panel.conn is None)
            assert panel.journal.current["state"]=="exit" and not panel.timer
            panel.close()
        saved=link.link_health.Journal(app.settings.path.parent)
        assert [r["state"] for r in saved.rows]==["start","stop","start","ok","control","ok","exit"]
        assert fixture.PRIVATE not in saved.path.read_text("utf8")
        assert saved.clear()
        assert not errors,errors
        print("LINK_UI_OK stale, stopped, ready, disconnected, recovered, exited, reloaded, cleared")
    finally:
        release.set()
        root.destroy()
        f.doCleanups()


if __name__=="__main__":
    run()
