"""Owner-selected pytest and node:test files. No live model or network."""
from pathlib import Path
import sys
import tempfile
import threading
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
from team_tests import feedback, load_tests_for_job, run_suite


class Selection(unittest.TestCase):
    def test_javascript_revisions_and_separation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            ws=community.Workspace(root)
            tests=["unit.py","unit.js","unit.cjs","unit.mjs"]
            for name in tests:
                (root/name).write_bytes(b"original")
            sources,revisions=load_tests_for_job(ws,["main.py"],tests)
            self.assertEqual(set(sources),set(tests))
            with self.assertRaises(ValueError):
                load_tests_for_job(ws,["unit.mjs"],tests)
            with self.assertRaisesRegex(ValueError,"BAD_TEST_SELECTION"):
                load_tests_for_job(ws,[],["untrusted.cmd"])
            (root/"unit.cjs").write_bytes(b"external edit")
            with self.assertRaisesRegex(ValueError,"TESTS_CHANGED"):
                load_tests_for_job(ws,["main.py"],tests,revisions)


class IsolatedRunners(unittest.TestCase):
    def test_heliotail_report_helpers(self):
        # The same cross-language task used during development, with no model.
        engine=Path(__file__).resolve().parents[1]/"engine"
        sources={p:(engine/p).read_text("utf8") for p in ("team_usage.py","team_line.cjs")}
        tests={"tests/test_duration.py":"""import pytest
from team_usage import duration_label, checks_label, usage_label

@pytest.mark.parametrize("ms,lang,expected",[
    (0,"en","0 ms"), (502,"ru","502 мс"), (999,"en","999 ms"),
    (1000,"en","1.00 s"), (1599,"ru","1,60 с"), (2009,"en","2.01 s"),
    (30195,"ru","30,20 с")])
def test_localized_elapsed_time(ms,lang,expected):
    assert duration_label(ms, lang) == expected

@pytest.mark.parametrize("bad",[None,True,False,-1,1.1,"123",{}])
def test_invalid_or_boolean_duration_is_unknown(bad):
    assert duration_label(bad,"ru")=="?"

def test_unrelated_formats():
    assert checks_label([dict(passed=True,ran=5,skipped=2)],"en")=="Tests 3/5"
    assert usage_label([dict(usage={"totalTokens":2500})],"ru")=="Токены: 2 500"
""",
               "tests/lines.test.cjs":r"""'use strict';
const assert = require('node:assert/strict');
const { test } = require('node:test');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
const { failureLine } = require('../team_line.cjs');
const file=path.resolve('tests','тест (01).cjs');
test('real stack',async()=>{
  let err;
  try { throw new Error('debug'); } catch(e) {err=e;}
  assert.equal(failureLine(err,__filename,1),10);
});
test('absolute path with spaces',()=>{
  const error={stack:'AssertionError\n    at other ('+file+'.js:1:2)\n    at TestContext.<anonymous> ('+file+':42:8)'};
  assert.equal(failureLine(error,file,3),42);
});
test('file URI',()=>{
  const error={stack:'Error\n    at '+pathToFileURL(file).href+':167:20'};
  assert.equal(failureLine(error,file,3),167);
});
test('unrelated and invalid',()=>{
  for (const stack of [null,1,undefined,'Error\n at random.js:2:1','Error\n at '+file+':50001:8','Error\n at '+file+':0:1']) {
    assert.equal(failureLine({stack},file,6),6);
  }
  assert.equal(failureLine(undefined,file,6),6);
});
test('ignore misleading stack message and path suffixes',()=>{
  const stack='Error: '+file+':12:6\n    at fn (else'+file+':9:8)\n    at fn ('+file+':16:9)';
  assert.equal(failureLine({stack},file,4),16);
});
"""}
        report=run_suite(sources,tests,threading.Event(),python_runner="pytest")
        self.assertEqual(report,dict(ran=20,skipped=0,errors=0,failures=0,issues=[]))

    def test_mixed_with_parameters_fixture_and_async_modules(self):
        sources={"calc.py":"def double(x): return x*2\n",
                 "calc.cjs":"module.exports = x => x * 2;\n"}
        tests={"tests/test_calc.py":"""from pathlib import Path
import pytest
from calc import double

@pytest.fixture
def output(tmp_path):
    return tmp_path / 'answer'

@pytest.mark.parametrize('x', [0, -2])
def test_double(x, output):
    output.write_text(str(double(x)))
    assert int(output.read_text()) == x + x
    with pytest.raises(PermissionError):
        Path('calc.py').write_text('overwrite')
""",
               "tests/test_calc.mjs":"""import { test } from 'node:test';
import assert from 'node:assert/strict';
import double from '../calc.cjs';
test('async', async () => assert.equal(await Promise.resolve(double(4)), 8));
""",
               "tests/test_calc.js":"""const test = require('node:test');
const assert = require('node:assert/strict');
test('read only', () => {
  assert.equal(process.env.OPENAI_API_KEY, undefined);
  assert.throws(() => require('node:fs').writeFileSync('calc.cjs', 'overwrite'));
});
test.skip('later', () => {});
""",
               "tests/test_calc.cjs":"""const { test } = require('node:test');
const double = require('../calc.cjs');
test('sync', () => require('node:assert/strict').equal(double(3), 6));
"""}
        report=run_suite(sources,tests,threading.Event(),python_runner="pytest")
        self.assertEqual(report,dict(ran=6,skipped=1,errors=0,failures=0,issues=[]))

    def test_javascript_failure_survives_green_python(self):
        tests={"test_ok.py":"def test_ok(): assert True\n",
               "tests/bad.js":"""const test = require('node:test');
test('PRIVATE_TITLE', () => {
  console.log('PRIVATE_OUTPUT');
  require('node:assert/strict').equal(2, 1, 'PRIVATE_DETAIL');
});
"""}
        report=run_suite({},tests,threading.Event(),python_runner="pytest")
        self.assertEqual(report["ran"],2)
        self.assertEqual(report["failures"],1)
        issue,=report["issues"]
        self.assertEqual(issue["kind"],"AssertionError")
        self.assertEqual(issue["line"],4)
        self.assertTrue(issue["test"].startswith("tests/bad.js:Node."))
        self.assertNotIn("PRIVATE",str(report)+feedback(report))

    def test_pytest_failure_hides_parameter_ids_and_output(self):
        tests={"tests/bad.py":"""import pytest
@pytest.mark.parametrize('x', [pytest.param(2, id='PRIVATE_ID')])
def test_result(x):
    print('PRIVATE_OUTPUT')
    assert x == 1, 'PRIVATE_DETAIL'
"""}
        report=run_suite({},tests,threading.Event(),python_runner="pytest")
        self.assertEqual(report["failures"],1)
        self.assertEqual(report["issues"],[dict(test="tests/bad.py:Module.test_result",
                                                kind="AssertionError",line=5)])
        self.assertNotIn("PRIVATE",str(report)+feedback(report))

    def test_each_selected_file_needs_an_executed_test(self):
        tests={"test_ok.py":"def test_ok(): pass\n",
               "test_empty.py":"# empty",
               "test_skip.py":"import pytest\ndef test_skip(): pytest.skip('offline')\n",
               "ok.js":"require('node:test')('ok', () => {});",
               "empty.mjs":"// empty",
               "skip.cjs":"require('node:test').skip('skip', () => {});"}
        report=run_suite({},tests,threading.Event(),python_runner="pytest")
        self.assertEqual({i["test"].partition(":")[0]:i["kind"] for i in report["issues"]},
                         {"test_empty.py":"NoTests","test_skip.py":"AllSkipped",
                          "empty.mjs":"NoTests","skip.cjs":"AllSkipped"})
