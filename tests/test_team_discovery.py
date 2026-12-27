"""Local planning search and noninteractive team client diagnostics."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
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


class ClientDiscovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        self.q = SimpleNamespace(ws=SimpleNamespace(root=self.root))
        # Do not discover or launch clients on the computer running the tests.
        self.enterContext(patch.object(Path, "home", return_value=self.base))
        self.enterContext(patch.dict(os.environ, dict(LOCALAPPDATA=str(self.base), PATH=""), clear=True))
        self.popen = self.enterContext(patch.object(subprocess, "Popen", side_effect=AssertionError))

    def put(self, rel):
        path = self.base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture")
        return str(path)

    def status(self, provider, ru=False, **kwargs):
        return search.client_status(self.q, provider, lambda r, e: r if ru else e, **kwargs)

    def test_passive_suggestions_never_approve_cli(self):
        configured = self.put("custom/codex.exe")
        old = self.put("OpenAI/Codex/bin/0.9.0/codex.exe")
        new = self.put("OpenAI/Codex/bin/0.10.0/codex.exe")
        os.environ.update(HELIOTAIL_CODEX=configured, PATH=str(self.base / "custom"))
        with patch.object(search.clients, "executable") as approve:
            self.assertEqual(search.client_candidates(self.root, "Codex"), [configured, new, old])
            status = self.status("Codex")
            self.assertEqual((status["state"], status["path"]), ("found", configured))
            self.assertEqual(self.status("Codex", probe=True)["code"], "CHECK_CLI_PATH")
            approve.assert_not_called()
        self.popen.assert_not_called()

    def test_hex_desktop_folder_can_start_with_a_letter(self):
        binary = self.put("OpenAI/Codex/bin/abc1927d47feb423/codex.exe")
        self.assertIn(binary, search.client_candidates(self.root, "Codex"))
        self.popen.assert_not_called()

    def test_skip_project_relative_paths_and_wrong_desktop_exe(self):
        local = self.put("project/bin/claude.exe")
        desktop = self.put("Claude/app-1.0/claude.exe")
        self.put("external/claude.exe")
        os.environ.update(HELIOTAIL_CLAUDE=desktop,
                          PATH=os.pathsep.join([str(Path(local).parent), "external", "."]))
        self.assertEqual(self.status("Claude")["state"], "missing")
        for path in (local, desktop):
            binary = search.clients.executable(path, "Claude")
            self.assertEqual(self.status("Claude", binary=binary, probe=True)["code"], "CHECK_CLI_PATH")
        npm = self.put("npm/node_modules/@anthropic-ai/claude-code-win32-arm64/claude.exe")
        os.environ["APPDATA"] = str(self.base)
        self.assertEqual(self.status("Claude")["path"], npm)
        self.popen.assert_not_called()

    def test_requires_matching_file_hash_for_all_clients(self):
        for provider, (_, filename) in search.clients.CLI_NAMES.items():
            path = self.put("approved/" + filename)
            binary = search.clients.executable(path, provider)
            Path(path).write_bytes(b"changed")
            status = self.status(provider, probe=True, binary=binary)
            self.assertEqual(status["code"], "CLI_CHANGED")
            self.assertNotIn(path, str(status))
        self.popen.assert_not_called()

    def test_codex_local_options_only(self):
        binary = search.clients.executable(self.put("codex.exe"), "Codex")
        with patch.object(search.clients.Codex, "_probe",
                          side_effect=["  -c, --config <v>\n    --stdio\n", "codex-cli 0.123.0"]) as probe:
            status = self.status("Codex", probe=True, binary=binary)
        self.assertEqual(status["state"], "ok")
        self.assertIn("0.123.0", status["hint"])
        self.assertEqual([c.args for c in probe.call_args_list], [("app-server", "--help"), ("--version",)])
        with patch.object(search.clients.Codex, "_probe", return_value="  --other"):
            self.assertEqual(self.status("Codex", probe=True, binary=binary)["code"], "CODEX_UNSUPPORTED")

    def test_gemini_help_on_stderr_no_session_or_model(self):
        binary = search.clients.executable(self.put("agy.exe"), "Gemini")
        help_text = ("Usage: agy.exe acp [flags]\n  --stdio\n  --sandbox\n  --disable-telemetry\n"
                     "  --include-default-customizations bool\npersonal@example.com")
        with patch.object(search.clients.Gemini, "_probe", return_value=help_text) as probe:
            status = self.status("Gemini", probe=True, binary=binary)
            self.assertEqual(status["state"], "ok")
            self.assertNotIn("personal", str(status))
            self.assertEqual(probe.call_count, 1)
            self.assertEqual(probe.call_args.args, ("acp", "--help"))
            self.assertEqual(probe.call_args.kwargs["options"]["stderr"], subprocess.STDOUT)
            probe.return_value = help_text.replace("  --sandbox", "example: --sandbox")
            self.assertEqual(self.status("Gemini", probe=True, binary=binary)["code"], "GEMINI_UNSUPPORTED")

    def test_claude_code_auth_and_free_alternative(self):
        binary = search.clients.executable(self.put("claude.exe"), "Claude")
        with patch.object(search.clients, "check_claude") as probe:
            probe.return_value = dict(version="2.1.0", authenticated=False)
            status = self.status("Claude", ru=True, probe=True, binary=binary)
            self.assertEqual(status["code"], "CLAUDE_LOGIN_REQUIRED")
            self.assertIn("Claude Desktop", status["hint"])
            probe.return_value["authenticated"] = True
            self.assertEqual(self.status("Claude", probe=True, binary=binary)["state"], "ok")
            probe.side_effect = search.clients.ProviderError("CLAUDE_BILLING")
            self.assertEqual(self.status("Claude", probe=True, binary=binary)["state"], "attention")

    def test_desktop_checks_project_presence_only(self):
        desktop = search.clients.DESKTOP
        with patch.object(search.team_presence, "connected", return_value=False) as connected:
            self.assertEqual(search.client_candidates(self.root, desktop), [])
            self.assertEqual(self.status(desktop)["code"], "MCP_OFFLINE")
            connected.assert_called_once_with(self.q)
            connected.return_value = True
            self.assertEqual(self.status(desktop, probe=True)["code"], "MCP_ONLINE")
        self.popen.assert_not_called()

    def test_no_raw_diagnostics_and_honour_cancellation(self):
        binary = search.clients.executable(self.put("codex.exe"), "Codex")
        with patch.object(search.clients, "check_codex") as check:
            for exc in (OSError("private"), search.clients.ProviderError("private")):
                check.side_effect = exc
                status = self.status("Codex", probe=True, binary=binary)
                self.assertEqual(status["state"], "attention")
                self.assertNotIn("private", str(status))
            check.side_effect = InterruptedError()
            with self.assertRaises(InterruptedError):
                self.status("Codex", probe=True, binary=binary)
            stop = threading.Event()
            stop.set()
            check.reset_mock()
            with self.assertRaises(InterruptedError):
                self.status("Codex", probe=True, binary=binary, stop=stop)
            check.assert_not_called()
