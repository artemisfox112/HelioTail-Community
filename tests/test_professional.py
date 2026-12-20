from pathlib import Path
import tempfile
import hashlib
import unittest
import json
from unittest.mock import Mock,patch
import sys
import shutil
import os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community as c
import pro_tools as pro

class Collaboration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.owner=Mock()
        self.owner.review.return_value=True
        self.a=self.client("develop")
        self.b=self.client("edit")
        self.r=self.client("read")

    def client(self,profile,**kw):
        s=c.Local(self.root,profile,self.owner,**kw)
        self.addCleanup(s.close)
        return s

    def call(self,service,name,**kw):
        return json.loads(service.call(name,kw)[0]["text"])

    def test_roundtrip(self):
        post=self.call(self.a,"agent_post",kind="task",sender="A",recipient="B",message="prepare preview")
        self.assertFalse(self.call(self.r,"agent_inbox",recipient="C")["messages"])
        task=self.call(self.b,"agent_inbox",recipient="B")["messages"][0]
        self.assertEqual(task["id"],post["thread"])
        self.call(self.b,"agent_post",kind="status",sender="B",state="working",message="rendering",thread=task["thread"])
        (self.root/"out.blend").write_bytes(b"demo")
        self.call(self.b,"agent_post",kind="artifact",sender="B",state="done",artifact="out.blend",message="ready",thread=task["thread"])
        first=self.call(self.r,"agent_inbox",limit=1,thread=post["thread"])
        self.assertEqual(first["messages"][0]["file"]["sha256"],hashlib.sha256(b"demo").hexdigest())
        second=self.call(self.r,"agent_inbox",before=first["next_before"])
        self.assertEqual([x["kind"] for x in second["messages"]],["status","task"])
        (self.root/"out.blend").unlink()
        self.assertFalse(self.call(self.r,"agent_inbox",kind="artifact")["messages"][0]["file"]["available"])

    def test_scope_and_denial(self):
        for name in ("agent_post","media_preview","transfer_file","media_software"):
            self.assertNotIn(name,self.r.tools)
        self.owner.review.return_value=False
        with self.assertRaisesRegex(ValueError,"OWNER_DENIED"):
            self.call(self.a,"agent_post",kind="task",sender="a",message="x")
        self.assertFalse((self.root/pro.BOX).exists())
        self.owner.review.return_value=True
        with self.assertRaises(ValueError):
            self.call(self.a,"agent_post",kind="artifact",sender="a",message="x",artifact="../outside")
        self.assertNotIn("transfer_file",self.b.tools)
        self.assertNotIn("media_preview",self.b.tools)

    def test_invalid_messages(self):
        directory=self.root/pro.BOX
        directory.mkdir()
        for i,b in enumerate((b"null",b"[]" ,b"{}",b"a"*26000,b"invalid")):
            (directory/(f"{i:020d}-"+"0"*32+".json")).write_bytes(b)
        res=self.call(self.r,"agent_inbox")
        self.assertEqual((res["messages"],res["skipped"]),([],5))

    def test_copy_and_resume(self):
        data=os.urandom(4194304+4)
        (self.root/"one.bin").write_bytes(data)
        def interrupt(*args):raise InterruptedError()
        with self.assertRaises(InterruptedError):
            pro.local_copy(self.a.ws,"one.bin","two.bin",progress=interrupt)
        self.assertFalse((self.root/"two.bin").exists())
        with self.assertRaisesRegex(ValueError,"USE_RESUME"):
            self.call(self.a,"transfer_file",source="one.bin",destination="two.bin")
        result=self.call(self.a,"transfer_file",source="one.bin",destination="two.bin",resume=True)
        self.assertEqual(result["resumed_bytes"],4194304)
        self.assertEqual((self.root/"two.bin").read_bytes(),data)
        with self.assertRaises(ValueError):self.call(self.a,"transfer_file",source="one.bin",destination="two.bin")
        with self.assertRaises(ValueError):self.call(self.a,"transfer_file",source="one.bin",destination="../bad")

    def test_asset_search(self):
        d=self.root/"scene"/"assets"
        d.mkdir(parents=True)
        (d/"Ship.blend").write_bytes(b"")
        (d/".git").write_text("gitdir: ../outside")
        items=self.call(self.r,"workspace_scan")["matches"]
        self.assertEqual(set(i["kind"] for i in items),{"asset","folder","gitfile"})
        self.assertEqual(self.call(self.r,"workspace_scan",query="ship")["matches"][0]["path"],"scene/assets/Ship.blend")
        self.assertTrue(self.call(self.r,"workspace_scan",limit=1)["partial"])
        with self.assertRaises(ValueError):self.call(self.r,"workspace_scan",path="../")
        s=self.client("edit",group=True)
        self.assertEqual(self.call(s,"project_find",assets="ship")["projects"],["scene"])
        self.assertEqual(self.call(s,"project_find",assets="missing")["projects"],[])
        self.call(s,"agent_post",project="scene",kind="question",sender="a",message="progress?")
        self.assertFalse(self.call(self.r,"agent_inbox")["messages"])
        self.assertEqual(len(self.call(s,"agent_inbox",project="scene")["messages"]),1)

    def test_diagnostics(self):
        self.call(self.a,"system_info")
        for event in [("command","failed:2"),("agent_post","OWNER_DENIED"),("workspace_scan","BAD_CALL"),("controller","MONITOR_ERROR")]:
            self.a.execution.audit(*event)
        d=self.call(self.a,"system_info",diagnostics=True)["diagnostics"]["recent_events"]
        for key in ("program_nonzero","owner_denied","tool_rejected","internal_error"):
            self.assertGreaterEqual(d[key],1)
    def test_preview_limits(self):
        (self.root/"a.mp4").write_bytes(b"")
        with patch.object(pro,"decoder_path",return_value=None):
            with self.assertRaisesRegex(ValueError,"FFMPEG_NOT_CONFIGURED"):
                self.call(self.a,"media_preview",source="a.mp4",destination="out.jpg",times_ms=[0])
        for dest,times in [("../out.jpg",[0]),("out.cmd",[1]),("out.jpg",[]),("out.jpg",[-1]),("out.jpg",[1]*13)]:
            with self.assertRaises(ValueError):
                self.call(self.a,"media_preview",source="a.mp4",destination=dest,times_ms=times)
