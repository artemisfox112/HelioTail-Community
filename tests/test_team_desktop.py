"""Desktop rendezvous tests use an isolated queue, no CLI or model calls."""
import json
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
from agent_teams import Queue
from team_clients import ProviderError
import team_checkpoint as cp
import team_desktop as desk


class DesktopTurns(unittest.TestCase):
    def setUp(self):
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        base=Path(tmp).resolve()
        self.root=base/"project"
        self.root.mkdir()
        (self.root/"test.py").write_bytes(b"x = 1\n")
        self.q=Queue(community.Workspace(self.root),base/"queue.sqlite")
        self.run_key=secrets.token_hex(16)
        self.job=self.q.start_many(["test.py"],"change x",writer="Codex",reviewer="Codex")
        self.cancel=threading.Event()
        self.run=SimpleNamespace(queue=self.q,job=self.job,key=self.run_key,cancel=self.cancel,
                                 is_set=self.cancel.is_set)
        self.worker=None
        self.addCleanup(self.stop)

    def stop(self):
        self.cancel.set()
        if self.worker:
            self.worker.join(3)

    def stage(self,role="reviewer",**fields):
        path="test.py" if role=="writer" else ""
        with self.q.transaction() as j:
            if role=="writer":
                j["assignments"]={path:desk.PROVIDER}
            elif role=="reviewer":
                j["reviewer"]=desk.PROVIDER
            elif role=="integrator":
                j["integrator"]=dict(provider=desk.PROVIDER)
            else:
                j["crew"]={role:dict(provider=desk.PROVIDER)}
            rec=dict(provider=desk.PROVIDER,round=1,version=0,role=role,path=path,**fields)
            j.update(round=1,state="reviewer" if role=="reviewer" else "writer",runner=self.run.key,
                     history=[rec],calls=1,stage="asking")
        self.answer=None
        self.failure=None
        def ask():
            try:
                self.answer=desk.ask(self.run,"text only",role,path,0)
            except Exception as exc:
                self.failure=exc
        self.worker=threading.Thread(target=ask,daemon=True)
        self.worker.start()

    def claim(self,**fields):
        return desk.call(self.q,dict(action="claim",wait_seconds=2,**fields))

    def submit(self,turn,action,**fields):
        return desk.call(self.q,dict(action=action,job=turn["job"],lease=turn["lease"],**fields))

    def finish(self,code=None):
        self.worker.join(4)
        self.assertFalse(self.worker.is_alive())
        self.assertNotIn("desktop_turn",self.q.snapshot())
        if code:
            self.assertEqual(str(self.failure),code)
        elif self.failure:
            raise self.failure

    def test_isolated_review_and_one_answer(self):
        self.assertEqual(self.claim(),dict(available=False,state="idle",next=desk.STOP))
        self.stage()
        turn=self.claim()
        self.assertTrue(turn["available"])
        self.assertEqual(turn["prompt"],"text only")
        self.assertNotIn(self.run.key,json.dumps(turn))
        self.assertNotIn(self.job,json.dumps(turn))
        self.assertFalse(self.claim(job=turn["job"])["available"])
        for bad in (dict(turn,job="0"*32),dict(turn,lease="0"*32)):
            with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
                self.submit(bad,"approve",text="ok")
        with self.assertRaisesRegex(ValueError,"WRONG_ROLE"):
            self.submit(turn,"draft",text="bad")
        with self.assertRaisesRegex(ValueError,"BAD_RESPONSE"):
            self.submit(turn,"revise",text="bad",files=["missing.py"])
        response=self.submit(turn,"revise",text="set x",files=["test.py"])
        self.assertEqual(response["job"],turn["job"])
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            self.submit(turn,"approve",text="ok")
        self.finish()
        self.assertEqual(json.loads(self.answer),dict(decision="revise",reason="set x",files=["test.py"]))
        self.assertEqual((self.root/"test.py").read_bytes(),b"x = 1\n")

    def test_roles_and_json(self):
        for role,reply in (("writer",dict(content="x = 2\n")),("architect",dict(content="plan")),
                            ("integrator",dict(edits=[])),("reviewer",dict(decision="approve",reason="ok"))):
            self.stage(role)
            turn=self.claim()
            self.assertEqual(turn["role"],role)
            with self.assertRaisesRegex(ValueError,"BAD_RESPONSE"):
                self.submit(turn,"answer",text="not JSON")
            self.submit(turn,"answer",text=json.dumps(reply))
            self.finish()
            self.assertEqual(json.loads(self.answer),reply)

    def test_stale_after_pause_and_resume(self):
        self.stage()
        turn=self.claim()
        cp.pause(self.q,self.job)
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            self.submit(turn,"approve",text="ok")
        self.worker.join(3)
        self.assertIsInstance(self.failure,InterruptedError)
        self.run.key=secrets.token_hex(16)
        self.stage()
        self.assertEqual(self.claim(job=turn["job"])["state"],"stopped")
        self.submit(self.claim(),"reject")
        self.finish("DESKTOP_REJECTED")

    def test_invalidated_by_owner_amendment(self):
        from team_batch import Revised
        self.stage()
        turn=self.claim()
        cp.steer(self.q,self.job,"use x=3")
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            self.submit(turn,"approve",text="ok")
        self.worker.join(3)
        self.assertIsInstance(self.failure,Revised)
        self.assertEqual(self.q.snapshot()["state"],"writer")
        self.assertNotIn("desktop_turn",self.q.snapshot())

    def test_changes_checked_before_claim_and_submission(self):
        self.stage()
        path=self.root/"test.py"
        path.write_bytes(b"x = 2\n")
        with self.assertRaisesRegex(ValueError,"STALE_REVISION"):
            self.claim()
        path.write_bytes(b"x = 1\n")
        turn=self.claim()
        path.write_bytes(b"x = 2\n")
        with self.assertRaisesRegex(ValueError,"STALE_REVISION"):
            self.submit(turn,"approve",text="ok")

    def test_timeout_and_oversize(self):
        with patch.object(desk,"CLAIM_TIME",0):
            self.stage()
            self.finish("DESKTOP_TIMEOUT")
        self.assertEqual(self.q.snapshot()["history"][-1]["desktop_timeout"],"pickup")
        with self.assertRaisesRegex(ProviderError,"DESKTOP_TOO_LARGE"):
            desk.ask(self.run,"x"*(desk.MAX_PROMPT+1),"reviewer","",0)

    def test_on_time_reply_survives_late_poll_and_owner_retry(self):
        entered,release=threading.Event(),threading.Event()
        def park(_):
            entered.set()
            release.wait(5)
        with patch.object(self.cancel,"wait",park):
            self.stage()
            try:
                self.assertTrue(entered.wait(3))
                turn=self.claim()
                before=self.q.snapshot()
                with patch.object(desk,"_receipt",return_value={"state":"received"}):
                    self.submit(turn,"approve",text="timely")
                with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
                    desk.retry_chat(self.q,before)
                # The runner wakes up just after an already accepted turn expired.
                with self.q.transaction() as j:
                    j.update(desktop_turn=dict(j["desktop_turn"],until=time.time()-0.01))
            finally:
                release.set()
            self.finish()
        self.assertEqual(json.loads(self.answer)["reason"],"timely")
        self.assertNotIn("desktop_timeout",self.q.snapshot()["history"][-1])

    def test_late_answer_after_deadline_is_still_refused(self):
        self.stage()
        turn=self.claim()
        with self.q.transaction() as j:
            j.update(desktop_turn=dict(j["desktop_turn"],until=time.time()-0.01))
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            self.submit(turn,"approve",text="late")
        self.finish("DESKTOP_TIMEOUT")
        last=self.q.snapshot()["history"][-1]
        self.assertEqual(last["desktop_timeout"],"reply")
        self.assertNotIn(turn["lease"],json.dumps(last))
        self.assertNotIn("prompt",last)

    def test_retry_rechecks_sources_and_scope(self):
        self.stage()
        turn=self.claim()
        shown=self.q.snapshot()
        (self.root/"test.py").write_bytes(b"x = 2\n")
        with self.assertRaisesRegex(ValueError,"STALE_REVISION"):
            desk.retry_chat(self.q,shown)
        self.assertEqual(self.q.snapshot(),shown)
        cp.steer(self.q,self.job,"use x=3")
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            desk.retry_chat(self.q,shown)
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            self.submit(turn,"approve",text="stale")

    def test_poll_releases_db_and_never_switches_job(self):
        with self.q.transaction() as j:
            j.update(reviewer=desk.PROVIDER,runner=self.run.key)
        pending=desk.call(self.q,dict(action="claim",wait_seconds=0))
        self.assertEqual(pending["state"],"waiting")
        seen=[]
        poll=threading.Thread(target=lambda:seen.append(self.claim(job=pending["job"])))
        poll.start()
        time.sleep(.05)
        with self.q.transaction() as j:
            j.update(job=secrets.token_hex(16))
        poll.join(1.7)
        self.assertEqual(seen,[dict(available=False,state="stopped",next=desk.STOP)])

    def test_lost_owner_never_gets_a_lease(self):
        self.stage()
        turn=self.claim()
        with patch.object(desk,"lost",return_value=True):
            self.assertFalse(self.claim()["available"])
            with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
                self.submit(turn,"approve",text="ok")
