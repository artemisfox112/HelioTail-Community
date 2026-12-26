"""48 files, fragment recovery, bounded edits and independent integration."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import agent_teams
import team_auto
import team_checkpoint as cp
import team_parts as parts
import team_room as room
from team_clients import ProviderError
from team_usage import part_label


class Large(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name).resolve()
        self.root=home/"scope"
        self.root.mkdir()
        self.q=agent_teams.Queue(community.Workspace(self.root),home/"state.sqlite")
        self.paths=[f"module{i}.txt" for i in range(48)]
        self.source="\ufeffSTART\r\n"+("Секция 🦊\r\n"*4600)+"FINISH\r\n"
        for i,p in enumerate(self.paths):
            (self.root/p).write_bytes((self.source if not i else f"old {i}").encode())
        self.calls=[]
        self.interrupt_at=None

    @contextmanager
    def client(self,provider,binary,stop):
        owner=self
        class Agent:
            model=provider
            usage=None
            def prepare(self):pass
            def limits(self):
                return {"week":[75,time.time()+900],"5h":[75,time.time()+900]}
            def ask(self,prompt):
                data=json.loads(prompt.rsplit("\n",1)[1])
                if "drafts" in data:
                    owner.calls.append("integrator")
                    p=owner.paths[1]
                    return json.dumps(dict(edits=[dict(path=p,before="new 1",after="merged 1")]))
                if "files" in data:
                    owner.calls.append("review")
                    if owner.interrupt_at=="review":
                        raise ConnectionResetError()
                    assert data["files"][1]["draft"]=="merged 1"
                    return '{"decision":"approve","reason":"ok"}'
                if "part" in data:
                    owner.calls.append(data["part"])
                    if owner.interrupt_at==data["part"]:
                        raise ConnectionResetError()
                    return json.dumps(dict(edits=[dict(path=data["path"],before=token,after=token.lower())
                               for token in ("START","FINISH") if token in data["editable"]]))
                owner.calls.append(data["path"])
                return json.dumps(dict(content=data["original"].replace("old","new")))
        yield Agent()

    def runner(self):
        return team_auto.Run(self.q,self.job,{"Codex":True,"Gemini":True},self.client)

    def test_full_batch(self):
        self.job=self.q.start_many(self.paths,"edit",parallel=3,rounds=1)
        self.runner().run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"ready",j["stage"])
        self.assertEqual(len(j["drafts"]),48)
        self.assertEqual(j["calls"],sum(j["parts"].values())+2)
        self.assertEqual(j["calls"],j["limit"])
        self.assertEqual(self.calls[-2:],["integrator","review"])
        self.assertEqual((self.root/self.paths[0]).read_bytes(),self.source.encode())
        self.q.apply(self.job,j["drafts"])
        self.assertEqual((self.root/self.paths[0]).read_bytes(),self.source.replace("START","start").replace("FINISH","finish").encode())
        self.assertEqual((self.root/self.paths[1]).read_bytes(),b"merged 1")
        self.assertEqual((self.root/self.paths[47]).read_bytes(),b"new 47")

    def test_resume_part_and_review(self):
        self.job=self.q.start_many(self.paths[:2],"edit",parallel=1,rounds=1)
        self.interrupt_at=3
        self.runner().run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"paused")
        self.assertEqual(len(j["fragments"][self.paths[0]]),2)
        self.assertTrue(part_label(j,"en").startswith("Parts 2/"))
        self.interrupt_at="review"
        cp.resume(self.runner(),j).run()
        j=self.q.snapshot()
        self.assertTrue(j["integrated"])
        self.interrupt_at=None
        cp.resume(self.runner(),j).run()
        self.assertEqual(self.calls.count(1),1)
        self.assertEqual(self.calls.count("integrator"),1)
        self.assertEqual(self.q.snapshot()["state"],"ready")

    def test_named_integrator(self):
        self.paths=self.paths[1:3]
        lineup=[room.member("Fox","writer","Codex","🦊"),room.member("Lynx","integrator","Gemini","🐯"),
                room.member("Owl","reviewer","Codex","🦉")]
        # In this selection module2 is the integrator's target.
        (self.root/self.paths[1]).write_text("old 1")
        self.job=self.q.start_many(self.paths,"edit",lineup=lineup)
        self.runner().run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"ready",j["stage"])
        self.assertEqual(j["history"][-2]["name"],"Lynx")
        self.assertEqual(j["history"][-2]["merged"],[self.paths[1]])
        with self.assertRaises(ValueError):
            room.validate(lineup+[dict(lineup[1],name="Duplicate")])

    def test_bounds_and_conflicts(self):
        with self.assertRaises(ValueError):
            self.q.start_many(self.paths+["another.txt"],"edit")
        with self.assertRaisesRegex(ValueError,"PART_LIMIT"):
            parts.counts({"x":"X"*(128*6000+1)})
        for bad in ([("no","abc")],[("x","ab"),("x","bc")],[("x","a")],[("x","")]):
            with self.assertRaises(ProviderError):
                parts.apply_edits(dict(edits=[dict(path=p,before=s,after="ok") for p,s in bad]),{"x":"abca"})
        for value in (self.source,"x"*69001,"я"*5999+"\r\n"+"🦊"*6000):
            chunks=list(parts.split(value,parts.counts({"x":value})["x"]))
            self.assertEqual("".join(chunks),value)
            self.assertFalse(any(c.endswith("\r") for c in chunks))
