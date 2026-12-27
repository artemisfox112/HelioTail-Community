"""Memory scheduling without exhausting the host or invoking real agents."""
from contextlib import contextmanager
import ctypes
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "engine"),
                str(Path(__file__).resolve().parents[1])]
import team_memory_guard as guard
from team_clients import ProviderError


class MemoryGuard(unittest.TestCase):
    def setUp(self):
        self.job = dict(job="task", runner="run", state="writer", parallel=3,
                        deadline=time.time()+1800, watch_until=time.time()+60)
        self.run = SimpleNamespace(queue=self, job="task", key="run", cancel=threading.Event())

    @contextmanager
    def transaction(self):
        proposed = self.job.copy()
        yield proposed
        self.job = proposed

    def check(self, free, requested=1, **options):
        with patch.object(guard, "available_mib", return_value=free):
            return guard.check(self.run, requested, **options)

    def test_exact_thresholds_and_owner_cap(self):
        for free, cap in [(0, 0), (767, 0), (768, 1), (1535, 1),
                          (1536, 2), (2303, 2), (2304, 3), (8192, 3)]:
            for requested in (1, 2, 3):
                with self.subTest(free=free, requested=requested):
                    self.assertEqual(guard.plan(free, requested), dict(
                        available_mib=free, requested=requested, workers=min(requested, cap),
                        limited=requested > cap))
        self.assertEqual(guard.plan(65536, 20)["workers"], 3)
        for n in (False, 1.0, -1, 0):
            with self.assertRaises(ValueError):
                guard.plan(2000, n)

    def test_unavailable_keeps_approved_parallelism(self):
        self.assertEqual(self.check(None, 2), 2)
        self.assertNotIn("memory", self.job)
        self.check(960, 2)
        snapshot = self.job["memory"].copy()
        self.assertEqual(self.check(None, 2), 2)
        self.assertEqual(self.job["memory"], snapshot)

    def test_native_counter_and_failure(self):
        def read(pointer):
            data = ctypes.cast(pointer, ctypes.POINTER(guard._Memory)).contents
            self.assertEqual(data.length, 64)
            data.total = 16 * 1024**3
            data.available = 1536 * 1024**2 - 1
            return True

        with patch.object(guard, "os", SimpleNamespace(name="nt")):
            with patch.object(guard, "_reader", return_value=read):
                self.assertEqual(guard.available_mib(), 1535)
            with patch.object(guard, "_reader", side_effect=OSError()):
                self.assertIsNone(guard.available_mib())
            with patch.object(guard, "_reader", return_value=lambda p: False):
                self.assertIsNone(guard.available_mib())

    def test_recovery_and_low_water_mark(self):
        until = self.job["watch_until"]
        self.assertEqual(self.check(1800, 3), 2)
        self.assertEqual(self.check(900, 3), 1)
        self.assertEqual(self.check(4096, 3), 3)
        self.assertEqual(self.check(3100), 1)
        self.assertFalse(self.job["memory"]["limited"])
        self.assertEqual(self.job["memory"]["min_available_mib"], 900)
        self.assertEqual(self.job["memory"]["peak_requested"], 3)
        self.assertEqual(self.job["memory"]["peak_workers"], 1)
        self.assertEqual(self.job["parallel"], 3)
        self.assertEqual(self.job["watch_until"], until)

    def test_pause_commits_before_exception_and_retains_progress(self):
        self.job.update(state="reviewer", drafts={"x": "approved text"}, tested=True)
        self.check(920, 3)
        with self.assertRaisesRegex(ProviderError, "LOW_MEMORY"):
            self.check(512)
        self.assertEqual(self.job["memory"]["workers"], 0)
        self.assertEqual(self.job["drafts"], {"x": "approved text"})
        self.assertTrue(self.job["tested"])
        self.check(4096)
        self.assertEqual(self.job["memory"]["peak_workers"], 0)

    def test_cold_desktop_requires_launch_headroom_only_until_connected(self):
        self.assertEqual(self.check(1535), 1)
        with self.assertRaisesRegex(ProviderError, "LOW_MEMORY"):
            self.check(1535, cold_desktop=True)
        self.assertTrue(self.job["memory"]["cold_desktop"])
        self.assertEqual(self.job["memory"]["workers"], 0)
        self.assertEqual(self.check(1536, cold_desktop=True), 1)
        self.assertEqual(self.check(1536), 1)
        self.assertFalse(self.job["memory"].get("cold_desktop"))
        self.assertEqual(self.check(768), 1)

    def test_stale_cancelled_or_expired_never_write(self):
        for fields in (dict(job="new"), dict(runner="new"), dict(state="paused"),
                       dict(watch_until=0), dict(deadline=0)):
            with self.subTest(fields=fields), patch.dict(self.job, fields):
                with self.assertRaises(InterruptedError):
                    self.check(0)
                self.assertNotIn("memory", self.job)
        self.run.cancel.set()
        with self.assertRaises(InterruptedError):
            self.check(None)
        self.assertNotIn("memory", self.job)

    @unittest.skipUnless(sys.platform == "win32", "Windows Agent Teams queue")
    def test_throttle_pause_resume_only_unfinished_files(self):
        import community
        import agent_teams
        import team_auto
        import team_checkpoint

        requested = []
        free = 1000

        class Client:
            model = "test"
            usage = {}

            def prepare(self):
                pass

            def limits(self):
                return {k: [95, time.time()+900] for k in ("week", "5h")}

            def ask(self, prompt):
                nonlocal free
                data = json.loads(prompt.rsplit("\n", 1)[1])
                if "files" in data:
                    return '{"decision":"approve","reason":"ok"}'
                requested.append(data["path"])
                if len(requested) == 1:
                    free = 300
                return json.dumps(dict(content=data["original"]+" done"))

        @contextmanager
        def connect(*args):
            yield Client()

        with tempfile.TemporaryDirectory() as tmp, patch.object(
                guard, "available_mib", side_effect=lambda: free):
            base = Path(tmp).resolve()
            project = base / "demo"
            project.mkdir()
            paths = ["first.txt", "second.txt"]
            for name in paths:
                (project/name).write_text(name, encoding="utf-8")
            queue = agent_teams.Queue(community.Workspace(project), base / "queue.sqlite")
            key = queue.start_many(paths, "Append done", parallel=2)
            bins = {"Codex": True, "Gemini": True}
            team_auto.Run(queue, key, bins, connect).run()
            paused = queue.snapshot()
            self.assertEqual((paused["state"], paused["stage"]), ("paused", "LOW_MEMORY"))
            self.assertEqual(paused["partial"], {"first.txt": "first.txt done"})
            self.assertEqual(requested, paths[:1])
            free = 4096
            team_checkpoint.resume(team_auto.Run(queue, key, bins, connect), paused).run()
            self.assertEqual(queue.snapshot()["state"], "ready")
            self.assertEqual(requested, paths)


if __name__ == "__main__":
    unittest.main()
