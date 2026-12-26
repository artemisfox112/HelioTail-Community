"""Hybrid runs with a real owner queue, an independent MCP peer and a fake CLI."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
from agent_teams import Queue
from team_auto import Run
from team_clients import DESKTOP, DESKTOP_BIN
import team_checkpoint as cp
import team_desktop as desk
from team_usage import duration_label


def payload(prompt):
    return json.loads(prompt.split("\n",1)[1])


class DesktopBatch(unittest.TestCase):
    def test_long_turn_display(self):
        for ms,lang,want in [(59994,"ru","59,99 с"),(59995,"en","1:00.00"),
                             (61005,"en","1:01.01"),(3599995,"ru","1:00:00,00"),
                             (3600000,"en","1:00:00.00"),(7321456,"ru","2:02:01,46")]:
            with self.subTest(ms=ms):
                self.assertEqual(duration_label(ms,lang),want)

    def setUp(self):
        base=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root=base/"project"
        root.mkdir()
        self.source=root/"source.py"
        self.source.write_bytes(b"x = 1\n")
        self.owner=Queue(community.Workspace(root),base/"jobs.sqlite")
        self.peer=Queue(community.Workspace(root),self.owner.db)
        self.prompts=[]

    @contextmanager
    def client(self,provider,binary,stop):
        self.assertEqual(provider,"Codex")
        prompts=self.prompts
        class FakeCodex:
            model="test"
            usage={"totalTokens":7}
            def prepare(self):pass
            def limits(self):
                return {"week":[90,time.time()+900]}
            def ask(self,prompt):
                data=payload(prompt)
                prompts.append(data)
                if "files" in data:
                    return json.dumps(dict(decision="approve",reason="Checked"))
                return json.dumps(dict(content="x = 3\n" if data["feedback"] else "x = 2\n"))
        yield FakeCodex()

    def launch(self,writer="Codex",reviewer=DESKTOP,paused=None):
        if paused is None:
            self.job=self.owner.start_many(["source.py"],"Set x",writer=writer,reviewer=reviewer,rounds=2)
        run=Run(self.owner,self.job,{"Codex":"stub",DESKTOP:DESKTOP_BIN},self.client)
        if paused is not None:
            cp.resume(run,paused)
        self.runner=run.start()
        self.addCleanup(run.thread.join,5)
        self.addCleanup(run.cancel.set)
        deadline=time.monotonic()+5
        while not self.peer.snapshot().get("runner"):
            self.assertTrue(run.thread.is_alive() and time.monotonic()<deadline,run.error)
            time.sleep(.02)

    def claim(self,**scope):
        turn=desk.call(self.peer,dict(action="claim",wait_seconds=5,**scope))
        self.assertTrue(turn["available"],(turn["state"],self.runner.error))
        return turn

    def submit(self,turn,action,text,**options):
        return desk.call(self.peer,dict(job=turn["job"],lease=turn["lease"],action=action,text=text,**options))

    def ready(self,turn,expected):
        self.runner.thread.join(5)
        self.assertFalse(self.runner.thread.is_alive())
        self.assertIsNone(self.runner.error)
        j=self.owner.snapshot()
        self.assertEqual(j["state"],"ready")
        self.assertNotIn("desktop_turn",j)
        self.assertNotIn(DESKTOP,j["quotas"])
        self.assertEqual(j["drafts"],{"source.py":expected})
        self.assertEqual(self.source.read_bytes(),b"x = 1\n")
        end=desk.call(self.peer,dict(action="claim",job=turn["job"],wait_seconds=0))
        self.assertEqual((end["available"],end["state"]),(False,"ready"))
        return j

    def test_desktop_writes_codex_reviews(self):
        self.launch(writer=DESKTOP,reviewer="Codex")
        turn=self.claim()
        self.assertEqual(turn["role"],"writer")
        self.assertEqual(payload(turn["prompt"])["original"],"x = 1\n")
        ack=self.submit(turn,"draft","x = 4\n")
        self.assertEqual((ack["state"],ack["next"]),("ready",desk.STOP))
        j=self.ready(turn,"x = 4\n")
        self.assertEqual(self.prompts[0]["files"][0]["draft"],"x = 4\n")
        self.assertEqual([r["provider"] for r in j["history"]],[DESKTOP,"Codex"])
        self.assertIsNone(j["history"][0]["usage"])

    def test_desktop_revision_reaches_codex_and_returns_to_same_chat(self):
        self.launch()
        first=self.claim()
        self.assertEqual(first["role"],"reviewer")
        self.assertEqual(payload(first["prompt"])["files"][0]["draft"],"x = 2\n")
        ack=self.submit(first,"revise","Set x to 3",files=["source.py"])
        self.assertEqual((ack["state"],ack["next"]),("received",desk.AGAIN))
        second=self.claim(job=ack["job"])
        self.assertEqual(first["job"],second["job"])
        self.assertNotEqual(first["lease"],second["lease"])
        self.assertEqual(second["round"],2)
        self.assertIn("Set x to 3",self.prompts[1]["feedback"])
        self.assertEqual(payload(second["prompt"])["files"][0]["draft"],"x = 3\n")
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            self.submit(first,"approve","Late answer")
        end=self.submit(second,"approve","Checked")
        self.assertEqual((end["state"],end["next"]),("ready",desk.STOP))
        j=self.ready(second,"x = 3\n")
        self.assertEqual([r["decision"] for r in j["history"]],["draft","revise","draft","approve"])

    def test_resume_requires_fresh_chat_and_reuses_codex_draft(self):
        self.launch()
        old=self.claim()
        cp.pause(self.owner,self.job)
        paused=self.owner.snapshot()
        self.assertNotIn("desktop_turn",paused)
        self.launch(paused=paused)
        new=self.claim()
        self.assertNotEqual(old["job"],new["job"])
        self.assertEqual(desk.call(self.peer,dict(action="claim",job=old["job"]))["state"],"stopped")
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            self.submit(old,"approve","Late answer")
        self.submit(new,"approve","Checked again")
        self.ready(new,"x = 2\n")
        self.assertEqual(len(self.prompts),1)

    def test_stop_rejects_late_answer(self):
        self.launch()
        turn=self.claim()
        self.owner.stop(self.job)
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            self.submit(turn,"approve","Late answer")
        self.runner.thread.join(5)
        self.assertFalse(self.runner.thread.is_alive())
        self.assertFalse(self.peer.snapshot())
        self.assertEqual(self.source.read_bytes(),b"x = 1\n")
