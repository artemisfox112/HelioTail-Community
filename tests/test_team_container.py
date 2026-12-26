"""Integration with an actual Windows restricted process. No model or internet."""
from pathlib import Path
import json
import sys
import threading
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
from team_tests import run_suite, parse_result
from team_clients import ProviderError


class Isolated(unittest.TestCase):
    def run_case(self,body,**opts):
        return run_suite({"calc.py":"def add(x,y): return x+y\n"},
                         {"tests/test_calc.py":body},threading.Event(),**opts)

    def test_isolated_and_read_only(self):
        result=self.run_case("""import unittest, os
from pathlib import Path
from calc import add
class Check(unittest.TestCase):
    def test_access(self):
        self.assertNotIn('USERPROFILE',os.environ)
        self.assertNotIn('OPENAI_API_KEY',os.environ)
        self.assertFalse(Path('unselected.txt').exists())
        self.assertEqual(add(2,3),5)
        with self.assertRaises(PermissionError):
            Path('calc.py').write_text('overwrite')
        with self.assertRaises(PermissionError):
            Path('tests/test_calc.py').write_text('overwrite')
""")
        self.assertEqual(result,dict(ran=1,skipped=0,errors=0,failures=0,issues=[]))

    def test_diagnostics_do_not_include_output(self):
        result=self.run_case("""import unittest
class Check(unittest.TestCase):
    def test_access(self):
        print('UNSHARED')
        self.assertEqual(0,1,'UNSHARED')
""")
        self.assertEqual(result["failures"],1)
        self.assertEqual(result["issues"],[dict(test="tests/test_calc.py:Check.test_access",kind="AssertionError",line=5)])
        self.assertNotIn("UNSHARED",str(result))

    def test_empty_and_skipped(self):
        self.assertEqual(self.run_case("# nothing")["issues"][0]["kind"],"NoTests")
        self.assertEqual(self.run_case("""import unittest
class Case(unittest.TestCase):
    @unittest.skip('skip')
    def test_x(self): pass
""")["issues"][0]["kind"],"AllSkipped")

    def test_transient_file_lock_preserves_timeout(self):
        from unittest.mock import patch
        import team_container
        with self.assertRaisesRegex(TimeoutError,"TEST_TIMEOUT"):
            with patch.object(team_container.time,"sleep",side_effect=lambda delay:handle.close()):
                with team_container.container() as (tmp,_):
                    handle=(tmp/"locked.txt").open("w")
                    self.addCleanup(handle.close)
                    raise TimeoutError("TEST_TIMEOUT")
        self.assertTrue(handle.closed)
        self.assertFalse(tmp.exists())

    def test_cleanup_retries_are_bounded(self):
        from unittest.mock import Mock,patch
        import team_container
        folder=Mock()
        folder.cleanup.side_effect=PermissionError(13,"busy",None,32)
        with patch.object(team_container.time,"sleep"),self.assertRaises(PermissionError):
            team_container._cleanup_folder(folder)
        self.assertEqual(folder.cleanup.call_count,5)

    def test_timeout_and_abrupt_exit(self):
        with self.assertRaisesRegex(ProviderError,'TEST_TIMEOUT'):
            self.run_case("import time; time.sleep(10)",timeout=.4)
        with self.assertRaisesRegex(ProviderError,'TEST_CONTAINER_FAILED'):
            self.run_case("import os; os._exit(0)")

    def test_stop_after_launch(self):
        class Stop:
            n=0
            def is_set(self):
                self.n+=1
                return self.n>=3
        with self.assertRaises(InterruptedError):
            run_suite({},{"test_cancel.py":"import time; time.sleep(10)"},Stop(),timeout=3)

    def test_reject_bad_reports(self):
        base=dict(ran=2,failures=0,errors=0,skipped=0,issues=[])
        for bad in [dict(base,ran=True),dict(base,ran=0),dict(base,skipped=2),
                    dict(base,errors=1),dict(base,issues=['bad']),dict(base,log="unwanted")]:
            with self.assertRaises(ProviderError):
                parse_result(json.dumps(bad),{"tests/test_calc.py":""})
