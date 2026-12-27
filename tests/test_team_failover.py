"""Provider failover through the real queue, with no network or user accounts."""
from contextlib import contextmanager
import json
import subprocess
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import community
from agent_teams import Queue
from team_auto import Run
from team_checkpoint import steer
from team_clients import DESKTOP, DESKTOP_BIN, ProviderError, Codex, Gemini
from team_room import member


class Failover(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.root = home / "project"
        self.root.mkdir()
        for path in ("a.txt", "b.txt", "test.py"):
            (self.root / path).write_text("base")
        self.q = Queue(community.Workspace(self.root), home / "queue.sqlite")
        self.enterContext(patch("team_memory_guard.available_mib", return_value=4000))
        self.bins = {"Codex": True, "Gemini": True, "Claude": True}
        self.left = {}
        self.connected = []
        self.sent = []
        self.on_ask = lambda provider, data: None
        self.unavailable = set()

    @contextmanager
    def client(self, provider, binary, stop):
        self.connected.append(provider)
        if len(self.connected) > 12:
            raise RuntimeError("Too many client launches")
        case = self

        class Fake:
            usage = {"totalTokens": 7}

            def prepare(self, model="", effort=""):
                if model in case.unavailable:
                    raise ProviderError("MODEL_UNAVAILABLE")
                self.model = model or provider + "-default"
                self.effort = effort

            def limits(self):
                left = case.left.get(provider, 90)
                return {k: [left, time.time() + 900] for k in ("week", "5h")}

            def ask(self, prompt):
                line = prompt.rsplit("\n", 1)[-1]
                # The architect's payload follows its instructions on the same line.
                data = json.loads(line if line.startswith("{") else line[line.index('{"goal":'):])
                case.sent.append((provider, data, prompt))
                answer = case.on_ask(provider, data)
                if answer is not None:
                    return json.dumps(answer)
                if "path" in data:
                    return json.dumps(dict(content=provider + " edited " + data["path"]))
                return json.dumps(dict(decision="approve", reason="ok"))

        yield Fake()

    def start(self, paths=("a.txt",), note=None, **options):
        job = self.q.start_many(list(paths), "Edit selected files", **options)
        if note:
            steer(self.q, job, note)
        Run(self.q, job, self.bins, self.client).run()
        j = self.q.snapshot()
        self.assertEqual(j["calls"], len(j["history"]))
        self.assertLessEqual(j["calls"], j["limit"])
        self.assertTrue(all((self.root / path).read_text() == "base" for path in paths))
        return j

    def test_explicit_consent_required(self):
        for target in ("unknown", DESKTOP, {}, True):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "BAD_FALLBACK"):
                self.q.start_many(["a.txt"], "Edit", fallback=target)
            self.assertFalse(self.q.snapshot())
        self.left["Codex"] = 10
        j = self.start()
        self.assertEqual((j["state"], j["stage"]), ("paused", "RESERVE_REACHED"))
        self.assertFalse(j.get("failovers"))
        self.assertFalse(self.sent)

    def test_writer_quota_falls_back_before_charging(self):
        self.left["Codex"] = 10
        j = self.start(fallback="Claude", rounds=1)
        self.assertEqual(j["state"], "ready", j)
        self.assertEqual([r["provider"] for r in j["history"]], ["Claude", "Gemini"])
        event, = j["failovers"]
        keys = ("role", "path", "source", "target", "reason", "round", "version")
        self.assertEqual(tuple(event[k] for k in keys),
                         ("writer", "a.txt", "Codex", "Claude", "RESERVE_REACHED", 1, 0))

    def test_missing_writer_cli(self):
        del self.bins["Codex"]
        j = self.start(reviewer="Claude", fallback="Gemini")
        self.assertEqual(j["state"], "ready", j)
        self.assertNotIn("Codex", self.connected)
        self.assertEqual([p for p, _, _ in self.sent], ["Gemini", "Claude"])

    def test_reserve_applies_to_replacement_too(self):
        self.left.update(Codex=5, Claude=33)
        j = self.start(fallback="Claude", resources={"floors": {"Claude": 33}})
        self.assertEqual((j["state"], j["stage"]), ("paused", "RESERVE_REACHED"))
        self.assertFalse(self.sent)
        self.assertEqual(self.connected.count("Claude"), 1)

    def test_denial_from_backup_stops_the_chain(self):
        def refuse(provider, data):
            raise ProviderError("CLAUDE_LIMIT" if provider == "Claude" else "GOOGLE_ACCESS_DENIED")
        self.on_ask = refuse
        j = self.start(writer="Gemini", reviewer="Codex", fallback="Claude", rounds=1)
        self.assertEqual((j["state"], j["stage"]), ("paused", "CLAUDE_LIMIT"))
        self.assertEqual([p for p, _, _ in self.sent], ["Gemini", "Claude"])
        self.assertEqual(j["calls"], 2)
        self.assertEqual(len(j["failovers"]), 1)

    def test_denied_attempt_retains_its_token_reservation(self):
        def refuse(provider, data):
            raise ProviderError("GOOGLE_ACCESS_DENIED")
        self.on_ask = refuse
        # Leave room for one estimate only. A refusal must not reset that budget.
        job = self.q.start_many(["a.txt"], "Edit", writer="Gemini", reviewer="Codex", fallback="Claude")
        with self.q.transaction() as j:
            f = j["forecast"]
            cap = (f["high"] + f["first"] - 1) // f["first"]
            j["resources"] = dict(j["resources"], cap=cap)
        Run(self.q, job, self.bins, self.client).run()
        j = self.q.snapshot()
        self.assertEqual((j["state"], j["stage"]), ("paused", "TOKEN_BUDGET"))
        self.assertEqual([p for p, _, _ in self.sent], ["Gemini"])
        self.assertEqual(j["history"][0]["reserved_tokens"], cap)

    def test_missing_profile_model_keeps_role_and_uses_backup_defaults(self):
        author = member("Expert", "writer", "Codex", "🦊", "gpt-missing", "high", "Keep units")
        reviewer = member("QA", "reviewer", "Gemini", "🦉")
        self.unavailable.add(author["model"])
        j = self.start(lineup=[author, reviewer], fallback="Claude")
        self.assertEqual(j["state"], "ready", j)
        agent = j["crew"]["writers"]["a.txt"]
        self.assertEqual((agent["provider"], agent["role"], agent["model"], agent["effort"]),
                         ("Claude", "writer", "", ""))
        self.assertEqual(j["crew"]["reviewer"], reviewer)
        self.assertEqual(j["history"][0]["model"], "Claude-default")
        self.assertIn("Keep units", self.sent[0][2])

    def test_auxiliary_roles_keep_their_own_tasks(self):
        def help_team(provider, data):
            if "drafts" in data:
                return dict(edits=[])
            if "files" in data and "changes" not in data:
                return dict(content="Plan for authors")
        self.on_ask = help_team
        self.unavailable.add("retired")
        lineup = [member("Planner", "architect", "Gemini", "🐼", "retired", "medium"),
                  member("Writer", "writer", "Codex", "🦊"),
                  member("Merge", "integrator", "Codex", "🐯", "retired", "high"),
                  member("Review", "reviewer", "Gemini", "🦉")]
        j = self.start(lineup=lineup, fallback="Claude")
        self.assertEqual(j["state"], "ready", j)
        self.assertEqual([(r["role"], r["provider"]) for r in j["history"]],
                         [("architect", "Claude"), ("writer", "Codex"),
                          ("integrator", "Claude"), ("reviewer", "Gemini")])
        self.assertEqual(self.sent[1][1]["architect_advice"], "Plan for authors")
        self.assertEqual(self.sent[2][1]["drafts"], j["drafts"])

    def test_reviewer_preflight_uses_selected_backup(self):
        self.left["Gemini"] = 1
        j = self.start(fallback="Claude")
        self.assertEqual(j["state"], "ready", j)
        self.assertEqual([p for p, _, _ in self.sent], ["Codex", "Claude"])
        self.assertEqual(j["failovers"][0]["role"], "reviewer")
        self.assertEqual(self.sent[-1][1]["files"][0]["draft"], "Codex edited a.txt")

    def test_reviewer_quota_after_writing_reuses_tested_draft(self):
        def exhaust(provider, data):
            if provider == "Codex":
                self.left["Gemini"] = 0
        self.on_ask = exhaust
        passed = dict(ran=1, skipped=0, errors=0, failures=0, issues=[])
        with patch("team_tests.run_suite", return_value=passed) as checks:
            j = self.start(fallback="Claude", tests=["test.py"], rounds=1)
        self.assertEqual(j["state"], "ready", j)
        self.assertEqual(checks.call_count, 1)
        self.assertEqual([p for p, _, _ in self.sent], ["Codex", "Claude"])
        self.assertIn("Local unittest ran 1", self.sent[-1][2])

    def test_parallel_denial_preserves_peer_draft_and_context(self):
        def refuse(provider, data):
            if provider == "Gemini":
                deadline = time.monotonic() + 6
                while "a.txt" not in self.q.snapshot()["partial"]:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Sibling failed to commit")
                    time.sleep(.02)
                raise ProviderError("GEMINI_UNAVAILABLE_HERE")

        self.on_ask = refuse
        j = self.start(["a.txt", "b.txt"], writer="Split", reviewer="Codex", parallel=2,
                       fallback="Claude", note="Keep metrics", instructions={"b.txt": "Use bytes"},
                       rounds=1)
        self.assertEqual(j["state"], "ready", j)
        self.assertEqual(j["drafts"], {"a.txt": "Codex edited a.txt", "b.txt": "Claude edited b.txt"})
        self.assertEqual(j["calls"], 4)
        self.assertEqual(len(j["failovers"]), 1)
        target, = [data for p, data, _ in self.sent if p == "Claude"]
        self.assertEqual(target["goal"], "Edit selected files")
        self.assertEqual(target["owner_updates"], ["Keep metrics"])
        self.assertEqual(target["task"], "Use bytes")
        self.assertEqual(target["context"]["a.txt"], j["drafts"]["a.txt"])
        handoff = target["handoff"]
        self.assertEqual(handoff["completed"], ["a.txt"])
        self.assertEqual((handoff["source"], handoff["target"], handoff["reason"]),
                         ("Gemini", "Claude", "GEMINI_UNAVAILABLE_HERE"))

    def test_repair_context_keeps_feedback_and_prior_draft(self):
        def revise(provider, data):
            if provider == "Gemini" and not self.left:
                self.left["Codex"] = 1
                return dict(decision="revise", reason="Fix the units")
        self.on_ask = revise
        j = self.start(fallback="Claude", rounds=2)
        self.assertEqual(j["state"], "ready", j)
        self.assertEqual(j["round"], 2)
        target, = [data for p, data, _ in self.sent if p == "Claude"]
        self.assertEqual(target["feedback"].strip(), "Fix the units")
        self.assertEqual(target["draft"], "Codex edited a.txt")

    def test_explicit_repair_writer_failure_clears_its_model(self):
        def revise(provider, data):
            if "files" in data and len(self.sent) == 2:
                return dict(decision="revise", reason="Repair")
        self.on_ask = revise
        self.unavailable.add("retired")
        repair = member("Expert", "writer", "Codex", "🦊", "retired", "high")
        j = self.start(writer="Gemini", reviewer="Gemini", stronger=repair, fallback="Claude")
        self.assertEqual(j["state"], "ready", j)
        self.assertEqual(j["history"][-2]["model"], "Claude-default")
        self.assertEqual(j["handoffs"][0]["reason"], "revise")
        self.assertEqual(j["failovers"][0]["reason"], "MODEL_UNAVAILABLE")

    def test_ambiguous_or_unsafe_outcomes_never_replay(self):
        for reason in ("CLI_TIMEOUT", "CLI_CLOSED", "TOOLS_DENIED", "BAD_RESPONSE", "CHECK_CLI_PATH"):
            with self.subTest(reason=reason):
                def fail(provider, data):
                    raise ProviderError(reason)
                self.on_ask = fail
                self.sent.clear()
                j = self.start(fallback="Claude")
                self.assertEqual((j["state"], j["stage"]), ("paused", reason))
                self.assertEqual([p for p, _, _ in self.sent], ["Codex"])
                self.assertFalse(j.get("failovers"))
                self.q.stop(j["job"])

    def test_budget_is_global(self):
        j = self.start(fallback="Claude", resources={"cap": 1})
        self.assertEqual((j["state"], j["stage"]), ("paused", "TOKEN_BUDGET"))
        self.assertFalse(self.sent)
        self.assertFalse(j.get("failovers"))

    def test_changed_source_is_not_forwarded(self):
        def change(provider, data):
            (self.root / "a.txt").write_text("external edit")
            raise ProviderError("GOOGLE_ACCESS_DENIED")
        self.on_ask = change
        job = self.q.start_many(["a.txt"], "Edit", writer="Gemini", reviewer="Codex", fallback="Claude")
        Run(self.q, job, self.bins, self.client).run()
        self.assertEqual(self.q.snapshot()["state"], "paused")
        self.assertEqual([p for p, _, _ in self.sent], ["Gemini"])
        self.assertEqual((self.root / "a.txt").read_text(), "external edit")

    def test_desktop_is_never_reassigned(self):
        self.bins[DESKTOP] = DESKTOP_BIN
        with patch("team_desktop.ask", side_effect=ProviderError("DESKTOP_TIMEOUT")):
            j = self.start(reviewer=DESKTOP, fallback="Claude")
        self.assertEqual((j["state"], j["stage"]), ("paused", "DESKTOP_TIMEOUT"))
        self.assertNotIn("Claude", self.connected)
        self.assertFalse(j.get("failovers"))


