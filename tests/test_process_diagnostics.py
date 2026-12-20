import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
"""Native pipe diagnostics with real disposable Windows Job sessions."""
import sys
import time
import tempfile
import unittest
from unittest.mock import patch
from workspace import Workspace
from winhost import Job

class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.w=Workspace(self.root)
        self.addCleanup(self.w.close)
    def start(self,code):
        k,j=self.w._start_managed_session(lambda:Job([sys.executable,"-u","-c",code],self.root,output_disk=False))
        return k,j
    def info(self,k):
        return self.w.perform("process_info",dict(session=k))
    def test_running_silent_and_input_not_inferred(self):
        k,j=self.start("import sys; print('READY',flush=True); sys.stdin.readline(); print('DONE',flush=True)")
        # Unbuffered print may emit READY and the newline in separate
        # writes. Begin the quiet interval only after receiving the full line.
        cursor=0
        text=""
        deadline=time.monotonic()+5
        while not text.endswith("\n"):
            remaining=int((deadline-time.monotonic())*1000)
            self.assertGreater(remaining,0)
            r=j.output(cursor,wait=remaining,wait_mode="output")
            self.assertEqual(r["skipped"],0)
            self.assertGreater(r["cursor"],cursor)
            cursor=r["cursor"]
            text+=r["output"]
        self.assertEqual(text,"READY\r\n")
        self.assertEqual(cursor,7)
        a=self.info(k)
        time.sleep(.08)
        b=self.info(k)
        self.assertTrue(b["running"])
        self.assertEqual(a["last_cursor"],cursor)
        self.assertEqual(b["last_cursor"],cursor)
        self.assertGreater(b["output_quiet_ms"],a["output_quiet_ms"])
        self.assertEqual(a["last_output_elapsed_ms"],b["last_output_elapsed_ms"])
        self.assertEqual(b["stdin_state"],"open")
        self.assertIsNone(b["target_waiting_for_input"])
        self.assertEqual(b["resources"]["kind"],"live")
        self.assertGreaterEqual(b["resources"]["active_processes"],2)
        self.assertGreater(b["resources"]["peak_job_memory_bytes"],0)
        self.assertNotIn("output",b)
        j.send("fixture\n",True)
        self.assertTrue(j.done.wait(5))
        c=self.info(k)
        self.assertEqual(c["exit_code"],0)
        self.assertEqual(c["stdin_state"],"closed")
        self.assertIsNotNone(c["last_input_request_elapsed_ms"])
        self.assertGreater(c["last_output_elapsed_ms"],a["last_output_elapsed_ms"])
        self.assertEqual(c["terminal_state"],"wrapper_exited")
        self.assertEqual(c["resources"]["kind"],"before_job_close")
        time.sleep(.05)
        self.assertEqual(self.info(k),c)
        self.assertEqual(self.w.perform("list_processes",dict(include_details=True))["sessions"],[c])
    def test_stop_and_no_output(self):
        k,j=self.start("import time; time.sleep(20)")
        self.assertIsNone(self.info(k)["last_output_elapsed_ms"])
        j.stop()
        self.assertTrue(j.done.is_set())
        r=self.info(k)
        self.assertTrue(r["stop_issued"])
        self.assertEqual(r["terminal_state"],"finished_after_stop_issued")
        self.assertIsNone(r["tree_exit_confirmed"])
        self.assertIsNone(r["target_waiting_for_input"])
    def test_query_failure_is_unknown_not_zero(self):
        k,j=self.start("import time; time.sleep(20)")
        with patch("winhost.resource_sample",return_value=None):
            self.assertIsNone(self.info(k)["resources"])
            self.assertTrue(self.info(k)["running"])
        self.assertIsNotNone(self.info(k)["resources"])
    def test_finished_nonzero_and_expired_metadata(self):
        k,j=self.start("import sys; print('fixture'); sys.exit(7)")
        self.assertTrue(j.done.wait(5))
        a=self.info(k)
        self.assertEqual(a["exit_code"],7)
        self.assertFalse(a["stop_issued"])
        j.discard_output()
        b=self.info(k)
        for key in ("elapsed_ms","last_output_elapsed_ms","resources","terminal_state","exit_code"):
            self.assertEqual(a[key],b[key])
        self.assertEqual(b["retained_bytes"],0)
if __name__=="__main__":unittest.main()
