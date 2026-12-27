"""Offline recovery, amendments and races, using actual SQLite files."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import agent_teams as at
import team_auto as auto
import team_checkpoint as cp
from team_usage import checkpoint_label


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name).resolve()
        self.root=home/"project"
        self.root.mkdir()
        self.paths=["a.txt","b.txt"]
        self.db=home/"queue.sqlite"
        for path in self.paths:
            (self.root/path).write_text("base")
        self.reopen()
        self.calls=[]
        self.hook=lambda name:None
        self.left=90

    def reopen(self):
        self.q=at.Queue(community.Workspace(self.root),self.db)

    def start(self,**kwargs):
        self.job=self.q.start_many(self.paths,"edit",parallel=1,rounds=1,**kwargs)

    def runner(self):
        return auto.Run(self.q,self.job,{"Codex":True,"Gemini":True},self.client)

    @contextmanager
    def client(self,p,b,stop):
        owner=self
        class Agent:
            model=p
            usage=None
            def prepare(self):pass
            def limits(self):
                return {"week":[owner.left,time.time()+900],"5h":[owner.left,time.time()+800]}
            def ask(self,text):
                data=json.loads(text.split("\n",1)[1])
                name=data.get("path","review")
                owner.calls.append(name)
                owner.hook(name)
                if name=="review":
                    return '{"decision":"approve","reason":"ok"}'
                return json.dumps(dict(content="base "+" ".join(data["owner_updates"])+"!"))
        yield Agent()

    def interrupt(self,name):
        if name=="b.txt":
            raise ConnectionResetError()

    def test_disconnect_resume_skips_saved(self):
        self.start()
        self.hook=self.interrupt
        self.runner().run()
        self.reopen()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"paused")
        self.assertEqual(checkpoint_label(j,"ru"),"Сохранено 1/2")
        working=[]
        def inspect(name):
            if name=="review":
                from team_monitor import rows
                current=self.q.snapshot()
                working.extend(r["key"] for r in rows(current,[],lambda ru,en:en,time.time()) if r["busy"])
        self.hook=inspect
        run=cp.resume(self.runner(),j)
        with self.assertRaises(ValueError):
            cp.resume(self.runner(),j)
        run.run()
        j=self.q.snapshot()
        self.assertEqual(self.calls,["a.txt","b.txt","b.txt","review"])
        self.assertEqual(working,[("reviewer","")])
        self.assertNotIn("decision",j["history"][1])
        self.assertEqual(j["state"],"ready")
        self.assertEqual(j["calls"],j["limit"])
        self.assertEqual((self.root/"a.txt").read_text(),"base")
        self.q.apply(self.job,j["drafts"])

    def test_late_answer_after_pause(self):
        self.start()
        entered,release=threading.Event(),threading.Event()
        def hold(name):
            entered.set()
            release.wait(6)
        self.hook=hold
        run=self.runner().start()
        try:
            self.assertTrue(entered.wait(4))
            cp.pause(self.q,self.job)
            self.hook=lambda name:None
            cp.resume(self.runner(),self.q.snapshot()).run()
            before=self.q.snapshot()
            self.assertEqual(before["state"],"ready")
        finally:
            release.set()
            run.thread.join(6)
        self.assertEqual(before,self.q.snapshot())

    def test_new_note_during_review_invalidates_approval(self):
        self.start()
        def amend(name):
            if name=="review" and self.calls.count(name)==1:
                cp.steer(self.q,self.job,"new")
        self.hook=amend
        self.runner().run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"ready")
        self.assertEqual(j["calls"],6)
        self.assertTrue(j["history"][2]["superseded"])
        self.assertEqual(set(j["drafts"].values()),{"base new!"})
        with self.assertRaises(ValueError):
            cp.steer(self.q,self.job,"late")

    def test_note_at_pause_and_change_before_confirmation(self):
        self.start()
        cp.pause(self.q,self.job)
        before=self.q.snapshot()
        cp.steer(self.q,self.job,"amend")
        with self.assertRaises(ValueError):
            cp.resume(self.runner(),before)
        for invalid in (""," ","x"*1001,"\0"):
            with self.assertRaises(ValueError):
                cp.steer(self.q,self.job,invalid)
        self.assertIn("update pending",checkpoint_label(self.q.snapshot(),"en"))
        cp.resume(self.runner(),self.q.snapshot()).run()
        self.assertEqual(self.q.snapshot()["drafts"]["a.txt"],"base amend!")

    def test_changed_sources_or_tests(self):
        (self.root/"test_ok.py").write_text("pass")
        self.start(tests=["test_ok.py"])
        cp.pause(self.q,self.job)
        for name in ("b.txt","test_ok.py"):
            p=self.root/name
            original=p.read_bytes()
            p.write_text("changed")
            with self.assertRaises(ValueError):
                cp.resume(self.runner(),self.q.snapshot())
            p.write_bytes(original)
        self.assertFalse(self.calls)

    def test_terminated_runner_and_quota(self):
        self.start()
        with patch.object(cp,"lost",return_value=True):
            self.assertEqual(self.q.call("writer",dict(action="status"))["state"],"paused")
        self.left=10
        cp.resume(self.runner(),self.q.snapshot()).run()
        self.assertEqual(self.q.snapshot()["stage"],"RESERVE_REACHED")
        self.assertFalse(self.calls)

    def test_stopped_is_not_resumable(self):
        self.start()
        cp.pause(self.q,self.job)
        j=self.q.snapshot()
        self.q.stop(self.job)
        with self.assertRaises(ValueError):
            cp.resume(self.runner(),j)
        self.assertFalse(self.q.snapshot())
