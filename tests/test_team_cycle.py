"""Automatic checks gate review and owner application without exposing test code."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import agent_teams as at
import team_auto as auto
import team_tests


SOURCE="calc.py"
TEST="tests/test_math.py"
ORIGINAL="def add(a,b): return None\n"
BAD="def add(a,b): return a-b\n"
GOOD="def add(a,b): return a+b\n"
SUITE="""import unittest
from calc import add

class Math(unittest.TestCase):
    def test_sum(self):
        self.assertEqual(add(2, 3), 5, "PRIVATE_TEST_MARKER")
"""


class TestCycle(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name).resolve()
        self.root=home/"project"
        (self.root/"tests").mkdir(parents=True)
        (self.root/SOURCE).write_bytes(ORIGINAL.encode())
        (self.root/TEST).write_bytes(SUITE.encode())
        self.q=at.Queue(community.Workspace(self.root),home/"queue.sqlite")
        self.sent=[]
        self.checked=[]
        self.writes=[]
        self.reviews=[]

    @contextmanager
    def client(self,name,binary,stop):
        outer=self
        class Agent:
            model=name
            usage={"totalTokens":3}
            def prepare(self):pass
            def limits(self):
                return {k:[80,time.time()+900] for k in ("week","5h")}
            def ask(self,text):
                outer.sent.append(text)
                data=json.loads(text.split("\n",1)[1])
                if "files" in data:
                    outer.reviews.append(data["files"][0]["draft"])
                    decision="revise" if outer.revise and len(outer.reviews)==1 else "approve"
                    return json.dumps(dict(decision=decision,reason="Check arithmetic"))
                outer.writes.append(data)
                return json.dumps(dict(content=next(outer.drafts)))
        yield Agent()

    def suite(self,sources,tests,stop):
        self.checked.append((sources.copy(),tests.copy()))
        issues=[] if sources[SOURCE]==GOOD else [
            dict(test=TEST+":Math.test_sum",kind="AssertionError",line=6)]
        return dict(ran=1,skipped=0,failures=len(issues),errors=0,issues=issues)

    def cycle(self,*drafts,revise=False,check=None):
        self.revise=revise
        self.drafts=iter(drafts)
        self.job=self.q.start_many([SOURCE],"Implement addition",rounds=len(drafts),tests=[TEST])
        with patch.object(team_tests,"run_suite",side_effect=check or self.suite):
            auto.Run(self.q,self.job,{"Codex":"","Gemini":""},self.client).run()
        self.assertEqual((self.root/SOURCE).read_bytes(),ORIGINAL.encode())
        for prompt in self.sent:
            self.assertNotIn("PRIVATE_TEST_MARKER",prompt)
            self.assertNotIn("self.assertEqual",prompt)
        return self.q.snapshot()

    def test_fix_recheck_then_review_and_apply(self):
        j=self.cycle(BAD,GOOD)
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual(self.checked,[({SOURCE:d},{TEST:SUITE}) for d in (BAD,GOOD)])
        self.assertEqual([(r["round"],r["passed"]) for r in j["checks"]],[(1,False),(2,True)])
        self.assertIn("test_math.py",self.writes[1]["feedback"])
        self.assertEqual(self.writes[1]["draft"],BAD)
        self.assertEqual(self.reviews,[GOOD])
        self.assertEqual(j["calls"],3)
        self.q.apply(self.job,j["drafts"])
        self.assertEqual((self.root/SOURCE).read_bytes(),GOOD.encode())
        self.assertEqual((self.root/TEST).read_bytes(),SUITE.encode())

    def test_failure_limit_blocks_review_and_apply(self):
        j=self.cycle(BAD,BAD)
        self.assertEqual(j["state"],"limit",j)
        self.assertEqual(len(j["checks"]),2)
        self.assertFalse(self.reviews)
        with self.assertRaises(ValueError):
            self.q.apply(self.job,j["drafts"])

    def test_review_revision_requires_fresh_green_result(self):
        j=self.cycle(GOOD,BAD,GOOD,revise=True)
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual([r["passed"] for r in j["checks"]],[True,False,True])
        self.assertEqual(self.reviews,[GOOD,GOOD])
        self.assertEqual(self.writes[-1]["draft"],BAD)

    def test_changed_tests_invalidate_approval(self):
        j=self.cycle(GOOD)
        self.assertEqual(j["state"],"ready",j)
        (self.root/TEST).write_bytes(b"# external edit")
        with self.assertRaises(ValueError):
            self.q.apply(self.job,j["drafts"])
        self.assertEqual((self.root/SOURCE).read_bytes(),ORIGINAL.encode())

    def test_tests_cannot_be_writer_targets(self):
        for path in (TEST,TEST.upper()):
            with self.assertRaises(ValueError):
                self.q.start_many([path],"Overlap",tests=[TEST])
            self.assertFalse(self.q.snapshot())

    def test_stop_during_check_discards_late_result(self):
        def stop_now(sources,tests,stop):
            self.q.stop(self.job)
            return self.suite(sources,tests,stop)
        self.assertFalse(self.cycle(GOOD,check=stop_now))
        self.assertEqual(len(self.checked),1)
        self.assertFalse(self.reviews)

    def test_syntax_error_before_execution_retries(self):
        j=self.cycle("def add(: pass",GOOD)
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual(len(self.checked),1)
        self.assertEqual(j["checks"][0]["issues"],[dict(test=SOURCE,kind="SyntaxError",line=1)])
        self.assertIn("SyntaxError",self.writes[1]["feedback"])
        self.assertEqual(self.reviews,[GOOD])

    def test_no_retry_for_missing_tests(self):
        def empty(*args):
            return dict(ran=0,failures=0,skipped=0,errors=1,issues=[
                dict(kind="NoTests",test=TEST+":Module.load",line=1)])
        j=self.cycle(GOOD,GOOD,check=empty)
        self.assertEqual(j["state"],"paused")
        self.assertEqual(j["stage"],"TESTS_INCOMPLETE")
        self.assertEqual(j["calls"],1)
        self.assertFalse(self.reviews)

    def test_green_bound_to_runner_and_selected_tests(self):
        self.cycle(GOOD)
        with self.q.transaction() as j:
            j.update(python_runner="pytest")
        with self.assertRaisesRegex(ValueError,"TESTS_REQUIRED"):
            self.q.apply(self.job,{SOURCE:GOOD})
        self.assertEqual((self.root/SOURCE).read_text(),ORIGINAL)

    def test_unknown_framework_and_missing_runtime_block_start(self):
        with self.assertRaisesRegex(ValueError,"BAD_TEST_SELECTION"):
            self.q.start_many([SOURCE],"Implement addition",tests=[TEST],python_runner="shell")
        with patch.object(team_tests,"archives",side_effect=ValueError("PYTEST_UNAVAILABLE")):
            with self.assertRaisesRegex(ValueError,"PYTEST_UNAVAILABLE"):
                self.q.start_many([SOURCE],"Implement addition",tests=[TEST],python_runner="pytest")
        js="tests/calc.test.mjs"
        (self.root/js).write_text("// example")
        with patch.object(team_tests,"node_runtime",side_effect=ValueError("NODE_UNAVAILABLE")):
            with self.assertRaisesRegex(ValueError,"NODE_UNAVAILABLE"):
                self.q.start_many([SOURCE],"Implement addition",tests=[js])
        self.assertFalse(self.q.snapshot())

    def test_framework_change_invalidates_review(self):
        self.cycle(GOOD)
        with self.q.transaction() as j:
            j.update(js_runner="vitest")
        with self.assertRaisesRegex(ValueError,"TESTS_REQUIRED"):
            self.q.apply(self.job,{SOURCE:GOOD})
        with self.q.transaction() as j:
            j.update(js_runner="node:test",plugins=["pytest-mock"])
        with self.assertRaisesRegex(ValueError,"TESTS_REQUIRED"):
            self.q.apply(self.job,{SOURCE:GOOD})

    def test_green_bound_to_approved_contents(self):
        self.cycle(GOOD)
        with self.q.transaction() as j:
            j.update(drafts={SOURCE:BAD})
        with self.assertRaisesRegex(ValueError,"TESTS_REQUIRED"):
            self.q.apply(self.job,{SOURCE:BAD})
        self.assertEqual((self.root/SOURCE).read_text(),ORIGINAL)

    def test_changed_during_test_never_reviewed(self):
        def altered(*args):
            (self.root/TEST).write_text("changed")
            return self.suite(*args)
        j=self.cycle(GOOD,GOOD,check=altered)
        self.assertEqual(j["state"],"paused")
        self.assertEqual(j["stage"],"TESTS_CHANGED")
        self.assertFalse(self.reviews)
