"""Connections dialog state without a display or an installed CLI."""
from pathlib import Path
from queue import SimpleQueue
import sys
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import community
import team_connections as ui


class ClientSelection(unittest.TestCase):
    def setUp(self):
        self.a, self.b = (str(Path(name) / "codex.exe") for name in ("first", "other"))
        self.bins = {"Codex": (self.a, "one"), "Gemini": ("agy.exe", "other")}
        self.pending = {}
        self.scan = self.enterContext(patch.object(ui, "client_candidates",
                                                   return_value=[self.a, self.b, self.a]))
        self.worker = self.enterContext(patch.object(ui, "Thread"))
        self.dialog = self.open()

    def open(self):
        c = ui.Clients.__new__(ui.Clients)
        c.tr = lambda ru, en: en
        c.q = SimpleNamespace(ws=SimpleNamespace(root=Path.cwd()))
        c.provider = "Codex"
        c.binaries, c.pending, c.history = self.bins, self.pending, {}
        c.timer = c.checking = None
        c.stop, c.out, c.tabs = Event(), SimpleQueue(), {}
        for key in ("window", "browse", "pick", "bar", "details", "label", "hint",
                    "notice", "path", "action", "reset", "rescan"):
            setattr(c, key, Mock())
        c.path.current.return_value = 0
        c.scan()
        return c

    def finish(self, binary, state):
        self.dialog.out.put((binary, dict(state=state, label="probe", hint="result")))
        self.dialog.poll()

    def test_choice_survives_rescan_and_close_without_reusing_old_approval(self):
        c = self.dialog
        self.assertEqual(c.options, [self.a, self.b])
        self.assertEqual(c.label.configure.call_args.kwargs["text"], "Selected for launch")
        c.path.current.return_value = 1
        c.changed()
        self.assertEqual(c.label.configure.call_args.kwargs["text"], "Check required")
        self.assertNotIn("Codex", self.bins)
        c._close(SimpleNamespace(widget=c.window))
        c = self.open()
        self.scan.return_value = [self.a]
        c.refresh()
        self.assertEqual(c.options, [self.b, self.a])
        self.assertEqual(self.pending, {"Codex": self.b})
        c.clear()
        self.assertEqual(c.options, [self.a])
        self.assertEqual(self.pending, {})
        self.assertEqual(self.bins, {"Gemini": ("agy.exe", "other")})
        self.worker.assert_not_called()

    def test_browse_and_failed_check_require_explicit_recheck(self):
        c = self.dialog
        with patch.object(ui.filedialog, "askopenfilename", return_value=self.b):
            c.choose()
        self.assertEqual(c.options, [self.b, self.a])
        self.assertNotIn("Codex", self.bins)
        c.check()
        c.check()
        c.clear()
        c.refresh()
        self.worker.assert_called_once()
        self.finish(None, "attention")
        self.assertNotIn("Codex", self.bins)
        self.assertEqual(self.pending, {"Codex": self.b})
        c.check()
        self.finish((self.b, "two"), "ok")
        self.assertFalse(self.pending)
        self.assertEqual(self.bins["Codex"], (self.b, "two"))

    def test_late_result_cannot_approve_different_selection(self):
        c = self.dialog
        c.check()
        c.path.current.return_value = 1
        c.changed()
        self.finish((self.a, "one"), "ok")
        self.assertEqual(self.pending, {"Codex": self.b})
        self.assertNotIn("Codex", self.bins)

    def test_close_cancels_poll_and_does_not_restore_approval(self):
        c = self.dialog
        c.check()
        c._close(SimpleNamespace(widget=c.window))
        c.window.after_cancel.assert_called_once()
        self.finish((self.a, "one"), "ok")
        self.assertNotIn("Codex", self.bins)
        self.assertEqual(self.pending, {"Codex": self.a})
