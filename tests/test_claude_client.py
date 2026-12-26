"""Offline transcript tests. No account data, provider or installed CLI required."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
import team_clients as api
import team_claude as cc

VERSION = "2.1.358 (Claude Code)"
HELP = "\n".join("  "+x+" <value>" for x in cc.FLAGS if x.startswith("--") and x!="--max-turns")
STATUS = dict(loggedIn=True, authMethod="claude.ai", apiProvider="firstParty", subscriptionType="max")
MODEL = "claude-sonnet-5-6"


def report():
    reset = (datetime.now(timezone.utc)+timedelta(hours=2)).isoformat()
    return dict(rate_limits_available=True, subscription_type="max", rate_limits={
        "five_hour":dict(utilization=0, resets_at=reset),
        "seven_day":dict(utilization=14, resets_at=reset),
        "seven_day_opus":dict(utilization=99, resets_at=reset),
        "seven_day_sonnet":dict(utilization=26.5, resets_at=reset)})


def success(seq, data):
    return dict(type="control_response", response=dict(request_id=str(seq), subtype="success", response=data))


def transcript():
    info = dict(account=dict(apiProvider="firstParty",subscriptionType="Claude Max",apiKeySource="none"),
                current_permission_mode="dontAsk",
                models=[dict(value="sonnet", resolvedModel=MODEL, supportedEffortLevels=["low","high"]),
                        dict(value="haiku", resolvedModel="claude-haiku-5-5"),
                        dict(value="--invalid", resolvedModel="claude-data")])
    settings = dict(applied=dict(apiProvider="firstParty", model=MODEL, effort="high"))
    return [dict(type="system",subtype="ui_invalidate"), success(1,info), success(2,settings),
            success(3,report())]


class ClaudeClient(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.exe = self.home/"claude.exe"
        self.exe.write_bytes(b"fixture")
        self.stop = threading.Event()
        self.enterContext(patch.object(subprocess,"CREATE_NO_WINDOW",0,create=True))
        self.bin = api.executable(self.exe,"Claude")

    def client(self, messages=(), status=None):
        c = cc.Claude(str(self.exe),str(self.home),self.stop)
        c._probe = Mock(side_effect=[VERSION, HELP, json.dumps(STATUS if status is None else status)])
        c.launch = Mock()
        c.send = Mock()
        c.receive = Mock(side_effect=messages)
        return c

    def test_existing_native_and_npm_installations(self):
        project = self.home/"project"
        project.mkdir()
        (project/"claude.exe").touch()
        with patch.object(Path,"home",return_value=self.home), patch.dict(
                os.environ,PATH=str(project), APPDATA=str(self.home)):
            self.assertIsNone(cc.installed(project))
            npm = self.home/"npm/node_modules/@anthropic-ai/claude-code-win32-x64/claude.exe"
            npm.parent.mkdir(parents=True)
            npm.touch()
            self.assertEqual(cc.installed(project),str(npm))
            native = self.home/".local/bin/claude.exe"
            native.parent.mkdir(parents=True)
            native.touch()
            self.assertEqual(cc.installed(project),str(native))

    def test_unknown_binary_or_changed_cli_never_runs(self):
        with patch.object(cc.Claude,"_probe") as probe:
            with self.assertRaisesRegex(api.ProviderError,"CHECK_CLI_PATH"):
                with api.connect("Other",self.bin,self.stop):
                    self.fail()
            self.exe.write_bytes(b"changed")
            with self.assertRaisesRegex(api.ProviderError,"CLI_CHANGED"):
                api.check_claude(self.bin,self.stop)
            c=self.client()
            c.path=str(self.home/"Claude/app-1.0/Claude.exe")
            with self.assertRaisesRegex(api.ProviderError,"CLAUDE_UNSUPPORTED"):
                c.diagnose()
            c._probe.assert_not_called()
            probe.assert_not_called()

    def test_check_does_not_log_identifiers_or_start_a_model(self):
        status=dict(STATUS,email="private",orgId="private")
        with patch.object(cc.Claude,"_probe",side_effect=[VERSION, HELP, json.dumps(status)]), \
                patch.object(cc.Claude,"launch") as start:
            self.assertEqual(api.check_claude(self.bin,self.stop), dict(version="2.1.358",authenticated=True))
            start.assert_not_called()

    def test_signed_out_missing_flags_and_external_billing(self):
        for status, error in (({"loggedIn":False},"LOGIN_REQUIRED"),(dict(STATUS,authMethod="api_key"),"BILLING"),
                              (dict(STATUS,subscriptionType="free"),"BILLING"),({},"UNSUPPORTED")):
            c=self.client(status=status)
            with self.assertRaisesRegex(api.ProviderError,"CLAUDE_"+error):
                c.open()
            c.launch.assert_not_called()
        c=self.client()
        c._probe.side_effect=[VERSION,HELP.replace("--safe-mode","--safe-mode-example")]
        with self.assertRaisesRegex(api.ProviderError,"UNSUPPORTED"):
            c.open()

    def test_credentials_not_in_child_environment(self):
        with patch.dict(os.environ, ANTHROPIC_API_KEY="key", CLAUDE_CODE_OAUTH_TOKEN="token",
                        ANTHROPIC_BASE_URL="endpoint",OTEL_EXPORTER_OTLP_HEADERS="secret",
                        HELIOTAIL_CLAUDE="cli"):
            env = self.client().options["env"]
            self.assertTrue(set(env).isdisjoint({"ANTHROPIC_API_KEY","CLAUDE_CODE_OAUTH_TOKEN",
                                                "ANTHROPIC_BASE_URL","OTEL_EXPORTER_OTLP_HEADERS","HELIOTAIL_CLAUDE"}))

    def test_catalog_supports_default_effort(self):
        c=self.client(transcript())
        c.open()
        self.assertEqual(c.catalog(),{"sonnet":["","low","high"],"haiku":[""]})
        self.assertFalse(any(x.kwargs.get("type")=="user" for x in c.send.call_args_list))

    def test_text_only_with_exact_model_and_one_turn(self):
        reply = dict(type="result",subtype="success",result='{"content":"ok"}',is_error=False,
                     modelUsage={MODEL:{}}, usage=dict(input_tokens=2,output_tokens=3,
                     cache_read_input_tokens=5,cache_creation_input_tokens=7))
        c=self.client([*transcript(),dict(type="system",subtype="init",model=MODEL,tools=[],mcp_servers=[]),
                       dict(type="assistant",message={"model":MODEL,"content":[{"type":"text","text":"ok"}]}),reply])
        c.open()
        c.prepare("sonnet","high")
        self.assertEqual(c.model,MODEL)
        flags=c.launch.call_args.args[0]
        self.assertEqual(flags[flags.index("--tools")+1],"")
        self.assertEqual(flags[flags.index("--permission-prompts")+1],"none")
        self.assertIn("--strict-mcp-config",flags)
        self.assertIn("--safe-mode",flags)
        self.assertNotIn("sensitive content",flags)
        self.assertEqual(c.limits()["week"][0],73.5)
        self.assertEqual(c.send.call_args.kwargs["request"],{"subtype":"get_usage","skip_behaviors":True})
        self.assertEqual(c.ask("sensitive content"),reply["result"])
        self.assertEqual(c.send.call_args.kwargs["message"],{"role":"user","content":"sensitive content"})
        self.assertEqual(c.usage["totalTokens"],17)
        with self.assertRaisesRegex(api.ProviderError,"QUOTA_STALE"):
            c.ask("again")

    def test_missing_limits_and_unknown_counts_are_not_assumed_free(self):
        for field in ("five_hour","seven_day"):
            for value in (None, float("nan"), -1, 200, True):
                data=report()
                data["rate_limits"][field]["utilization"]=value
                with self.assertRaisesRegex(api.ProviderError,"CLAUDE_USAGE_UNAVAILABLE"):
                    cc.quota(data,MODEL)
        data=report()
        data["rate_limits"]["five_hour"]["resets_at"]=None
        with self.assertRaisesRegex(api.ProviderError,"CLAUDE_USAGE_UNAVAILABLE"):
            cc.quota(data,MODEL)
        data=report()
        data["rate_limits"]["seven_day_sonnet"]["utilization"]=100
        with self.assertRaisesRegex(api.ProviderError,"CLAUDE_LIMIT"):
            cc.quota(data,MODEL)
        self.assertEqual(cc.usage_counts({"output_tokens":5}),{})
        c=self.client(transcript())
        c.prepare()
        with self.assertRaisesRegex(api.ProviderError,"QUOTA_STALE"):
            c.ask("not ready")

    def test_model_effort_or_account_changed(self):
        for key,value in (("model","claude-opus-5-6"),("effort","low"),("apiProvider","bedrock")):
            stream=transcript()
            stream[2]["response"]["response"]["applied"][key]=value
            c=self.client(stream)
            c.open()
            with self.assertRaisesRegex(api.ProviderError,"MODEL_MISMATCH|CLAUDE_BILLING"):
                c.prepare("sonnet","high")
        c=self.client(transcript())
        with self.assertRaisesRegex(api.ProviderError,"MODEL_UNAVAILABLE"):
            c.prepare("--bad-flag")
        c.launch.assert_not_called()

    def test_tool_requests_overages_and_error_results_are_refused(self):
        for event, code in ((dict(type="control_request"),"PERMISSION_DENIED"),
                (dict(type="system",subtype="init",tools=["Bash"]),"TOOLS_DENIED"),
                (dict(type="assistant",message={"content":[{"type":"tool_use"}]}),"TOOLS_DENIED"),
                (dict(type="rate_limit_event",rate_limit_info={"status":"rejected"}),"CLAUDE_LIMIT"),
                (dict(type="rate_limit_event",rate_limit_info={"isUsingOverage":True}),"CLAUDE_BILLING"),
                (dict(type="result",is_error=True,result="private"),"CLAUDE_REQUEST_FAILED"),
                (dict(type="result",subtype="success",modelUsage={"other":{}}),"MODEL_MISMATCH")):
            c=self.client([*transcript(),event])
            c.prepare()
            c.limits()
            with self.assertRaisesRegex(api.ProviderError,"^"+code+"$"):
                c.ask("check")


if __name__=="__main__":
    unittest.main()
