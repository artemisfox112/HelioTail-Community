"""Queue-level repair routing with synthetic providers and no external quota."""
from contextlib import contextmanager
import json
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
from team_checkpoint import resume
import team_handoff
from team_room import member


class Handoffs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        root = home / "project"
        root.mkdir()
        self.paths = ["first.txt", "second.txt"]
        for path in self.paths:
            (root / path).write_text("initial")
        (root / "test.py").write_text("import unittest")
        self.q = Queue(community.Workspace(root), home / "queue.sqlite")
        self.stronger = member("Expert", "writer", "Codex", "🦊", "gpt-test", "high")
        self.bins = {"Codex": True, "Gemini": True}
        self.reject = 0
        self.targets = ["first.txt"]
        self.remaining = 90

    @contextmanager
    def client(self, provider, binary, stop):
        case = self

        class Fake:
            usage = {"totalTokens": 12}

            def prepare(self, model="", effort=""):
                self.model = model or provider
                self.effort = effort

            def limits(self):
                left = case.remaining if self.effort == "high" else 90
                return {p: [left, time.time() + 900] for p in ("5h", "week")}

            def ask(self, prompt):
                data = json.loads(prompt.splitlines()[-1])
                if "files" in data:
                    case.review_prompt = prompt
                    if case.reject:
                        case.reject -= 1
                        return json.dumps(dict(decision="revise", reason="fix", files=case.targets))
                    return json.dumps(dict(decision="approve", reason="ok"))
                return json.dumps(dict(content=self.effort or "initial draft"))
        yield Fake()

    def start(self, **kwargs):
        ident = self.q.start_many(self.paths, "edit", stronger=self.stronger, **kwargs)
        Run(self.q, ident, self.bins, self.client).run()
        return self.q.snapshot()

    def test_selective_revision_preserves_other_roles(self):
        team = [member("Author", "writer", "Gemini", "🐼", "gemini-test", "low"),
                member("Reviewer", "reviewer", "Codex", "🦉", "gpt-other", "medium")]
        self.reject = 1
        j = self.start(lineup=team)
        self.assertEqual(j["state"], "ready", j)
        self.assertEqual(j["drafts"], {"first.txt": "high", "second.txt": "low"})
        self.assertEqual(j["assignments"], {"first.txt": "Codex", "second.txt": "Gemini"})
        self.assertEqual(j["crew"]["writers"]["second.txt"], team[0])
        self.assertEqual(j["crew"]["reviewer"], team[1])
        self.assertEqual(j["handoffs"][0]["paths"], ["first.txt"])
        self.assertEqual(j["handoffs"][0]["reason"], "revise")
        self.assertEqual([r["name"] for r in j["history"][2:]], ["Reviewer", "Expert", "Reviewer"])
        self.assertEqual(j["calls"], 5)

    def test_failed_checks_respect_reserve_then_resume_and_recheck(self):
        failed = dict(ran=1, skipped=0, errors=0, failures=1,
                      issues=[dict(test="test.py", line=1, kind="AssertionError")])
        passed = dict(ran=1, skipped=0, errors=0, failures=0, issues=[])
        self.remaining = 17
        with patch("team_tests.run_suite", side_effect=[failed, passed]) as checks:
            j = self.start(writer="Gemini", reviewer="Gemini", tests=["test.py"],
                           resources={"floors": {"Codex": 17}})
            self.assertEqual((j["state"], j["stage"]), ("paused", "RESERVE_REACHED"))
            self.assertEqual(j["calls"], 2)
            self.assertEqual(j["handoffs"][0]["reason"], "tests_failed")
            self.assertEqual(j["handoffs"][0]["paths"], self.paths)
            self.remaining = 90
            q = Queue(self.q.ws, self.q.db)
            resume(Run(q, j["job"], self.bins, self.client), j).run()
            j = q.snapshot()
            self.assertEqual(checks.call_count, 2)
        self.assertEqual(j["state"], "ready", j)
        self.assertEqual([r["passed"] for r in j["checks"]], [False, True])
        self.assertIn("current draft from round 2", self.review_prompt)
        self.assertIn('"round": 1, "ran": 1, "failures": 1', self.review_prompt)
        self.assertNotIn("AssertionError", self.review_prompt)
        self.assertEqual([r["model"] for r in j["history"][2:]], ["gpt-test", "gpt-test", "Gemini"])
        self.assertEqual(j["round"], 2)
        self.assertEqual(len(j["handoffs"]), 1)
        self.assertEqual(j["drafts"], dict.fromkeys(self.paths, "high"))
        self.assertTrue(all((self.q.ws.root / name).read_text() == "initial" for name in self.paths))

    def test_never_downgrade_or_relabel_equal_writer(self):
        team = [dict(self.stronger, name="Main"), dict(self.stronger, name="Other", effort="max"),
                member("Review", "reviewer", "Gemini", "🦉")]
        self.reject = 1
        self.targets = self.paths
        j = self.start(lineup=team, parallel=1)
        self.assertEqual(j["state"], "ready", j)
        self.assertFalse(j.get("handoffs"))
        self.assertEqual([r["name"] for r in j["history"][-3:-1]], ["Main", "Other"])
        self.assertEqual(j["crew"]["writers"]["second.txt"]["effort"], "max")

    def test_incomplete_suite_pauses_without_handoff(self):
        incomplete = dict(ran=0, skipped=0, errors=1, failures=0,
                          issues=[dict(test="test.py", line=1, kind="IncompleteSuite")])
        with patch("team_tests.run_suite", return_value=incomplete):
            j = self.start(writer="Gemini", tests=["test.py"])
        self.assertEqual((j["state"], j["stage"]), ("paused", "TESTS_INCOMPLETE"))
        self.assertFalse(j.get("handoffs"))
        self.assertEqual(j["calls"], 2)

    def test_no_extra_rounds_or_duplicate_transfers(self):
        self.reject = 3
        j = self.start(writer="Gemini", rounds=3)
        self.assertEqual((j["state"], j["round"]), ("limit", 3))
        self.assertEqual(len(j["handoffs"]), 1)
        self.assertEqual(j["handoffs"][0]["round"], 2)
        self.assertEqual(j["calls"], 7)

    def test_requires_explicit_writer_model_and_effort(self):
        self.assertIsNone(team_handoff.validate(None))
        for change in (dict(model=""), dict(effort=""), dict(role="reviewer"), dict(provider="other")):
            with self.assertRaisesRegex(ValueError, "BAD_HANDOFF"):
                team_handoff.validate(dict(self.stronger, **change))
