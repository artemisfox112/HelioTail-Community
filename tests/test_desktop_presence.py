"""Presence is a local MCP handshake hint, separate from the task queue."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"engine")]
import team_presence as presence

INIT=dict(jsonrpc="2.0",method="initialize",params={"protocolVersion":"2025-03-26"},id=1)
READY=dict(jsonrpc="2.0",method="notifications/initialized")
LIST=dict(jsonrpc="2.0",method="tools/list",id=2)


class EventProbe(unittest.TestCase):
    def test_scoped_name_and_non_creating_probe(self):
        q=SimpleNamespace(root="private-project",identity=lambda:"private-project",db=ROOT/"private.sqlite")
        api=Mock()
        api.OpenEventW.return_value=17
        api.CreateEventW.return_value=18
        with patch.object(presence,"_kernel",return_value=api):
            self.assertTrue(presence.connected(q))
            api.CreateEventW.assert_not_called()
            api.CloseHandle.assert_called_once_with(17)
            name=api.OpenEventW.call_args.args[-1]
            self.assertTrue(name.startswith("Local\\"))
            self.assertNotIn("private",name)
            handle=presence.advertise(q)
            api.CreateEventW.assert_called_once_with(None,True,True,name)
            presence.release(handle)
            api.CloseHandle.assert_called_with(18)
            with patch.object(presence,"__file__",str(ROOT/"copy"/"team_presence.py")):
                self.assertNotEqual(presence._name(q),name)
            q.identity=lambda:"replaced"
            self.assertFalse(presence.connected(q))
            self.assertIsNone(presence.advertise(q))

    def test_unavailable_signal_is_optional(self):
        with patch.object(presence,"_kernel",side_effect=OSError()):
            self.assertFalse(presence.connected(None))
            self.assertIsNone(presence.advertise(None))
            presence.release(None)
        if os.name!="nt":
            self.assertFalse(presence.connected(None))
            self.assertIsNone(presence.advertise(None))


@unittest.skipUnless(os.name=="nt","Windows session-local events")
class WindowsPresence(unittest.TestCase):
    def setUp(self):
        import community
        import agent_teams
        self.base=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root=self.base/"Проба MCP"
        self.root.mkdir()
        other=self.base/"other"
        other.mkdir()
        self.enterContext(patch.object(agent_teams,"BASE",self.base/"LocalCommanderCommunity"))
        self.q=agent_teams.Queue(community.Workspace(self.root))
        self.other=agent_teams.Queue(community.Workspace(other))
        self.copy=agent_teams.Queue(self.q.ws,self.base/"other.sqlite")

    def test_only_desktop_after_handshake(self):
        import community
        for role in (None,"writer","reviewer","desktop"):
            with self.subTest(role=role):
                local=community.Local(self.root,"read",team_role=role)
                try:
                    local.rpc(READY)
                    local.rpc(INIT)
                    self.assertFalse(presence.connected(self.q))
                    local.rpc(READY)
                    local.rpc(READY)
                    self.assertEqual(presence.connected(self.q),role=="desktop")
                finally:
                    local.close()
                self.assertFalse(presence.connected(self.q))

    def start_server(self):
        command=[sys.executable,"-I","-B","-X","utf8",str(ROOT/"community.py"),
                 "--root",str(self.root),"--team-role","desktop"]
        proc=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              env=dict(os.environ,LOCALAPPDATA=str(self.base)))
        def cleanup():
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
            for stream in (proc.stdin,proc.stdout,proc.stderr):
                stream.close()
        self.addCleanup(cleanup)
        proc.stdin.write(b"".join(json.dumps(msg).encode()+b"\n" for msg in (INIT,READY,LIST)))
        proc.stdin.flush()
        until=time.monotonic()+15
        while not presence.connected(self.q):
            self.assertIsNone(proc.poll(),"MCP server exited before initialization")
            self.assertLess(time.monotonic(),until,"Missing desktop MCP presence")
            time.sleep(.04)
        return proc

    def test_closed_pipe_releases_presence_without_files_or_extra_tools(self):
        self.assertFalse(presence.connected(self.q))
        proc=self.start_server()
        self.assertFalse(presence.connected(self.other))
        self.assertFalse(presence.connected(self.copy))
        # communicate closes stdin, so the real server exits via its normal EOF path.
        output,_=proc.communicate(timeout=15)
        self.assertEqual(proc.returncode,0)
        self.assertFalse(presence.connected(self.q))
        _,listing=map(json.loads,output.splitlines())
        self.assertEqual([t["name"] for t in listing["result"]["tools"]],["team_turn"])
        self.assertFalse(any(p.is_file() for p in self.base.rglob("*")))

    def test_process_exit_and_multiple_holders(self):
        proc=self.start_server()
        handle=presence.advertise(self.q)
        try:
            self.assertIsNotNone(handle)
            proc.kill()
            proc.wait(timeout=10)
            self.assertTrue(presence.connected(self.q))
        finally:
            presence.release(handle)
        self.assertFalse(presence.connected(self.q))
