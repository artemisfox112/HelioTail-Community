"""Loopback only. No installed tunnel, keys or provider accounts required."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
import link_health as health


PRIVATE="private-marker-never-store"


def body(plane="ok",child="running"):
    return json.dumps(dict(ready=True,trace=PRIVATE,components={
        "control-plane":{"status":plane},
        "mcp":{"details":{"child_state":child}}
    }))


class LocalServer(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file=Path(tmp.name).resolve()/"health"
        self.responses={"/health?details=true":(200,body()),"/metrics":(404,PRIVATE)}
        self.paths=[]
        fixture=self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass

            def do_GET(self):
                fixture.paths.append(self.path)
                code,text=fixture.responses[self.path]
                self.send_response(code)
                self.send_header("Content-Length",str(len(text.encode())))
                self.end_headers()
                self.wfile.write(text.encode())

        server=HTTPServer(("127.0.0.1",0),Handler)
        self.addCleanup(server.server_close)
        thread=threading.Thread(target=server.serve_forever,args=(.02,),daemon=True)
        thread.start()
        self.addCleanup(thread.join,2)
        self.addCleanup(server.shutdown)
        self.file.write_text("http://127.0.0.1:%d/"%server.server_port)

    def test_missing_metrics_do_not_imply_failure(self):
        row=health.probe(self.file)
        self.assertTrue(row["ready"])
        self.assertEqual(row["state"],"ok")
        self.assertIsNone(row["age"])
        self.assertIsNone(row["errors"])
        self.assertEqual(self.paths,["/health?details=true","/metrics"])
        self.assertNotIn(PRIVATE,str(row))

    def test_poll_lag_and_multiple_error_series(self):
        self.responses["/metrics"]=(200,'\n'.join([
            'commands_poll_last_successful_timestamp_seconds 1.94e3',
            'commands_poll_errors_total{reason="'+PRIVATE+'"} 2',
            'commands_poll_errors_total{reason="second kind"} 3.0',
            'commands_poll_errors_total_unrelated 999',
            'commands_poll_errors_total NaN',
            'commands_poll_errors_total +Inf']))
        with patch("link_health.time.time",return_value=2000):
            row=health.probe(self.file)
        self.assertTrue(row["ready"])
        self.assertEqual((row["state"],row["age"],row["errors"]),("slow",60,5))
        self.assertNotIn(PRIVATE,str(row))

    def test_status_plane_child_and_http_errors(self):
        for result,expected in [((200,body(child="stopped")),"mcp"),
                                ((503,body(plane=PRIVATE)),"control"),
                                ((503,body()),"status"),((200,"not-json"),"status"),
                                ((200,"{}"),"status"),((200,'{"components":1}'),"status")]:
            with self.subTest(state=expected):
                self.responses["/health?details=true"]=result
                row=health.probe(self.file)
                self.assertFalse(row["ready"])
                self.assertEqual(row["state"],expected)
                self.assertNotIn(PRIVATE,str(row))

    def test_invalid_port_host_query_or_redirect_never_followed(self):
        self.responses["/health?details=true"]=(302,"")
        self.assertEqual(health.probe(self.file)["state"],"status")
        self.assertEqual(len(self.paths),1)
        with patch("link_health.http.client.HTTPConnection") as client:
            for endpoint in ("localhost:8080","127.0.0.1:0","127.0.0.1:99999",
                             "127.0.0.1:80@other:80","127.0.0.1:80/?a=1","127.0.0.10:33","[::1]:80"):
                self.file.write_text("http://"+endpoint)
                self.assertEqual(health.probe(self.file)["state"],"invalid")
            self.file.unlink()
            self.assertEqual(health.probe(self.file)["state"],"waiting")
            client.assert_not_called()

    def test_no_raw_network_error(self):
        with patch("link_health._get",side_effect=TimeoutError(PRIVATE)):
            row=health.probe(self.file)
        self.assertEqual(row["state"],"local")
        self.assertNotIn(PRIVATE,str(row))


class Journal(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.file=self.base/health.LOG
        self.journal=health.Journal(self.base)
        self.ready=dict(state="ok",control=True,mcp=True,ready=True,age=1,errors=0,
                        route=True,url=PRIVATE,tid=PRIVATE,output=PRIVATE)

    def test_lost_recovered_stopped_and_reload(self):
        j=self.journal
        j.start()
        j.observe(self.ready)
        for age in range(2,30):
            j.observe(dict(self.ready,age=age))
        self.assertEqual(len(j.rows),2)
        j.observe(dict(self.ready,state="control",control=False,ready=False,errors=1))
        self.assertIn("сервисом",j.status("ru"))
        j.observe(dict(self.ready,errors=1))
        j.stop()
        j.observe(dict(self.ready,state="local"))
        self.assertEqual(j.status("en"),"Tunnel stopped")
        self.assertNotIn(PRIVATE,self.file.read_text("utf8"))
        reopened=health.Journal(self.base)
        self.assertFalse(reopened.active)
        self.assertEqual(reopened.status("en"),"No active tunnel")
        self.assertIn("Связь восстановлена",reopened.describe("ru"))
        self.assertIn("Tunnel service unavailable",reopened.describe("en"))
        self.assertNotIn("unexpectedly",reopened.describe("en"))
        reopened.start()
        reopened.stop(unexpected=True)
        self.assertIn("unexpectedly",reopened.status("en"))
        self.assertTrue(reopened.clear())
        self.assertFalse(self.file.exists())
        self.assertFalse(health.Journal(self.base).rows)

    def test_retention_and_active_clear(self):
        j=self.journal
        j.start()
        for n in range(health.LIMIT+8):
            j.observe(dict(self.ready,errors=n))
        self.assertEqual(len(health.Journal(self.base).rows),health.LIMIT)
        self.assertLess(self.file.stat().st_size,65536)
        self.assertTrue(j.clear())
        self.assertTrue(j.active)
        j.observe(dict(self.ready,errors=300))
        self.assertEqual(len(health.Journal(self.base).rows),1)

    def test_untrusted_or_unwritable_file(self):
        self.file.write_text(json.dumps([dict(state=PRIVATE,time=60000)]))
        j=health.Journal(self.base)
        self.assertFalse(j.rows)
        with patch("link_health.os.replace",side_effect=PermissionError(PRIVATE)):
            j.start()
            j.observe(self.ready)
            self.assertFalse(j.saved)
            self.assertNotIn(PRIVATE,j.describe("en"))
            self.assertEqual(j.status("ru"),"Туннель готов")
        self.assertEqual(list(self.base.iterdir()),[self.file])
        self.file.write_bytes(b"a"*65537)
        self.assertFalse(health.Journal(self.base).rows)

    def test_memory_only_or_unsafe_storage(self):
        unexpected=self.base/"other"
        unexpected.write_text(PRIVATE)
        try:
            self.file.hardlink_to(unexpected)
        except OSError:
            self.skipTest("Hard links unavailable")
        j=health.Journal(self.base)
        j.start()
        self.assertFalse(j.saved)
        self.assertFalse(j.clear())
        self.assertEqual(unexpected.read_text(),PRIVATE)
        j=health.Journal()
        j.start()
        j.observe(self.ready)
        self.assertIn("only available",j.describe("en"))
        self.assertTrue(j.clear())
