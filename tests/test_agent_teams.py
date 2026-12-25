"""Only synthetic local jobs. No vendor clients, credentials or network."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import community as c
import agent_teams as at


class AgentTeams(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name).resolve()
        self.root=base/"project"
        self.root.mkdir()
        self.file=self.root/"sample.json"
        self.file.write_bytes(b'{"n":0}')
        change=patch.object(at,"BASE",base/"state")
        change.start()
        self.addCleanup(change.stop)
        self.w=self.client("writer")
        self.r=self.client("reviewer")
        self.q=self.w.team_queue

    def client(self,role):
        client=c.Local(self.root,"read",team_role=role)
        self.addCleanup(client.close)
        client.phase="ready"
        return client

    def call(self,client,action,claim=None,**kw):
        if claim:
            kw.update(job=claim["job"],lease=claim["lease"])
        args=dict(action=action,**kw)
        return json.loads(client.call("delegate_task",args)[0]["text"])

    def start(self,limit=4):
        return self.q.start(self.file.name,"Set n to one",limit)

    def test_roundtrip(self):
        job=self.start()
        self.assertFalse(self.call(self.r,"claim")["available"])
        task=self.call(self.w,"claim")
        self.call(self.w,"progress",task,percent=60)
        self.assertEqual(self.call(self.r,"status")["percent"],60)
        self.call(self.w,"draft",task,text='{"n":2}')
        review=self.call(self.r,"claim")
        self.call(self.r,"revise",review,text="wrong number")
        task=self.call(self.w,"claim")
        self.assertEqual(task["feedback"],"wrong number")
        self.call(self.w,"draft",task,text='{"n":1}')
        review=self.call(self.r,"claim")
        self.call(self.r,"approve",review,text="ok")
        self.assertEqual(self.file.read_bytes(),b'{"n":0}')
        with self.assertRaises(ValueError):
            self.q.apply(job,"different")
        self.q.apply(job,review["draft"])
        self.assertEqual(self.file.read_bytes(),b'{"n":1}')
        self.assertFalse(self.q.snapshot())

    def test_invalid_then_limit(self):
        self.start(2)
        for i in range(2):
            claim=self.call(self.w,"claim")
            if i:
                self.assertEqual(claim["feedback"],"INVALID_SYNTAX")
            self.call(self.w,"draft",claim,text="{")
        self.assertEqual(self.call(self.w,"claim")["state"],"limit")

    def test_late_reply(self):
        job=self.start()
        task=self.call(self.w,"claim")
        self.q.stop(job)
        self.start()
        with self.assertRaises(ValueError):
            self.call(self.w,"draft",task,text="{}")
        self.assertEqual(self.q.snapshot()["calls"],0)

    def test_parallel(self):
        self.start()
        with ThreadPoolExecutor(4) as pool:
            rows=list(pool.map(lambda _:self.call(self.w,"claim"),range(4)))
        self.assertEqual(sum(r["available"] for r in rows),1)

    def test_restart_expiry(self):
        self.start()
        task=self.call(self.w,"claim")
        new=self.client("writer")
        self.assertFalse(self.call(new,"claim")["available"])
        with patch.object(at.time,"time",return_value=self.q.snapshot()["expires"]+1):
            replacement=self.call(new,"claim")
        self.assertNotEqual(task["lease"],replacement["lease"])
        with self.assertRaises(ValueError):
            self.call(self.w,"progress",task,percent=99)
        self.call(new,"draft",replacement,text="{}")
        self.assertEqual(self.call(self.client("reviewer"),"claim")["draft"],"{}")

    def test_external_change(self):
        job=self.start()
        self.call(self.w,"draft",self.call(self.w,"claim"),text="{}")
        self.call(self.r,"approve",self.call(self.r,"claim"),text="ok")
        self.file.write_bytes(b"new")
        with self.assertRaisesRegex(ValueError,"STALE"):
            self.q.apply(job,"{}")
        self.assertEqual(self.file.read_bytes(),b"new")

    def test_scope_and_roles(self):
        for opts in (dict(group=True),dict(compact=True)):
            with self.assertRaises(ValueError):
                c.Local(self.root,"read",team_role="writer",**opts)
        self.assertEqual(set(self.w.tools),{"delegate_task"})
        self.assertNotIn("delegate_task",c.catalog("full"))
        with self.assertRaises(ValueError):
            self.q.start("../sample.json","bad")
        self.start()
        task=self.call(self.w,"claim")
        with self.assertRaises(ValueError):
            self.call(self.w,"approve",task,text="bad")
        with self.assertRaises(ValueError):
            self.call(self.r,"approve",task,text="bad")
        with self.assertRaises(ValueError):
            self.call(self.w,"claim",role="reviewer")
        other=self.root/"other"
        other.mkdir()
        self.assertFalse(at.Queue(c.Workspace(other)).snapshot())

    def test_expired(self):
        self.start()
        with patch.object(at.time,"time",return_value=self.q.snapshot()["deadline"]+1):
            self.assertEqual(self.call(self.w,"claim")["state"],"expired")

    def test_real_stdio(self):
        env=dict(os.environ,LOCALAPPDATA=str(self.root.parent))
        data=[dict(jsonrpc="2.0",method="initialize",params={"protocolVersion":"2025-03-26"},id=1),
              dict(jsonrpc="2.0",method="notifications/initialized"),
              dict(jsonrpc="2.0",method="tools/list",id=2),
              dict(jsonrpc="2.0",method="tools/call",id=3,
                   params=dict(name="delegate_task",arguments={"action":"claim"}))]
        for role in at.ROLES:
            out=subprocess.run([sys.executable,"-I","-B",str(ROOT/"community.py"),"--root",str(self.root),
                    "--team-role",role],input="".join(json.dumps(m)+"\n" for m in data),
                    timeout=20,env=env,check=True,capture_output=True,text=True)
            _,listing,status=map(json.loads,out.stdout.splitlines())
            self.assertEqual([x["name"] for x in listing["result"]["tools"]],["delegate_task"])
            self.assertIn("idle",status["result"]["content"][0]["text"])

    def test_syntax(self):
        for name,text in (("x.py","return 2"),("x.json","NaN"),("x.txt"," ")):
            with self.assertRaises(ValueError):
                at.validate_draft(name,text)
        at.validate_draft("x.py","raise Exception('validation never executes')")

    def test_dedup(self):
        self.start()
        with self.assertRaisesRegex(ValueError,"CLEAR_PREVIOUS_JOB"):
            self.start()
        task=self.call(self.w,"claim")
        self.call(self.w,"draft",task,text='{}')
        with self.assertRaisesRegex(ValueError,"STALE_LEASE"):
            self.call(self.w,"draft",task,text='{}')
        self.assertEqual(self.call(self.w,"status")["calls"],1)

    def test_root_replaced(self):
        self.start()
        self.root.rename(self.root.with_name("old"))
        self.root.mkdir()
        self.file.write_bytes(b'{"n":0}')
        with self.assertRaisesRegex(ValueError,"ROOT_CHANGED"):
            self.call(self.w,"claim")
        self.assertEqual(self.call(self.client("writer"),"status")["state"],"idle")

    def test_no_remote_dispatch(self):
        self.w.ws.perform("agent_post",dict(sender="Example",kind="task",
                                            recipient="writer",message="test only"))
        self.assertEqual(self.call(self.w,"claim")["state"],"idle")
