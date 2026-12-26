"""Local planning search exercises the project's normal workspace policy."""
import hashlib
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import team_discovery as search


class Discovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.ws=community.Workspace(self.root)

    def put(self,name,text="unused"):
        path=self.root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(text.encode() if isinstance(text,str) else text)

    def test_selection_bounds_and_routing(self):
        from team_plan_view import suggest
        rows=[dict(path=str(i),score=score,size=size) for i,(score,size) in
              enumerate([(50,40000),(45,20000),(45,30000),(40,12000),(38,6000),(0,1),(0,1)])]
        self.assertEqual(suggest(rows,"Split"),{"0":"Codex","1":"Gemini","2":"Gemini","3":"Codex","4":"Gemini"})
        self.assertEqual(suggest(rows[-2:],"Gemini"),{})
        many=[dict(path=str(i),score=6,size=1) for i in range(50)]
        self.assertEqual(list(suggest(many,"Gemini").values()),["Gemini"]*48)

    def test_theme_and_no_snippets(self):
        for name in ("src/main.js","index.html","README.md"):
            self.put(name)
        data="body { color: red } /* личная запись */"
        self.put("styles.css",data)
        for goal in ("Добавь тёмную тему","Add dark theme"):
            rows,cut=search.discover(self.ws,goal)
            self.assertFalse(cut)
            self.assertEqual({r["path"] for r in rows if r["score"]},
                             {"styles.css","src/main.js","index.html"})
            first=rows[0]
            self.assertEqual(first["path"],"styles.css")
            self.assertEqual(first["revision"],hashlib.sha256(data.encode()).hexdigest())
            self.assertEqual(first["size"],len(data.encode()))
            self.assertNotIn("личная",str(rows))

    def test_query_and_order(self):
        self.put("engine/team_summary.py","def progress_line(): pass")
        self.put("other/team_summary.py")
        self.put("engine/team_clients.py")
        self.put("locales/ru.json")
        self.put("other/page.py","class Invoices: pass")
        for goal,name in (("Покажи прогресс в Agent Teams","engine/team_summary.py"),
                          ("Измени русский перевод","locales/ru.json"),
                          ("Check invoices","other/page.py"),
                          ("Please fix other/team_summary.py","other/team_summary.py")):
            rows,cut=search.discover(self.ws,goal)
            self.assertEqual(rows[0]["path"],name)
            self.assertTrue(rows[0]["reason"])

    def test_implementation_before_docs(self):
        for p in ["docs/AGENT_TEAMS.md","tests/test_agent_teams.py","engine/agent_teams.py",
                  "engine/team_summary.py","engine/team_view.py"]:
            self.put(p,"agent teams progress")
        rows,_=search.discover(self.ws,"Покажи прогресс в Agent Teams")
        self.assertEqual({r["path"] for r in rows[:2]}, {"engine/team_summary.py","engine/team_view.py"})
        rows,_=search.discover(self.ws,"Обнови docs/AGENT_TEAMS.md")
        self.assertEqual(rows[0]["path"],"docs/AGENT_TEAMS.md")

    def test_filters_before_reading(self):
        for name in (".git/refs.txt","dist/index.js","vendor/demo.css","credentials.json",
                     "node_modules/src/app.js","db/API-key.json","config.json","tmp.min.js",
                     "secret/README.md",".env.txt","debug.exe","build/main.py","private.json"):
            self.assertFalse(search.eligible(name),name)
            self.put(name)
        for bad in ("../a.py","a/../b.txt","C:/win.py","a//b.py","/a.py","a\\b.py",None):
            self.assertFalse(search.eligible(bad))
        self.put("big.py","x"*480001)
        self.put("bad.txt",b"\xff")
        self.put("app.js")
        with patch.object(self.ws,"read",wraps=self.ws.read) as read:
            rows,_=search.discover(self.ws,"app.js")
            self.assertEqual([r["path"] for r in rows],["app.js"])
            self.assertEqual({c.args[0].name for c in read.call_args_list},{"bad.txt","app.js"})

    def test_cancel_and_bounds(self):
        stop=threading.Event()
        stop.set()
        with self.assertRaises(InterruptedError):
            search.discover(self.ws,"Search",stop)
        for i in range(67):
            self.put(f"item{i}.py")
        rows,cut=search.discover(self.ws,"find item9.py")
        self.assertEqual(len(rows),64)
        self.assertTrue(cut)
        with patch.object(search,"MAX_READS",1):
            rows,cut=search.discover(self.ws,"find item9.py")
            self.assertEqual([r["path"] for r in rows],["item9.py"])
            self.assertTrue(cut)

    def test_still_checks_workspace(self):
        self.put("outer.py")
        validate=self.ws.path
        def deny(name):
            if name=="outer.py":
                raise ValueError("LINK_OR_SPECIAL_FILE")
            return validate(name)
        with patch.object(self.ws,"path",side_effect=deny),patch.object(self.ws,"read") as read:
            rows,_=search.discover(self.ws,"outer.py")
            self.assertFalse(rows)
            read.assert_not_called()
