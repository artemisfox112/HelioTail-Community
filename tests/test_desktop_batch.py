"""Hybrid runs with a real owner queue, an independent MCP peer and a fake CLI."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
from agent_teams import Queue
from team_auto import Run
from team_clients import DESKTOP, DESKTOP_BIN
import team_checkpoint as cp
import team_chat as chat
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
        self.enterContext(patch("team_memory_guard.available_mib",return_value=4096))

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

    def launch(self,writer="Codex",reviewer=DESKTOP,paused=None,*,paths=None):
        if paused is None:
            self.job=self.owner.start_many(paths or ["source.py"],"Set x",writer=writer,reviewer=reviewer,rounds=2)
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

    def offer(self):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            shown=self.owner.snapshot()
            if chat.waiting(shown):
                return shown
            time.sleep(.02)
        self.fail(self.runner.error or "Missing desktop offer")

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
        for key in ("wait_ms","reply_ms"):
            self.assertGreaterEqual(j["history"][0][key],0)
            self.assertNotIn(key,j["history"][1])
        self.assertIsNone(j["history"][0]["usage"])

    @patch.object(chat,"open_chat")
    def test_multiple_views_reserve_one_link_before_dispatch(self,opened):
        self.launch()
        shown=self.offer()
        other=self.peer.snapshot()
        first,second=chat.ChatLaunch(self.owner),chat.ChatLaunch(self.peer)
        def during_dispatch(tr):
            # The reservation must be visible and the transaction released
            # even if a second owner window acts before the OS call returns.
            self.assertEqual(second.prompt_status(self.peer.snapshot()),"opened")
            self.assertFalse(second.launch(other,tr))
        opened.side_effect=during_dispatch
        with patch("team_presence.connected",return_value=False), \
                patch("team_memory_guard.available_mib") as read:
            for reading in (None,chat.AUTO_OPEN_MIB-1):
                read.return_value=reading
                first.track(shown,True,True,None)
                self.assertEqual(first.prompt_status(shown),"low_memory")
                self.assertTrue(first.can_open(shown))
                self.assertNotIn("desktop_link",self.peer.snapshot())
                opened.assert_not_called()
            read.return_value=chat.AUTO_OPEN_MIB
            first.track(shown,True,True,None)
        second.track(other,True,True,None)
        copied=self.peer.snapshot()
        self.assertTrue(second.copied(copied))
        self.assertEqual(first.prompt_status(self.owner.snapshot()),"copied")
        self.assertFalse(chat.ChatLaunch(self.owner).launch(self.owner.snapshot(),None))
        opened.assert_called_once()
        turn=self.claim()
        duplicate=desk.call(self.peer,dict(action="claim",wait_seconds=0))
        self.assertEqual((duplicate["state"],duplicate["available"]),("claimed",False))
        self.assertFalse(first.copied(shown))
        self.assertEqual(first.prompt_status(self.owner.snapshot()),"")
        self.submit(turn,"approve","Checked")
        self.assertEqual(self.ready(turn,"x = 2\n")["calls"],2)

    @patch.object(chat,"open_chat")
    def test_stale_snapshot_cannot_launch_after_claim_or_owner_retry(self,opened):
        self.launch()
        shown=self.offer()
        self.claim()
        launcher=chat.ChatLaunch(self.owner)
        self.assertFalse(launcher.launch(shown,None))
        working=self.owner.snapshot()
        epoch=desk.retry_chat(self.owner,working)
        launcher.request_retry(working,epoch)
        next_offer=self.offer()
        self.assertFalse(launcher.launch(shown,None))
        opened.assert_not_called()
        launcher.track(next_offer,True,False,None)
        chat.ChatLaunch(self.peer).track(self.peer.snapshot(),True,True,None)
        opened.assert_called_once()
        replacement=self.claim()
        self.submit(replacement,"approve","Checked")
        self.ready(replacement,"x = 2\n")

    @patch.object(chat,"open_chat",side_effect=OSError())
    def test_copy_and_failed_launch_suppress_auto_across_windows(self,opened):
        self.launch()
        first=chat.ChatLaunch(self.owner)
        second=chat.ChatLaunch(self.peer)
        shown=self.offer()
        self.assertTrue(first.copied(self.owner.snapshot()))
        second.track(shown,True,True,None)
        opened.assert_not_called()
        self.assertFalse(first.launch(self.owner.snapshot(),None))
        queued=self.peer.snapshot()
        self.assertEqual(second.prompt_status(queued),"failed")
        second.track(queued,True,True,None)
        opened.assert_called_once()
        opened.side_effect=None
        self.assertTrue(second.launch(queued,None))
        self.assertEqual(opened.call_count,2)
        turn=self.claim()
        self.submit(turn,"approve","Checked")
        self.ready(turn,"x = 2\n")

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

    def test_claim_next_serial_writes_then_codex_review(self):
        other=self.source.with_name("second.py")
        other.write_bytes(b"x = 1\n")
        self.launch(writer=DESKTOP,reviewer="Codex",paths=["source.py",other.name])
        first=self.claim()
        self.assertIn("claim_next=true",first["next"])
        second=self.submit(first,"draft","x = 4\n",claim_next=True)
        self.assertTrue(second["available"])
        self.assertEqual((second["role"],second["job"]),("writer",first["job"]))
        self.assertNotEqual(second["lease"],first["lease"])
        names=[payload(t["prompt"])["path"] for t in (first,second)]
        self.assertCountEqual(names,["source.py",other.name])
        end=self.submit(second,"answer",json.dumps(dict(content="x = 5\n")),claim_next=True)
        self.assertEqual((end["available"],end["state"],end["next"]),(False,"ready",desk.STOP))
        self.runner.thread.join(5)
        self.assertFalse(self.runner.thread.is_alive())
        self.assertIsNone(self.runner.error)
        expected={names[0]:"x = 4\n",names[1]:"x = 5\n"}
        self.assertEqual(self.owner.snapshot()["drafts"],expected)
        self.assertEqual({f["path"]:f["draft"] for f in self.prompts[0]["files"]},expected)
        for path in (self.source,other):
            self.assertEqual(path.read_bytes(),b"x = 1\n")

    def test_claim_next_revision_and_final_approval(self):
        self.launch()
        first=self.claim()
        second=self.submit(first,"revise","Set x to 3",files=["source.py"],claim_next=True)
        self.assertTrue(second["available"])
        self.assertEqual((second["job"],second["round"]),(first["job"],2))
        self.assertNotEqual(second["lease"],first["lease"])
        self.assertEqual(payload(second["prompt"])["files"][0]["draft"],"x = 3\n")
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            self.submit(first,"approve","Late answer",claim_next=True)
        end=self.submit(second,"approve","Checked",claim_next=True)
        self.assertEqual((end["available"],end["state"],end["next"]),(False,"ready",desk.STOP))
        self.ready(second,"x = 3\n")

    def test_claim_next_field_validation_preserves_lease(self):
        self.launch()
        for value in (True,False):
            with self.assertRaisesRegex(ValueError,"BAD_FIELDS"):
                desk.call(self.peer,dict(action="claim",claim_next=value))
        turn=self.claim()
        for value in (True,False):
            with self.assertRaisesRegex(ValueError,"BAD_FIELDS"):
                desk.call(self.peer,dict(action="reject",job=turn["job"],lease=turn["lease"],claim_next=value))
        for value in (0,1,"true",None):
            with self.assertRaisesRegex(ValueError,"BAD_TYPE"):
                self.submit(turn,"approve","Checked",claim_next=value)
        ack=self.submit(turn,"approve","Checked",claim_next=False)
        self.assertEqual(ack,dict(state="ready",job=turn["job"],next=desk.STOP))
        self.ready(turn,"x = 2\n")

    def test_claim_next_never_acquires_replacement_job(self):
        self.launch()
        old=self.claim()
        transaction=self.peer.transaction
        @contextmanager
        def switch_after_commit():
            with transaction() as j:
                yield j
                switch="reply" in j.get("desktop_turn",{}) and j["job"]==self.job
            if switch:
                self.owner.stop(self.job)
                self.runner.thread.join(5)
                self.assertFalse(self.runner.thread.is_alive())
                self.launch()
        with patch.object(self.peer,"transaction",switch_after_commit):
            end=self.submit(old,"revise","Set x to 3",claim_next=True)
        self.assertEqual(end,dict(available=False,state="stopped",next=desk.STOP))
        new=self.claim()
        self.assertNotEqual(new["job"],old["job"])
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            self.submit(old,"approve","Late answer",claim_next=True)
        self.submit(new,"approve","Checked",claim_next=True)
        self.ready(new,"x = 2\n")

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

    def test_recover_lost_review_once_without_replaying_writer(self):
        self.launch()
        lost=self.claim()
        shown=self.owner.snapshot()
        epoch=desk.retry_chat(self.owner,shown)
        self.assertNotEqual(epoch,shown.get("desktop_epoch"))
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            desk.retry_chat(self.owner,shown)
        self.assertEqual(desk.call(self.peer,dict(action="claim",job=lost["job"]))["state"],"stopped")
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            self.submit(lost,"approve","Obsolete answer",claim_next=True)
        replacement=self.claim()
        self.assertEqual(lost["prompt"],replacement["prompt"])
        self.assertNotEqual(lost["job"],replacement["job"])
        self.assertNotEqual(lost["lease"],replacement["lease"])
        self.submit(replacement,"approve","Checked",claim_next=True)
        final=self.ready(replacement,"x = 2\n")
        self.assertEqual(len(self.prompts),1)
        self.assertEqual(final["calls"],3)
        self.assertEqual(final["limit"],shown["limit"]+1)
        self.assertTrue(final["history"][1]["revoked"])
        self.assertEqual(final["history"][2]["decision"],"approve")
        self.assertGreater(final["history"][2]["reserved_tokens"],0)

    def test_recover_second_file_after_answer_and_claim_next(self):
        other=self.source.with_name("second.py")
        other.write_bytes(b"x = 1\n")
        self.launch(writer=DESKTOP,reviewer="Codex",paths=["source.py",other.name])
        first=self.claim()
        second=self.submit(first,"draft","x = 4\n",claim_next=True)
        shown=self.owner.snapshot()
        self.assertTrue(shown["desktop_turn"]["followup"])
        desk.retry_chat(self.owner,shown)
        replacement=self.claim()
        self.assertFalse(self.owner.snapshot()["desktop_turn"]["followup"])
        self.assertEqual(second["prompt"],replacement["prompt"])
        self.submit(replacement,"draft","x = 5\n",claim_next=True)
        self.runner.thread.join(5)
        final=self.owner.snapshot()
        self.assertEqual(final["state"],"ready")
        self.assertEqual(final["drafts"],{payload(first["prompt"])["path"]:"x = 4\n",
                                          payload(second["prompt"])["path"]:"x = 5\n"})
        self.assertEqual(len(self.prompts),1)

    def test_exhausted_budget_keeps_original_chat_valid(self):
        self.launch()
        turn=self.claim()
        with self.owner.transaction() as j:
            j["resources"]=dict(j["resources"],cap=1)
        shown=self.owner.snapshot()
        with self.assertRaisesRegex(desk.ProviderError,"TOKEN_BUDGET"):
            desk.retry_chat(self.owner,shown)
        self.assertEqual(self.owner.snapshot(),shown)
        self.submit(turn,"approve","Checked")
        self.ready(turn,"x = 2\n")

    def test_stdio_disconnect_and_recovery_with_fresh_processes(self):
        import team_presence
        root=self.source.parent
        # Point every independent stdio server at this test's private queue.
        db=root.parent/"LocalCommanderCommunity"/"teams16.sqlite"
        self.owner=Queue(community.Workspace(root),db)
        self.peer=Queue(community.Workspace(root),db)
        def reconnect(*actions):
            messages=[dict(id=1,method="initialize",params={"protocolVersion":"2025-03-26"}),
                      dict(method="notifications/initialized")]
            for idx,action in enumerate(actions,2):
                messages.append(dict(id=idx,method="tools/call",
                                     params=dict(name="team_turn",arguments=action)))
            data="".join(json.dumps(dict(jsonrpc="2.0",**m))+"\n" for m in messages)
            proc=subprocess.run([sys.executable,"-I","-B","-X","utf8",community.__file__,
                                 "--root",str(root),"--team-role","desktop"],
                                env=dict(os.environ,LOCALAPPDATA=str(root.parent)),
                                input=data.encode(),capture_output=True,timeout=25,check=True)
            self.assertFalse(team_presence.connected(self.owner))
            return [json.loads(json.loads(line)["result"]["content"][0]["text"])
                    for line in proc.stdout.splitlines()[1:]]
        def approve(turn):
            return dict(action="approve",job=turn["job"],lease=turn["lease"],
                        text="Checked",claim_next=True)
        self.launch()
        claim=dict(action="claim",wait_seconds=5)
        lost,=reconnect(claim)
        self.assertTrue(lost["available"])
        shown=self.owner.snapshot()
        self.assertEqual(shown["stage"],"DESKTOP_WORKING")
        # A dropped pipe alone does not permit a second claim.
        duplicate,=reconnect(claim)
        self.assertFalse(duplicate["available"])
        desk.retry_chat(self.owner,shown)
        old,renewed=reconnect(approve(lost),claim)
        self.assertEqual(old,{"error":"STALE_LEASE"})
        self.assertEqual(renewed["prompt"],lost["prompt"])
        end,=reconnect(approve(renewed))
        self.assertEqual(end["state"],"ready")
        self.ready(renewed,"x = 2\n")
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
