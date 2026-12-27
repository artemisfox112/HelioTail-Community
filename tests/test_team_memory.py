"""Local memory reporting stays independent of providers and user accounts."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team_memory import iter_samples, render, summarize
from team_memory_win import _group, sample


def read_samples(lines):
    return list(iter_samples(lines))


class MemoryReaderTests(unittest.TestCase):
    def row(self, **kw):
        sample = dict(ms=100, free=700, groups=dict(runner=15, client=20))
        sample.update(kw)
        return json.dumps(sample)

    def test_only_aggregate_fields(self):
        rows = read_samples([self.row(miss=0, stage="waiting", detail="other")])
        self.assertEqual(rows, [dict(ms=100, free=700, groups=dict(runner=15, client=20))])

    def test_gaps_preserve_order(self):
        lines = (self.row(ms=0), "", "{", 4, None, "[]", self.row(ms=200))
        self.assertEqual([x["ms"] for x in read_samples(iter(lines))], [0, 200])

    def test_partial_samples_skip(self):
        self.assertEqual(read_samples([self.row(miss=1), self.row(miss=False), self.row(miss=0.0)]), [])

    def test_must_be_whole_bytes(self):
        for v in (False, None, -1, 0.0, "33"):
            self.assertEqual(read_samples([self.row(free=v), self.row(ms=v), self.row(groups={"gemini":v})]), [])

    def test_missing_fields(self):
        self.assertEqual(read_samples(["{}", self.row(groups={}), self.row(groups=None), self.row(groups=[])]), [])

    def test_unknown_group(self):
        self.assertEqual(read_samples([self.row(groups={"unknown":1, "runner":3})]), [])

    def test_empty(self):
        self.assertEqual(read_samples([]), [])

    def test_all_groups(self):
        groups = dict(runner=1, codex=2, gemini=3, client=4, helpers=0)
        self.assertEqual(read_samples([self.row(groups=groups)])[0]["groups"], groups)

    def test_duplicate_group_is_not_overwritten(self):
        bad = '{"ms":100,"free":500,"groups":{"client":700000000,"client":0}}'
        self.assertEqual(read_samples([bad]), [])

    def test_same_top_level_field_twice(self):
        bad = '{"ms":1,"free":3,"free":2,"groups":{"runner":1}}'
        self.assertEqual(read_samples([bad, self.row(ms=70)])[0]["ms"], 70)

    def test_escaped_duplicate_keys(self):
        bad = r'{"ms":8,"free":99,"groups":{"codex":1024,"co\u0064ex":2}}'
        self.assertEqual(read_samples([bad]), [])

    def test_partial_tail_followed_by_complete_sample(self):
        rows = read_samples([self.row(ms=1), '{"ms":2', self.row(ms=3)])
        self.assertEqual([x["ms"] for x in rows], [1, 3])


MIB = 1024**2
ROWS = [
    dict(ms=0, free=2*MIB, groups={"codex": MIB, "gemini": 0}),
    dict(ms=1250, free=5*MIB, groups={"codex": MIB, "gemini": 2*MIB}),
    dict(ms=2730, free=3*MIB//2, groups={"client": 3*MIB}),
]


class MemoryPeakTests(unittest.TestCase):
    def test_empty(self):
        self.assertIsNone(summarize(iter(())))

    def test_peak_is_simultaneous(self):
        self.assertEqual(summarize(ROWS)["peak"], 3*MIB)

    def test_tie_first(self):
        self.assertEqual(summarize(ROWS)["at_ms"], 1250)

    def test_sample_count(self):
        self.assertEqual(summarize(iter(ROWS))["count"], 3)

    def test_minimum_across_run(self):
        self.assertEqual(summarize(ROWS)["min_free"], 3*MIB//2)

    def test_independent_peaks(self):
        self.assertEqual(summarize(ROWS)["peaks"], dict(codex=MIB, gemini=2*MIB, client=3*MIB))

    def test_zero(self):
        rows = [dict(ms=43, free=0, groups={"runner": 0})]
        self.assertEqual(summarize(rows), dict(count=1, peak=0, at_ms=43, min_free=0, peaks={"runner": 0}))

    def test_retains_zero(self):
        self.assertEqual(summarize(ROWS[:1])["peaks"]["gemini"], 0)

    def test_immutable(self):
        row = dict(ms=11, free=3, groups=dict(client=7))
        summarize([row, dict(ms=14, free=2, groups=dict(client=11))])
        self.assertEqual(row, dict(ms=11, free=3, groups=dict(client=7)))

    def test_en(self):
        self.assertEqual(render(summarize(ROWS)), "Peak 3.0 MiB at 1250 ms · Min free 1.5 MiB")

    def test_ru(self):
        self.assertEqual(render(summarize(ROWS), "ru"), "Пик 3,0 МиБ на 1250 мс · Мин. доступно 1,5 МиБ")

    def test_fallback(self):
        self.assertEqual(render(summarize(ROWS), "es"), render(summarize(ROWS), "en"))

    def test_empty_report(self):
        self.assertEqual(render(None), "No data")
        self.assertEqual(render(None, "ru"), "Нет данных")


    def test_incomplete_measurement_cannot_claim_a_peak(self):
        lines = [json.dumps(dict(row, miss=int(row["ms"] != 0))) for row in ROWS]
        stats = summarize(iter_samples(lines))
        self.assertEqual(stats["count"], 1)
        self.assertEqual(stats["peak"], MIB)

    def test_no_valid_measurements(self):
        self.assertIsNone(summarize(iter_samples(["{", "null", "{}"])))


class ProcessFamilyTests(unittest.TestCase):
    rows = {10: (1, "python.exe"), 11: (10, "codex.exe"), 12: (11, "worker.exe"),
            13: (10, "agy.exe"), 14: (10, "claude.exe"), 15: (14, "claude.exe"),
            16: (15, "python.exe"), 17: (1, "claude.exe"), 18: (17, "node.exe"),
            19: (20, "other.exe"), 20: (19, "other.exe"), 21: (1, "codex.exe")}

    def test_scoped_families(self):
        names = [_group(pid, self.rows, 10, None) for pid in self.rows]
        self.assertEqual(names, ["runner", "codex", "codex", "gemini", "client", "client",
                                 "helpers", None, None, None, None, None])

    def test_explicit_desktop(self):
        self.assertEqual(_group(17, self.rows, 10, 17), "client")
        self.assertEqual(_group(18, self.rows, 10, 17), "helpers")

    @unittest.skipUnless(sys.platform == "win32", "Windows counters")
    def test_runner_sample(self):
        import os
        row = sample(os.getpid())
        if row["miss"] and "runner" not in row["groups"]:
            self.skipTest("Windows private working set counter unavailable")
        self.assertGreater(row["groups"]["runner"], 0)
        self.assertGreaterEqual(row["free"], 0)


if __name__ == "__main__":
    unittest.main()
