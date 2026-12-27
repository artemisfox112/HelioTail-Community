"""Durable, opt-in recovery with real SQLite, Windows DPAPI and offline model doubles."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import community
from agent_teams import Queue
from team_auto import Run
from team_backlog import Board, Session
import team_batch
import team_checkpoint as checkpoint
from team_clients import executable
from team_files import prepare
import team_memory_guard as memory
from team_recovery import close, projects, resume_due


class AutoResume(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.db = home / "queue.sqlite"
        self.root = home / "project"
        self.root.mkdir()
        self.paths = ["a.txt", "b.txt"]
        for path in self.paths:
            (self.root / path).write_text("original")
        self.bins = {}
        for provider, name in (("Codex", "codex.exe"), ("Gemini", "agy.exe")):
            path = home / name
            path.write_bytes(b"fixture only")
            self.bins[provider] = executable(path, provider)
        self.free = 4096
        self.enterContext(patch.object(memory, "available_mib", side_effect=lambda: self.free))
        self.windows = {}
        self.connected = []
        self.sent = []
        self.on_ask = lambda name: None
        self.reopen()

    def reopen(self):
        ws = community.Workspace(self.root)
        self.addCleanup(ws.close)
        self.q = Queue(ws, self.db)

    @contextmanager
    def client(self, provider, binary, stop):
        self.assertEqual(binary, self.bins[provider])
        self.connected.append(provider)
        case = self

        class Fake:
            model = provider
            usage = {"totalTokens": 7}

            def prepare(self, model="", effort=""):
                pass

            def limits(self):
                return case.windows.get(provider, {
                    key: [90, time.time() + 900] for key in ("week", "5h")})

            def ask(self, prompt):
                data = json.loads(prompt.rsplit("\n", 1)[-1])
                name = data.get("path", "review")
                case.sent.append(name)
                raw = case.on_ask(name)
                if raw is not None:
                    return raw
                if name == "review":
                    return json.dumps(dict(decision="approve", reason="ok"))
                return json.dumps(dict(content=name + " edited"))

        yield Fake()

    def start(self, **options):
        self.job = self.q.start_many(self.paths, "Edit both", rounds=1, parallel=1, **options)
        Run(self.q, self.job, self.bins, self.client).run()
        return self.q.snapshot()

    def waiting(self):
        self.free = 400
        job = self.start(auto_resume=True)
        self.assertEqual((job["state"], job["stage"]), ("paused", "LOW_MEMORY"))
        self.assertIn("auto_wait", job)
        self.assertTrue(job["resume_ticket"])
        self.free = 4096
        return job

    def due(self, job):
        return resume_due(self.q, job, factory=self.client, now=job["auto_wait"]["at"] + 1)

    def blocked(self, job):
        before = (list(self.connected), list(self.sent))
        now = job.get("auto_wait", {}).get("at", time.time()) + 1
        try:
            run = resume_due(self.q, job, factory=self.client, now=now)
        except ValueError:
            run = None
        self.assertIsNone(run)
        self.assertEqual((self.connected, self.sent), before)

    def detect_loss(self):
        self.reopen()
        with patch.object(checkpoint, "lost", return_value=True):
            status = self.q.call("writer", {"action": "status"})
        self.assertEqual(status["state"], "paused")
        job = self.q.snapshot()
        self.assertEqual(job["stage"], "RUN_INTERRUPTED")
        return job

    def test_low_memory_rechecks_ram_and_claims_only_once(self):
        paused = self.waiting()
        self.assertFalse(self.connected)
        self.assertNotIn("codex.exe", json.dumps(paused))
        self.assertNotIn("agy.exe", json.dumps(paused))
        self.reopen()
        self.free = 767
        self.assertIsNone(self.due(paused))
        self.assertFalse(self.connected)
        self.free = 4096
        paused = self.q.snapshot()
        run = self.due(paused)
        self.assertIsInstance(run, Run)
        self.assertFalse(run.thread.is_alive())
        self.assertFalse(self.connected)
        self.assertNotIn("auto_wait", self.q.snapshot())
        self.blocked(paused)
        run.run()
        self.assertEqual(self.sent, ["a.txt", "b.txt", "review"])
        self.assertEqual(self.q.snapshot()["state"], "ready")
        for name in self.paths:
            self.assertEqual((self.root / name).read_text(), "original")

    def test_restart_after_committed_draft_skips_finished_work(self):
        check = memory.check

        def loss_between_waves(*args, **kwargs):
            if self.sent == ["a.txt"]:
                raise SystemExit()
            return check(*args, **kwargs)

        with patch.object(memory, "check", side_effect=loss_between_waves), self.assertRaises(SystemExit):
            self.start(auto_resume=True)
        paused = self.detect_loss()
        self.assertEqual(paused["partial"], {"a.txt": "a.txt edited"})
        self.due(paused).run()
        result = self.q.snapshot()
        self.assertEqual(result["state"], "ready")
        self.assertEqual(result["limit"], paused["limit"])
        self.assertEqual(self.sent, ["a.txt", "b.txt", "review"])
        self.assertEqual(result["history"][0], paused["history"][0])

    def test_waits_for_last_exhausted_window_using_provider_floor(self):
        now = time.time()
        self.windows["Gemini"] = {"week": [20, now + 800], "5h": [25, now + 120]}
        paused = self.start(auto_resume=True, reserve=10, resources={"floors": {"Gemini": 25}})
        self.assertEqual(paused["stage"], "RESERVE_REACHED")
        self.assertGreaterEqual(paused["auto_wait"]["at"], now + 800)
        self.assertIsNone(resume_due(self.q, paused, factory=self.client, now=now + 121))
        self.assertEqual(self.connected, ["Gemini"])
        self.assertFalse(self.sent)
        self.windows.clear()
        self.due(paused).run()
        self.assertEqual(self.sent, ["a.txt", "b.txt", "review"])
        self.assertEqual(self.q.snapshot()["state"], "ready")

    def test_reset_time_alone_cannot_bypass_fresh_quota_check(self):
        now = time.time()
        self.windows["Gemini"] = {"week": [90, now + 800], "5h": [10, now + 120]}
        paused = self.start(auto_resume=True)
        self.assertLess(paused["auto_wait"]["at"], now + 800)
        self.windows["Gemini"] = {"week": [90, now + 2000], "5h": [5, now + 1300]}
        self.due(paused).run()
        again = self.q.snapshot()
        self.assertEqual((again["state"], again["stage"]), ("paused", "RESERVE_REACHED"))
        self.assertGreaterEqual(again["auto_wait"]["at"], now + 1300)
        self.assertFalse(self.sent)
        self.assertEqual(again["calls"], 0)

    def test_changed_binary_blocks_recovery_before_any_client_connects(self):
        paused = self.waiting()
        Path(self.bins["Codex"][0]).write_bytes(b"replacement")
        self.reopen()
        self.blocked(paused)
        current = self.q.snapshot()
        self.assertEqual((current["state"], current["stage"]), ("paused", "CLI_CHANGED"))
        self.assertNotIn("auto_wait", current)

    def test_changed_source_blocks_recovery(self):
        paused = self.waiting()
        (self.root / "b.txt").write_text("changed")
        self.blocked(paused)
        current = self.q.snapshot()
        self.assertEqual((current["state"], current["stage"]), ("paused", "STALE_REVISION"))
        self.assertNotIn("auto_wait", current)
        self.assertEqual((self.root / "b.txt").read_text(), "changed")

    def test_owner_pause_revokes_scheduled_retry_across_restart(self):
        paused = self.waiting()
        self.assertEqual(list(projects(self.db)), [self.root])
        checkpoint.pause(self.q, self.job)
        self.reopen()
        stopped = self.q.snapshot()
        self.assertEqual((stopped["state"], stopped["stage"]), ("paused", "OWNER_PAUSE"))
        self.assertNotIn("auto_wait", stopped)
        self.assertFalse(list(projects(self.db)))
        self.blocked(paused)
        self.blocked(stopped)

    def test_old_timer_cannot_resume_a_different_job(self):
        first = self.waiting()
        self.q.stop(self.job)
        second = self.waiting()
        self.assertNotEqual(first["job"], second["job"])
        self.blocked(first)
        self.assertEqual(self.q.snapshot(), second)
        self.due(second).run()
        self.assertEqual(self.q.snapshot()["state"], "ready")

    def test_default_is_manual_even_after_reopening_the_queue(self):
        self.free = 400
        paused = self.start()
        self.assertEqual(paused["stage"], "LOW_MEMORY")
        self.assertNotIn("auto_wait", paused)
        self.assertFalse(paused.get("resume_ticket"))
        self.free = 4096
        self.reopen()
        self.blocked(self.q.snapshot())
        self.assertFalse(self.connected)

    def test_lost_runner_during_review_never_replays_an_unanswered_request(self):
        def crash(name):
            if name == "review":
                raise SystemExit()

        self.on_ask = crash
        with self.assertRaises(SystemExit):
            self.start(auto_resume=True)
        paused = self.detect_loss()
        self.assertEqual(self.sent, ["a.txt", "b.txt", "review"])
        self.assertNotIn("finished", paused["history"][-1])
        self.assertNotIn("auto_wait", paused)
        self.blocked(paused)

    def test_metering_without_a_committed_decision_is_also_ambiguous(self):
        parse = team_batch.response

        def crash_on_review(raw):
            if self.sent[-1] == "review":
                raise SystemExit()
            return parse(raw)

        with patch.object(team_batch, "response", side_effect=crash_on_review), self.assertRaises(SystemExit):
            self.start(auto_resume=True)
        paused = self.detect_loss()
        last = paused["history"][-1]
        self.assertIn("finished", last)
        self.assertNotIn("decision", last)
        self.assertNotIn("auto_wait", paused)
        self.blocked(paused)

    def test_broken_reply_never_retries(self):
        self.on_ask = lambda name: '{"content":'
        paused = self.start(auto_resume=True)
        self.assertEqual((paused["state"], paused["stage"]), ("paused", "BAD_RESPONSE"))
        self.assertEqual(self.sent, ["a.txt"])
        self.assertNotIn("auto_wait", paused)
        self.blocked(paused)

    def test_two_startup_workers_can_only_claim_once(self):
        paused = self.waiting()
        first = self.q
        self.reopen()
        barrier = threading.Barrier(2)

        def claim(queue):
            barrier.wait(timeout=5)
            return resume_due(queue, paused, factory=self.client, now=paused["auto_wait"]["at"] + 1)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(claim, (first, self.q)))
        run, = [candidate for candidate in results if candidate is not None]
        self.assertFalse(self.connected)
        self.assertEqual(self.q.snapshot()["auto_count"], 1)
        run.run()
        self.assertEqual(self.sent, ["a.txt", "b.txt", "review"])
        self.assertEqual(self.q.snapshot()["state"], "ready")
        self.assertFalse(list(projects(self.db)))

    def test_restart_only_restores_the_active_job_in_a_queue(self):
        board = Board(self.q)
        ids = [board.enqueue(prepare(self.q, self.paths, goal, rounds=1, parallel=1, auto_resume=True))
               for goal in ("First task", "Second task")]
        self.assertFalse(list(projects(self.db)))
        session = Session(board, board.waiting(), self.bins, self.client)
        with patch.object(memory, "check", side_effect=SystemExit), self.assertRaises(SystemExit):
            session.run()
        with patch.object(checkpoint, "lost", return_value=True):
            self.assertEqual(list(projects(self.db)), [self.root])
        paused = self.detect_loss()
        self.assertEqual(paused["job"], ids[0])
        self.due(paused).run()
        self.assertEqual(self.sent, ["a.txt", "b.txt", "review"])
        rows = {r["job"]: r for r in Board(self.q).rows()}
        self.assertEqual([rows[key]["state"] for key in ids], ["ready", "waiting"])
        self.assertFalse(list(projects(self.db)))

    def test_close_at_safe_boundary_and_expired_approval(self):
        with patch.object(memory, "check", side_effect=SystemExit), self.assertRaises(SystemExit):
            self.start(auto_resume=True)
        self.assertFalse(list(projects(self.db)))
        close(self.q, self.job)
        self.reopen()
        paused = self.q.snapshot()
        self.assertEqual(paused["stage"], "RUN_INTERRUPTED")
        self.assertIn("auto_wait", paused)
        self.assertEqual(list(projects(self.db)), [self.root])
        self.assertIsNone(resume_due(self.q, paused, factory=self.client, now=paused["auto_until"]))
        self.assertEqual(self.q.snapshot()["stage"], "AUTO_EXPIRED")
        self.assertFalse(list(projects(self.db)))
        self.assertFalse(self.connected)

    def test_edited_goal_invalidates_ticket_and_startup_discovery(self):
        self.waiting()
        with self.q.transaction() as job:
            job.update(goal="Different task")
        self.assertFalse(list(projects(self.db)))
        self.blocked(self.q.snapshot())
        self.assertEqual(self.q.snapshot()["stage"], "RECOVERY_CHANGED")
        self.assertFalse(self.connected)


if __name__ == "__main__":
    unittest.main()
