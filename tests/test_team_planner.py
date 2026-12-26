"""Verify planning without contacting a provider or sending source data."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import community
from team_planner import ProviderError, refine


class Planner(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(path=p, size=410000, score=987, revision="private digest",
                          reason="private reason", text="private source")
                     for p in ("src/ui.js", "style.css", "index.html")]
        self.item = dict(path="style.css", provider="Codex", task="Set the palette")
        self.raw = json.dumps({"items": [self.item]})
        self.stop = threading.Event()
        self.prompts = []
        self.connected = []
        self.windows = {k: [80, time.time()+900] for k in ("week", "5h")}
        self.cancel_at = ""

    @contextmanager
    def factory(self, provider, binary, stop):
        self.connected.append(provider)
        outer = self
        class Client:
            model = "test"
            usage = {"totalTokens": 30}
            def prepare(self):
                pass
            def limits(self):
                if outer.cancel_at == "limits":
                    stop.set()
                return outer.windows
            def ask(self, prompt):
                outer.prompts.append(prompt)
                if outer.cancel_at == "ask":
                    stop.set()
                return outer.raw
        yield Client()

    def plan(self, **kw):
        args = dict(rows=self.rows, goal="Dark theme", writer="Codex", provider="Gemini",
                    binary=None, reserve=10, stop=self.stop, lang="en", factory=self.factory)
        args.update(kw)
        return refine(**args)

    def test_only_goal_and_paths_are_shared(self):
        items, receipt = self.plan()
        self.assertEqual(items, [self.item])
        self.assertEqual(receipt, dict(provider="Gemini", model="test",
                                       usage={"totalTokens": 30}, quotas=self.windows))
        self.assertEqual(self.connected, ["Gemini"])
        prompt, = self.prompts
        self.assertNotIn("private", prompt)
        self.assertEqual(json.loads(prompt.split("\n", 1)[1]),
                         dict(goal="Dark theme", paths=[r["path"] for r in self.rows]))

    def test_mixed_writers_russian(self):
        items = [dict(self.item, task="Добавить палитру"),
                 dict(path="src/ui.js", provider="Gemini", task="Переключать тему")]
        self.raw = json.dumps(dict(items=items))
        self.assertEqual(self.plan(writer="Split", lang="ru", goal="Тёмная тема")[0], items)

    def test_invalid_inputs_never_open_client(self):
        for kwargs in (dict(rows=[]), dict(rows=self.rows*9), dict(goal="  "), dict(goal="x"*2001),
                       dict(reserve=True), dict(reserve=0), dict(provider="Split"), dict(writer="unknown"),
                       dict(rows=[self.rows[0], self.rows[0]]), dict(rows=[dict(path="x.js", size=480001)]),
                       *(dict(rows=[dict(path=p, size=5)]) for p in
                         ("../a.py", "C:/src/app.js", ".env.json", "/outside.py", "vendor/a.py"))):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.plan(**kwargs)
        self.assertFalse(self.connected)

    def test_invalid_replies_are_not_used_or_retried(self):
        row = self.item
        bad = [[], [row, row], [dict(row, path="../style.css")], [dict(row, path="new.py")],
               [dict(row, path=[])], [dict(row, provider="Gemini")], [dict(row, command="no")],
               [dict(row, task="")], [dict(row, task="first\nsecond")], [dict(row, task="x"*401)],
               [dict(row, task="русский")], [dict(row, path=r["path"]) for r in self.rows]]
        for raw in ('private reply', '{}', '{"items":[],"items":['+json.dumps(row)+']}',
                    json.dumps({"items": [row], "extra": True}),
                    *(json.dumps({"items": items}) for items in bad)):
            self.raw = raw
            before = len(self.prompts)
            with self.subTest(raw=raw), self.assertRaisesRegex(ProviderError, "^BAD_PLAN$"):
                self.plan()
            self.assertEqual(len(self.prompts), before+1)

    def test_quota_block(self):
        self.windows["week"][0] = 10
        with self.assertRaisesRegex(ProviderError, "RESERVE_REACHED"):
            self.plan()
        del self.windows["5h"]
        with self.assertRaisesRegex(ProviderError, "QUOTA_MISSING"):
            self.plan()
        self.assertFalse(self.prompts)

    def test_cancel_before_and_during_planning(self):
        self.stop.set()
        with self.assertRaises(InterruptedError):
            self.plan()
        self.assertFalse(self.connected)
        for stage in ("limits", "ask"):
            self.stop.clear()
            self.cancel_at = stage
            with self.assertRaises(InterruptedError):
                self.plan()
            self.assertEqual(len(self.prompts), int(stage == "ask"))
