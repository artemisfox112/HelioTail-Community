import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

HOME=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME))
import community as c
from configure import configuration
from controls import words
from PIL import Image


class Project(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.file=self.root/"hello.txt"
        self.file.write_text("Test Привет",encoding="utf-8")
        self.owner=Mock()
        self.owner.review.return_value=False
        self.owner.active.return_value=False
        self.s=c.Local(self.root,"read",self.owner)
        self.addCleanup(self.s.close)

    def use(self,p):
        self.s.tools=c.catalog(p)

    def call(self,n,**kw):
        return json.loads(self.s.call(n,kw)[0]["text"])

    def test_catalog(self):
        for p,n in [("read",27),("edit",38),("develop",55),("desktop",6)]:
            self.assertEqual(len(c.catalog(p)),n)
        self.assertFalse(c.READ & c.REVIEW)
        self.assertFalse(set(c.catalog("desktop")) & set(c.catalog("develop")))

    def test_read(self):
        self.assertEqual(self.call("read_file",path="hello.txt")["text"],"Test Привет")
        self.owner.review.assert_not_called()

    def test_escape(self):
        for p in ["../other","C:/data",".env",".git/config","hello.txt:stream","./hello.txt","a/../secret"]:
            with self.subTest(p=p),self.assertRaises(ValueError):
                self.call("read_file",path=p)

    def test_hardlink(self):
        os.link(self.file,self.root/"second")
        with self.assertRaises(ValueError):
            self.call("read_file",path="second")

    def test_read_profile_never_writes(self):
        with self.assertRaisesRegex(ValueError,"TOOL_UNAVAILABLE"):
            self.call("create_file",path="new",text="x")
        self.assertFalse((self.root/"new").exists())
        self.owner.review.assert_not_called()

    def test_denial(self):
        self.use("edit")
        with self.assertRaisesRegex(ValueError,"OWNER_DENIED"):
            self.call("create_file",path="new",text="x")
        self.assertFalse((self.root/"new").exists())

    def test_revision(self):
        self.use("edit")
        self.owner.review.return_value=True
        rev=self.call("read_file",path="hello.txt")["sha256"]
        args=dict(path="hello.txt",sha256=rev,old="Test",new="Hello")
        self.call("edit_file",**args)
        self.assertEqual(self.file.read_text(encoding="utf-8"),"Hello Привет")
        with self.assertRaisesRegex(ValueError,"STALE_REVISION"):
            self.call("edit_file",**args)
        self.assertEqual(self.owner.review.call_count,2)

    def test_no_terminal_in_edit(self):
        self.use("edit")
        with self.assertRaises(ValueError):
            self.call("start_process",shell="cmd",command="echo test")

    def test_command_denied(self):
        self.use("develop")
        with self.assertRaisesRegex(ValueError,"OWNER_DENIED"):
            self.call("start_process",shell="cmd",command="echo test")
        self.assertFalse(self.s.ws.sessions)

    def test_process(self):
        self.use("develop")
        self.owner.review.return_value=True
        r=self.call("start_process",shell="cmd",command="echo community",wait_ms=1500)
        self.assertIn("community",r["output"])
        self.assertEqual(r["exit_code"],0)
        self.assertEqual(len(self.call("list_processes")["sessions"]),1)

    def test_image(self):
        Image.new("RGB",(32,32),"teal").save(self.root/"image.png")
        result=self.s.call("read_image",dict(path="image.png"))
        self.assertEqual(result[1]["type"],"image")

    def test_source(self):
        (self.root/"example.py").write_text("raise Exception()",encoding="utf-8")
        self.assertTrue(self.call("check_source",path="example.py"))

    def test_screen_denied(self):
        self.use("desktop")
        with self.assertRaisesRegex(ValueError,"OWNER_DENIED"):
            self.call("desktop_request",reason="Test")
        with self.assertRaisesRegex(ValueError,"CONTROL_REQUIRED"):
            self.call("desktop_screenshot",control="0"*32)

    def test_revoked(self):
        self.use("desktop")
        self.owner.review.return_value=True
        with patch.object(self.s.ws.desktop,"grant_desktop") as grant:
            r=self.call("desktop_request",reason="Test")
            grant.assert_called_once()
            self.assertEqual(len(r["control"]),32)
            with self.assertRaisesRegex(ValueError,"CONTROL_REQUIRED"):
                self.call("desktop_screenshot",control=r["control"])

    def test_locales(self):
        self.assertEqual(words("ru").keys(),words("en").keys())
        self.assertNotEqual(words("ru")["allow"],words("en")["allow"])
        with self.assertRaises(ValueError):
            words("../en")

    def test_configuration(self):
        for p in ["read","edit","develop","desktop"]:
            obj=configuration(self.root,p,"en")["mcpServers"]["localcommander-"+p]
            self.assertTrue(Path(obj["command"]).is_file())
            self.assertIn(str(self.root),obj["args"])
        for bad in [HOME,HOME.parent,Path("."),Path(self.root.anchor)]:
            with self.assertRaises(ValueError):
                configuration(bad,"read","en")

    def test_protocol(self):
        incoming=[dict(id=1,method="tools/list"),
                  dict(id=2,method="initialize",params=dict(protocolVersion="2025-11-25")),
                  dict(method="notifications/initialized"),
                  dict(id=3,method="tools/list"),
                  dict(id=4,method="tools/call",params=dict(name="read_file",arguments=dict(path="hello.txt")))]
        data=b"bad\n"+b"".join((json.dumps(dict(msg,jsonrpc="2.0"))+"\n").encode() for msg in incoming)
        out=io.BytesIO()
        c.serve(self.s,io.BytesIO(data),out)
        replies=list(map(json.loads,out.getvalue().splitlines()))
        self.assertEqual(len(replies),5)
        self.assertEqual(replies[0]["error"]["code"],-32700)
        self.assertEqual(replies[1]["error"]["code"],-32002)
        self.assertEqual(len(replies[3]["result"]["tools"]),27)
        self.assertIn("Привет",replies[4]["result"]["content"][0]["text"])

    def test_notifications_cannot_call(self):
        self.use("develop")
        self.s.phase="ready"
        r=self.s.rpc(dict(jsonrpc="2.0",method="tools/call",params={"name":"start_process"}))
        self.assertIsNone(r)
        self.owner.review.assert_not_called()

    def test_oversized(self):
        out=io.BytesIO()
        c.serve(self.s,io.BytesIO(b"x"*(c.LIMIT+1)),out)
        self.assertEqual(out.getvalue(),b"")


if __name__=="__main__":
    unittest.main()
