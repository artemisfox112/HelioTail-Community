import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import clients
import configure
from controls import words


class ClientTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.path=self.home/"settings.json"
        self.entry={"command":"example","args":["two words"]}

    def test_roundtrip(self):
        for p in clients.locations(self.home,self.home).values():
            c=clients.plan(p,self.entry)
            self.assertFalse(p.exists())
            c.apply()
            self.assertEqual(json.loads(p.read_bytes())["mcpServers"][clients.KEY],self.entry)
            c.undo()
            self.assertFalse(p.exists())

    def test_merge_and_replace(self):
        original=b'\xef\xbb\xbf{"a":3,"mcpServers":{"other":{"command":"abc"}}}\r\n'
        self.path.write_bytes(original)
        c=clients.plan(self.path,self.entry)
        c.apply()
        obj=json.loads(self.path.read_bytes())
        self.assertEqual(obj["a"],3)
        self.assertEqual(obj["mcpServers"]["other"],{"command":"abc"})
        same=clients.plan(self.path,self.entry)
        self.assertEqual(same.new,same.old)
        replace=clients.plan(self.path,{"command":"changed"})
        with self.assertRaises(ValueError):
            replace.apply()
        replace.apply(True)
        replace.undo()
        c.undo()
        self.assertEqual(self.path.read_bytes(),original)

    def test_stale(self):
        c=clients.plan(self.path,self.entry)
        c.apply()
        self.path.write_bytes(b"{}")
        for method in (c.apply,c.undo):
            with self.assertRaises(ValueError):
                method()
            self.assertEqual(self.path.read_bytes(),b"{}")

    def test_invalid(self):
        for data in (b'{"v":1.1234567890123456789}',b'{"v":NaN}',b"[]",b"{",b'{"mcpServers":[]}',b'{"dup":0,"dup":1}',
                     b'{"mcpServers":{"localcommander-read":{}}}',b'\xff',b" "* (clients.MAX+1)):
            self.path.write_bytes(data)
            with self.assertRaises(ValueError):
                clients.plan(self.path,self.entry)
            self.assertEqual(self.path.read_bytes(),data)
        os.link(self.path,self.home/"link")
        with self.assertRaises(ValueError):
            clients.plan(self.path,self.entry)

    def test_compact_probe(self):
        entry=configure.configuration(self.home,"read","ru",compact=True)["mcpServers"]["localcommander-read"]
        self.assertEqual(clients.probe(entry,"read"),13)
        for profile in configure.PROFILES:
            with self.assertRaises(ValueError):
                configure.configuration(self.home,profile,"en",group=profile=="read",compact=True)

    def test_local_probe(self):
        self.assertEqual(words("ru")["setup"].keys(),words("en")["setup"].keys())
        for profile in configure.PROFILES:
            config=configure.configuration(self.home,profile,"en")
            entry=next(iter(config["mcpServers"].values()))
            self.assertGreater(clients.probe(entry,profile),0)
