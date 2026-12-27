"""Offline timeout, cleanup and accounting checks with a real SQLite queue."""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "engine")]
import team_clients as api
from team_clients import ProviderError


class Retry(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        project = home / "demo"
        project.mkdir()
        for name in ("a.txt", "b.txt"):
            (project / name).write_bytes(b"original")
        if sys.platform == "win32":
            from community import Workspace
            ws = Workspace(project)
        else:
            # Exercise the scheduler without the Windows vault and AppContainer.
            self.enterContext(patch.dict(sys.modules, credential_vault=SimpleNamespace(BASE=home),
                    team_container=SimpleNamespace(container=None, launch=None)))
            ws = SimpleNamespace(root=project, path=project.joinpath,
                                 read=lambda path: (path.read_bytes(), path.read_text()))
        from agent_teams import Queue
        self.queue = Queue(ws, home / "jobs.sqlite")
        self.memory = self.enterContext(patch("team_memory_guard.available_mib", return_value=4096))
        self.events = []
        self.sent = []
        self.hook = lambda provider, stage: None
        self.left = {}

    @contextmanager
    def connect(self, provider, binary, stop):
        case = self
        self.assertEqual(binary, provider)

        def step(stage):
            case.events.append((provider, stage))
            case.hook(provider, stage)

        class Fake:
            usage = {"totalTokens": 7}

            def prepare(self, model="", effort=""):
                self.model = model or provider
                self.effort = effort
                step("prepare")

            def limits(self):
                step("quota")
                return {k: [case.left.get(provider, 95), time.time()+900] for k in ("week", "5h")}

            def ask(self, text):
                data = json.loads(text.splitlines()[-1])
                case.sent.append((provider, data.get("path", "review"), self.model, self.effort))
                step("send")
                if "path" in data:
                    return '{"content":"edit"}'
                return '{"decision":"approve","reason":"ok"}'

        try:
            step("open")
            yield Fake()
        finally:
            step("close")

    def start(self, paths=("a.txt",), **kwargs):
        from team_auto import Run
        job = self.queue.start_many(list(paths), "Edit", rounds=1, **kwargs)
        self.runner = Run(self.queue, job, {p:p for p in api.PROVIDERS}, self.connect)
        return self.runner

    def execute(self, *args, **kwargs):
        self.start(*args, **kwargs).run()
        j = self.queue.snapshot()
        self.assertEqual(j["calls"], len(j["history"]))
        self.assertEqual(j["calls"], len(self.sent))
        self.assertLessEqual(j["calls"], j["limit"])
        for path in j["paths"]:
            self.assertEqual(self.queue.ws.path(path).read_bytes(), b"original")
        return j

    def inject(self, provider, stage, code, occurrences=(1,), before=None):
        def hook(name, phase):
            if (name, phase) == (provider, stage) and self.events.count((name, phase)) in occurrences:
                if before:
                    before()
                raise ProviderError(code)
        self.hook = hook

    def reset_case(self):
        self.queue.stop(self.runner.job)
        self.events.clear()
        self.sent.clear()

    def test_idle_reviewer_exits_before_dispatch(self):
        run = self.start(fallback="Codex")
        factory = run.factory

        @contextmanager
        def watch(provider, binary, stop):
            with factory(provider, binary, stop) as client:
                if provider == "Gemini":
                    # Usage comes from a different process and still succeeds.
                    client.proc = SimpleNamespace(poll=lambda: 1 if self.sent else None)
                yield client

        run.factory = watch
        run.run()
        j = self.queue.snapshot()
        self.assertEqual((j["state"], j["calls"]), ("ready", 2))
        self.assertEqual([(p, n) for p, n, *_ in self.sent], [("Codex", "a.txt"), ("Codex", "review")])
        self.assertEqual(j["failovers"][0]["reason"], "CLI_CLOSED")

    def test_setup_timeout_restarts_with_same_model_and_no_extra_charge(self):
        from team_room import member
        for provider, stage, code in (("Codex", "open", "CODEX_PROBE_TIMEOUT"),
                                      ("Claude", "prepare", "CLAUDE_TIMEOUT"),
                                      ("Gemini", "quota", "CLI_TIMEOUT")):
            with self.subTest(provider=provider):
                self.inject(provider, stage, code)
                reviewer = "Claude" if provider != "Claude" else "Gemini"
                crew = [member("Author", "writer", provider, "🦊", "selected", "high"),
                        member("Review", "reviewer", reviewer, "🐼")]
                j = self.execute(lineup=crew, fallback="Codex")
                self.assertEqual(j["state"], "ready", j)
                self.assertEqual((j["calls"], j["limit"], j["cli_restarts"]), (2, 2, 1))
                self.assertEqual(j["last_cli_restart"], dict(provider=provider, role="writer", reason=code))
                self.assertEqual(self.sent[0], (provider, "a.txt", "selected", "high"))
                self.assertEqual([s for p,s in self.events if p==provider and s in ("open","close")],
                                 ["open","close","open","close"])
                self.assertFalse(j["failovers"])
                self.reset_case()

    def test_at_most_one_restart_before_fallback_or_pause(self):
        for backup in (None, "Claude"):
            with self.subTest(backup=backup):
                self.inject("Codex", "quota", "CLI_TIMEOUT", range(1, 10))
                j = self.execute(fallback=backup)
                self.assertEqual(self.events.count(("Codex", "open")), 2)
                self.assertEqual(j["cli_restarts"], 1)
                if backup:
                    self.assertEqual(j["state"], "ready", j)
                    self.assertEqual([s[0] for s in self.sent], ["Claude", "Gemini"])
                    self.assertEqual(j["failovers"][0]["reason"], "CLI_TIMEOUT")
                else:
                    self.assertEqual((j["state"], j["stage"], j["calls"]), ("paused", "CLI_TIMEOUT", 0))
                self.reset_case()

    def test_reviewer_released_before_refresh_without_repeating_writes(self):
        self.inject("Gemini", "quota", "CLI_TIMEOUT", (2,))
        j = self.execute()
        self.assertEqual(j["state"], "ready", j)
        self.assertEqual(j["last_cli_restart"]["role"], "reviewer")
        self.assertEqual([s[:2] for s in self.sent], [("Codex","a.txt"), ("Gemini","review")])
        self.assertEqual([s for p,s in self.events if p=="Gemini"],
                         ["open","prepare","quota","quota","close","open","prepare","quota","send","close"])

    def test_initial_and_refreshed_reviewer_checks_share_one_restart(self):
        self.inject("Gemini", "quota", "CLI_TIMEOUT", (1,3))
        j = self.execute()
        self.assertEqual((j["state"], j["stage"], j["cli_restarts"]), ("paused", "CLI_TIMEOUT", 1))
        self.assertEqual(self.events.count(("Gemini", "open")), 2)
        self.assertEqual([s[:2] for s in self.sent], [("Codex", "a.txt")])

    def test_after_dispatch_never_replay_or_switch(self):
        for provider, code in (("Codex","CLI_TIMEOUT"), ("Claude","CLAUDE_TIMEOUT"),
                               ("Gemini","CLI_TIMEOUT")):
            with self.subTest(provider=provider):
                self.inject(provider, "send", code)
                j = self.execute(writer="Claude" if provider=="Claude" else "Codex",
                                 fallback="Claude" if provider!="Claude" else "Codex")
                self.assertEqual((j["state"],j["stage"]), ("paused",code))
                self.assertEqual(self.events.count((provider,"open")), 1)
                self.assertNotIn("decision", j["history"][-1])
                self.assertFalse(j.get("cli_restarts") or j["failovers"])
                self.reset_case()

    def test_no_retry_for_protocol_policy_or_model_errors(self):
        for code in ("PERMISSION_DENIED","MODEL_MISMATCH","CLI_CHANGED","CODEX_PROTOCOL","CLI_CLOSED"):
            with self.subTest(code=code):
                self.inject("Codex", "prepare", code)
                j = self.execute()
                self.assertEqual((j["state"],j["stage"],j["calls"]), ("paused",code,0))
                self.assertEqual(self.events.count(("Codex","open")), 1)
                self.assertFalse(j.get("cli_restarts"))
                self.reset_case()

    def test_cancellation_deadlines_and_low_memory_prevent_restart(self):
        for reason in ("cancel","deadline","watch_until","memory"):
            with self.subTest(reason=reason):
                def interrupt():
                    if reason == "cancel":
                        self.runner.cancel.set()
                    elif reason == "memory":
                        self.memory.return_value = 200
                    else:
                        with self.queue.transaction() as job:
                            job[reason] = time.time()-1
                self.inject("Codex", "prepare", "CLI_TIMEOUT", before=interrupt)
                j = self.execute(fallback="Claude")
                self.assertEqual(self.events.count(("Codex","open")), 1)
                self.assertFalse(j.get("cli_restarts") or j["failovers"] or self.sent)
                self.reset_case()

    def test_parallel_writer_restart_does_not_duplicate_peer(self):
        self.inject("Gemini", "quota", "CLI_TIMEOUT")
        j = self.execute(("a.txt","b.txt"), writer="Split", reviewer="Claude", parallel=2)
        self.assertEqual(j["state"], "ready", j)
        self.assertEqual(sorted(s[1] for s in self.sent), ["a.txt","b.txt","review"])
        self.assertEqual(j["cli_restarts"], 1)

    def test_quota_failure_identifies_worker_and_sample(self):
        import team_batch
        from team_room import member
        for role in ("parallel", "reviewer", "integrator", "busy"):
            with self.subTest(role=role):
                target = "Gemini"
                crew = [member("Author","writer","Codex","🦊"), member("Merge","integrator",target,"🐯"),
                        member("Review","reviewer","Claude","🐼")]
                if role == "integrator":
                    run = self.start(lineup=crew)
                elif role == "reviewer":
                    run = self.start()
                else:
                    run = self.start(("a.txt","b.txt"), writer="Split", reviewer="Claude", parallel=2)
                self.left[target] = 11 if role == "busy" else 3
                if role == "busy":
                    with self.queue.transaction(shared=True) as shared:
                        shared[target] = {"other":[time.time()+240,10]}
                with self.queue.transaction() as job:
                    run.key = job["runner"] = "run"
                code = "QUOTA_BUSY" if role == "busy" else "RESERVE_REACHED"
                with self.assertRaisesRegex(ProviderError,code) as failure:
                    team_batch.execute(run,job)
                self.assertEqual(run.provider,target)
                self.assertEqual(failure.exception.windows["week"][0], self.left[target])
                self.reset_case()


class Transport(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(subprocess, "CREATE_NO_WINDOW", 0, create=True))
        self.stop = threading.Event()
        self.client = api.Gemini("agy.exe", ".", self.stop)

    def test_broken_pipe_before_or_during_dispatch_has_fixed_error(self):
        for error in (BrokenPipeError(), OSError(22, "invalid handle")):
            self.client.proc = Mock()
            self.client.proc.poll.return_value = None
            self.client.proc.stdin.flush.side_effect = error
            with self.assertRaisesRegex(ProviderError, "^CLI_CLOSED$"):
                self.client.send(method="session/prompt")
            self.client.proc.stdin.write.assert_called_once()

    def test_inherited_pipe_does_not_hide_dead_cli(self):
        self.client.proc = Mock()
        self.client.proc.poll.return_value = 1
        with self.assertRaisesRegex(ProviderError, "^CLI_CLOSED$"):
            self.client.send(method="initialize")
        self.client.proc.stdin.write.assert_not_called()
        with self.assertRaisesRegex(ProviderError, "^CLI_CLOSED$"):
            self.client.receive(time.monotonic()+2)

    def test_blocked_pipe_does_not_hold_close_or_kill_another_process(self):
        release = threading.Event()
        child = self.client.proc = Mock()
        child.poll.return_value = None
        self.client.reader = Mock()
        child.stdin.write.side_effect = lambda data: release.wait(5)
        child.kill.side_effect = release.set
        self.addCleanup(release.set)
        with api.setup_window(.1), self.assertRaisesRegex(ProviderError,"CLI_TIMEOUT"):
            self.client.send(method="initialize")
        self.client.close()
        child.kill.assert_called_once_with()
        self.assertFalse(self.client.sender.is_alive())
        self.assertTrue(release.is_set())

    def test_shared_preflight_deadline_expires_and_is_reset_on_exit(self):
        with api.setup_window(0), self.assertRaisesRegex(ProviderError,"CLI_TIMEOUT"):
            self.client.receive(time.monotonic()+35)
        self.client.messages.put({"result":True})
        self.assertEqual(self.client.receive(time.monotonic()+1), {"result":True})

    def test_usage_child_is_interruptible_and_errors_are_fixed_codes(self):
        self.client.usage_options = {}
        for failure, expected in ((ProviderError("GEMINI_PROBE_TIMEOUT"), "CLI_TIMEOUT"),
                                  (ProviderError("GEMINI_PROBE_FAILED"), "QUOTA_MISSING"),
                                  (InterruptedError(), None)):
            with api.setup_window(23), patch.object(self.client,"_probe",side_effect=failure):
                with self.assertRaises(ProviderError if expected else InterruptedError) as error:
                    self.client.limits()
                if expected:
                    self.assertEqual(str(error.exception), expected)


if __name__ == "__main__":
    unittest.main()
