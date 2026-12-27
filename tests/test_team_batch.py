"""Batch coordination with a real queue, local files and deterministic clients."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import agent_teams as at
import team_auto as auto


class Batch(unittest.TestCase):
    def setUp(self):
        # A real two-party barrier below must not depend on free RAM on the test host.
        self.enterContext(patch("team_memory_guard.available_mib",return_value=4096))
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name).resolve()
        self.root=home/"project"
        self.root.mkdir()
        self.original={"first.txt":"first","second.txt":"second"}
        self.paths=list(self.original)
        for path,text in self.original.items():
            (self.root/path).write_bytes(text.encode())
        self.ws=community.Workspace(self.root)
        self.q=at.Queue(self.ws,home/"state.sqlite")
        self.writes=[]
        self.reviews=[]
        self.barrier=None
        self.reject=0
        self.left={"Codex":90,"Gemini":90}
        self.lock=threading.Lock()

    def files(self):
        return {p:(self.root/p).read_bytes().decode() for p in self.paths}

    @contextmanager
    def client(self,name,binary,stop):
        outer=self
        class Agent:
            model=name
            usage={"totalTokens":7}
            def prepare(self):pass
            def limits(self):
                return {k:[outer.left[name],time.time()+900] for k in ("week","5h")}
            def ask(self,text):
                data=json.loads(text.split("\n",1)[1])
                with outer.lock:
                    if "files" in data:
                        outer.reviews.append((name,data))
                        if len(outer.reviews)<=outer.reject:
                            return json.dumps(dict(decision="revise",reason="Use lowercase"))
                        return json.dumps(dict(decision="approve",reason="Looks good"))
                    outer.writes.append((name,data))
                if outer.barrier:
                    outer.barrier.wait(timeout=8)
                suffix=" done" if data.get("feedback") else " DONE"
                return json.dumps(dict(content=data["original"]+suffix))
        yield Agent()

    def start(self,**options):
        self.job=self.q.start_many(self.paths,"Mark both",**options)
        return auto.Run(self.q,self.job,{"Codex":"","Gemini":""},self.client)

    def test_overlap_review_and_apply(self):
        self.barrier=threading.Barrier(2)
        self.start(writer="Gemini",reviewer="Codex",parallel=2).run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual([name for name,_ in self.writes],["Gemini","Gemini"])
        self.assertEqual([name for name,_ in self.reviews],["Codex"])
        self.assertEqual({d["path"]:d["original"] for _,d in self.writes},self.original)
        data=self.reviews[0][1]
        self.assertEqual(data["goal"],"Mark both")
        self.assertEqual({r["path"]:r["original"] for r in data["files"]},self.original)
        expected={k:v+" DONE" for k,v in self.original.items()}
        self.assertEqual({r["path"]:r["draft"] for r in data["files"]},expected)
        self.assertEqual(j["drafts"],expected)
        self.assertEqual(j["calls"],3)
        self.assertEqual(len(j["history"]),3)
        self.assertEqual(sum(r["usage"]["totalTokens"] for r in j["history"]),21)
        self.assertEqual(self.files(),self.original)
        self.q.apply(self.job,j["drafts"])
        self.assertEqual(self.files(),expected)
        self.assertFalse(self.q.snapshot())

    def test_revise_round(self):
        self.reject=1
        self.start(rounds=2).run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual(len(self.reviews),2)
        self.assertEqual(j["calls"],6)
        self.assertEqual(j["drafts"],{k:v+" done" for k,v in self.original.items()})
        for _,data in self.writes[2:]:
            self.assertIn("Use lowercase",data["feedback"])
            self.assertEqual(data["draft"],data["original"]+" DONE")

    def test_round_limit(self):
        self.reject=2
        self.start(rounds=1).run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"limit")
        self.assertEqual(j["calls"],3)
        self.assertEqual(self.files(),self.original)

    def test_scope_and_exact_proposal(self):
        outside=self.root.parent/"outside.txt"
        outside.write_bytes(b"untouched")
        for bad in ("../outside.txt",self.paths[0]):
            with self.assertRaises(ValueError):
                self.q.start_many([self.paths[0],bad],"Bad path")
        self.start().run()
        drafts=self.q.snapshot()["drafts"]
        for invalid in (dict(drafts,extra="not approved"),{self.paths[0]:"changed"}):
            with self.assertRaises(ValueError):
                self.q.apply(self.job,invalid)
        self.assertEqual(self.files(),self.original)
        self.assertEqual(outside.read_bytes(),b"untouched")

    def test_stale_second_file_before_apply(self):
        self.start().run()
        drafts=self.q.snapshot()["drafts"]
        (self.root/self.paths[1]).write_bytes(b"external")
        with self.assertRaises(ValueError):
            self.q.apply(self.job,drafts)
        self.assertEqual(self.files(),{"first.txt":"first","second.txt":"external"})

    def test_rollback_after_second_write_fails(self):
        self.start().run()
        drafts=self.q.snapshot()["drafts"]
        commit=self.ws.commit_text
        calls=[]
        def faulty(path,data,original=None):
            calls.append(path)
            if len(calls)==2:
                raise OSError("synthetic disk error")
            return commit(path,data,original)
        with patch.object(self.ws,"commit_text",side_effect=faulty):
            with self.assertRaises((OSError,ValueError,RuntimeError)):
                self.q.apply(self.job,drafts)
        self.assertEqual(len(calls),3)
        self.assertEqual(calls[0],calls[2])
        self.assertEqual(self.files(),self.original)

    def test_stop_and_replace_in_flight(self):
        entered=threading.Event()
        release=threading.Event()
        class Gate:
            def wait(self,timeout):
                entered.set()
                if not release.wait(timeout):
                    raise TimeoutError()
        self.barrier=Gate()
        run=self.start()
        runner=threading.Thread(target=run.run)
        runner.start()
        try:
            self.assertTrue(entered.wait(8))
            self.q.stop(self.job)
            replacement=self.q.start_many(self.paths,"New job")
        finally:
            release.set()
            runner.join(10)
        self.assertFalse(runner.is_alive())
        j=self.q.snapshot()
        self.assertEqual(j["job"],replacement)
        self.assertEqual(j["calls"],0)
        self.assertFalse(self.reviews)
        self.assertEqual(self.files(),self.original)

    def test_writer_reserve_blocks_requests(self):
        self.left["Codex"]=10
        self.start(reserve=10).run()
        self.assertEqual(self.q.snapshot()["state"],"paused")
        self.assertFalse(self.writes)
        self.assertFalse(self.reviews)
        self.assertEqual(self.files(),self.original)

    def test_split_and_serial(self):
        self.start(writer="Split",reviewer="Codex",parallel=1).run()
        self.assertEqual([(n,d["path"]) for n,d in self.writes],
                         [("Codex","first.txt"),("Gemini","second.txt")])
        self.assertEqual(self.reviews[0][0],"Codex")
        self.assertEqual(self.q.snapshot()["state"],"ready")

    def test_multi_wave(self):
        for i in range(4):
            path=f"{i}.txt"
            self.paths.append(path)
            (self.root/path).write_text("extra")
        self.start(writer="Split",parallel=3,rounds=1).run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"ready")
        self.assertEqual(j["limit"],7)
        self.assertEqual(set(j["drafts"]),set(self.paths))
        self.assertEqual(len(self.reviews[0][1]["files"]),6)

    def test_parallel_failure(self):
        self.left["Gemini"]=1
        self.start(writer="Split",reviewer="Codex").run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"paused")
        self.assertEqual(j["calls"],0)
        self.assertFalse(self.writes)
        self.assertFalse(self.reviews)

    def test_batch_not_claimable_by_manual_clients(self):
        self.start()
        with self.assertRaises(ValueError):
            self.q.call("writer",dict(action="claim"))

    def test_options(self):
        for bad in [dict(parallel=0),dict(parallel=4),dict(rounds=4),dict(reserve=0),
                    dict(writer="unknown"),dict(reviewer="Split")]:
            with self.assertRaises(ValueError):
                self.start(**bad)
        with self.assertRaises(ValueError):
            self.q.start_many(self.paths*4,"too many")
        with self.assertRaises(ValueError):
            self.q.start_many(["first.txt","FIRST.txt"],"duplicates")
        with self.assertRaises(ValueError):
            self.q.start_many(["first.txt","../sibling.txt"],"outside")

    def test_status_does_not_interrupt_final_review(self):
        ask=self.client
        q=self.q
        @contextmanager
        def factory(name,binary,stop):
            with ask(name,binary,stop) as c:
                method=c.ask
                def check(text):
                    data=json.loads(text.split("\n",1)[1])
                    if "files" in data:
                        self.assertEqual(q.call("writer",dict(action="status"))["state"],"reviewer")
                    return method(text)
                c.ask=check
                yield c
        run=self.start(rounds=1)
        run.factory=factory
        run.run()
        self.assertEqual(q.snapshot()["state"],"ready")

    def test_rollback_conflict_preserves_external_edit(self):
        self.start().run()
        j=self.q.snapshot()
        commit=self.ws.commit_text
        def faulty(name,data,original):
            if name==self.paths[1]:
                (self.root/self.paths[0]).write_bytes(b"colleague")
                raise OSError("external update")
            return commit(name,data,original)
        with patch.object(self.ws,"commit_text",side_effect=faulty):
            with self.assertRaisesRegex(ValueError,"ROLLBACK_CONFLICT"):
                self.q.apply(self.job,j["drafts"])
        self.assertEqual(self.files()[self.paths[0]],"colleague")
        self.assertEqual(self.q.snapshot()["state"],"recovery")
        with self.assertRaises(ValueError):
            self.q.stop(self.job)
        with self.assertRaisesRegex(ValueError,"ROLLBACK_CONFLICT"):
            self.q.recover(self.job)
        self.assertEqual(self.files()[self.paths[0]],"colleague")

        with self.assertRaises(ValueError):
            self.q.keep_conflicts(self.job,["wrong.txt"])
        self.q.keep_conflicts(self.job,self.q.snapshot()["conflicts"])
        self.assertFalse(self.q.snapshot())
        self.assertEqual(self.files()[self.paths[0]],"colleague")

    def test_restart_after_partial_write(self):
        self.start().run()
        j=self.q.snapshot()
        commit=self.ws.commit_text
        def interrupted(name,data,original):
            if name==self.paths[1]:
                raise KeyboardInterrupt()
            return commit(name,data,original)
        with patch.object(self.ws,"commit_text",side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt):
                self.q.apply(self.job,j["drafts"])
        recovered=at.Queue(self.ws,self.q.db)
        self.assertEqual(recovered.snapshot()["state"],"applying")
        self.assertNotEqual(self.files(),self.original)
        recovered.recover(self.job)
        self.assertEqual(self.files(),self.original)
        self.assertEqual(recovered.snapshot()["state"],"ready")

    def run_targeted(self,targets,**options):
        run=self.start(rounds=len(targets)+1,**options)
        factory=run.factory
        self.reject=len(self.reviews)+len(targets)
        replies=iter(targets)
        @contextmanager
        def client(name,binary,stop):
            with factory(name,binary,stop) as c:
                ask=c.ask
                def reply(prompt):
                    data=json.loads(ask(prompt))
                    if data.get("decision")=="revise":
                        data["files"]=next(replies)
                    return json.dumps(data)
                c.ask=reply
                yield c
        run.factory=client
        run.run()
        return self.q.snapshot()

    def test_selective_revision_and_combined_review(self):
        a,b=self.paths
        j=self.run_targeted([[b],[a]],writer="Split",overrides={a:"Gemini",b:"Codex"})
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual(j["assignments"],{a:"Gemini",b:"Codex"})
        self.assertCountEqual([(n,d["path"]) for n,d in self.writes[:2]],
                              [("Gemini",a),("Codex",b)])
        self.assertEqual([(n,d["path"]) for n,d in self.writes[2:]],
                         [("Codex",b),("Gemini",a)])
        self.assertEqual(j["calls"],7)
        self.assertEqual(len(j["history"]),7)
        for _,data in self.writes[2:]:
            self.assertEqual(data["original"],self.original[data["path"]])
            self.assertEqual(data["draft"],data["original"]+" DONE")
        self.assertEqual(self.writes[2][1]["context"],{a:"first DONE"})
        self.assertEqual(self.writes[3][1]["context"],{b:"second done"})
        reviews=[{r["path"]:r["draft"] for r in data["files"]} for _,data in self.reviews]
        self.assertEqual(reviews,[{a:"first DONE",b:"second DONE"},
                                  {a:"first DONE",b:"second done"},
                                  {a:"first done",b:"second done"}])
        self.assertEqual(self.files(),self.original)
        self.q.apply(self.job,j["drafts"])
        self.assertEqual(self.files(),reviews[-1])

    def test_partial_overrides_preserve_default_assignments(self):
        a,b=self.paths
        self.start(writer="Split",overrides={a:"Gemini"}).run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual(j["assignments"],{a:"Gemini",b:"Gemini"})
        self.assertEqual([n for n,_ in self.writes],["Gemini","Gemini"])

    def test_invalid_assignments_rejected_before_start(self):
        a,b=self.paths
        for bad in ([],["Codex"],{a:"Split"},{b:None},{"other.txt":"Gemini"},{a:["Codex"]}):
            with self.subTest(overrides=bad):
                with self.assertRaises(ValueError):
                    self.start(writer="Split",overrides=bad)
                self.assertFalse(self.q.snapshot())

    def test_invalid_review_targets_do_not_start_another_round(self):
        a,b=self.paths
        for bad in ([],[a,a],a,None,[b,"unknown.txt"],[{}],{a:True}):
            with self.subTest(targets=bad):
                before=len(self.writes),len(self.reviews)
                j=self.run_targeted([bad])
                self.assertEqual(j["state"],"paused",j)
                self.assertEqual(j["stage"],"BAD_REVIEW_TARGETS")
                self.assertEqual(j["calls"],3)
                self.assertEqual((len(self.writes),len(self.reviews)),(before[0]+2,before[1]+1))
                self.assertEqual(self.files(),self.original)
                self.q.stop(self.job)

    def test_error_after_replace_restores_current_file(self):
        self.start().run()
        j=self.q.snapshot()
        commit=self.ws.commit_text
        def faulty(name,data,original):
            commit(name,data,original)
            if name==self.paths[1] and data!=self.original[name].encode():
                raise OSError("post-write verification failed")
        with patch.object(self.ws,"commit_text",side_effect=faulty):
            with self.assertRaises(OSError):
                self.q.apply(self.job,j["drafts"])
        self.assertEqual(self.files(),self.original)
        self.assertEqual(self.q.snapshot()["state"],"ready")

    def test_progress_only_counts_current_targets(self):
        from team_summary import progress_line
        j=self.run_targeted([[self.paths[1]]])
        self.assertEqual(j["state"],"ready",j)
        self.assertEqual(j["history"][2]["files"],[self.paths[1]])
        self.assertEqual(j["active"],[self.paths[1]])
        self.assertEqual(progress_line(j,"en"),"Round 2/2 · Rework 1/1 · Carried over 1 · Requests 5/6")
        self.assertIn("Доработка 1/1 · Без правок 1",progress_line(j,"ru"))
        del j["active"]
        self.assertIn("Files 1/2",progress_line(j,"en"))

    def test_planned_instructions_and_review(self):
        a,b=self.paths
        revisions={p:at.digest(s.encode()) for p,s in self.original.items()}
        tasks={a:"Проверь заголовок"}
        self.start(instructions=tasks,expected_revisions=revisions).run()
        self.assertEqual(self.q.snapshot()["state"],"ready")
        self.assertEqual({d["path"]:d["task"] for _,d in self.writes},{a:tasks[a],b:""})
        review=self.reviews[0][1]
        self.assertEqual({r["path"]:r["task"] for r in review["files"]},{a:tasks[a],b:""})
        for data in [review]+[d for _,d in self.writes]:
            self.assertEqual(data["goal"],"Mark both")

    def test_planned_revisions_require_exact_snapshot(self):
        a,b=self.paths
        revisions={p:at.digest(s.encode()) for p,s in self.original.items()}
        for bad in ({},{a:revisions[a]},dict(revisions,extra=revisions[b])):
            with self.subTest(revisions=bad),self.assertRaises(ValueError):
                self.start(expected_revisions=bad)
            self.assertFalse(self.q.snapshot())
        (self.root/b).write_bytes(b"edited after planning")
        with self.assertRaises(ValueError):
            self.start(expected_revisions=revisions)
        self.assertFalse(self.q.snapshot())
        self.assertFalse(self.writes)

    def test_invalid_planned_instructions(self):
        a=self.paths[0]
        for bad in ([],{"other.txt":"Fix"},{a:None},{a:""},{a:"  "},{a:"x"*401},
                    {a:"x\ny"},{a:"x\ry"},{a:"x\0y"}):
            with self.subTest(instructions=bad),self.assertRaises(ValueError):
                self.start(instructions=bad)
            self.assertFalse(self.q.snapshot())
        self.start(instructions={a:"я"*400})
        self.assertEqual(self.q.snapshot()["state"],"writer")

    def test_ambiguous_provider_json(self):
        for role,raw in (
                ("writer",'{"content":"a","content":"b"}'),
                ("reviewer",'{"decision":"revise","decision":"approve","reason":"ok"}'),
                ("reviewer",'{"decision":"approve","reason":"ok","extra":{"x":1,"x":2}}')):
            with self.subTest(role=role,raw=raw),self.assertRaisesRegex(auto.ProviderError,"BAD_RESPONSE"):
                auto.parse(role,raw)
