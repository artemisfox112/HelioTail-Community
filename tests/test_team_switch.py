"""Owner switch tests through the real SQLite coordinator. Never start an external client."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "engine")]


class OwnerSwitch(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        project = home / "project"
        project.mkdir()
        for path in ("a.txt", "b.txt", "c.txt"):
            (project / path).write_text("original")
        if sys.platform == "win32":
            from community import Workspace
            ws = Workspace(project)
            self.addCleanup(ws.close)
        else:
            self.enterContext(patch.dict(sys.modules, credential_vault=SimpleNamespace(BASE=home),
                    team_container=SimpleNamespace(container=None, launch=None)))
            ws = SimpleNamespace(root=project, path=project.joinpath,
                                 read=lambda path: (path.read_bytes(), path.read_text()))
        from agent_teams import Queue
        import team_switch
        self.switch = team_switch
        self.q = Queue(ws, home / "jobs.sqlite")
        self.memory = self.enterContext(patch("team_memory_guard.available_mib", return_value=4096))
        self.bins = dict(Codex=True, Gemini=True, Claude=True)
        self.sent = []
        self.preflight = lambda p: None
        self.on_ask = lambda p, d: None
        self.left = {}

    @contextmanager
    def connect(self, provider, binary, stop):
        case = self

        class Stub:
            usage = {"totalTokens": 10}

            def prepare(self, model="", effort=""):
                self.model = model or provider + "-default"
                case.preflight(provider)

            def limits(self):
                return {k:[case.left.get(provider, 95),time.time()+900] for k in ("week", "5h")}

            def ask(self, text):
                line = text.rsplit("\n", 1)[-1]
                data = json.loads(line if line.startswith("{") else line[line.index('{"goal":'):])
                case.sent.append((provider, data))
                output = case.on_ask(provider, data)
                if output is not None:
                    return json.dumps(output)
                if "drafts" in data or "editable" in data:
                    return '{"edits":[]}'
                if "path" in data or isinstance(data.get("files"),dict):
                    return '{"content":"edit"}'
                return '{"decision":"approve","reason":"ok"}'

        yield Stub()

    def move(self, role, target, path=""):
        return self.switch.request(self.q,self.q.snapshot(),role,path,target)

    def start(self, paths=("a.txt",), **kwargs):
        from team_auto import Run
        ident = self.q.start_many(list(paths), "Edit", rounds=1, **kwargs)
        run = Run(self.q, ident, self.bins, self.connect)
        run.run()
        j = self.q.snapshot()
        self.assertEqual(len(self.sent),j["calls"],run.error)
        self.assertLessEqual(j["calls"],j["limit"])
        return j

    def test_move_future_file_and_reviewer_keep_finished_draft(self):
        def move(provider, data):
            if data.get("path") == "a.txt":
                self.move("writer","Gemini","b.txt")
                self.move("reviewer","Claude")
        self.on_ask = move
        j = self.start(["a.txt","b.txt"],parallel=1,fallback="Claude")
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual([p for p,d in self.sent],["Codex","Gemini","Claude"])
        self.assertEqual(self.sent[1][1]["handoff"]["completed"],["a.txt"])
        self.assertEqual(self.sent[1][1]["context"]["a.txt"],"edit")
        self.assertEqual(len(j["failovers"]),2)
        self.assertTrue(all(e["reason"]=="OWNER_SWITCH" and e["at"]>0 for e in j["failovers"]))
        self.assertEqual((j["calls"],j["limit"]),(3,3))

    def test_parallel_siblings_finish_once(self):
        pair = threading.Barrier(2)
        def move(provider, data):
            if data.get("path") in ("a.txt","b.txt"):
                pair.wait(timeout=5)
                if data["path"] == "b.txt":
                    self.move("writer","Gemini","c.txt")
                pair.wait(timeout=5)
        self.on_ask = move
        j = self.start(["a.txt","b.txt","c.txt"],parallel=2)
        self.assertEqual(j["state"],"ready",j)
        self.assertCountEqual([row["path"] for row in j["history"]],["a.txt","b.txt","c.txt",""])
        self.assertEqual(j["history"][2]["provider"],"Gemini")

    def test_monitor_48_files_economy_then_switch_then_restore_parallelism(self):
        import team_load
        import team_monitor
        paths = [f"unit-{n:02}.txt" for n in range(48)]
        for path in paths:
            self.q.ws.path(path).write_text("initial")
        observed=[]
        resumed=threading.Barrier(3)

        def watch(provider,data):
            name=data.get("path")
            if name==paths[0]:
                job=self.q.snapshot()
                fresh=team_load.snapshot(job)
                rows=team_monitor.rows(job,fresh,lambda ru,en:en,time.time())
                observed.append((sum(row["busy"] for row in rows),job["cpu_guard"]["active"]))
                self.assertEqual({r["role"] for r in fresh},{"writer","reviewer"})
                self.move("writer","Gemini",paths[-1])
                cpu.return_value=(58,False)
            elif name in paths[1:4]:
                resumed.wait(timeout=5)

        self.on_ask=watch
        with patch.object(team_load,"pressure",return_value=(95,True)) as cpu:
            j=self.start(paths,parallel=3)
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual(observed,[(1,True)])
        self.assertFalse(j["cpu_guard"]["active"])
        self.assertEqual(j["parallel"],3)
        writers=[r for r in j["history"] if r["role"]=="writer"]
        self.assertCountEqual([row["path"] for row in writers],paths)
        self.assertEqual(next(r for r in writers if r["path"]==paths[-1])["provider"],"Gemini")
        self.assertEqual(team_load.snapshot(j),[])

    def test_multipart_and_integration_follow_receipts(self):
        self.q.ws.path("a.txt").write_text("a"*7100)
        def move(provider,data):
            if data.get("part")==1:
                self.move("writer","Gemini","a.txt")
                self.move("integrator","Codex")
        self.on_ask = move
        j = self.start()
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual([p for p,d in self.sent],["Codex","Gemini","Codex","Gemini"])
        self.assertEqual(self.sent[1][1]["handoff"]["parts_done"],1)
        self.assertTrue(j["integrated"])

    def test_review_switch_after_first_page_preserves_coverage(self):
        def move(provider,data):
            if data.get("changes",{}).get("number")==1:
                self.move("reviewer","Codex")
        self.on_ask = move
        with patch("team_changes.pages",return_value=[[],[]]):
            def allow_extra(provider):
                if not self.sent:
                    with self.q.transaction() as j:
                        j.update(page_credit=1)
            self.preflight = allow_extra
            j = self.start()
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual([p for p,d in self.sent],["Codex","Gemini","Codex"])
        self.assertEqual([r.get("page") for r in j["history"]],[None,1,2])
        self.assertEqual(self.sent[-1][1]["handoff"]["pages_done"],1)

    def test_architect_switch_clears_client_specific_profile(self):
        from team_room import member
        crew = [member("Author","writer","Codex","🦊"),member("Review","reviewer","Gemini","🐧"),
                member("Plan","architect","Codex","🐼","plan-id","high","Use short names")]
        def move(provider):
            self.preflight = lambda p: None
            self.move("architect","Gemini")
        self.preflight = move
        j = self.start(lineup=crew)
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual(j["history"][0]["model"],"Gemini-default")
        self.assertEqual(j["crew"]["architect"]["notes"],"Use short names")
        self.assertEqual(self.sent[0][1]["handoff"]["source"],"Codex")

    def test_stale_snapshot_desktop_and_unapproved_targets_rejected(self):
        def move(provider,data):
            if data.get("path")!="a.txt":
                return
            shown = self.q.snapshot()
            self.assertEqual(self.switch.choices(shown),[("reviewer","","Gemini",("Codex",))])
            for role,path,target in [("writer","a.txt","Gemini"),("reviewer","","Claude"),
                                     ("reviewer","","Claude Desktop"),("reviewer","","Gemini")]:
                with self.assertRaisesRegex(ValueError,"BAD_ASSIGNMENT"):
                    self.move(role,target,path)
            with self.q.transaction() as j:
                j.update(watch_until=time.time()+300)
            self.switch.request(self.q,shown,"reviewer","","Codex")
            with self.assertRaisesRegex(ValueError,"STALE_CHECKPOINT"):
                self.switch.request(self.q,shown,"reviewer","","Codex")
        self.on_ask = move
        j = self.start()
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual(self.switch.choices(j),[])
        self.assertEqual(len(j["failovers"]),1)

    def test_low_memory_paused_job_disarmed_no_implicit_dispatch(self):
        self.memory.return_value = 200
        j = self.start()
        self.assertEqual(j["stage"],"LOW_MEMORY")
        with self.q.transaction() as j:
            j.update(auto_resume=True,resume_ticket="fixture",auto_wait={"reason":"LOW_MEMORY"})
        self.move("writer","Gemini","a.txt")
        j = self.q.snapshot()
        self.assertEqual(j["state"],"paused")
        self.assertFalse(j.get("auto_wait") or j.get("resume_ticket") or j.get("auto_resume"))
        self.assertEqual(j["calls"],0)

    def test_respect_quota_and_restrict_missing_binary(self):
        del self.bins["Claude"]
        self.left["Gemini"]=11
        def move(provider,data):
            if data.get("path")=="a.txt":
                self.assertNotIn("Claude",self.q.snapshot()["switch_pool"])
                self.move("writer","Gemini","b.txt")
                self.left["Gemini"]=10
        self.on_ask=move
        j=self.start(["a.txt","b.txt"],parallel=1)
        self.assertEqual((j["state"],j["stage"]),("paused","RESERVE_REACHED"))
        self.assertEqual(j["calls"],1)

    def test_preflight_switch_supersedes_stale_failure(self):
        from team_clients import ProviderError
        def move(provider):
            if provider=="Codex":
                self.move("writer","Gemini","a.txt")
                raise ProviderError("MODEL_UNAVAILABLE")
        self.preflight=move
        j=self.start(fallback="Claude")
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual([p for p,d in self.sent],["Gemini","Gemini"])
        self.assertEqual([e["reason"] for e in j["failovers"]],["OWNER_SWITCH"])

    def test_no_switch_after_lost_answer(self):
        from team_clients import ProviderError
        def fail(provider,data):
            raise ProviderError("CLI_TIMEOUT")
        self.on_ask=fail
        j=self.start()
        self.assertEqual(j["state"],"paused")
        self.assertEqual(self.switch.choices(j),[])
        self.assertEqual(j["calls"],1)


if __name__ == "__main__":
    unittest.main()