class ClientErrors(unittest.TestCase):
    def reply(self, answer, stop="end_turn", output=0):
        client = Gemini("agy.exe", ".", None)
        client.session, client.parts = "test", [answer]
        client.request = lambda *a, **k: dict(stopReason=stop, usage={"outputTokens":output})
        return client.ask("test")

    def test_denial_text_in_generated_file_is_not_a_refusal(self):
        body=json.dumps({"content":"Error: User location is not supported. #3501 do not have a valid license"})
        for raw in (body, "```json\n"+body+"\n```"):
            self.assertEqual(self.reply(raw),raw)
        message="Error: User location is not supported"
        with self.assertRaisesRegex(ProviderError,"GEMINI_INCOMPLETE"):
            self.reply(message,"cancelled")
        with self.assertRaisesRegex(ProviderError,"GEMINI_REQUEST_FAILED"):
            self.reply(message,output=23)
        with self.assertRaisesRegex(ProviderError,"GEMINI_UNAVAILABLE_HERE"):
            self.reply(message)
        with self.assertRaisesRegex(ProviderError,"GOOGLE_ACCESS_DENIED"):
            self.reply("⚠ Error #3501")

    def test_preflight_quota_only(self):
        codex=Codex("codex.exe",".",None)
        with patch.object(codex,"request",side_effect=ProviderError("CLI_ACCOUNT_RATELIMITS_READ")):
            with self.assertRaisesRegex(ProviderError,"QUOTA_MISSING"):
                codex.limits()
        gemini=Gemini("agy.exe",".",None)
        gemini.usage_options={}
        with patch("team_clients.subprocess.check_output",return_value=b"not-json"):
            with self.assertRaisesRegex(ProviderError,"QUOTA_MISSING"):
                gemini.limits()
        with patch("team_clients.subprocess.check_output",side_effect=subprocess.TimeoutExpired("usage",1)):
            with self.assertRaisesRegex(ProviderError,"CLI_TIMEOUT"):
                gemini.limits()

    def test_wrong_recipient_or_later_round_has_no_stale_context(self):
        from team_failover import context
        job=dict(round=1,version=0,assignments={"a":"Gemini"},failovers=[
            dict(role="writer",path="a",source="Codex",target="Gemini",reason="RESERVE_REACHED",round=1,version=0)])
        self.assertIn("handoff",context(job,"writer","a"))
        for change in (dict(round=2),dict(version=1),dict(assignments={"a":"Claude"})):
            self.assertEqual(context({**job,**change},"writer","a"),{})


if __name__ == "__main__":
    unittest.main()
