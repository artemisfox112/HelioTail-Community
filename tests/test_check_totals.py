"""Regression tests for the test-run totals in Agent Teams."""
import unittest
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
from team_usage import check_totals


class CheckTotals(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(check_totals([]), (0, 0, 0, 0, 0, 0))

    def test_multiple_rounds_from_iterator(self):
        checks = iter([
            {"ran": 10, "skipped": 2, "failures": 1, "errors": 3, "duration_ms": 120},
            {"ran": 8, "skipped": 1, "failures": 3, "errors": 2, "duration_ms": 45},
        ])
        self.assertEqual(check_totals(checks), (2, 18, 3, 4, 5, 165))

    def test_invalid_fields_and_non_dicts(self):
        checks = [
            None, "ignored", 42, {},
            {"ran": True, "skipped": -1, "failures": "2", "errors": 1.5, "duration_ms": 50},
            {"ran": 6, "skipped": 2, "failures": 1, "errors": 3, "duration_ms": False},
        ]
        self.assertEqual(check_totals(checks), (3, 6, 2, 1, 3, 50))

    def test_does_not_mutate_input(self):
        checks = [{"ran": 4, "errors": -1}, {"skipped": True}]
        original = [check.copy() for check in checks]
        check_totals(checks)
        self.assertEqual(checks, original)
