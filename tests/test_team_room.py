"""Offline agent room checks. No external clients or user state."""
from contextlib import contextmanager
from pathlib import Path
import tempfile
import threading
import time
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
from agent_teams import Queue
from team_auto import Run
from team_clients import ProviderError, Gemini, Codex
from team_usage import member_label
import team_room as r


class Rooms(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name).resolve()
        self.project=home/"one"
        self.project.mkdir()
        self.q=Queue(community.Workspace(self.project),home/"queue.sqlite")
        self.team=[r.member("Iris","architect","Gemini","🦉","gemini-a","high"),
                   r.member("Fox","writer","Codex","🦊","gpt-a","low","Preserve API"),
                   r.member("Owl","reviewer","Gemini","🐼","gemini-b","medium")]
        self.sent=[]
        self.settings=[]
        self.stop=threading.Event()
        self.bins={"Codex":True,"Gemini":True}
        self.left=80

    @contextmanager
    def client(self,p,b,stop):
        owner=self
        class Agent:
            usage=None
            def prepare(self,model,effort):
                self.model=model
                owner.settings.append((p,model,effort))
            def limits(self):
                return {"week":[owner.left,time.time()+900],"5h":[owner.left,time.time()+800]}
            def ask(self,text):
                owner.sent.append(text)
                if "Chat history" in text:
                    return "reply-"+self.model
                if "implementation plan" in text:
                    return '{"content":"plan-99"}'
                if "Review all changes" in text:
                    return '{"decision":"approve","reason":"ok"}'
                return '{"content":"changed"}'
        yield Agent()

    def chat(self,target=""):
        r.discuss(self.q,self.team,target,"hello",self.bins,10,self.stop,self.client)

    def test_persistence(self):
        r.save(self.q,"A",self.team)
        other=self.project.parent/"two"
        other.mkdir()
        self.assertEqual(r.history(Queue(community.Workspace(other),self.q.db)),{})
        self.assertEqual(r.select(Queue(self.q.ws,self.q.db),"A"),self.team)
        self.chat("Fox")
        self.assertEqual(len(self.sent),1)
        self.assertEqual(r.history(self.q)["messages"][-1]["name"],"Fox")
        r.clear(self.q)
        self.assertFalse(r.history(self.q)["messages"])
        r.select(self.q,"A",True)
        self.assertFalse(r.history(self.q)["groups"])

    def test_roles(self):
        for rows in (self.team[:1],self.team[:2],self.team[::2],
                     self.team+[dict(self.team[1],name="fox ")],self.team*3):
            with self.assertRaises(ValueError):
                r.save(self.q,"bad",rows)

    def test_pinned_goal_is_per_project_and_outlives_chat(self):
        goal="Сверить заголовки"
        r.pin_goal(self.q,goal)
        q=Queue(self.q.ws,self.q.db)
        other=self.project.parent/"other"
        other.mkdir()
        self.assertNotIn("pinned_goal",r.history(Queue(community.Workspace(other),q.db)))
        r.save(q,"New team",self.team)
        for i in range(12):
            self.chat("Fox")
        self.assertEqual(self.sent[-1].count(goal),1)
        self.assertTrue(all(goal not in m["body"] for m in r.history(q)["messages"]))
        r.clear(q)
        self.assertEqual(r.history(q)["pinned_goal"],goal)
        r.unpin_goal(q)
        self.chat("Fox")
        self.assertNotIn(goal,self.sent[-1])

    def test_chat_uses_confirmed_pin_even_if_it_changes(self):
        r.pin_goal(self.q,"Another window")
        for approved in ("","Previously pinned"):
            r.discuss(self.q,self.team,"","hello",self.bins,10,self.stop,self.client,pinned=approved)
            for prompt in self.sent[-len(self.team):]:
                self.assertNotIn("Another window",prompt)
                self.assertEqual("Previously pinned" in prompt,bool(approved))

    def test_goal_boundaries_and_launch(self):
        for text in ("",None,"   ","x"*2001,"a\0b"):
            with self.assertRaisesRegex(ValueError,"INVALID_GOAL"):
                r.pin_goal(self.q,text)
        self.assertNotIn("pinned_goal",r.history(self.q))
        with self.assertRaisesRegex(ValueError,"INVALID_GOAL"):
            r.launch_goal("x"*1998,"y")
        self.assertEqual(r.launch_goal("",""),"")
        self.assertEqual(r.launch_goal(""," task "),"task")
        self.assertEqual(r.launch_goal("pin","pin"),"pin")
        self.assertEqual(r.launch_goal("pin",""),"pin")
        self.assertEqual(r.launch_goal("pin","next"),"pin\n\nnext")
        self.assertEqual(len(r.launch_goal("x"*1997,"y")),2000)

    def test_context_and_limits(self):
        self.chat()
        self.assertIn("reply-gemini-a",self.sent[1])
        self.assertIn("reply-gpt-a",self.sent[2])
        self.left=10
        with self.assertRaisesRegex(ProviderError,"RESERVE_REACHED"):
            self.chat()
        self.stop.set()
        with self.assertRaises(InterruptedError):
            self.chat()
        self.assertEqual(len(self.sent),3)

    def test_run(self):
        (self.project/"x.txt").write_text("unchanged")
        job=self.q.start_many(["x.txt"],"edit",lineup=self.team,rounds=1)
        Run(self.q,job,self.bins,self.client).run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"ready")
        self.assertEqual([x["name"] for x in j["history"]],["Iris","Fox","Owl"])
        self.assertEqual(j["limit"],j["calls"])
        self.assertIn("plan-99",self.sent[1])
        self.assertIn("Preserve API",self.sent[1])
        self.assertCountEqual(self.settings,[(m["provider"],m["model"],m["effort"]) for m in self.team])
        self.assertEqual((self.project/"x.txt").read_text(),"unchanged")

    def test_routes(self):
        team=self.team+[dict(self.team[1],name="Second")]
        result=r.routes(team,["a","b","c"])
        self.assertEqual([m["name"] for m in result["writers"].values()],["Fox","Second","Fox"])

    def test_refuse_substitution(self):
        client=Mock(folder="tmp",session="id")
        client.catalog.return_value={"gemini-a":["high"]}
        client.request.return_value={"configOptions":[]}
        with self.assertRaisesRegex(ProviderError,"MODEL_MISMATCH"):
            Gemini.prepare(client,"gemini-a","high")
        with self.assertRaisesRegex(ProviderError,"MODEL_UNAVAILABLE"):
            Codex.prepare(client,"unknown","low")

    def test_labels(self):
        self.assertEqual(member_label(dict(provider="Codex",model="gpt")),"Codex / gpt")
        self.assertEqual(member_label(dict(name="Fox",provider="Codex",model="gpt",effort="low")),"Fox · Codex / gpt / low")
        self.assertEqual(member_label(dict(name="Owl",provider="Gemini",model="gemini-a-high",effort="high")),"Owl · Gemini / gemini-a-high")
        self.assertEqual(member_label({}),"? / ?")
