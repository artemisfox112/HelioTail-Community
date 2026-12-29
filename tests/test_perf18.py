"""Regression cases for incremental terminal tails and bounded project search."""
import io
import sys
import threading
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
from workspace import Workspace
from winhost import Job
import terminal_text as vt
import terminal_spool as ts
import search_pages as sp


class IncrementalTail(unittest.TestCase):
    def setUp(self):
        j=self.job=Job.__new__(Job)
        j.lock=threading.RLock()
        j.changed=threading.Condition(j.lock)
        j.done=threading.Event()
        j.proc=SimpleNamespace(returncode=0)
        j.separate_output=j.pipe_error=False
        j.stderr_spool=None
        j.spool=self.ring()

    def ring(self):
        ring=ts.OutputRing(disk=False)
        self.addCleanup(ring.discard)
        return ring

    def tail(self,**args):
        return vt.plain_tail(Workspace,self.job,dict(plain_tail=True,**args))

    def test_append_and_finish(self):
        r=self.job.spool
        r.append(b"row 01020304\r\n"*7300+b"\x1b[3")
        with patch.object(r,"read",wraps=r.read) as read:
            first=self.tail()
            self.assertTrue(first["transcript"]["incomplete_escape"])
            read.reset_mock()
            self.assertEqual(self.tail(),first)
            self.assertTrue(all(c.args[0]==r.end for c in read.call_args_list))
            r.append(b"2mgreen\rOK\x1b[K\r\n\x1b]0;not visible")
            self.assertNotIn("not visible",self.tail()["transcript"]["text"])
            r.append(b"\x07"+bytes([0xd0]))
            mid=self.tail()
            self.assertEqual(mid["pending_utf8_bytes"],1)
            r.append(bytes([0x90]))
            final=self.tail()
            self.assertTrue(final["transcript"]["text"].endswith("OK\nА"))
            self.assertTrue(all(c.args[0]>=first["cursor"] for c in read.call_args_list))
            self.job.done.set()
            status=self.tail()
            self.assertFalse(status["running"])
            self.assertEqual(status["exit_code"],0)
            r.tail_state=None
            self.assertEqual(status,self.tail())

    def test_incomplete_utf8_on_exit(self):
        self.job.spool.append(b'ok\xf0\x9f')
        self.assertEqual(self.tail()['transcript']['text'],'ok')
        self.job.done.set()
        self.assertEqual(self.tail()['transcript']['text'],'ok\ufffd')

    def test_independent_streams(self):
        j=self.job
        j.separate_output=True
        j.stderr_spool=self.ring()
        j.spool.append(b'left')
        j.stderr_spool.append(b'right')
        for _ in range(2):
            self.assertEqual(self.tail(stream="stdout")["transcript"]["text"],"left")
            self.assertEqual(self.tail(stream="stderr")["transcript"]["text"],"right")
        with self.assertRaises(ValueError):self.tail(stream="combined")

    def test_wrap_and_expiry(self):
        r=self.job.spool
        r.append(b'prior data\n')
        self.tail()
        r.append(b'a'*(r.capacity-4)+b"\nend")
        self.assertIsNone(r.tail_state)
        new=self.tail()
        self.assertEqual(new,self.tail())
        self.assertEqual(new["skipped"],11)
        self.assertNotIn("prior data",new["transcript"]["text"])
        r.discard()
        self.assertIsNone(r.tail_state)
        self.assertEqual(self.tail()["transcript"]["text"],"")
        self.assertIsNone(r.tail_state)

    def test_wrap_between_lookup_and_read(self):
        r=self.job.spool
        r.append(b'secret prefix\n')
        self.tail()
        original=Workspace.output_page
        def race(*a,**kw):
            if r.begin==0:r.append(b'y'*(r.capacity-3)+b'end')
            return original(*a,**kw)
        with patch.object(Workspace,'output_page',side_effect=race):
            page=self.tail()
        r.tail_state=None
        self.assertEqual(page,self.tail())
        self.assertNotIn('secret',page['transcript']['text'])

    def test_wrap_on_second_new_page(self):
        r=self.job.spool
        r.append(b'old prefix\n')
        self.tail()
        r.append(b'x'*(r.capacity-r.retained))
        original=Workspace.output_page
        def race(job,args):
            if args["cursor"]>=65536 and r.begin==0:r.append(b"y"*12)
            return original(job,args)
        with patch.object(Workspace,'output_page',side_effect=race):
            page=self.tail()
        self.assertEqual(page["skipped"],12)
        self.assertNotIn("old prefix",page["transcript"]["text"])
        r.tail_state=None
        self.assertEqual(page,self.tail())

    def test_parallel_readers(self):
        self.job.spool.append(('line 000000 \tтест\n'*2000).encode())
        expected=self.tail()
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertTrue(all(v==expected for v in pool.map(lambda _:self.tail(),range(20))))

    def test_exact_expiration_clears_cached_tail(self):
        j=self.job
        j.end_time=1000.008  # (end_time+1800)-end_time rounds below 1800.
        j.spool.append(b"test data")
        j.done.set()
        self.tail()
        scope=SimpleNamespace(sessions={"x":j},output_pins={})
        Workspace.expire_output(scope,j.end_time+1799.99)
        self.assertIsNotNone(j.spool.tail_state)
        Workspace.expire_output(scope,j.end_time+1800)
        self.assertTrue(j.spool.expired)
        self.assertIsNone(j.spool.tail_state)

    def test_exact_pty_expiration(self):
        from pty_session_fixture import Session
        s=Session.__new__(Session)
        s.changed=self.job.changed
        s.done=self.job.done
        s.done.set()
        s.end_time=1000.008
        s.spool=self.job.spool
        s.expire_output(s.end_time+1799.99)
        self.assertFalse(s.spool.expired)
        s.expire_output(s.end_time+1800)
        self.assertTrue(s.spool.expired)

    def test_control_sequences(self):
        parts=["before9876\r12345678","\x1b[14GABCDEFGH","\x1b]52;c;private data","\x07\n", "и\u0301🦊"*8,
               "x"*512+"\bX\n","\x1b[2J", "line\r\n"*114,"\x1b[31mred\x1b[0m\x1b"]
        slow,fast=vt.Transcript(),vt.Transcript()
        for part in parts:
            fast.feed(part)
            for c in part:slow.feed(c)
            self.assertEqual(fast.result(),slow.result())
            self.assertEqual(fast.cells,slow.cells)
            self.assertEqual(fast.x,slow.x)


