import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
import tempfile
import time
import unittest
from unittest.mock import patch
from pty_protocol import *
from protocol_host_fixture import Host

class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.clean_temp)
        self.root=Path(self.temp.name)
    def clean_temp(self):
        deadline=time.monotonic()+5
        while True:
            try:self.root.rmdir();self.temp.cleanup();return
            except FileNotFoundError:return
            except PermissionError:
                if time.monotonic()>=deadline:raise
                time.sleep(.05)
    def host(self,mode="normal"):
        h=Host(self.root,mode)
        self.addCleanup(h.close)
        return h
    def collect(self,h,token=None,finished=False):
        data=bytearray()
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            r=h.call("poll")
            self.assertEqual(r["skipped"],0)
            data.extend(r["bytes"])
            if finished and r["state"]=="finished" and r["end"]==r["latest"]:return r,bytes(data)
            if token is not None and token in data:return r,bytes(data)
            time.sleep(.03)
        self.fail("FIXTURE_WAIT_TIMEOUT")
    def test_roundtrip(self):
        h=self.host()
        self.collect(h,b"READY")
        r=h.call("input",data=payload(b"fixture\r"))
        data=r["bytes"]
        if b"ECHO:fixture" not in data:
            # Output can be split across arbitrary VT chunks.
            deadline=time.monotonic()+5
            while b"ECHO:fixture" not in data and time.monotonic()<deadline:
                data+=h.call("poll")["bytes"]
                time.sleep(.03)
        self.assertIn(b"ECHO:fixture",data)
        h.call("resize",cols=100,rows=30)
        r=h.call("input",data=payload(b"\r"))
        end,tail=self.collect(h,finished=True)
        self.assertIn(b"columns=100, lines=30",r["bytes"]+tail)
        self.assertEqual(end["exit_code"],7)
        self.assertEqual(h.state()["target_exit_code"],7)
        self.assertIsNone(h.state()["worker_exit_code"])
        h.call("close")
        self.assertEqual(h.state()["worker_exit_code"],0)
        self.assertTrue(h.state()["worker_terminal"])
    def test_worker_crash_unknown_target(self):
        h=self.host("crash")
        self.collect(h,b"READY")
        with self.assertRaises(ValueError):h.call("input",data=payload(b"x\r"))
        s=h.state()
        self.assertIsNone(s["target_exit_code"])
        self.assertEqual(s["worker_exit_code"],73)
        self.assertTrue(s["worker_terminal"])
        with self.assertRaisesRegex(ValueError,"HOST_CLOSED"):h.call("input",data=payload(b"x\r"))
    def test_deadline_no_replay(self):
        h=self.host("stall")
        self.collect(h,b"READY")
        start=time.monotonic()
        with self.assertRaises(TimeoutError):h.call("input",timeout=.25,data=payload(b"x\r"))
        elapsed=time.monotonic()-start
        self.assertLess(elapsed,4)
        self.assertGreaterEqual(elapsed,.2)
        s=h.state()
        self.assertEqual(s["failure"],"TIMEOUT")
        self.assertIsNone(s["target_exit_code"])
        self.assertTrue(s["worker_terminal"])
        with self.assertRaisesRegex(ValueError,"HOST_CLOSED"):h.call("poll")
        print("DEADLINE_AND_STOP_MS",round(elapsed*1000,1))
    def test_invalid_request_stays_local(self):
        h=self.host()
        self.collect(h,b"READY")
        seq=h.seq
        for fields in (dict(cols=0,rows=24),dict(cols=True,rows=24),dict(cols=80,rows=24,extra=1)):
            with self.assertRaises(ValueError):h.call("resize",**fields)
        self.assertEqual(h.seq,seq)
        self.assertFalse(h.closed)
        with self.assertRaises(ValueError):h.call("input",data=payload(b"x"*4097))
        self.assertEqual(h.seq,seq)
        self.assertEqual(h.call("poll")["state"],"running")
    def test_transport_gap_fails_closed(self):
        h=self.host()
        self.collect(h,b"READY")
        original=h.job.output
        def damaged(*a,**kw):
            r=original(*a,**kw);r["skipped"]=1;return r
        with patch.object(h.job,"output",side_effect=damaged):
            with self.assertRaisesRegex(ValueError,"TRANSPORT_GAP"):h.call("poll")
        self.assertTrue(h.state()["worker_terminal"])
        self.assertIsNone(h.target_exit)
    def test_local_stop(self):
        h=self.host()
        self.collect(h,b"READY")
        h.close()
        self.assertTrue(h.state()["worker_terminal"])
        self.assertIsNone(h.state()["target_exit_code"])
        self.assertEqual(h.state()["failure"],"LOCAL_STOP")
    def test_sequence_and_duplicate_fields(self):
        with self.assertRaisesRegex(ValueError,"DUPLICATE_FIELD"):decode(b'{"id":1,"id":2}\n',REQUEST_CAP)
        with self.assertRaises(ValueError):decode(b"x"*REQUEST_CAP+b"\n",REQUEST_CAP)
        req=dict(v=1,id=1,op="poll",cursor=0)
        self.assertEqual(request(req,1),"poll")
        with self.assertRaisesRegex(ValueError,"BAD_SEQUENCE"):request(req,2)
        with self.assertRaises(ValueError):request(dict(req,id=True),1)
    def test_response_invariants(self):
        obj=dict(v=1,id=1,state="running",start=5,end=7,latest=9,data=payload(b"ab"),exit_code=None,reader_error=None)
        self.assertEqual(response(obj,1,0),b"ab")
        for change in (dict(start=8),dict(end=9),dict(exit_code=0),dict(id=2),dict(state="finished"),dict(data="@@"),dict(latest=1)):
            with self.assertRaises(ValueError):response(dict(obj,**change),1,0)
        self.assertEqual(response(dict(obj,state="finished",exit_code=7),1,0),b"ab")
    def test_bad_deadlines_do_not_send(self):
        h=self.host()
        self.collect(h,b"READY")
        seq=h.seq
        for timeout in (True,0,-1,6,float("inf"),float("nan"),"1"):
            with self.assertRaisesRegex(ValueError,"BAD_TIMEOUT"):h.call("poll",timeout=timeout)
        self.assertEqual(h.seq,seq)
        self.assertFalse(h.closed)
        self.assertEqual(h.call("poll")["state"],"running")
    def test_output_regression_fails_closed(self):
        h=self.host()
        self.collect(h,b"READY")
        self.assertGreater(h.latest,0)
        # Fault injection at the decoded transport boundary, not a native event.
        original=response
        def regress(obj,seq,cursor):
            result=original(obj,seq,cursor)
            obj["latest"]=h.latest-1
            return result
        with patch("protocol_host_fixture.response",side_effect=regress):
            with self.assertRaisesRegex(ValueError,"OUTPUT_REGRESSION"):h.call("poll")
        self.assertTrue(h.state()["worker_terminal"])
        self.assertIsNone(h.target_exit)
    def test_send_handoff_counts_against_deadline(self):
        h=self.host()
        self.collect(h,b"READY")
        original=h.job.send
        seq=h.seq
        sent=[]
        def delayed(*a,**kw):
            sent.append(1)
            time.sleep(.10)
            return original(*a,**kw)
        with patch.object(h.job,"send",side_effect=delayed):
            with self.assertRaisesRegex(TimeoutError,"REQUEST_TIMEOUT"):
                h.call("poll",timeout=.05)
        self.assertEqual(sent,[1])
        self.assertEqual(h.seq,seq)
        self.assertIsNone(h.target_exit)
        self.assertTrue(h.state()["worker_terminal"])
        self.assertEqual(h.failure,"TIMEOUT")

    def test_late_decoded_reply_not_accepted(self):
        h=self.host()
        self.collect(h,b"READY")
        seq=h.seq
        original=response
        def delayed(obj,seq,cursor):
            result=original(obj,seq,cursor)
            time.sleep(.25)
            return result
        with patch("protocol_host_fixture.response",side_effect=delayed):
            with self.assertRaises(TimeoutError):h.call("poll",timeout=.2)
        self.assertEqual(h.seq,seq)
        self.assertIsNone(h.target_exit)
        self.assertTrue(h.state()["worker_terminal"])

    def test_invalid_wire_cursor_rejected(self):
        for op,fields in (("input",dict(data=payload(b"fixture\r"))),("resize",dict(cols=100,rows=30))):
            with self.subTest(op=op):
                h=self.host()
                self.collect(h,b"READY")
                raw=encode(dict(v=1,id=h.seq,op=op,cursor=2**53-1,**fields),REQUEST_CAP)
                h.job.send(raw.decode("ascii"),False)
                self.assertTrue(h.job.done.wait(5))
                self.assertEqual(h.job.proc.returncode,75)
                self.assertIsNone(h.target_exit)

    def test_invalid_cursor_has_no_fixture_side_effect(self):
        import io
        import threading
        import protocol_worker_fixture as worker
        from types import SimpleNamespace
        from unittest.mock import Mock
        for op,fields in (("input",dict(data=payload(b"fixture\r"))),("resize",dict(cols=100,rows=30))):
            with self.subTest(op=op):
                f=Mock()
                f.done=False
                f.pi=SimpleNamespace(process=1)
                f.lock=threading.Lock()
                f.dropped=0
                f.output=bytearray(b"READY")
                raw=encode(dict(v=1,id=1,op=op,cursor=1,**fields),REQUEST_CAP)
                source=SimpleNamespace(buffer=io.BytesIO(raw))
                with patch.object(worker,"Fixture",return_value=f),patch.object(worker,"wait",return_value=258),patch.object(worker.sys,"stdin",source):
                    with self.assertRaisesRegex(ValueError,"BAD_CURSOR"):worker.main("normal")
                f.send.assert_not_called()
                f.resize.assert_not_called()
                f.finish.assert_called_once_with(force=True)

    def test_wire_duplicate_request_rejected(self):
        h=self.host()
        self.collect(h,b"READY")
        raw=encode(dict(v=1,id=h.seq-1,op="poll",cursor=h.cursor),REQUEST_CAP)
        h.job.send(raw.decode("ascii"),False)
        self.assertTrue(h.job.done.wait(5))
        self.assertEqual(h.job.proc.returncode,75)
        self.assertIsNone(h.target_exit)

if __name__=="__main__":unittest.main()
