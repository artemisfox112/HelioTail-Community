from pathlib import Path
import tempfile
import unittest
import sys
import json
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community as c
import configure,clients
from saved_connection import Settings


class Groups(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        for k in ("One","Два",".private"):
            (self.root/k).mkdir()
            (self.root/k/"name.txt").write_text(k,"utf-8")
        self.s=c.Local(self.root,"read",group=True)
        self.addCleanup(self.s.close)

    def call(self,name,**kw):
        return json.loads(self.s.call(name,kw)[0]["text"])

    def test_isolation(self):
        self.assertEqual(self.call("project_list")["projects"],["One","Два"])
        self.assertEqual(self.call("project_find",query="ДВ")["projects"],["Два"])
        for proj in ("One","Два","One"):
            self.assertEqual(self.call("read_file",project=proj,path="name.txt")["text"],proj)
        for p in (None,"..","One/../Два",".private","unknown"):
            with self.assertRaises(ValueError):
                self.call("list_directory",project=p)
        self.assertNotIn("project",c.catalog("read")["read_file"]["inputSchema"]["properties"])

    def test_snapshot(self):
        (self.root/"New").mkdir()
        with self.assertRaises(ValueError):self.call("list_directory",project="New")
        (self.root/"One").rename(self.root/"Old")
        (self.root/"One").mkdir()
        with self.assertRaisesRegex(ValueError,"PROJECT_CHANGED"):
            self.call("list_directory",project="One")

    def test_group_full(self):
        owner=Mock()
        owner.review.return_value=False
        s=c.Local(self.root,"full",owner,True)
        self.addCleanup(s.close)
        self.assertEqual(len(s.tools),57)
        with self.assertRaisesRegex(ValueError,"OWNER_DENIED"):
            s.call("project_list",{})
        owner.review.return_value=True
        s.call("project_list",{})
        for name in ("One","Два"):
            s.call("list_directory",dict(project=name))
        self.assertEqual(owner.review.call_count,2)
        owner.active.return_value=False
        with self.assertRaisesRegex(ValueError,"CONTROL_REVOKED"):
            s.call("project_list",{})

    def test_probe(self):
        for profile in configure.PROFILES:
            config=configure.configuration(self.root,profile,"en",True)
            entry=next(iter(config["mcpServers"].values()))
            self.assertEqual(clients.probe(entry,profile),len(c.catalog(profile))+(0 if profile=="desktop" else 2))

    def test_fixed_group(self):
        import subsets
        with patch.object(subsets,"BASE",self.root/".state"):
            key=subsets.store(self.root,["One"])
            subsets.restrict(self.s.projects,key)
            self.assertEqual(self.call("project_list")["projects"],["One"])
            with self.assertRaises(ValueError):self.call("list_directory",project="Два")
            path=subsets.scope(self.root)/(key+".json")
            path.write_bytes(b"[]")
            with self.assertRaises(ValueError):subsets.restrict(self.s.projects,key)

    def test_saved(self):
        store=Settings(self.root)
        self.assertIsNone(store.load())
        store.save(str(self.root),"full","ru",True,"tunnel_example","synthetic-value")
        raw=store.path.read_bytes()
        self.assertNotIn(b"synthetic-value",raw)
        self.assertEqual(Settings(self.root).load()["key"],"synthetic-value")
        self.assertNotIn("grant",store.load())
        store.path.write_bytes(raw[:24])
        with self.assertRaises(OSError):store.load()
        store.forget()
        self.assertFalse(store.path.exists())
