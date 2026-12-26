"""Real Playwright Test runs and revision-bound npm imports. No downloads or credentials."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import agent_teams
import team_auto
import team_npm
import team_tests


class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name).resolve()
        self.project=home/"scope"
        self.project.mkdir()
        self.q=agent_teams.Queue(community.Workspace(self.project),home/"queue.sqlite")
        self.stop=threading.Event()
        self.src={"App.tsx":"""import {label} from '@demo/caption';
export default function App(){return <button>{label('quota')}</button>}"""}
        packages={"":{"dependencies":{"@demo/caption":"1.0.0"}}}
        for name,body,dependencies in [
                ("@demo/caption","const {upper}=require('caps');exports.label=upper;",{"caps":"1.0.0"}),
                ("caps","exports.upper=s=>s.toUpperCase();",{})]:
            key="node_modules/"+name
            folder=self.project/key
            folder.mkdir(parents=True)
            meta=dict(name=name,version="1.0.0",main="index.js",types="index.d.ts",dependencies=dependencies,
                      scripts={"postinstall":"exit 93"})
            packages[key]=meta
            (folder/"package.json").write_text(json.dumps(meta))
            (folder/"index.js").write_text(body)
            (folder/"index.d.ts").write_text("export function label(value:string):string;")
        (self.project/"package.json").write_text(json.dumps(packages[""]))
        (self.project/"package-lock.json").write_text(json.dumps(dict(lockfileVersion=3,packages=packages)))
        (self.project/"App.tsx").write_text(self.src["App.tsx"])
        self.meta,self.modules=team_npm.snapshot(self.project)

    def test_native_spec_and_transitive_import(self):
        case="""import { test, expect } from '@playwright/test';
test.describe('quota',()=>{
  test.beforeEach(async({page})=>{await page.goto('/')});
  test('caption',async({page})=>{
    const button=page.getByRole('button');
    await expect(button).toHaveText('QUOTA');
    await button.click();
  });
});"""
        result=team_tests.run_suite(self.src,{"e2e/example.spec.ts":case},self.stop,
                                    js_runner="playwright",modules=self.modules)
        self.assertEqual(result,dict(ran=3,errors=0,skipped=0,failures=0,issues=[]))
        self.assertEqual(self.meta["count"],2)
        self.assertEqual(team_tests.groups(["ui.spec.ts"],"unittest"),{"vitest":["ui.spec.ts"]})

    def test_expected_failure_and_skip_cannot_pass(self):
        case="""const {test,expect}=require('@playwright/test');
test('desktop only',async({request},info)=>{
  test.skip(info.project.name==='mobile');
  expect((await request.get('/')).status()).toBe(200);
});"""
        bad="""const {test,expect}=require('@playwright/test');
test('private case',async()=>{expect(1).toBe(2)});"""
        result=team_tests.run_suite({"index.html":"ok"},{"skip.spec.js":case,"fail.spec.cjs":bad},
                                    self.stop,js_runner="playwright")
        self.assertEqual(result["skipped"],1)
        self.assertEqual(result["failures"],3)
        self.assertTrue(any(x["kind"]=="IncompleteSuite" for x in result["issues"]))
        self.assertNotIn("private case",str(result))

    def test_browser_start_failure_is_not_an_assertion(self):
        case="""import {test} from '@playwright/test';
test('page',async({page})=>{await page.goto('/')});"""
        with patch("team_browser.executable",return_value=self.project/"missing-edge.exe"):
            with self.assertRaisesRegex(team_tests.ProviderError,"BROWSER_FAILED"):
                team_tests.run_suite({"index.html":"ok"},{"start.spec.ts":case},
                                     self.stop,js_runner="playwright")

    def test_changed_dependency_blocks_apply(self):
        job=self.q.start_many(["App.tsx"],'Replace exactly ["quota","budget"]',npm=self.meta)
        team_auto.Run(self.q,job,{}).run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"ready",j["stage"])
        (self.project/"node_modules/caps/index.js").write_text("exports.upper=s=>s;")
        with self.assertRaisesRegex(ValueError,"NPM_CHANGED"):
            self.q.apply(job,j["drafts"])
        self.assertEqual((self.project/"App.tsx").read_text(),self.src["App.tsx"])

    def test_lock_mismatch_and_links_rejected(self):
        lock=self.project/"package-lock.json"
        data=json.loads(lock.read_text())
        data["packages"]["node_modules/caps"]["version"]="2.0.0"
        lock.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,"NPM_UNAVAILABLE"):
            team_npm.snapshot(self.project)
        data["packages"]["node_modules/caps"].update(version="1.0.0",link=True)
        lock.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,"NPM_UNAVAILABLE"):
            team_npm.snapshot(self.project)

    def test_vitest_and_json_see_packages(self):
        tests={"unit.test.ts":"import {label} from '@demo/caption';test('upper',()=>expect(label('a')).toBe('A'));",
               "smoke.pw.json":json.dumps(dict(entry="App.tsx",steps=[["text","button","QUOTA"]]))}
        result=team_tests.run_suite(self.src,tests,self.stop,modules=self.modules)
        self.assertEqual(result,dict(ran=4,errors=0,skipped=0,failures=0,issues=[]))