class EfficientSearch(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        self.w=Workspace(self.root)
        self.addCleanup(self.w.close)

    def search(self,query,paged=True,**kwargs):
        return self.w.perform("search_files",dict(paged=paged,query=query,mode="content",**kwargs))

    def test_unicode_boundaries(self):
        original="a"*8190+"Straße\r\nПривет\rMaß\u2028Straße\nend"
        (self.root/"test.txt").write_bytes(original.encode())
        self.assertEqual([r["line"] for r in self.search("STRASSE")["matches"]],[1,3])
        self.assertEqual([r["line"] for r in self.search("STRASSE",False)["matches"]],[1,4])
        self.assertEqual(self.search("нет совпадения")["scanned_lines"],4)
        self.assertEqual(self.search("приВЕТ")["matches"][0]["line"],2)
        for text in ["","\n","a\r","\r\nb","\r\n\r\ra\r\n","a\x85b\u2028c","a\r\r\n"]:
            self.assertEqual(sp.line_count(text),len(io.StringIO(text,newline=None).readlines()))

    def test_miss_file_boundaries(self):
        f=self.root/"a.txt"
        f.write_bytes(b"one\rtwo\r\nthree\n")
        with patch.object(sp,"MAX_LINES",3):
            a=self.search("absent")
            self.assertEqual(a["scanned_lines"],3)
            self.assertIsNotNone(a["next_cursor"])
            f.unlink()
            b=self.search("absent",cursor=a["next_cursor"])
            self.assertEqual(b["skipped_entries"],1)
            self.assertIsNone(b["next_cursor"])

    def test_limits_and_blocked_names(self):
        (self.root/".env").write_bytes(b"findme")
        (self.root/"binary").write_bytes(b"findme\0")
        (self.root/"oversize").write_bytes(b"x"*(sp.MAX_FILE+1))
        d=self.root/"src"
        d.mkdir()
        (d/"valid.txt").write_bytes(b"findme")
        for paged in (True,False):
            a=self.search("findme",paged)
            self.assertEqual([r["path"] for r in a["matches"]],[str(Path("src")/"valid.txt")])
            if paged:self.assertEqual(a["skipped_entries"],3)
            self.assertEqual(self.w.perform("search_files",dict(paged=paged,query=".env"))["matches"],[])
        with self.assertRaisesRegex(ValueError,"LARGE_OR_BINARY"):self.w.read(self.root/"oversize")

    def test_resumed_directory_rechecked(self):
        d=self.root/"nested"
        d.mkdir()
        for i in range(3):(d/f"test{i}.txt").write_text("needle")
        q=dict(query="test",paged=True,max_matches=1)
        first=self.w.perform("search_files",q)
        orig=self.w.path
        def changed(rel=".",*a,**k):
            if rel=="nested":raise ValueError("BLOCKED_PATH")
            return orig(rel,*a,**k)
        with patch.object(self.w,"path",side_effect=changed):
            last=self.w.perform("search_files",dict(q,cursor=first["next_cursor"]))
        self.assertEqual(last["matches"],[])
        self.assertEqual(last["skipped_entries"],1)

    def test_short_read_never_succeeds(self):
        (self.root/"test").write_bytes(b'x')
        with patch("file_pages.fingerprint",return_value=("stable",10)):
            with self.assertRaisesRegex(ValueError,"STALE_REVISION"):self.w.read(self.root/"test")


if __name__=="__main__":unittest.main()
