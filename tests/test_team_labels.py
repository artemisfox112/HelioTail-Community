"""Visible results stay accurate across retries and partial provider records."""
from pathlib import Path
import sys
import unittest

if (Path(__file__).resolve().parents[1]/"engine").is_dir():
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
from team_usage import checks_label, usage_label


class Summary(unittest.TestCase):
    def test_no_checks_empty(self):
        self.assertEqual(checks_label([], "en"), "")

    def test_latest_success(self):
        history=[dict(passed=False, ran=5, skipped=0),dict(passed=True, ran=5, skipped=0)]
        self.assertEqual(checks_label(history,"ru"), "Тесты 5/5")
        self.assertEqual(checks_label(history,"en"), "Tests 5/5")

    def test_skipped_tests_are_not_passes_but_in_denominator(self):
        result=[dict(passed=True,ran=5,skipped=2)]
        self.assertEqual(checks_label(result,"en"), "Tests 3/5")
        self.assertEqual(checks_label(result,"ru"), "Тесты 3/5")

    def test_failed_or_syntax_error(self):
        result=[dict(passed=True,ran=1,skipped=0),dict(passed=False,ran=0,skipped=0)]
        self.assertEqual(checks_label(result,"en"), "Tests failed")
        self.assertEqual(checks_label(result,"ru"), "Тесты не пройдены")

    def test_missing_and_malformed_usage(self):
        self.assertEqual(usage_label([{"usage":{}},{"usage":{"totalTokens":1234}}],"ru"),"Токены: 1 234 + ?")

    def test_non_dict_history_row_counts_as_unknown_usage(self):
        self.assertEqual(usage_label([None],"en"),"Tokens: ?")
        self.assertEqual(usage_label([{"usage":{"totalTokens":42}},False],"en"),"Tokens: 42 + ?")
