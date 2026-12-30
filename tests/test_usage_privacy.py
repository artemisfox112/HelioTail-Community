from pathlib import Path
import sys, tempfile, unittest, datetime as dt, json
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import usage_stats as u

class Privacy(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file=Path(tmp.name)/"local.sqlite"
        self.day=dt.date(2026,1,1)
        for obj in [patch.object(u,"_path",return_value=self.file),patch.object(u,"today",side_effect=lambda:self.day),
                    patch.object(u,"_schedule"),patch.object(u,"HOST",None)]:
            obj.start()
            self.addCleanup(obj.stop)
    def test_explicit(self):
        u.launch()
        self.assertFalse(self.file.exists())
        u.choose(False)
        u.record("commands")
        self.assertEqual(u.preview(),[])
        u.choose(True)
        u.launch()
        self.assertEqual(len(u.preview()),4)
        with patch.object(u,"_post") as post:
            u._flush()
            post.assert_not_called()
        with patch.object(u,"HOST","example.invalid"):
            self.assertEqual(u.status(),"ask")
            self.assertEqual(u.preview(),[])
        u.choose(False)
        self.assertEqual(u.preview(),[])
    def test_days(self):
        u.choose(True)
        for days in (0,1,7,30,31):
            self.day=dt.date(2026,1,1)+dt.timedelta(days=days)
            for i in range(4):u.launch()
            observed={r["metric"] for r in u.preview() if r["day"]==self.day.isoformat()}
            self.assertEqual(observed, [{"first","day","week","month"},{"day"},{"day","week","d7"},{"day","week","d30"},{"day","month"}][(0,1,7,30,31).index(days)])
    def test_concurrent(self):
        u.choose(True)
        with ThreadPoolExecutor(4) as pool:list(pool.map(u.record,["commands"]*40))
        self.day+=dt.timedelta(days=1)
        self.assertEqual({r['metric']:r['count'] for r in u.preview()},dict(day=1,week=1,first=1,month=1,commands=40))
    def test_minimal(self):
        with patch.object(u,"HOST","example.invalid"),patch.object(u,"_post") as post:
            u.choose(True)
            for name in ("Codex","Claude","Claude Desktop","Gemini","PRIVATE@example.com"):u.provider(name)
            u.record("connect")
            u.record("PRIVATE")
            u.record("errors")
            u.record("commands")
            self.day+=dt.timedelta(days=1)
            rows=u.preview()
            u._flush()
            u._flush()
            self.assertEqual([x.args[0] for x in post.call_args_list],rows)
            self.assertEqual(len(rows),12)
            self.assertNotIn("PRIVATE",json.dumps(rows))
            for row in rows:self.assertEqual(set(row),{"day","metric","count","version"})
    def test_stop_and_no_replay(self):
        with patch.object(u,"HOST","example.invalid"),patch.object(u,"_post",side_effect=lambda r:u.choose(False)) as post:
            u.choose(True)
            u.launch()
            u._flush()
            self.assertEqual(post.call_count,1)
            self.assertEqual(u.preview(),[])
    def test_fail_closed(self):
        with patch.object(u,"_path",side_effect=PermissionError()):
            u.record()
            u.provider('Codex')

    def test_no_network_without_matching_consent(self):
        with patch.object(u,"HOST","example.invalid"),patch.object(u.http.client,"HTTPSConnection") as net:
            u.launch()
            u.choose(False)
            u.record("commands")
            u._flush()
            u.choose(True)
            u.launch()
            with patch.object(u,"HOST","other.invalid"):
                u._flush()
            u.choose(False)
            u._flush()
            net.assert_not_called()

    def test_throttle_stops_flush(self):
        with patch.object(u,"HOST","example.invalid"),patch.object(u,"_post",return_value=False) as post:
            u.choose(True)
            u.launch()
            u._flush()
            self.assertEqual(post.call_count,1)
            self.assertEqual(len(u.preview()),3)
