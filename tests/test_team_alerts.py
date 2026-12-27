"""Headless tests of Team task notification transitions."""
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import team_alerts as alerts


class AlertTests(unittest.TestCase):
    def setUp(self):
        self.flash = self.enterContext(patch.object(alerts, "_flash"))
        self.win = Mock()
        self.win.title.return_value = "HelioTail · Agent Teams"
        self.win.tk.call.return_value = ""
        self.title = self.win.title.return_value
        self.notice = alerts.Notifier(self.win, lambda ru, en: en)
        self.notice.update({})
        self.ready = dict(job="private-id", state="ready", goal="secret", paths=["secret.py"])

    def test_one_private_alert_until_focus_and_no_replay_after_focus(self):
        self.notice.update(self.ready)
        self.win.title.assert_called_with("Result ready · " + self.title)
        self.notice.update(dict(self.ready, remaining=5))
        self.flash.assert_called_once_with(self.win, True)
        self.notice.clear()
        self.win.title.assert_called_with(self.title)
        self.notice.update(self.ready)
        self.flash.assert_called_with(self.win, False)
        self.assertEqual(self.flash.call_count, 2)

    def test_reopen_quiet_then_localized_pause_and_owner_resume(self):
        notice = alerts.Notifier(self.win, lambda ru, en: ru)
        notice.update(self.ready)
        pause = dict(job="new", state="paused", stage="LOW_MEMORY")
        notice.update(dict(pause, auto_wait={"at":1}))
        notice.update(dict(pause, stage="OWNER_PAUSE"))
        self.flash.assert_not_called()
        notice.update(pause)
        self.win.title.assert_called_with("Нужно ваше внимание · " + self.title)
        notice.update(dict(pause, state="writer"))
        self.win.title.assert_called_with(self.title)

    def test_foreground_mute_and_destroy(self):
        self.win.tk.call.return_value = str(self.win)+".child"
        self.notice.update(self.ready)
        self.win.tk.call.return_value = ""
        self.notice.update(self.ready)
        self.notice.update(dict(self.ready, state="expired"), enabled=False)
        self.notice.update(dict(self.ready, state="expired"))
        self.flash.assert_not_called()
        self.notice.update(self.ready)
        self.notice.update(self.ready, enabled=False)
        self.win.title.assert_called_with(self.title)
        self.notice._destroy(SimpleNamespace(widget=self.win))
        self.notice.update(dict(self.ready, job="other"))
        self.assertEqual(self.flash.call_count, 2)

    def test_desktop_offer_and_followup(self):
        turn = dict(job="j", runner="r", until=time.time()+180)
        job = dict(job="j", runner="r", state="reviewer", stage="DESKTOP_WAITING",
                   desktop_turn=turn)
        self.notice.update(job)
        self.win.title.assert_called_with("Waiting for Claude Desktop · " + self.title)
        self.notice.update(dict(job, desktop_link={"status":"opened"}))
        self.flash.assert_called_once_with(self.win, True)
        self.notice.update(dict(job, desktop_turn=dict(turn, lease="claimed")))
        self.notice.update(dict(job, desktop_turn=dict(turn, followup=True)))
        self.win.title.assert_called_with(self.title)
        self.assertEqual(self.flash.call_count, 2)

    def test_one_alert_for_a_completed_queue(self):
        session = SimpleNamespace(thread=Mock(), error=None, completed=2)
        session.thread.is_alive.return_value = True
        self.notice.update(self.ready, session=session)
        self.notice.update({}, session=session)
        self.flash.assert_not_called()
        session.thread.is_alive.return_value = False
        self.notice.update({}, session=session)
        self.notice.update({})
        self.win.title.assert_called_with("Check the queue · " + self.title)
        self.flash.assert_called_once_with(self.win, True)
        self.notice.update(dict(job="next", state="writer"))
        self.win.title.assert_called_with(self.title)

    def test_queue_error_is_generic(self):
        session = SimpleNamespace(thread=Mock(), error="sensitive", completed=0)
        session.thread.is_alive.return_value = False
        self.notice.update({}, session=session)
        self.notice.update({})
        self.win.title.assert_called_with("Action needed · " + self.title)
