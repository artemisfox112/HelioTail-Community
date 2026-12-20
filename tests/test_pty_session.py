import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from pty_session_fixture import Session
from terminal_spool import ram_reservation_bytes

class SessionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.addCleanup(self.cleanup_temp)
    def cleanup_temp(self):
        deadline=time.monotonic()+5
        while True:
            try:self.root.rmdir();self.temp.cleanup();return
            except FileNotFoundError:return
            except PermissionError:
                if time.monotonic()>=deadline:raise
                time.sleep(.05)
    def session(self,mode="normal"):
        s=Session(self.root,mode)
        self.addCleanup(s.close)
        return s
    def ready(self,s):
        deadline=time.monotonic()+8
        cursor=0;text=""
        while time.monotonic()<deadline:
            r=s.output(cursor,500,wait_mode="output")
            cursor=r["cursor"];text+=r["output"]
            self.assertEqual(r["skipped"],0)
            if "READY" in text:return cursor
            if not r["running"]:break
        self.fail("READY_MISSING")
    def finish(self,s):
        s.send("fixture\r");s.resize(100,30);s.send("\r")
        self.assertTrue(s.done.wait(10))
    def test_auto_close_and_retained_output(self):
        s=self.session()
        self.ready(s);self.finish(s)
        self.assertTrue(s.supervisor_done.is_set())
        r=s.output()
        self.assertEqual((r["running"],r["exit_code"],r["worker_exit_code"],r["failure"]),(False,7,0,None))
        self.assertIn("ECHO:fixture",r["output"])
        self.assertIn("columns=100, lines=30",r["output"])
        self.assertEqual(r["output_kind"],"vt_screen_updates")
        cursor=0;out=""
        while True:
            part=s.output(cursor,max_bytes=17)
            cursor=part["cursor"];out+=part["output"]
            if not part["more"]:break
        self.assertEqual(out,r["output"])
        self.assertEqual(cursor,r["cursor"])
        self.assertFalse(s.thread.is_alive())
    def test_active_idle_is_not_killed(self):
        s=self.session();self.ready(s)
        start=s.poll_count
        time.sleep(2)
        self.assertTrue(s.output()["running"])
        self.assertFalse(s.host.closed)
        self.assertLessEqual(s.poll_count-start,10)
        self.finish(s)
    def test_worker_failure_is_not_target_result(self):
        s=self.session("crash");self.ready(s)
        with self.assertRaisesRegex(ValueError,"ACTION_UNCONFIRMED"):s.send("x\r")
        self.assertTrue(s.done.wait(10))
        r=s.output()
        self.assertIsNone(r["exit_code"])
        self.assertEqual(r["worker_exit_code"],73)
        self.assertEqual(r["failure"],"PROTOCOL_OR_WORKER_FAILURE")
        with self.assertRaisesRegex(ValueError,"SESSION_CLOSED"):s.send("x\r")
    def test_local_stop_preserves_unknown_result(self):
        s=self.session();self.ready(s);s.stop()
        r=s.output()
        self.assertFalse(r["running"])
        self.assertIsNone(r["exit_code"])
        self.assertEqual(r["failure"],"LOCAL_STOP")
        self.assertFalse(s.thread.is_alive())
    def test_finished_expiration_preserves_status(self):
        s=self.session();self.ready(s);self.finish(s)
        r=s.output()
        s.expire_output(s.end_time+1799)
        self.assertFalse(s.output()["output_expired"])
        s.expire_output(s.end_time+1800)
        after=s.output()
        self.assertTrue(after["output_expired"])
        self.assertEqual(after["exit_code"],7)
        self.assertEqual(after["worker_exit_code"],0)
        self.assertEqual(after["skipped"],r["cursor"])
        self.assertEqual(after["output"],"")
    def test_no_eof_or_invalid_resize(self):
        s=self.session();self.ready(s)
        with self.assertRaisesRegex(ValueError,"PTY_EOF_UNSUPPORTED"):s.send("",True)
        with self.assertRaisesRegex(ValueError,"BAD_SIZE"):s.resize(True,24)
        with self.assertRaisesRegex(ValueError,"INPUT_LIMIT"):s.send("x"*4097)
        self.finish(s)
    def test_action_and_stop_race(self):
        s=self.session("stall");self.ready(s)
        errors=[]
        def action():
            try:s.send("x\r")
            except ValueError as e:errors.append(str(e))
        t=threading.Thread(target=action);t.start()
        time.sleep(.1)
        s.stop()
        t.join(2)
        self.assertFalse(t.is_alive())
        self.assertTrue(errors)
        self.assertTrue(s.done.is_set())
        self.assertIsNone(s.output()["exit_code"])
    def test_reservations_released(self):
        before=ram_reservation_bytes()
        s=self.session();self.ready(s)
        self.assertGreater(ram_reservation_bytes(),before)
        s.close()
        self.assertEqual(ram_reservation_bytes(),before)
    def test_gap_is_not_fabricated_output(self):
        s=self.session();self.ready(s);s.stop()
        # Synthetic transport gap after observed fixture output; only tests adapter.
        before=s.spool.end
        start=before+19
        s._accept(dict(start=start,end=start+3,bytes=b"new",reader_error=None,state="running"))
        r=s.output(0)
        self.assertEqual(r["skipped"],start)
        self.assertEqual(r["output"],"new")
        self.assertEqual(r["cursor"],start+3)
if __name__=="__main__":unittest.main()
