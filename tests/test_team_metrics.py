"""Verify projections of automatic task receipts without accessing a provider."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from team_metrics import describe, summary


def receipt(a, b, tokens=10, **fields):
    row = dict(provider="Gemini", role="writer", round=1, name="Writer", model="model",
               effort="low", started=a, finished=b, usage={"totalTokens": tokens})
    row.update(fields)
    return row


class Metrics(unittest.TestCase):
    def test_overlap_uses_union_not_pairs_and_skips_pauses(self):
        rows = [receipt(3, 5), receipt(1, 6), receipt(2, 4), receipt(6, 8), receipt(2000, 2001)]
        stats = summary(dict(history=rows))
        self.assertEqual(stats["active_ms"], 8000)
        self.assertEqual(stats["overlap_ms"], 3000)
        self.assertEqual(stats["duration_ms"], 12000)
        self.assertEqual(stats["agents"][0]["calls"], 5)
        self.assertIn("1,50", describe(stats, "ru"))
        self.assertIn("mean concurrency 1.50", describe(stats, "en"))
        self.assertNotIn("speedup", describe(stats, "en"))

    def test_unfinished_and_corrupt_rows_are_never_estimated(self):
        rows = [receipt(0, 1, 0), receipt(2, None, None, reserved_tokens=999),
                receipt(float("nan"), 2, -1), receipt(3, 2, True),
                receipt(False, 2, "untrusted"), None]
        stats = summary(dict(history=rows, state="paused", deadline=10000))
        self.assertEqual((stats["calls"], stats["timed"], stats["metered"]), (6, 1, 1))
        self.assertEqual((stats["active_ms"], stats["tokens"]), (1000, 0))
        self.assertIn("Tokens 0 + ?", describe(stats, "en"))
        self.assertIn("1/6", describe(stats, "ru"))
        self.assertNotIn("999", json.dumps(stats, allow_nan=False))

    def test_no_receipts_and_zero_length(self):
        self.assertEqual(summary({"history": [], "local": True}), {})
        self.assertEqual(describe(summary({"archived": True}), "ru"), "")
        no_usage = summary(dict(history=[receipt(1000, 1000, None)]))
        self.assertIn("Tokens ?", describe(no_usage, "en"))
        self.assertIn("0 ms", describe(no_usage, "en"))
        self.assertNotIn("concurrency", describe(no_usage, "en"))

    def test_roles_handoffs_and_first_request_numbers(self):
        rows = [receipt(2, 3), receipt(2, 4, name="Peer"), receipt(4, 5),
                receipt(6, 7, provider="Codex", effort="high", round=2),
                receipt(7, 8, provider="Codex", effort="high", round=2, role="reviewer")]
        stats = summary(dict(history=rows))
        self.assertEqual([x["first_call"] for x in stats["agents"]], [1, 2, 4, 5])
        self.assertEqual([x["tokens"] for x in stats["agents"]], [20, 10, 10, 10])
        self.assertIn("#4 Codex · Правки · high", describe(stats, "ru"))
        self.assertIn("#5 Codex · Review · high", describe(stats, "en"))

    def test_estimate_targets_first_round_only(self):
        rows = [receipt(1, 2), receipt(3, 4, 20), receipt(9, 10, 900, round=2)]
        for low, high, label in [(20, 30, "in range"), (5, 15, "above by 15"), (33, 40, "below by 3")]:
            with self.subTest(low=low):
                stats = summary(dict(history=rows, forecast=dict(first=2, low=low, high=high),
                                     planning=receipt(0, 1, 200)))
                self.assertEqual(stats["tokens"], 930)
                self.assertEqual(stats["first"]["tokens"], 30)
                self.assertIn(label, describe(stats, "en"))

    def test_missing_meter_or_changed_call_count_blocks_comparison(self):
        forecast = dict(first=2, low=100, high=200)
        for rows in ([receipt(1, 2)], [receipt(1, 2), receipt(3, 4, None)]):
            text = describe(summary(dict(history=rows, forecast=forecast)), "en")
            self.assertIn("estimate 100–200", text)
            self.assertNotIn("below", text)

    def test_archive_has_bounded_metadata_only(self):
        secret = "PRIVATE_PAYLOAD"
        rows = [receipt(i, i + 1, role=secret, provider=secret, model=secret, effort=secret,
                        name=secret + str(i), avatar=secret, path=secret) for i in range(500)]
        job = dict(history=rows, goal=secret, drafts={secret: secret})
        packed = json.dumps(summary(job), allow_nan=False)
        self.assertNotIn(secret, packed)
        self.assertLess(len(packed), 4096)
        data = json.loads(packed)
        self.assertEqual(data["tokens"], 5000)
        self.assertIn("5 000", describe(data, "ru"))
        data["agents"][0]["provider"] = secret
        self.assertNotIn(secret, describe(data, "en"))
        self.assertEqual(describe({"agents": [{}]}, "ru"), "")


if __name__ == "__main__":
    unittest.main()
