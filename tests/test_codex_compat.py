"""Codex launch negotiation without a real login, network or model prompt."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import tomllib
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
import team_clients as api

ALPHA = "Options:\r\n  -c, --config <key=value>\r\n      --stdio\r\n"
NATIVE = ALPHA + "      --log-dir <DIR>\r\n"


class CodexCompatibility(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        (home/"config.toml").write_text("[mcp_servers.local_test]\n", encoding="utf-8")
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(home), OPENAI_API_KEY="secret"))
        self.enterContext(patch.object(subprocess, "CREATE_NO_WINDOW", 0, create=True))
        self.stop = threading.Event()
        exe = home/"codex.exe"
        exe.write_bytes(b"fixture")
        self.binary = api.executable(exe, "Codex")
        self.client = api.Codex(str(exe), str(home), self.stop)

    def test_selects_transport_by_flags_and_retains_restrictions(self):
        for help_text, native in [(NATIVE, True), (ALPHA, False),
                (ALPHA+"   --log-dir-extra <path>\n   Example: --log-dir <path>\n",False)]:
            with self.subTest(help_text=help_text):
                c = self.client
                c.folder = r"C:\Проверка 17\temp"
                c._probe = Mock(return_value=help_text)
                c.launch = Mock()
                c.request = Mock(side_effect=[{},dict(account=dict(type="chatgpt"))])
                c.send = Mock()
                c.open()
                c.launch.assert_called_once()
                c._probe.assert_called_once_with("app-server","--help")
                flags = c.launch.call_args.args[0]
                self.assertEqual(flags[:2],["app-server","--stdio"])
                if native:
                    self.assertEqual(flags[2:4],["--log-dir",c.folder])
                else:
                    self.assertNotIn("--log-dir",flags)
                    self.assertEqual(flags[2],"-c")
                    self.assertEqual(tomllib.loads(flags[3]),dict(log_dir=c.folder))
                for entry in ("mcp_servers.local_test.enabled=false","features.shell_tool=false",
                              "features.multi_agent=false",'web_search="disabled"','model_provider="openai"'):
                    self.assertIn(entry,flags)
                self.assertEqual([x.args[0] for x in c.request.call_args_list],["initialize","account/read"])

    def test_unsupported_or_unparseable_help_never_launches_server(self):
        for help_text,code in [(ALPHA.replace("--stdio","--stdio-proxy"),"CODEX_UNSUPPORTED"),
                ("--stdio\n","CODEX_UNSUPPORTED"), ("private text", "CODEX_PROBE_FAILED")]:
            with patch.object(self.client,"_probe",return_value=help_text), patch.object(self.client,"launch") as launch:
                with self.assertRaisesRegex(api.ProviderError,"^"+code+"$"):
                    self.client.open()
                launch.assert_not_called()

    def test_probe_only_reports_validated_version_and_flag(self):
        for version,want in [("codex-cli 0.178.0-alpha.5","0.178.0-alpha.5"),
                             ("codex-cli 0.179.0\nprivate path","")]:
            with patch.object(api.Codex,"_probe",side_effect=[ALPHA,version]) as probe, \
                    patch.object(api.Codex,"launch") as launch:
                self.assertEqual(api.check_codex(self.binary,self.stop),dict(version=want,native_log=False))
                self.assertEqual([x.args for x in probe.call_args_list],[("app-server","--help"),("--version",)])
                launch.assert_not_called()

    def test_binary_replacement_rejected_before_probe(self):
        Path(self.binary[0]).write_bytes(b"changed")
        with patch.object(subprocess,"Popen") as start:
            with self.assertRaisesRegex(api.ProviderError,"^CLI_CHANGED$"):
                api.check_codex(self.binary,self.stop)
            with self.assertRaisesRegex(api.ProviderError,"^CLI_CHANGED$"):
                with api.connect("Codex",self.binary,self.stop):
                    self.fail("unexpected connection")
            start.assert_not_called()

    def test_check_output_is_bounded_and_no_client_text_in_errors(self):
        for data,rc in [(b"",0),(b"private",1),(b"x"*65537,0),(NATIVE.encode(),0)]:
            with patch.object(subprocess,"Popen") as popen:
                child=popen.return_value.__enter__.return_value
                child.poll.return_value=child.returncode=rc
                def simulate(cmd,**options):
                    self.assertEqual(cmd,[self.binary[0],"app-server","--help"])
                    self.assertNotIn("OPENAI_API_KEY",options["env"])
                    self.assertEqual(options["stdin"],subprocess.DEVNULL)
                    self.assertEqual(options["stderr"],subprocess.DEVNULL)
                    options["stdout"].write(data)
                    return popen.return_value
                popen.side_effect=simulate
                if data==NATIVE.encode():
                    self.assertTrue(self.client.supports_log_flag())
                else:
                    with self.assertRaisesRegex(api.ProviderError,"^CODEX_PROBE_FAILED$"):
                        self.client.supports_log_flag()

    def test_timeout_and_cancellation_stop_child(self):
        for cancel in (False,True):
            self.stop.clear()
            with patch.object(subprocess,"Popen") as popen, patch.object(api.time,"monotonic",side_effect=[1,10]):
                child=popen.return_value.__enter__.return_value
                def poll():
                    if cancel:
                        self.stop.set()
                    return None
                child.poll.side_effect=poll
                with self.assertRaises(InterruptedError if cancel else api.ProviderError) as err:
                    self.client.supports_log_flag()
                if not cancel:
                    self.assertEqual(str(err.exception),"CODEX_PROBE_TIMEOUT")
                child.kill.assert_called_once()

    def test_handshake_does_not_retry_or_relax_policy(self):
        for failure,code in [(api.ProviderError("CLI_CLOSED"),"CODEX_START_FAILED"),
                             (BrokenPipeError("private"),"CODEX_START_FAILED"),
                             (api.ProviderError("CLI_INITIALIZE"),"CODEX_PROTOCOL"),
                             (api.ProviderError("PERMISSION_DENIED"),"PERMISSION_DENIED")]:
            with patch.object(self.client,"_probe",return_value=NATIVE), \
                    patch.object(self.client,"launch") as launch, \
                    patch.object(self.client,"request",side_effect=failure):
                with self.assertRaisesRegex(api.ProviderError,"^"+code+"$"):
                    self.client.open()
                launch.assert_called_once()
