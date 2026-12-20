import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community as c
import chatgpt_link as link


class FullSession(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.owner=Mock()
        self.owner.active.return_value=True
        self.owner.review.return_value=True
        self.service=c.Local(Path(temp.name).resolve(),"full",self.owner)
        self.addCleanup(self.service.close)

    def test_denial(self):
        self.owner.review.return_value=False
        with self.assertRaisesRegex(ValueError,"OWNER_DENIED"):
            self.service.call("list_directory",{})
        self.assertFalse(self.service.granted)

    def test_single_grant(self):
        s=self.service
        self.assertEqual(len(s.tools),61)
        with patch.object(s.ws,"perform",return_value={}) as op,patch.object(s.ws.desktop,"grant_desktop") as grant:
            s.call("list_directory",{})
            s.call("git_status",{})
            s.call("desktop_request",{"reason":"review"})
            grant.assert_called_once()
            self.owner.review.assert_called_once()
            self.owner.active.return_value=False
            with self.assertRaisesRegex(ValueError,"CONTROL_REVOKED"):
                s.call("list_directory",{})
            self.assertEqual(op.call_count,2)

    def test_tunnel_args(self):
        e={"command":"C:/Program Files/python.exe","args":["-I","-B","C:/Folder A/community.py"]}
        a=link.command(e,"tunnel_"+"0"*32,Path("health"))
        self.assertIn("env:LC_TUNNEL_RUNTIME_KEY",a)
        self.assertIn("127.0.0.1:0",a)
        with self.assertRaises(ValueError):
            link.command(e,"bad id",Path("health"))

    def test_failed_network(self):
        with tempfile.TemporaryDirectory() as temp:
            conn=link.Connection.__new__(link.Connection)
            conn.health=Path(temp)/"health"
            conn.health.write_text("http://127.0.0.1:8888")
            with patch.object(link.http.client,"HTTPConnection") as factory:
                response=factory.return_value.getresponse.return_value
                response.status=200
                response.read.return_value=b'{"ready":true,"components":{"control-plane":{"status":"degraded"}}}'
                self.assertFalse(conn.ready())
