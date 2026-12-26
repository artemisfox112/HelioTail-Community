"""Owner-initiated deep links contain fixed instructions and never launch a second turn."""
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
import team_chat as chat
from team_usage import chat_timing_label


def tr(ru,en):
    return en


def waiting():
    return dict(job="job-private",runner="run-private",goal="secret-task",state="writer",
                stage="DESKTOP_WAITING",
                desktop_turn=dict(runner="run-private",job="job-private",prompt="secret-file",until=time.time()+180))


class ChatLinks(unittest.TestCase):
    def setUp(self):
        self.open=self.enterContext(patch.object(chat.os,"startfile",create=True))
        self.launch=chat.ChatLaunch()
        self.j=waiting()

    def test_recorded_intervals(self):
        samples=[(dict(wait_ms=7000,reply_ms=2354),"en","Pickup 7.00 s · Reply 2.35 s"),
                 (dict(wait_ms=62345,reply_ms=340),"ru","До получения 1:02,35 · До ответа 340 мс"),
                 (dict(wait_ms=0,reply_ms=0),"en","Pickup 0 ms · Reply 0 ms"),
                 (dict(wait_ms=1000,reply_ms=59995),"ru","До получения 1,00 с · До ответа 1:00,00"),
                 (dict(wait_ms=5,reply_ms=6,foo=9),"en","Pickup 5 ms · Reply 6 ms")]
        for rec,lang,expected in samples:
            with self.subTest(rec=rec):
                self.assertEqual(chat_timing_label(rec,lang),expected)
        for rec in ({},None,True,dict(wait_ms=1),dict(reply_ms=33),dict(wait_ms=-10,reply_ms=5),
                    dict(wait_ms=False,reply_ms=1),dict(wait_ms=3,reply_ms=4.5),dict(wait_ms=2,reply_ms="9")):
            self.assertEqual(chat_timing_label(rec,"ru"),"")

    def test_only_fixed_prompt(self):
        for translate in (tr, lambda ru,en:ru):
            self.assertTrue(self.launch.launch(self.j,translate))
            url=self.open.call_args.args[0]
            self.assertTrue(url.isascii())
            self.assertNotIn(" ",url)
            self.assertLess(len(url),2000)
            parts=urlsplit(url)
            self.assertEqual((parts.scheme,parts.netloc,parts.path,parts.fragment),
                             ("claude","claude.ai","/new",""))
            self.assertEqual(parse_qs(parts.query),{"q":[chat.prompt(translate)]})
            self.assertIn("claim_next=true",chat.prompt(translate))
            for private in ("job-private","run-private","secret-task","secret-file"):
                self.assertNotIn(private,url)

    def test_no_launch_without_local_opt_in_or_valid_turn(self):
        self.launch.track(self.j,False,True,tr)
        self.launch.track(self.j,True,False,tr)
        for job in ({},dict(self.j,state="ready"),dict(self.j,runner="different"),
                    dict(self.j,desktop_turn={}),dict(self.j,stage="DESKTOP_WORKING"),
                    dict(self.j,desktop_turn=dict(self.j["desktop_turn"],until=0))):
            self.launch.track(job,True,True,tr)
            self.assertFalse(self.launch.launch(job,tr))
        self.open.assert_not_called()

    def test_only_first_turn_of_each_runner(self):
        self.launch.track(self.j,True,True,tr)
        self.launch.track(dict(self.j,stage="testing"),True,True,tr)
        self.launch.track(dict(self.j,round=2),True,True,tr)
        self.open.assert_called_once()
        self.j["runner"]=self.j["desktop_turn"]["runner"]="new-run"
        self.launch.track(self.j,True,True,tr)
        self.assertEqual(self.open.call_count,2)

    def test_manual_claim_prevents_new_window(self):
        self.j["desktop_turn"]["lease"]="private"
        self.launch.track(self.j,True,False,tr)
        self.assertFalse(self.launch.launch(self.j,tr))
        self.launch.track(waiting(),True,True,tr)
        self.open.assert_not_called()

    def test_failed_protocol_does_not_loop_and_allows_manual_retry(self):
        self.open.side_effect=OSError()
        self.launch.track(self.j,True,True,tr)
        self.launch.track(self.j,True,True,tr)
        self.open.assert_called_once()
        self.assertEqual(self.launch.failed,self.j["runner"])
        self.open.side_effect=None
        self.assertTrue(self.launch.launch(self.j,tr))
        self.assertIsNone(self.launch.failed)
