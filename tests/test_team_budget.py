"""No external calls. Use the actual coordinator, journal and isolated workspaces."""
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
import team_budget as b
import team_budget_view as view
import team_checkpoint as cp
import team_local
import team_room
from team_clients import ProviderError


class Budget(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name).resolve()
        self.root=home/"one"
        self.root.mkdir()
        (home/"two").mkdir()
        self.q,self.other=[agent_teams.Queue(community.Workspace(home/p),home/"data.sqlite") for p in ("one","two")]
        self.files={"one.py":"x=1\n","two.py":"y=1\n"}
        for path,text in self.files.items():
            (self.root/path).write_bytes(text.encode())
        self.asked=[]
        self.remaining=90
        self.options=dict(writer="Split",reviewer="Codex",parallel=2)

    @contextmanager
    def connect(self,p,binary,stop):
        owner=self
        class Agent:
            model=p
            usage={"totalTokens":12000}
            def prepare(self):pass
            def limits(self):
                return {k:[owner.remaining,time.time()+900] for k in ("week","5h")}
            def ask(self,text):
                if "Propose a concise implementation plan" in text:
                    return json.dumps(dict(content="plan"))
                data=json.loads(text.rsplit("\n",1)[1])
                owner.asked.append(p)
                if "drafts" in data:
                    return '{"edits":[]}'
                if "files" in data:
                    return '{"decision":"approve","reason":"ok"}'
                return json.dumps(dict(content=data["original"].replace("=1","=2")))
        yield Agent()

    def runner(self):
        return team_auto.Run(self.q,self.q.snapshot()["job"],{"Codex":True,"Gemini":True},self.connect)

    def test_settings_and_roles(self):
        b.store(self.q,dict(mode="speed",floors={"Gemini":44}))
        self.assertEqual(b.profile(self.other),b.policy())
        self.assertEqual(b.profile(self.q)["floors"]["Gemini"],44)
        for data in ({"mode":"bad"},{"floors":{"Gemini":101}},{"cap":True},{"alerts":{"other":10}}):
            with self.assertRaises(ValueError):
                b.store(self.q,data)
        sources=dict(self.files,**{"third.py":"z=1"})
        for mode,workers in zip(b.MODES,(2,2,1,3)):
            route=b.select(sources,"edit",self.options,dict(mode=mode))
            self.assertEqual(route["parallel"],workers)
            self.assertEqual(bool(route["integrator"]),mode in ("auto","speed"))
        team=[team_room.member("Wolf","writer","Codex","🐺"),
              team_room.member("Owl","reviewer","Gemini","🦉")]
        route=b.select(self.files,"миграция",dict(self.options,lineup=team),dict(mode="speed"))
        self.assertFalse(route["crew"]["architect"])
        self.assertEqual(route["crew"]["reviewer"]["name"],"Owl")
        self.assertEqual(set(route["assignments"].values()),{"Codex"})

    def test_architect_integrator_and_median(self):
        for i in range(4):
            goal="Refactor modules"
            job=self.q.start_many(list(self.files),goal,**self.options,resources={"mode":"auto"})
            plan=self.q.snapshot()
            self.assertEqual(plan["forecast"]["samples"],i)
            self.assertEqual(plan["forecast"]["calls"],plan["limit"])
            self.runner().run()
            j=self.q.snapshot()
            self.assertEqual(j["state"],"ready",j["stage"])
            self.assertEqual([x["role"] for x in j["history"]],
                             ["architect","writer","writer","integrator","reviewer"])
            if i==0:
                high=j["forecast"]["high"]
            if i==3:
                self.assertLess(j["forecast"]["high"],high)
            self.q.stop(job)

    def test_shared_provider_reservation_and_cleanup(self):
        windows={k:[11,time.time()+600] for k in ("week","5h")}
        with b.slot(self.q,"Codex",windows,10):
            with b.slot(self.other,"Gemini",windows,10):
                with self.assertRaisesRegex(ProviderError,"QUOTA_BUSY"):
                    with b.slot(self.other,"Codex",windows,5):
                        self.fail()
        with self.assertRaises(InterruptedError):
            with b.slot(self.q,"Codex",windows,10):
                raise InterruptedError()
        with self.other.transaction(shared=True) as db:
            db["Codex"]={"crashed":[time.time()-1,99]}
        with b.slot(self.other,"Codex",windows,10):
            pass

    def test_parallel_cap_and_explicit_raise(self):
        self.q.start_many(list(self.files),"edit",**self.options,resources=dict(mode="auto",cap=35000))
        self.runner().run()
        j=self.q.snapshot()
        self.assertEqual((j["state"],j["stage"],j["calls"]),("paused","TOKEN_BUDGET",1))
        self.assertEqual(len(j["partial"]),1)
        with self.assertRaises(ValueError):
            cp.resume(self.runner(),j,raised_cap=100)
        cp.resume(self.runner(),j,raised_cap=200000).run()
        final=self.q.snapshot()
        self.assertEqual(final["state"],"ready",final["stage"])
        self.assertEqual(len(self.asked),4)
        self.assertEqual(final["resources"]["cap"],200000)

    def test_provider_floor_and_warning(self):
        self.remaining=30
        self.q.start_many(list(self.files),"edit",**self.options,
                          resources=dict(floors={"Gemini":30},alerts={"Gemini":40}))
        self.runner().run()
        j=self.q.snapshot()
        self.assertEqual(j["stage"],"RESERVE_REACHED")
        self.assertEqual(self.asked,[])
        self.assertEqual(view.warnings(j,lambda ru,en:en),"Low quota · Gemini")
        self.remaining=80
        cp.resume(self.runner(),j).run()
        self.assertEqual(self.q.snapshot()["state"],"ready")
        self.assertFalse(view.warnings(self.q.snapshot(),lambda ru,en:en))

    def test_local_no_cli_and_atomic_apply(self):
        job=self.q.start_many(list(self.files),'Заменить точно ["=1","=3"]')
        team_auto.Run(self.q,job,{}).run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"ready",j["stage"])
        self.assertEqual((j["forecast"]["high"],j["calls"]),(0,0))
        self.assertEqual((self.root/"one.py").read_text(),"x=1\n")
        self.q.apply(job,j["drafts"])
        self.assertEqual((self.root/"one.py").read_text(),"x=3\n")
        with self.assertRaisesRegex(ValueError,"BAD_LOCAL_OPERATION"):
            self.q.start_many(list(self.files),'Replace exactly ["x","z"]')
        self.assertFalse(self.q.snapshot())

    def test_split_balances_parts_and_keeps_override(self):
        sources={"a.py":"x"*15000,"b.py":"x","c.py":"x"}
        config=dict(self.options,overrides={"a.py":"Gemini"})
        selected=b.select(sources,"edit",config,dict(mode="auto"))
        self.assertEqual(list(selected["assignments"].values()),["Gemini","Codex","Codex"])

    def test_local_formats(self):
        op=team_local.transform
        self.assertEqual(op('CSS value ["color","red","teal"]',{"a.css":"a{color:red}"}),{"a.css":"a{color:teal}"})
        self.assertEqual(op('Переименовать ["x","y"]',{"a.py":"xx=x"}),{"a.py":"xx=y"})
        self.assertEqual(op('JSON поле ["x",true]',{"a.json":'{"x":1}\r\n'}),{"a.json":'{"x": true}\r\n'})
        for goal in ['JSON field ["x",true]','Replace exactly ["x","y"]','CSS value []']:
            with self.assertRaises(ValueError):
                op(goal,{"a.json":'{"x":1,"x":2}'})

    def test_live_labels(self):
        from team_usage import forecast_label
        self.assertEqual(forecast_label(dict(low=3000,high=20000),"ru"),"Прогноз на первый раунд · 3 000–20 000 токенов")
        self.assertEqual(forecast_label(dict(low=1,high=1000),"en"),"First round estimate · 1–1 000 tokens")
        self.assertEqual(forecast_label(dict(low=1,high=False),"en"),"")
