"""Portable display projections from synthetic job receipts."""
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root),str(root/"engine")]


class MonitorTests(unittest.TestCase):
    def setUp(self):
        if sys.platform!="win32":
            self.enterContext(patch.dict(sys.modules,credential_vault=SimpleNamespace(BASE=root),
                                         team_container=SimpleNamespace(container=None,launch=None)))
        import team_monitor
        self.m=team_monitor
        self.tr=lambda ru,en:en
        self.job=dict(job="one",runner="active",paths=["b.py","a.py"],state="writer",
                      assignments={"a.py":"Gemini","b.py":"Codex"},quotas={"Codex":{"5h":[34,209],"week":[88,400]}},
                      history=[dict(provider="Codex",role="writer",path="b.py",started=80,version=0,round=1)],
                      partial={},crew={},round=1,version=0,reviewer="Claude Desktop",active=["b.py","a.py"])
        self.samples=[dict(role="writer",path="b.py",provider="Codex",mib=141,cpu=0)]

    def rows(self):
        return self.m.rows(self.job,self.samples,self.tr,100)

    def test_idle_and_local(self):
        for j in ({},{"local":True,"assignments":{"p":"Codex"}},{"state":"ready","path":"a"}):
            self.assertEqual(self.m.rows(j,[],self.tr,100),[])

    def test_load_is_bound_to_step_and_order_is_stable(self):
        b,a,review=self.rows()
        self.assertEqual(b["key"],("writer","b.py"))
        self.assertEqual(b["values"][3:],("Working","34%","0%","141"))
        self.assertIn("20 s",b["details"])
        self.assertEqual(a["values"][-2:],("—","—"))
        self.assertEqual(review["values"][-3:],("—","—","—"))
        self.assertEqual(review["key"],("reviewer",""))

    def test_remaining_quota_expires_and_is_never_an_estimate(self):
        for windows in ({},{"x":[33,100]},{"x":[21,200],"y":[45,88]},{"x":[float("nan"),200]}):
            self.assertEqual(self.m.quota(windows,100),"—")
        self.assertEqual(self.m.quota({"5h":[0,200]},100),"0%")

    def test_handoff_during_a_fragment_keeps_actual_worker(self):
        self.job["assignments"]["b.py"]="Gemini"
        b=self.rows()[0]
        self.assertEqual(b["values"][0],"Codex")
        self.assertIn("Next Gemini",b["details"])
        self.job["history"][0]["finished"]=97
        next_row=self.rows()[0]
        self.assertEqual(next_row["values"][0],"Gemini")
        self.assertEqual(next_row["values"][-1],"—")

    def test_completed_and_paused_do_not_show_stale_live_measurements(self):
        self.job.update(state="paused",partial={"a.py":"new"})
        b,a,_=self.rows()
        self.assertEqual(b["values"][3],"Paused")
        self.assertEqual(a["values"][3],"Done")
        self.assertFalse(any(row["busy"] for row in self.rows()))
        self.assertTrue(all(row["values"][-1]=="—" for row in self.rows()))

    def test_repair_and_switch_history_survives_summary_without_prompt_data(self):
        from team_backlog import summary
        self.job.update(goal="scope",calls=1,metrics={"sample":True},
                        failovers=[dict(role="writer",path="b.py",source="Codex",target="Gemini",round=1,
                                        at=200,reason="OWNER_SWITCH",text="private")],
                        handoffs=[dict(provider="Claude",paths=["b.py"],sources={"b.py":"Gemini"},
                                       at=300,reason="revise",round=2,notes="private")])
        lines=self.m.transfers(self.job,self.tr)
        self.assertIn("Gemini → Claude Code",lines[0])
        self.assertIn("your choice",lines[1])
        archived=summary(self.job,archived=True)
        self.assertEqual(lines,self.m.transfers(archived,self.tr))
        self.assertNotIn("private",repr(archived))


if __name__=="__main__":
    unittest.main()
