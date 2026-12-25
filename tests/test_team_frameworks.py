"""Windows AppContainer integration for optional test runners. No network or models."""
from pathlib import Path
import sys
import threading
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
from team_tests import feedback, run_suite


PLUGINS=("pytest-asyncio","pytest-mock")
FRAMEWORKS=(("jest","cjs","Jest"),("vitest","mjs","Vitest"))


class Frameworks(unittest.TestCase):
    def test_invalid_runners_and_plugins_are_rejected(self):
        tests={"unit.py":"def test_x(): pass", "unit.js":"test('x',()=>{})"}
        for options in (dict(js_runner="npm test"),dict(python_runner="pytest",plugins=["local.plugin"]),
                        dict(python_runner="pytest",plugins=["pytest-mock"]*2),
                        dict(python_runner="unittest",plugins=PLUGINS)):
            with self.subTest(options=options),self.assertRaisesRegex(ValueError,"BAD_TEST_SELECTION"):
                run_suite({},tests,threading.Event(),**options)

    def test_plugins_are_opt_in_per_run(self):
        for plugins in ((),("pytest-mock",),("pytest-asyncio",)):
            with self.subTest(plugins=plugins):
                body="""from importlib.util import find_spec
def test_plugins():
    assert (find_spec("pytest_asyncio") is not None) == %s
    assert (find_spec("pytest_mock") is not None) == %s
""" % ("pytest-asyncio" in plugins,"pytest-mock" in plugins)
                result=run_suite({},{"test_plugins.py":body},threading.Event(),
                                 python_runner="pytest",plugins=plugins)
                self.assertEqual(result,dict(ran=1,skipped=0,errors=0,failures=0,issues=[]))

    def test_mixed_jest_and_async_pytest(self):
        sources={"score.py":"async def score(fetch): return 2 * await fetch()\n",
                 "score.cjs":"module.exports = async fetch => 2 * await fetch();",
                 "tests/unselected.test.cjs":"throw new Error('not selected')"}
        tests={"tests/test_score.py":"""import asyncio, pytest
from score import score

@pytest.mark.asyncio
async def test_score(mocker):
    fetch = mocker.AsyncMock(return_value=4)
    await asyncio.sleep(0)
    assert await score(fetch) == 8
    fetch.assert_awaited_once_with()
""",
               "tests/score.test.cjs":"""const score = require('../score.cjs');
test('doubles score', async () => {
  const fetch = jest.fn().mockResolvedValue(5);
  await expect(score(fetch)).resolves.toBe(10);
  expect(fetch).toHaveBeenCalledTimes(1);
});
"""}
        report=run_suite(sources,tests,threading.Event(),python_runner="pytest",
                         plugins=PLUGINS,js_runner="jest")
        self.assertEqual(report,dict(ran=2,skipped=0,errors=0,failures=0,issues=[]))

    def test_vitest_parameterized_esm_and_explicit_selection(self):
        sources={"math.mjs":"export const double = x => 2 * x;",
                 "tests/unselected.test.mjs":"throw new Error('not selected')"}
        tests={"tests/score.test.mjs":"""import { expect, test } from 'vitest';
import { double } from '../math.mjs';
test.each([[3,6],[-1,-2]])('double %i', (value, expected) => {
  expect(double(value)).toBe(expected);
});
""",
               "tests/async.test.js":"""import { expect, test, vi } from 'vitest';
test('resolves', async () => {
  const fetch = vi.fn().mockResolvedValue(9);
  await expect(fetch()).resolves.toBe(9);
  expect(fetch).toHaveBeenCalledOnce();
});
"""}
        report=run_suite(sources,tests,threading.Event(),js_runner="vitest")
        self.assertEqual(report,dict(ran=3,skipped=0,errors=0,failures=0,issues=[]))

    def test_framework_failures_are_private(self):
        for runner,ext,label in FRAMEWORKS:
            with self.subTest(runner=runner):
                name=f"tests/score.test.{ext}"
                body="""test('PRIVATE_TITLE', () => {
  console.log('PRIVATE_OUTPUT');
  expect('PRIVATE_ACTUAL').toBe('PRIVATE_EXPECTED');
});
"""
                report=run_suite({},{name:body},threading.Event(),js_runner=runner)
                self.assertEqual((report["ran"],report["failures"]),(1,1))
                issue,=report["issues"]
                self.assertEqual(issue["kind"],"AssertionError")
                self.assertGreater(issue["line"],0)
                self.assertTrue(issue["test"].startswith(f"{name}:{label}.test_line_"))
                self.assertNotIn("PRIVATE",str(report)+feedback(report))

    def test_empty_and_skipped_modules_block_approval(self):
        for runner,ext,_ in FRAMEWORKS:
            with self.subTest(runner=runner):
                empty=f"tests/empty.test.{ext}"
                skipped=f"tests/skipped.test.{ext}"
                tests={empty:"// empty",skipped:"test.skip('later', () => {});",
                       f"tests/pass.test.{ext}":"test('ok', () => {});"}
                report=run_suite({},tests,threading.Event(),js_runner=runner)
                self.assertEqual({i["test"].partition(":")[0] for i in report["issues"]},
                                 {empty,skipped})

    def test_report_helpers_across_both_engines(self):
        # The preview work item can be replayed offline with no CLI credentials.
        engine=Path(__file__).resolve().parents[1]/"engine"
        sources={p:(engine/p).read_text("utf8") for p in ("team_usage.py","team_line.cjs")}
        python_tests="""import pytest
import team_usage
@pytest.mark.asyncio
async def test_history_from_queue(mocker):
    fetch = mocker.AsyncMock(return_value={'backends':['pytest','jest'],'plugins':['pytest-asyncio','pytest-mock']})
    assert team_usage.runner_label(await fetch())=='pytest + pytest-asyncio + pytest-mock + Jest'
    fetch.assert_awaited_once()
@pytest.mark.parametrize('record,expected',[
    ({'backends':['unittest']},'unittest'),
    ({'backends':['node:test']},'node:test'),
    ({'backends':['vitest','pytest'],'plugins':['pytest-mock']},'Vitest + pytest + pytest-mock'),
    ({'backends':['jest'],'plugins':['pytest-mock']},'Jest'),
    ({'backends':['PRIVATE','unittest','unittest']},'unittest'),
    ({'backends':['pytest'],'plugins':['pytest-mock','pytest-mock','PRIVATE']},'pytest + pytest-mock'),
    ({'backends':['pytest'],'plugins':None},'pytest'),
    ({'backends':[{},[]]},''), ({'backends':'jest'},''), ({},''), (None,'')])
def test_valid_names_only(record,expected):
    assert team_usage.runner_label(record)==expected
"""
        cases="""test.each([
  [{matcherResult:{}}, 'AssertionError'],
  [{name:'JestAssertionError'}, 'AssertionError'],
  [{name:'AssertionError'}, 'AssertionError'],
  [new TypeError('PRIVATE'), 'TypeError'],
  [{name:'SyntaxError'}, 'SyntaxError'],
  [{name:'ReferenceError'}, 'NameError'],
  [{code:'ERR_MODULE_NOT_FOUND'}, 'ModuleNotFoundError'],
  [{code:'MODULE_NOT_FOUND'}, 'ModuleNotFoundError'],
  [{name:'PRIVATE',message:'PRIVATE'}, 'Error'],
  [{name:'constructor'}, 'Error'],
  [null, 'Error']
])('redacted %i', (value,expected)=>expect(failureKind(value)).toBe(expected));
test('throwing getter',()=>expect(failureKind({get name(){throw Error('PRIVATE')}})).toBe('Error'));
test('stack helper intact',()=>expect(failureLine(null, __filename, 7)).toBe(7));
"""
        for runner,ext,imports in (
            ("jest","cjs","const {failureKind,failureLine} = require('../team_line.cjs');"),
            ("vitest","mjs","import helpers from '../team_line.cjs'; const {failureKind,failureLine} = helpers;"),
        ):
            with self.subTest(runner=runner):
                tests={"tests/test_runners.py":python_tests,f"tests/kinds.test.{ext}":imports+cases}
                report=run_suite(sources,tests,threading.Event(),python_runner="pytest",
                                 plugins=PLUGINS,js_runner=runner)
                self.assertEqual(report,dict(ran=25,skipped=0,errors=0,failures=0,issues=[]))

    def test_failed_import_is_not_a_pass(self):
        for runner,ext,_ in FRAMEWORKS:
            with self.subTest(runner=runner):
                name=f"tests/bad.test.{ext}"
                body="require('./PRIVATE.cjs');" if runner=="jest" else "import './PRIVATE.mjs';"
                report=run_suite({},{name:body},threading.Event(),js_runner=runner)
                self.assertGreater(report["failures"]+report["errors"],0)
                self.assertTrue(report["issues"][0]["test"].startswith(name+":"))
                self.assertNotIn("PRIVATE",str(report)+feedback(report))
