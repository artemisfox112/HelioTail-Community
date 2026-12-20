import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
"""Local-only launch tests with disposable paths and synthetic commands."""
import tempfile
import time
import unittest
from unittest.mock import patch
from pty_launch import spec,pack,unpack,native
from pty_session_fixture import Session
from protocol_host_fixture import Host
from terminal_spool import ram_reservation_bytes

class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
    def launch(self,shell,command):
        s=Session(self.root,command=spec(shell,command))
        self.addCleanup(s.close)
        return s
    def wait_text(self,s,token,seconds=8):
        text="";cursor=0
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            r=s.output(cursor,500,wait_mode="output")
            cursor=r["cursor"];text+=r["output"]
            if token in text:return text
            if not r["running"]:break
        self.fail("MISSING_MARKER "+repr((text[-500:],s.output().get("exit_code"),s.output().get("failure"))))
    def test_cmd_exit_and_working_directory(self):
        s=self.launch("cmd","echo LC_CMD_OK & echo file-fixture>fixture.txt & exit /b 23")
        self.assertTrue(s.done.wait(10))
        r=s.output()
        self.assertEqual((r["exit_code"],r["worker_exit_code"]),(23,0),r)
        self.assertIn("LC_CMD_OK",r["output"])
        self.assertEqual((self.root/"fixture.txt").read_text().strip(),"file-fixture")
        self.assertTrue(s.host.job.tree_exit_confirmed)
    def test_powershell_interactive(self):
        s=self.launch("powershell","[Console]::WriteLine('LC_PS_READY'); $line=[Console]::ReadLine(); [Console]::WriteLine('LC_PS_ECHO:'+$line); exit 19")
        self.wait_text(s,"LC_PS_READY")
        s.send("fixture\r")
        self.assertTrue(s.done.wait(10))
        r=s.output()
        self.assertEqual((r["exit_code"],r["worker_exit_code"]),(19,0),r)
        self.assertIn("LC_PS_ECHO:fixture",r["output"])
    def test_powershell_pipeline_interactive(self):
        # Cold Windows Server images can spend >30 seconds loading cmdlets.
        # The independent Console test above retains its 8 second deadline.
        s=self.launch("powershell","Write-Output 'LC_PIPE_READY'; $line=[Console]::ReadLine(); Write-Output ('LC_PIPE_ECHO:'+$line); exit 19")
        self.wait_text(s,"LC_PIPE_READY",90)
        s.send("fixture\r")
        self.assertTrue(s.done.wait(10))
        result=s.output()
        self.assertEqual((result["exit_code"],result["worker_exit_code"]),(19,0),result)
        self.assertIn("LC_PIPE_ECHO:fixture",result["output"])

    def test_general_stop_unknown_target(self):
        before=ram_reservation_bytes()
        s=self.launch("powershell","[Console]::WriteLine('LC_STOP_READY'); [Threading.Thread]::Sleep(30000)")
        self.wait_text(s,"LC_STOP_READY")
        s.stop()
        self.assertFalse(s.output()["running"])
        self.assertIsNone(s.output()["exit_code"])
        self.assertTrue(s.host.job.tree_exit_confirmed)
        s.close()
        self.assertEqual(ram_reservation_bytes(),before)
    def test_validation_before_worker_creation(self):
        with patch("protocol_host_fixture.Job") as factory:
            for val in ({"shell":"bash","command":"echo x"},{"shell":"cmd","command":""},
                        {"shell":"cmd","command":"a\0b"},{"shell":"cmd","command":"x"*4097},
                        {"shell":"cmd","command":"\ud800"},{"shell":"cmd","command":"echo x","cwd":"."}):
                with self.subTest(val=repr(val)[:80]):
                    with self.assertRaises((ValueError,UnicodeError)):Host(self.root,command=val)
            with self.assertRaises(ValueError):Host(self.root,"stall",command=spec("cmd","echo x"))
            factory.assert_not_called()
    def test_exact_spec_roundtrip(self):
        value=spec("powershell","Write-Output '\u041f\u0440\u0438\u0432\u0435\u0442'; exit 3")
        self.assertEqual(unpack(pack(value)),value)
        exe,line=native(spec("cmd",'echo "quoted value" & exit /b 2'))
        self.assertEqual(line,f'"{exe}" /d /s /c "echo "quoted value" & exit /b 2"')
if __name__=="__main__":unittest.main()
