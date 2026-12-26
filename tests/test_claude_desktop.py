"""Verify manual and automatic Agent Teams role snippets without a Claude account."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import community
import agent_teams
import team_view


class DesktopRole(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.project=self.base/"Проба MCP"
        self.project.mkdir()
        self.q=agent_teams.Queue(community.Workspace(self.project),self.base/"jobs.sqlite")

    def test_isolated_stdio_role(self):
        requests=[
            dict(method="initialize",params={"protocolVersion":"2025-03-26"},id=1),
            dict(method="notifications/initialized"),
            dict(method="tools/list",id=2),
            dict(method="tools/call",id=3,params=dict(name="delegate_task",arguments={"action":"claim"}))]
        data="".join(json.dumps(dict(jsonrpc="2.0",**r))+"\n" for r in requests).encode()
        for role in ("reviewer","writer"):
            config=json.loads(team_view.desktop_json(self.q,role))
            self.assertEqual(list(config["mcpServers"]),["heliotail-"+role])
            entry=config["mcpServers"]["heliotail-"+role]
            self.assertEqual(set(entry),{"command","args"})
            self.assertEqual(entry["args"][-4:],["--root",str(self.project),"--team-role",role])
            proc=subprocess.run([entry["command"],*entry["args"]],input=data,timeout=20,check=True,
                                capture_output=True,env=dict(os.environ,LOCALAPPDATA=str(self.base)))
            _,listing,answer=map(json.loads,proc.stdout.splitlines())
            self.assertEqual([x["name"] for x in listing["result"]["tools"]],["delegate_task"])
            self.assertEqual(json.loads(answer["result"]["content"][0]["text"]),{"state":"idle"})

    def test_hybrid_stdio_role(self):
        entry=json.loads(team_view.desktop_json(self.q,"desktop"))["mcpServers"]["heliotail-desktop"]
        self.assertEqual(entry["args"][-4:],["--root",str(self.project),"--team-role","desktop"])
        requests=[
            dict(method="initialize",params={"protocolVersion":"2025-03-26"},id=1),
            dict(method="notifications/initialized"),
            dict(method="tools/list",id=2)]
        data="".join(json.dumps(dict(jsonrpc="2.0",**r))+"\n" for r in requests).encode()
        proc=subprocess.run([entry["command"],*entry["args"]],input=data,timeout=20,check=True,
                            capture_output=True,env=dict(os.environ,LOCALAPPDATA=str(self.base)))
        _,listing=map(json.loads,proc.stdout.splitlines())
        self.assertEqual([x["name"] for x in listing["result"]["tools"]],["team_turn"])

    def test_chat_prompt_and_status(self):
        for tr in (lambda ru,en:ru,lambda ru,en:en):
            prompt=team_view.desktop_prompt(tr)
            for name in ("heliotail-desktop","team_turn","action=claim","job","lease","action=answer","text"):
                self.assertIn(name,prompt)
            self.assertNotIn(str(self.project),prompt)
            self.assertNotIn("delegate_task",prompt)
            self.assertIn("ready",prompt)
            with patch("team_status.time.time",return_value=1000):
                turn=dict(until=1600)
                job=dict(state="reviewer",desktop_turn=turn)
                hint=team_view.team_status.desktop_hint
                self.assertIn("10:00",hint(job,tr))
                turn.update(lease="private",until=1008.1)
                self.assertIn("0:09",hint(job,tr))
                self.assertNotIn("private",hint(job,tr))
                self.assertNotIn("0:09",hint(dict(job,state="ready"),tr))
            notice=team_view.team_schedule.desktop_notice(tr)
            self.assertIn("Claude Desktop",notice)
            self.assertIn("Free",notice)
            for stage in ("DESKTOP_WAITING","DESKTOP_WORKING","DESKTOP_BUSY",
                          "DESKTOP_TIMEOUT","DESKTOP_TOO_LARGE","DESKTOP_REJECTED"):
                state="writer" if stage in ("DESKTOP_WAITING","DESKTOP_WORKING") else "paused"
                text=team_view.team_status.guidance(dict(state=state,stage=stage),tr)
                self.assertTrue(text)
                self.assertNotIn(stage,text)

    def test_connect_requires_owner_consent(self):
        with patch("clients.locations",return_value={"claude":self.base/"settings.json"}), \
             patch("clients.plan_desktop") as plan, patch.object(team_view,"messagebox") as box:
            change=plan.return_value
            change.old,change.new,change.conflict=b"old",b"new",True
            box.askyesno.return_value=False
            team_view.configure_desktop(None,self.q,lambda ru,en:en)
            change.apply.assert_not_called()
            self.assertIn("Replace",box.askyesno.call_args.args[1])
            self.assertIn("heliotail-desktop",box.askyesno.call_args.args[1])
            box.askyesno.return_value=True
            team_view.configure_desktop(None,self.q,lambda ru,en:en)
            change.apply.assert_called_once_with(replace=True)
            change.apply.reset_mock()
            team_view.configure_desktop(None,self.q,lambda ru,en:en,True)
            change.apply.assert_not_called()
            change.conflict=False
            team_view.configure_desktop(None,self.q,lambda ru,en:en,True)
            change.apply.assert_called_once_with(replace=False)
            self.assertTrue(plan.call_args.kwargs["disconnect"])

    def test_gui_interpreter_and_scope(self):
        console=self.base/"python.exe"
        console.touch()
        with patch.object(sys,"executable",str(self.base/"pythonw.exe")):
            config=json.loads(team_view.desktop_json(self.q,"reviewer"))
            self.assertEqual(config["mcpServers"]["heliotail-reviewer"]["command"],str(console))
        with self.assertRaises(ValueError):
            team_view.desktop_json(self.q,"full")
        self.project.rename(self.base/"old")
        self.project.mkdir()
        with self.assertRaises(ValueError):
            team_view.desktop_json(self.q,"writer")
