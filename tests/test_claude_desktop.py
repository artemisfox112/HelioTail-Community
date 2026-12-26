"""Verify the manual Agent Teams role snippet without a Claude account or settings."""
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
