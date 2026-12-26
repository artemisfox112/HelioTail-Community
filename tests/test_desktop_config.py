import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import clients


class DesktopConfig(unittest.TestCase):
    def setUp(self):
        folder=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path=folder/"config.json"
        self.other={"mcpServers":{"personal":{"command":"local"}}, "preference":"пример"}
        self.path.write_text(json.dumps(self.other), encoding="utf-8")
        self.entry=dict(command=sys.executable,args=["-I","-B","-X","utf8","community.py",
                        "--root",str(folder),"--team-role","desktop"])

    def test_isolated_connect_repeat_disconnect(self):
        change=clients.plan_desktop(self.path,self.entry)
        self.assertFalse(change.conflict)
        self.assertEqual(self.path.read_bytes(),change.old)
        change.apply()
        same=clients.plan_desktop(self.path,self.entry)
        self.assertEqual(same.old,same.new)
        remove=clients.plan_desktop(self.path,self.entry,disconnect=True)
        remove.apply()
        self.assertEqual(json.loads(self.path.read_bytes()),self.other)

    def test_conflict_requires_explicit_owner_choice(self):
        clients.plan_desktop(self.path,self.entry).apply()
        self.entry["args"][6]+="2"
        with self.assertRaises(ValueError):
            clients.plan_desktop(self.path,self.entry,disconnect=True)
        conflict=clients.plan_desktop(self.path,self.entry)
        self.assertTrue(conflict.conflict)
        with self.assertRaises(ValueError):
            conflict.apply()
        conflict.apply(replace=True)
        with self.assertRaises(ValueError):
            clients.plan_desktop(self.path,dict(self.entry,args=["--profile","full"]))

    def test_race_and_invalid_json_fail_closed(self):
        plan=clients.plan_desktop(self.path,self.entry)
        for data in ('{"mcpServers":true}', '{"a":1,"a":2}', '{'):
            self.path.write_text(data, encoding="utf-8")
            with self.assertRaises(ValueError):
                plan.apply()
            with self.assertRaises(ValueError):
                clients.plan_desktop(self.path,self.entry)
            self.assertEqual(data,self.path.read_text(encoding="utf-8"))
