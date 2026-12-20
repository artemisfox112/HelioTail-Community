import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
import gc
import random
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
import terminal_spool as spool
from winhost import Job

class SpoolTests(unittest.TestCase):
    def test_wrap_and_cursor(self):
        with patch.object(spool,"SESSION_CAP",32):
            r=spool.OutputRing()
            try:
                r.append(bytes(range(25)))
                r.append(bytes(range(25,70)))
                self.assertEqual((r.begin,r.end,r.retained),(38,70,32))
                self.assertEqual(r.read(38,32),bytes(range(38,70)))
                self.assertEqual(r.read(60,16),bytes(range(60,70)))
            finally:r.close()

    def test_global_reservation(self):
        before=spool._reserved
        with patch.object(spool,"DISK_CAP",before+spool.SESSION_CAP):
            a=spool.OutputRing()
            b=spool.OutputRing()
            try:
                self.assertIsNotNone(a.file)
                self.assertIsNone(b.file)
                self.assertEqual(spool._reserved,before+spool.SESSION_CAP)
            finally:a.close();b.close()
        self.assertEqual(spool._reserved,before)

    def test_disk_failure_falls_back(self):
        before=spool._reserved
        with patch.object(spool.tempfile,"TemporaryFile",side_effect=OSError):
            r=spool.OutputRing()
        self.assertTrue(r.storage_error)
        r.append(b"x"*(spool.RAM_CAP+11))
        self.assertEqual(r.begin,11)
        self.assertEqual(r.read(11,10),b"x"*10)
        self.assertEqual(spool._reserved,before)

    def test_finalizer_and_tempfile(self):
        before=spool._reserved
        r=spool.OutputRing()
        path=r.file.name
        r.append(b"test")
        del r
        gc.collect()
        self.assertEqual(spool._reserved,before)
        self.assertFalse(Path(path).exists())

    def test_many_wraps(self):
        rng=random.Random(42)
        with patch.object(spool,"SESSION_CAP",103):
            r=spool.OutputRing()
            expected=b""
            try:
                for _ in range(250):
                    data=rng.randbytes(rng.randrange(1,270))
                    expected=(expected+data)[-103:]
                    r.append(data)
                    self.assertEqual(r.read(r.begin,103),expected)
            finally:r.close()

    def test_write_failure_reports_gap(self):
        from unittest.mock import Mock
        r=spool.OutputRing()
        try:
            r.append(b"old")
            real=r.file
            r.file=Mock(wraps=real)
            r.file.write.side_effect=OSError("disk full")
            r.append(b"new")
            self.assertTrue(r.storage_error)
            self.assertEqual((r.begin,r.end),(3,6))
            self.assertEqual(r.read(3,3),b"new")
        finally:r.close()

    def test_utf8_and_cap_real_job(self):
        with patch.object(spool,"SESSION_CAP",32768):
            with tempfile.TemporaryDirectory() as root:
                job=Job([sys.executable,"-c","import sys; sys.stdout.buffer.write(b'x'*100000+b'END')"],root,output_disk=True)
                try:
                    self.assertTrue(job.done.wait(20))
                    r=job.output(0)
                    self.assertEqual(r["exit_code"],0)
                    self.assertEqual(r["skipped"],100003-32768)
                    self.assertEqual(r["storage_mode"],"disk")
                    last=job.output(r["cursor"])
                    self.assertFalse(last["more"])
                    self.assertEqual(r["output"]+last["output"],"x"*(32768-3)+"END")
                    with self.assertRaisesRegex(ValueError,"BAD_CURSOR"):job.output(100004)
                finally:
                    if not job.done.is_set():job.stop()
                    job.spool.close()
        with tempfile.TemporaryDirectory() as root:
            job=Job([sys.executable,"-c","import sys; sys.stdout.buffer.write(b'x'*16383+chr(0x20ac).encode('utf-8')+b'END')"],root,output_disk=True)
            try:
                self.assertTrue(job.done.wait(20))
                a=job.output(0);b=job.output(a["cursor"])
                self.assertEqual(a["cursor"],16383)
                self.assertEqual(a["output"]+b["output"],"x"*16383+chr(0x20ac)+"END")
                self.assertFalse(b["more"])
            finally:
                if not job.done.is_set():job.stop()
                job.spool.close()

    def test_real_windows_job(self):
        with tempfile.TemporaryDirectory() as root:
            job=Job([sys.executable,"-c","import sys; sys.stdout.buffer.write(b'BEGIN'+b'x'*700000+b'END')"],root,output_disk=True)
            try:
                self.assertTrue(job.done.wait(20))
                self.assertEqual(job.proc.returncode,0)
                data=[]
                cursor=0
                while True:
                    result=job.output(cursor)
                    self.assertEqual(result["skipped"],0)
                    self.assertFalse(result["storage_error"])
                    data.append(result["output"])
                    cursor=result["cursor"]
                    if not result["more"]:break
                self.assertEqual("".join(data),"BEGIN"+"x"*700000+"END")
            finally:
                if not job.done.is_set():job.stop()
                job.spool.close()

if __name__=="__main__":unittest.main()
