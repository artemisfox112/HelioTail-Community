"""Offline recovery drills against a real SQLite queue and isolated project files."""
from concurrent.futures import as_completed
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
from team_checkpoint import resume
from team_clients import CLI_NAMES, ProviderError, executable
from team_recovery import resume_due


class Stress(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.root = home / "project"
        self.root.mkdir()
        self.db = home / "queue.sqlite"
        self.reopen()
        self.bins = {}
        for provider, (_, filename) in CLI_NAMES.items():
            path = home / filename
            path.write_bytes(b"fixture only")
            self.bins[provider] = executable(path, provider)
        self.free = 4096
        self.left = {}
        self.sent = []
        self.lock = threading.Lock()
        self.on_ask = lambda data, client, run: None
        self.enterContext(patch("team_memory_guard.available_mib", side_effect=lambda: self.free))

    def reopen(self):
        workspace = community.Workspace(self.root)
        self.addCleanup(workspace.close)
        self.q = Queue(workspace, self.db)

    def start(self, count, *, fragmented=False, **options):
        self.paths = [f"file{i:02}.txt" for i in range(count)]
        self.original = {path: path.encode() for path in self.paths}
        if fragmented:
            self.original[self.paths[0]] = b"a" * 8000
        for path, content in self.original.items():
            (self.root / path).write_bytes(content)
        self.job = self.q.start_many(self.paths, "Mark all files", parallel=3, rounds=1,
                                     fallback="Claude", auto_resume=True, **options)
        return Run(self.q, self.job, self.bins, self.client)

    @contextmanager
    def client(self, provider, binary, run):
        case = self

        class Fake:
            model = provider
            usage = {"totalTokens": 11}

            def prepare(self, model="", effort=""):
                pass

            def limits(self):
                left = case.left.get(provider, 90)
                return {key: [left, time.time() + 900] for key in ("week", "5h")}

            def ask(self, prompt):
                data = json.loads(prompt.rsplit("\n", 1)[-1])
                with case.lock:
                    case.sent.append((provider, data))
                case.on_ask(data, self, run)
                if "drafts" in data or "editable" in data:
                    return json.dumps(dict(edits=[]))
                if "path" in data:
                    return json.dumps(dict(content=data["original"] + " edited"))
                return json.dumps(dict(decision="approve", reason="ok"))

        yield Fake()

    def checkpoint(self):
        with self.q.transaction(shared=True) as slots:
            self.assertFalse(any(slots.values()), "Leaked a shared quota reservation")
        for path, content in self.original.items():
            self.assertEqual((self.root / path).read_bytes(), content)
        state = self.q.snapshot()
        self.assertEqual(len(state["history"]), state["calls"])
        self.assertLessEqual(state["calls"], state["limit"])
        return state

    def test_48_files_throttle_failover_restart_and_apply(self):
        run = self.start(48)
        three = threading.Barrier(3, timeout=10)

        def pressure(data, client, runner):
            path = data.get("path")
            if path in self.paths[:3]:
                three.wait()
                self.free = 850
            elif path == self.paths[3]:
                self.left["Codex"] = 0
            elif path == self.paths[4]:
                self.free = 550
            elif path in self.paths[5:8]:
                three.wait()

        self.on_ask = pressure
        run.run()
        paused = self.checkpoint()
        self.assertEqual((paused["state"], paused["stage"]), ("paused", "LOW_MEMORY"))
        self.assertEqual(set(paused["partial"]), set(self.paths[:5]))
        self.assertEqual(paused["memory"]["min_available_mib"], 550)
        event, = paused["failovers"]
        self.assertEqual((event["source"], event["target"], event["reason"], event["path"]),
                         ("Codex", "Claude", "RESERVE_REACHED", self.paths[4]))
        name, data = self.sent[-1]
        self.assertEqual(name, "Claude")
        self.assertCountEqual(data["handoff"]["completed"], self.paths[:4])
        self.assertEqual(data["context"][self.paths[3]], self.paths[3] + " edited")

        self.reopen()
        now = paused["auto_wait"]["at"] + 1
        self.assertIsNone(resume_due(self.q, paused, now=now, factory=self.client))
        self.assertEqual(len(self.sent), 5)
        self.free = 4096
        self.left.clear()
        continued = resume_due(self.q, paused, now=now, factory=self.client)
        self.assertIsInstance(continued, Run)
        self.assertIsNone(resume_due(self.q, paused, now=now, factory=self.client))
        continued.run()

        ready = self.checkpoint()
        self.assertEqual((ready["state"], ready["auto_count"], ready["calls"]), ("ready", 1, 50))
        self.assertCountEqual([row["path"] for row in ready["history"] if row["role"] == "writer"],
                              self.paths)
        self.assertEqual([row["role"] for row in ready["history"][-2:]], ["integrator", "reviewer"])
        expected = {p: p + " edited" for p in self.paths}
        self.assertEqual(ready["drafts"], expected)
        self.q.apply(self.job, expected)
        self.assertFalse(self.q.snapshot())
        self.assertEqual({p: (self.root / p).read_text() for p in self.paths}, expected)

    def test_primary_and_backup_exhausted_during_parallel_preflight(self):
        run = self.start(3)
        self.left.update(Codex=0, Claude=0)
        run.run()
        paused = self.checkpoint()
        self.assertEqual((paused["state"], paused["stage"], paused["calls"]),
                         ("paused", "RESERVE_REACHED", 0))
        self.assertEqual(paused["provider"], "Claude")
        self.assertCountEqual([event["path"] for event in paused["failovers"]], self.paths)
        self.assertFalse(self.sent)

        self.reopen()
        at = paused["auto_wait"]["at"]
        self.assertIsNone(resume_due(self.q, paused, now=at - 1, factory=self.client))
        self.left["Claude"] = 90
        continued = resume_due(self.q, paused, now=at + 1, factory=self.client)
        self.assertIsInstance(continued, Run)
        continued.run()
        ready = self.checkpoint()
        self.assertEqual((ready["state"], ready["calls"]), ("ready", 4))
        self.assertCountEqual([(provider, data.get("path")) for provider, data in self.sent],
                              [("Claude", p) for p in self.paths] + [("Gemini", None)])

    def test_confirmed_denial_while_sibling_pauses_between_fragments(self):
        run = self.start(2, fragmented=True, writer="Split")
        large, denied = self.paths
        sent = threading.Barrier(2, timeout=10)

        def pressure(data, client, runner):
            sent.wait()
            if data["path"] == denied:
                raise ProviderError("GOOGLE_ACCESS_DENIED")
            self.free = 550

        self.on_ask = pressure
        run.run()
        paused = self.checkpoint()
        self.assertEqual((paused["state"], paused["stage"]), ("paused", "LOW_MEMORY"))
        self.assertEqual(len(paused["fragments"][large]), 1)
        self.assertEqual(paused["assignments"][denied], "Claude")
        self.assertEqual((paused["calls"], paused["limit"]), (2, 6))
        self.assertCountEqual([row["decision"] for row in paused["history"]], ["part", "declined"])

        self.reopen()
        self.free = 4096
        self.on_ask = lambda data, client, runner: None
        continued = resume_due(self.q, paused, now=paused["auto_wait"]["at"] + 1, factory=self.client)
        self.assertIsInstance(continued, Run)
        continued.run()
        ready = self.checkpoint()
        self.assertEqual((ready["state"], ready["calls"]), ("ready", 6))
        self.assertEqual(ready["history"][:2], paused["history"])
        self.assertCountEqual([(provider, data["path"], data.get("part"))
                               for provider, data in self.sent[2:] if "path" in data],
                              [("Claude", denied, None), ("Codex", large, 2)])
        self.assertEqual(ready["drafts"], {large: "a" * 8000, denied: denied + " edited"})

    def test_writer_thread_exits_after_dispatch_without_acknowledgment(self):
        run = self.start(2)
        lost = self.paths[0]
        crashed = threading.Event()

        def exit_once(data, client, runner):
            if data.get("path") == lost and not crashed.is_set():
                crashed.set()
                raise SystemExit()

        self.on_ask = exit_once
        run.run()
        self.reopen()
        paused = self.checkpoint()
        self.assertEqual((paused["state"], paused["stage"]), ("paused", "RUN_INTERRUPTED"))
        self.assertFalse(paused.get("auto_wait"))
        self.assertFalse(paused.get("resume_ticket"))
        self.assertFalse(paused["failovers"])
        self.assertEqual([d.get("path") for _, d in self.sent].count(lost), 1)
        receipt, = [r for r in paused["history"] if r["path"] == lost]
        self.assertNotIn("decision", receipt)
        self.assertNotIn(lost, paused["partial"])

    def test_parallel_denial_disconnect_and_delayed_success(self):
        run = self.start(3, writer="Split")
        denied, lost, delayed = self.paths[1], self.paths[0], self.paths[2]
        sent = threading.Barrier(3, timeout=10)
        settled = threading.Event()

        def dispatch(data, client, runner):
            sent.wait()
            if data["path"] == denied:
                client.usage = {"totalTokens": 50000}
                raise ProviderError("GOOGLE_ACCESS_DENIED")
            if data["path"] == lost:
                raise ProviderError("CLI_CLOSED")
            if not settled.wait(10) or runner.is_set():
                raise InterruptedError()

        def completed(futures):
            # Two peers must have unwound before the healthy client replies.
            for index, result in enumerate(as_completed(futures)):
                if index == 1:
                    settled.set()
                yield result

        self.on_ask = dispatch
        with patch("team_batch.as_completed", completed):
            run.run()
        self.reopen()
        paused = self.checkpoint()
        self.assertEqual((paused["state"], paused["stage"], paused["calls"]), ("paused", "CLI_CLOSED", 3))
        self.assertFalse(paused.get("auto_wait"))
        self.assertFalse(paused.get("resume_ticket"))
        self.assertFalse(paused["failovers"])
        self.assertIsNone(resume_due(self.q, paused, now=time.time() + 3600, factory=self.client))
        self.assertEqual(len(self.sent), 3)
        rows = {r["path"]: r for r in paused["history"]}
        self.assertNotIn("decision", rows[lost])
        self.assertEqual(rows[denied].get("decision"), "declined")
        self.assertEqual(rows[denied]["reason"], "GOOGLE_ACCESS_DENIED")
        self.assertIn("finished", rows[denied])
        self.assertGreaterEqual(rows[denied]["reserved_tokens"], 50000)
        self.assertEqual(paused["partial"], {delayed: delayed + " edited"})

        # An explicit owner decision may retry both unfinished paths, never the successful peer.
        self.on_ask = lambda data, client, runner: None
        resume(Run(self.q, self.job, self.bins, self.client), paused).run()
        ready = self.checkpoint()
        self.assertEqual(ready["state"], "ready")
        self.assertCountEqual([d.get("path") for _, d in self.sent[3:]], [denied, lost, None])
        self.assertEqual(ready["history"][:3], paused["history"])


if __name__ == "__main__":
    unittest.main()
