"""Check owner-facing explanations and the persisted report, without a CLI."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "engine")]
from team_status import desktop_hint, guidance, reason, report, stage_label
from team_usage import check_totals


def en(russian, english):
    return english


def ru(russian, english):
    return russian


class Status(unittest.TestCase):
    def test_desktop_launch_is_not_a_claim(self):
        j=dict(state="reviewer",stage="DESKTOP_WAITING",desktop_turn=dict(until=1680))
        for tr in (ru,en):
            with patch("team_status.time.time",return_value=1600):
                for link in ("opened","failed","copied","low_memory"):
                    hint=desktop_hint(j,tr,connected=False,link=link)
                    self.assertIn("1:20",hint)
            offline=guidance(j,tr,connected=False,link="opened")
            online=guidance(j,tr,connected=True,link="opened")
            self.assertIn("Windows",offline)
            self.assertIn("heliotail-desktop",offline)
            self.assertIn("team_turn",online)
            self.assertNotEqual(online,offline)
            self.assertIn(tr("вручную","manually"),guidance(j,tr,connected=False,link="failed"))
            self.assertIn("2816",guidance(j,tr,connected=False,link="low_memory"))
            current=dict(j,stage="DESKTOP_WORKING",desktop_turn=dict(lease="SECRET"))
            self.assertIn("MCP",guidance(current,tr,connected=False))
            self.assertNotIn("SECRET",guidance(current,tr,connected=False))
            self.assertNotIn("MCP",guidance(current,tr,connected=True))

    def test_timeout_explains_only_the_current_attempt(self):
        j=dict(state="paused",stage="DESKTOP_TIMEOUT")
        for tr in (ru,en):
            missed=guidance(dict(j,history=[dict(desktop_timeout="pickup")]),tr)
            late=guidance(dict(j,history=[dict(desktop_timeout="reply")]),tr)
            self.assertIn(tr("не забрал","did not pick up"),missed)
            self.assertIn(tr("лимит","quota"),late)
            self.assertNotEqual(missed,late)
            self.assertEqual(guidance(j,tr),guidance(dict(j,history=[dict(desktop_timeout="pickup"),{}]),tr))
            self.assertEqual(guidance(dict(j,archived=True),tr),reason(j,tr))

    def test_claude_failures_are_distinct_localized_and_actionable(self):
        codes=("CLAUDE_LOGIN_REQUIRED","CLAUDE_UNSUPPORTED","CLAUDE_START_FAILED","CLAUDE_LIMIT",
               "CLAUDE_USAGE_UNAVAILABLE","CLAUDE_INCOMPLETE","CLAUDE_BILLING","CLAUDE_TIMEOUT","CLAUDE_REQUEST_FAILED")
        for tr in (ru,en):
            labels={stage_label(code,tr) for code in codes}
            self.assertEqual(len(labels),len(codes))
            for code in codes:
                job=dict(state="paused",stage=code)
                advice=guidance(job,tr)
                self.assertIn("Claude",stage_label(code,tr))
                self.assertNotEqual(stage_label(code,ru),stage_label(code,en))
                self.assertIn(stage_label(code,tr),advice)
                self.assertNotIn(code,advice)
                self.assertNotEqual(reason(job,tr),advice)
                self.assertEqual(guidance(dict(job,archived=True),tr),reason(job,tr))
                if code=="CLAUDE_LOGIN_REQUIRED":
                    self.assertIn("claude auth login",advice)

    def test_codex_probe_errors_are_distinct_and_actionable(self):
        codes=("CODEX_PROBE_FAILED","CODEX_PROBE_TIMEOUT","CODEX_UNSUPPORTED",
               "CODEX_START_FAILED","CODEX_PROTOCOL","CLI_CHANGED","CHECK_CLI_PATH")
        for tr in (ru,en):
            labels={stage_label(code,tr) for code in codes}
            self.assertEqual(len(labels),len(codes))
            self.assertNotIn(stage_label("PRIVATE_OUTPUT",tr),labels)
            for code in codes:
                job=dict(state="paused",stage=code)
                advice=guidance(job,tr)
                self.assertIn(stage_label(code,tr),advice)
                self.assertNotIn(code,advice)
                self.assertIn("--stdio" if code=="CODEX_UNSUPPORTED" else
                              "Agent Teams" if code in ("CLI_CHANGED","CHECK_CLI_PATH") else "CLI",advice)
                self.assertEqual(guidance(dict(job,archived=True),tr),reason(job,tr))

    def test_action_depends_on_pause_reason(self):
        cases = {
            "OWNER_PAUSE": ("checkpoint", "сохранённой точки"),
            "CLI_TIMEOUT": ("connection", "связь"),
            "RESERVE_REACHED": ("quota reset", "сброса квоты"),
            "TOKEN_BUDGET": ("token cap", "увеличить лимит"),
            "EDGE_MEMORY_LOW": ("test environment", "среду запуска"),
            "TESTS_CHANGED": ("new task", "новым запуском"),
        }
        for stage, (english, russian) in cases.items():
            job = dict(state="paused", stage=stage)
            for tr, tip in ((en, english), (ru, russian)):
                with self.subTest(stage=stage, tip=tip):
                    self.assertIn(tip, guidance(job, tr))
                    self.assertNotIn(stage, guidance(job, tr))
                    self.assertEqual(guidance(dict(job, archived=True), tr), reason(job, tr))

    def test_outcome_distinguishes_checks_review_and_exhaustion(self):
        for stage, phrase in (("tests_failed", "Checks failed"), ("checked", "reviewer"),
                              ("STAGE_LIMIT", "No calls")):
            row = dict(state="limit", stage=stage)
            self.assertIn(phrase, reason(row, en))
            archived = dict(row, state="stopped", prior_state="limit", archived=True)
            self.assertEqual(guidance(archived, ru), reason(row, ru))
        self.assertIn("expired", reason({"state": "expired"}, en))
        self.assertIn("откату", reason({"state": "recovery"}, ru))
        for state in ("ready", "waiting", "applied", "writer", "reviewer"):
            self.assertEqual(guidance(dict(state=state, stage="checked"), en), "")

    def test_client_output_never_becomes_a_label_or_tip(self):
        raw = "CLI_CLOSED\nPRIVATE_OUTPUT /private/file"
        row = dict(state="paused", stage=raw, feedback=raw, provider=raw)
        for tr in (ru, en):
            self.assertEqual(reason(row, tr), reason(dict(state="paused", stage="UNKNOWN"), tr))
            self.assertTrue(reason(row, tr))
            self.assertNotIn("PRIVATE_OUTPUT", guidance(row, tr))
            self.assertNotIn("/private/file", guidance(row, tr))

    def test_check_totals_skip_invalid_counters_and_missing_rows(self):
        self.assertEqual(check_totals([]), (0, 0, 0, 0, 0, 0))
        self.assertEqual(check_totals([None, {}, dict(ran=True, skipped=-1, failures="1",
                                                      errors=2, duration_ms=2.5)]),
                         (2, 0, 0, 0, 2, 0))

    def test_report_refresh_uses_selected_record_only(self):
        rows = [dict(job="other", state="paused", stage="CLI_TIMEOUT"),
                dict(job="target", state="ready", totals=[2, 4, 1, 0, 0, 120])]
        board = SimpleNamespace(rows=lambda: rows)
        stub = SimpleNamespace(show=lambda parent, title, lang, refresh: refresh)
        with patch.dict(sys.modules, {"owner_report": stub}):
            refresh = report(SimpleNamespace(), board, "target", en)
        self.assertIn("total 4", str(refresh()))
        self.assertNotIn("timed out", str(refresh()))
        rows.pop()
        self.assertIn("Record unavailable", str(refresh()))
        self.assertNotIn("total 4", str(refresh()))

    def test_stopped_pause_after_reopening_sqlite(self):
        import community
        from agent_teams import Queue
        from team_backlog import Board
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve() / "project"
            root.mkdir()
            (root / "demo.txt").write_text("PRIVATE_OUTPUT")
            db = root.parent / "queue.sqlite"
            q = Queue(community.Workspace(root), db)
            ident = q.start_many(["demo.txt"], "Update demo")
            with q.transaction() as job:
                job.update(state="paused", stage="CLI_TIMEOUT", calls=2, feedback="PRIVATE_OUTPUT",
                           history=[dict(provider="Gemini", role="writer", round=1,
                                         started=2, finished=5, usage={"totalTokens": 47}),
                                    dict(provider="Codex", role="reviewer", round=1,
                                         started=9, usage=None, model="PRIVATE_OUTPUT")],
                           checks=[dict(ran=3, failures=1, duration_ms=220, issues=["PRIVATE_OUTPUT"]),
                                   dict(ran=4, skipped=1, duration_ms=180)])
            original, = Board(q).rows()
            q.stop(ident)
            reopened = Board(Queue(community.Workspace(root), db))
            row, = reopened.rows()
            self.assertTrue(row["archived"])
            self.assertEqual((row["state"], row["prior_state"]), ("stopped", "paused"))
            self.assertEqual(row["totals"], [2, 7, 1, 1, 0, 400])
            self.assertEqual(row["metrics"], original["metrics"])
            self.assertEqual(row["metrics"]["active_ms"], 3000)
            self.assertEqual(row["metrics"]["tokens"], 47)
            self.assertNotIn("PRIVATE_OUTPUT", json.dumps(row))
            self.assertIn("timed out", reason(row, en))
            self.assertEqual(guidance(row, en), reason(original, en))
            repeated = reopened.repeat(ident)
            self.assertEqual(repeated["history"], [])
            self.assertNotIn("prior_state", repeated)
            self.assertNotIn("metrics", repeated)


if __name__ == "__main__":
    unittest.main()
