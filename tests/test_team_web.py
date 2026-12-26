"""Exercise the actual type checker, React renderer and offline Edge, with no external sites."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import agent_teams
import team_auto
import team_browser
import team_changes as delta
import team_checkpoint as cp
import team_tests as checks
import team_parts


class Web(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name).resolve()
        self.root=home/"scope"
        self.root.mkdir()
        self.q=agent_teams.Queue(community.Workspace(self.root),home/"q.sqlite")
        self.stop=threading.Event()

    def test_bad_types_block_local_apply(self):
        src=self.root/"number.ts"
        src.write_text("export const n:number=10")
        job=self.q.start_many([src.name],'Replace exactly ["10","false"]')
        team_auto.Run(self.q,job,{}).run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"limit",j["stage"])
        self.assertIn("TS2322",j["checks"][0]["issues"][0]["test"])
        with self.assertRaises(ValueError):
            self.q.apply(job,j["drafts"])
        self.assertIn("10",src.read_text())

    def test_react_vitest_playwright(self):
        src={"App.tsx":"""import {useState} from 'react';
import {next} from './counter';
export default function App(){ const [value,setValue]=useState(0);
return <button onClick={()=>setValue(next(value))}>{value}</button> }""",
             "counter.ts":"export function next(n:number){return n+1}"}
        tests={"unit.test.tsx":"""import App from './App';
import {renderToStaticMarkup} from 'react-dom/server';
test('SSR',()=>expect(renderToStaticMarkup(<App/>)).toContain('0'));""",
               "probe.pw.json":json.dumps(dict(entry="App.tsx",steps=[
                   ["text","button","0"],["click","button"],["text","button","1"]]))}
        report=checks.run_suite(src,tests,self.stop)
        self.assertEqual(report,dict(ran=5,errors=0,failures=0,skipped=0,issues=[]))

    def test_failure_is_sanitized_and_mobile_overflow_fails(self):
        src={"index.html":"<meta name='viewport' content='width=device-width'><div style='width:640px'>Private example</div>"}
        tests={"ui.pw.json":json.dumps(dict(entry="index.html",steps=[["visible","div"]]))}
        report=checks.run_suite(src,tests,self.stop)
        self.assertEqual((report["ran"],report["failures"]),(2,1),report)
        self.assertIn("width_390",report["issues"][0]["test"])
        self.assertNotIn("Private",str(report))

    def test_browser_refuses_commands_and_external_entries(self):
        for entry,steps in [("https://example.org",[["visible","main"]]),
                            ("app.html",[["evaluate","x"],["visible","main"]]),
                            ("app.html",[["click","main"]]),("app.html",[])]:
            with self.assertRaises(ValueError):
                team_browser.scenario(json.dumps(dict(entry=entry,steps=steps)),["app.html"])

    def test_far_changes_and_long_deletion(self):
        old="start A\n"+"ab\n"*22000+"middle B\n"+"ab\n"*22000+"end C\n"
        new=old.replace(" A"," D").replace(" B"," E").replace(" C"," F")
        pages=delta.pages({"x":old},{"x":new})
        self.assertEqual(len(pages),1)
        self.assertEqual(len(pages[0]),3)
        for row in pages[0]:
            i=row["new_offset"]
            self.assertTrue(new.startswith(row["after"],i))
        pages=delta.pages({"x":"z"*99000},{"x":"a"})
        self.assertEqual("".join(item["before"] for page in pages for item in page),"z"*99000)
        self.assertEqual("".join(item["after"] for page in pages for item in page),"a")

    def test_checkpointed_multi_page_rejection(self):
        path="big.txt"
        (self.root/path).write_text("a"*63000)
        asked=[]
        @contextmanager
        def factory(provider,binary,stop):
            class Client:
                model=provider
                usage=None
                def prepare(self):pass
                def limits(self):
                    return {k:[80,time.time()+900] for k in ("week","5h")}
                def ask(self,text):
                    data=json.loads(text.rsplit("\n",1)[1])
                    if "editable" in data:
                        return json.dumps(dict(edits=[dict(path=path,before=data["editable"],after="b"*len(data["editable"]))]))
                    current=data["changes"]
                    name="review" if "files" in data else "integration"
                    n=current["number"]
                    asked.append((name,n))
                    if name=="integration":
                        return '{"edits":[]}'
                    if n==2 and asked.count((name,2))==1:
                        raise ConnectionResetError()
                    if n==1:
                        return '{"decision":"revise","reason":"fix first","files":["big.txt"]}'
                    return '{"decision":"approve","reason":"ok"}'
            yield Client()
        job=self.q.start_many([path],"edit",rounds=1)
        def run():
            return team_auto.Run(self.q,job,{"Codex":True,"Gemini":True},factory)
        run().run()
        j=self.q.snapshot()
        self.assertEqual(j["stage"],"ConnectionResetError",j["stage"])
        self.assertEqual(j["coverage"]["next"],2)
        cp.resume(run(),j).run()
        final=self.q.snapshot()
        self.assertEqual(final["state"],"limit",final["stage"])
        self.assertEqual(asked.count(("review",1)),1)
        self.assertEqual(asked.count(("review",2)),2)
        self.assertGreater(asked[-1][1],2)
        self.assertEqual(asked.count(("integration",1)),1)
        self.assertIn("fix first",final["feedback"])
        self.assertEqual((self.root/path).read_text(),"a"*63000)
