"""Offline sampling, process boundaries and CPU scheduling."""
from contextlib import contextmanager
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import team_load as load
import team_memory_guard as guard
from team_clients import ProviderError


class Sampling(unittest.TestCase):
    def setUp(self):
        self.job = dict(job="task", runner="run", state="writer", parallel=3,
                        deadline=time.time()+1800, watch_until=time.time()+60)
        self.run = SimpleNamespace(queue=self, job="task", key="run", cancel=threading.Event())

    @contextmanager
    def transaction(self):
        proposed = self.job.copy()
        yield proposed
        self.job = proposed

    def test_scoped_live_snapshot_and_no_desktop_attribution(self):
        with patch.object(load.time, "monotonic", return_value=300) as clock:
            with self.assertRaises(RuntimeError):
                with load.track(self.run, object(), "Claude Desktop", "reviewer", ""):
                    clock.return_value += 4.7
                    row, = load.snapshot(self.job)
                    self.assertEqual(row, dict(provider="Claude Desktop", role="reviewer", path="",
                                               elapsed=4, cpu=None, mib=None, system_cpu=load.system_cpu()))
                    for change in (dict(runner="old"), dict(job="other"), dict(state="ready")):
                        self.assertEqual(load.snapshot(dict(self.job, **change)), [])
                    row.update(role="changed")
                    self.assertEqual(load.snapshot(self.job)[0]["role"], "reviewer")
                    raise RuntimeError("interrupted")
        self.assertEqual(load.snapshot(self.job), [])

    def test_registration_order_is_independent_of_completion(self):
        with load.track(self.run, object(), "Codex", "writer", "a.txt"):
            with load.track(self.run, object(), "Codex", "writer", "b.txt"):
                self.assertEqual([row["path"] for row in load.snapshot(self.job)], ["a.txt","b.txt"])
            self.assertEqual([row["path"] for row in load.snapshot(self.job)], ["a.txt"])
        self.assertEqual(load.snapshot(self.job), [])

    def test_cpu_uses_deltas_and_excludes_recycled_and_gone_children(self):
        mb = 1024**2
        before = {1:(9,40,mb), 2:(10,100,mb), 3:(10,100,mb)}
        after = {1:(9,60,mb), 2:(12,125,2*mb)}
        self.assertEqual(load._usage(after, before, 100), (20, 3))
        self.assertEqual(load._usage(after, None, 100), (None, 3))
        after[1] = (9,60,None)
        self.assertEqual(load._usage(after, before, 100), (20,None))
        self.assertEqual(load._usage(None, before, 100), (None,None))

    def test_child_handle_lifetime_and_parent_birth_constraints(self):
        api = Mock()
        api.OpenProcess.side_effect = lambda access, inherit, pid: pid
        root = SimpleNamespace(pid=1, _handle=1)
        children = {1:[2,3], 2:[4], 3:[5], 999:[7]}
        births = {1:200,2:201,3:199,4:220}
        with patch.object(load, "_read", side_effect=lambda _, h:(births[h],1,1000)):
            self.assertEqual(set(load._tree(api, root, children, 260)), {1,2,4})
            self.assertEqual(api.CloseHandle.call_count, 3)
            self.assertIsNone(load._tree(api, root, children, 215))
            self.assertEqual(api.CloseHandle.call_count, 6)
        api.OpenProcess.side_effect = None
        api.OpenProcess.return_value = None
        with patch.object(load, "_read", return_value=(200,1,1000)):
            self.assertIsNone(load._tree(api, root, children, 260))

    def test_sustained_load_and_recovery_with_hysteresis(self):
        cpu = load._Pressure()
        ticks = idle = 0
        self.assertIsNone(cpu.observe((ticks,idle)))
        for usage, active in ((100,False),(81,False),(90,False),(94,False),(96,True),
                              (72,True),(70,True),(88,True),(54,True),(69,False)):
            ticks += 100
            idle += 100 - usage
            self.assertEqual(cpu.observe((ticks,idle)), 100)
            self.assertEqual((cpu.cpu,cpu.active), (usage,active))
        self.assertIsNone(cpu.observe(None))
        self.assertEqual((cpu.cpu,cpu.active), (None,False))

    def test_cpu_reduces_only_upcoming_workers_and_keeps_ram_pause(self):
        until = self.job["watch_until"]
        with patch.object(load,"pressure",return_value=(95,True)) as cpu, \
                patch.object(guard,"available_mib",return_value=4096) as free:
            self.assertEqual(guard.check(self.run,3), 1)
            self.assertEqual(self.job["cpu_guard"], dict(
                active=True,workers=1,requested=3,cpu=95,reductions=1))
            self.assertFalse(self.job["memory"]["limited"])
            self.assertEqual(self.job["parallel"],3)
            self.assertEqual(self.job["watch_until"],until)
            free.return_value = 380
            with self.assertRaisesRegex(ProviderError,"LOW_MEMORY"):
                guard.check(self.run,2)
            free.return_value = None
            self.assertEqual(guard.check(self.run,3),1)
            cpu.return_value = (64,False)
            self.assertEqual(guard.check(self.run,3),3)
            self.assertFalse(self.job["cpu_guard"]["active"])
            self.assertEqual(self.job["cpu_guard"]["reductions"],2)

    def test_stale_pressure_cannot_limit_another_job(self):
        with patch.object(load, "_system", (time.monotonic(),95,True)):
            self.assertEqual(load.pressure(self.run), (None,False))
            with load.track(self.run, object(), "Codex", "reviewer"):
                self.assertEqual(load.pressure(self.run), (95,True))
                with patch.object(load,"_system",(time.monotonic()-10,95,True)):
                    self.assertEqual(load.pressure(self.run), (None,False))
                    self.assertIsNone(load.system_cpu())

    @unittest.skipUnless(sys.platform == "win32", "Windows native process metrics")
    def test_real_private_resident_and_cpu_of_a_short_local_process(self):
        with subprocess.Popen([sys.executable, "-I", "-B", "-c",
                               "import time; block = bytearray(12*1024**2); time.sleep(10)"],
                              creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            try:
                with load.track(self.run, SimpleNamespace(proc=proc),"Codex","writer","one"):
                    deadline = time.monotonic() + 6
                    while time.monotonic() < deadline:
                        row, = load.snapshot(self.job)
                        if row["cpu"] is not None and (row["mib"] or 0) >= 10:
                            break
                        time.sleep(.1)
                    self.assertGreaterEqual(row["mib"],10)
                    self.assertTrue(0 <= row["cpu"] <= 100)
                    self.assertTrue(0 <= row["system_cpu"] <= 100)
            finally:
                proc.terminate()
            self.assertEqual(load.snapshot(self.job), [])


if __name__ == "__main__":
    unittest.main()
