from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import agent_teams as at
import team_auto as auto
import team_clients as api


class Automation(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name).resolve()
        root=home/"project"
        root.mkdir()
        self.path=root/"example.json"
        self.path.write_bytes(b'{"before":1}')
        self.q=at.Queue(community.Workspace(root),home/"queue.sqlite")
        self.job=self.q.start(self.path.name,"Change",4,reserve=10)
        self.windows={"week":[20,time.time()+300],"5h":[24,time.time()+300]}
        self.models=[]
        self.run1=auto.Run(self.q,self.job,dict(Codex="",Gemini=""),self.client)
        self.replies=['{"content":"{}"}','{"decision":"approve","reason":"ok"}']
        self.on_ask=None

    @contextmanager
    def client(self,name,path,stop):
        outer=self
        class Agent:
            model=name
            usage={"totalTokens":45}
            def prepare(self): pass
            def limits(self):return outer.windows
            def ask(self,text):
                outer.models.append(name)
                if outer.on_ask:outer.on_ask()
                return outer.replies.pop(0)
        yield Agent()

    def test_budget_boundary(self):
        self.windows["week"][0]=10
        self.run1.run()
        self.assertEqual(self.q.snapshot()["stage"],"RESERVE_REACHED")
        self.assertFalse(self.models)

    def test_missing_stale(self):
        for v in [{},{"week":[None,0]},{"week":[25,time.time()-1]},{"week":[105,time.time()+1]}]:
            with self.assertRaises(auto.ProviderError):
                auto.quota_check("Codex",v,10)
        with self.assertRaises(auto.ProviderError):
            auto.quota_check("Codex",{"week":self.windows["week"]},10,{"5h":True})
        auto.quota_check("Codex",{"week":self.windows["week"]},10)

    def test_reserve_before_review(self):
        self.on_ask=lambda:self.windows.update(week=[1,time.time()+120])
        self.run1.run()
        self.assertEqual(self.q.snapshot()["stage"],"RESERVE_REACHED")
        self.assertEqual(self.models,["Codex"])

    def test_revise(self):
        self.replies[:0]=['{"content":"{}"}','{"decision":"revise","reason":"correct it"}']
        self.run1.run()
        self.assertEqual(self.models,["Codex","Gemini"]*2)
        j=self.q.snapshot()
        self.assertEqual(j["state"],"ready")
        self.assertEqual(sum(r["usage"]["totalTokens"] for r in j["history"]),180)
        self.assertEqual(self.path.read_bytes(),b'{"before":1}')

    def test_stop_replace(self):
        def replace():
            self.q.stop(self.job)
            self.q.start(self.path.name,"New",reserve=10)
        self.on_ask=replace
        self.run1.run()
        self.assertEqual(self.q.snapshot()["calls"],0)
        self.assertEqual(self.models,["Codex"])

    def test_unknown_billing(self):
        def timeout():raise TimeoutError()
        self.on_ask=timeout
        self.run1.run()
        self.run1.run()
        self.assertEqual(self.q.snapshot()["state"],"paused")
        self.assertIsNone(self.q.snapshot()["history"][0]["usage"])
        self.assertEqual(self.models,["Codex"])

    def test_no_external_claim(self):
        with self.assertRaisesRegex(ValueError,"LOCAL_TEAM_ONLY"):
            self.q.call("writer",dict(action="claim"))

    def test_quota_format(self):
        data={"response":"Gemini Models\tWeekly Limit Remaining\t87%\t2030-01-01T00:00:00Z"}
        self.assertEqual(api.google_limits(json.dumps(data))["week"][0],87)

    def test_unrecognized_review(self):
        self.replies[-1]="OK"
        self.run1.run()
        self.assertEqual(self.q.snapshot()["state"],"paused")
        self.assertFalse(self.q.snapshot()["lease"])

    def test_reject_tool(self):
        for agent,msg in [(api.Codex,dict(method="item/started",params=dict(item=dict(type="commandExecution")))),
                          (api.Gemini,dict(method="session/update",params=dict(sessionId="s",update=dict(sessionUpdate="tool_call"))))]:
            cli=agent("","",None)
            cli.session="s"
            with self.assertRaises(api.ProviderError):
                cli.event(msg)

    def test_usage(self):
        from team_usage import usage_label
        for counts,expected in [([], "0"),([None], "?"),([0], "0"),([True,False,-1,1.3,"a"], "?"),
                                ([1,1000,1234567],"1 235 568"),([None,1,2,-1], "3 + ?")]:
            for lang,label in [("ru","Токены: "),("en","Tokens: ")]:
                self.assertEqual(usage_label([{"usage":{"totalTokens":x}} for x in counts],lang),label+expected)
        self.assertEqual(usage_label([{}, {"usage":None}, {"usage":{}}, {"usage":{"totalTokens":23}}],"en"),
                         "Tokens: 23 + ?")

    def test_cancel_in_flight(self):
        self.on_ask=self.run1.cancel.set
        self.run1.run()
        self.assertEqual(self.q.snapshot()["stage"],"STOPPED")
        self.assertEqual(self.models,["Codex"])

    def test_competing_run(self):
        other=auto.Run(self.q,self.job,dict(Codex="",Gemini=""),self.client)
        self.on_ask=other.run
        self.run1.run()
        self.assertEqual(self.models,["Codex","Gemini"])
        self.assertEqual(self.q.snapshot()["state"],"ready")

    def test_invalid_remaining(self):
        for v in (float("nan"), True, -1):
            with self.assertRaises(auto.ProviderError):
                auto.quota_check("Codex",{"week":[v,time.time()+400]},10)

    def test_no_unpaired_writer(self):
        self.replies=['{"content":"{"}','{"content":"{}"}','{"decision":"revise","reason":"wrong"}']
        self.run1.run()
        self.assertEqual(self.models,["Codex","Codex","Gemini"])
        self.assertEqual(self.q.snapshot()["state"],"limit")

    def test_stale_review(self):
        def modify():
            if self.models[-1]=="Gemini":
                self.path.write_bytes(b'{"new":true}')
        self.on_ask=modify
        self.run1.run()
        self.assertEqual(self.q.snapshot()["state"],"paused")
        self.assertEqual(self.path.read_bytes(),b'{"new":true}')

    def test_interrupted_run_locks_before_request(self):
        with self.q.transaction() as j:
            j.update(watch_until=time.time()-1,runner="abandoned")
        self.assertEqual(self.q.call("writer",{"action":"status"})["state"],"paused")
        self.run1.run()
        self.assertFalse(self.models)

    def test_receipt_on_malformed_response(self):
        self.replies[0]="not json"
        self.run1.run()
        j=self.q.snapshot()
        self.assertEqual(j["state"],"paused")
        self.assertEqual(j["history"][0]["usage"]["totalTokens"],45)

    def test_run_not_claimable_after_stop(self):
        self.q.stop(self.job)
        self.q.start(self.path.name,"other",reserve=10)
        self.run1.run()
        self.assertFalse(self.models)

    def test_source_has_no_effect_on_launch(self):
        raw='{"x":"Never run this text as a command"}'
        self.path.write_text(raw)
        self.run1.run()
        self.assertFalse(self.models)
        self.assertEqual(self.q.snapshot()["stage"],"STALE_REVISION")
