"""Protocol and contract parity for the optional single-project read catalog."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import community as c
import compact_catalog as cc


def contract(value):
    if isinstance(value, dict):
        return {k: contract(v) for k, v in value.items() if k != "description"}
    if isinstance(value, list):
        return [contract(v) for v in value]
    return value


class CompactTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        (self.root / "note.txt").write_text("one\ntwo\n", encoding="utf8")
        self.s = c.Local(self.root, "read", compact=True)
        self.addCleanup(self.s.close)
        self.rpc("initialize", protocolVersion=c.PROTOCOLS[0])
        self.s.rpc(dict(jsonrpc="2.0", method="notifications/initialized"))

    def rpc(self, method, **params):
        return self.s.rpc(dict(jsonrpc="2.0", id=42, method=method, params=params))

    def test_exact_coverage(self):
        tools = self.rpc("tools/list")["result"]["tools"]
        self.assertEqual(len(tools), 13)
        originals = c.catalog("read")
        seen = []
        for tool in tools:
            name = tool["name"]
            schema = tool["inputSchema"]
            self.assertTrue(tool["annotations"]["readOnlyHint"])
            if name in cc.DIRECT:
                variants = [(None, schema)]
            else:
                self.assertEqual((schema["minProperties"], schema["maxProperties"]), (1, 1))
                variants = schema["properties"].items()
            for variant, fields in variants:
                payload = {"sentinel": 1}
                arguments = {variant: payload} if variant else payload
                with patch.object(self.s, "call", return_value=[]) as handler:
                    self.rpc("tools/call", name=name, arguments=arguments)
                    target = handler.call_args.args[0]
                    handler.assert_called_once_with(target, payload)
                self.assertEqual(contract(fields), contract(originals[target]["inputSchema"]))
                seen.append(target)
        self.assertCountEqual(seen, list(originals))

    def test_real_calls(self):
        for name, args, expected in [
            ("inspect_project", {"identity": {}}, "projects"),
            ("inspect_directory", {"listing": {}}, "entries"),
            ("inspect_paths", {"digest": {"path": "note.txt"}}, "sha256"),
            ("read_text", {"lines": {"path": "note.txt", "start_line": 2}}, "lines"),
            ("find_matches", {"within": {"path": "note.txt", "query": "two"}}, "matches"),
            ("compare_files", {"path": "note.txt", "other": "note.txt"}, "identical"),
        ]:
            with self.subTest(name=name):
                reply = self.rpc("tools/call", name=name, arguments=args)["result"]
                self.assertFalse(reply.get("isError"), reply)
                self.assertIn(expected, json.loads(reply["content"][0]["text"]))

    def test_invalid_calls(self):
        for args in [{}, {"lines": {}, "page": {}}, {"page": None}, {"create_file": {}},
                     {"page": {"path": "../note.txt"}}, {"page": {"path": "note.txt", "lines": 3}}]:
            reply = self.rpc("tools/call", name="read_text", arguments=args)
            self.assertTrue(reply["result"]["isError"])
        for name in ("create_file", "read_file", "desktop_click", "start_process"):
            self.assertEqual(self.rpc("tools/call", name=name, arguments={})["error"]["code"], -32602)
        for profile in ("edit", "develop", "desktop", "full"):
            with self.assertRaises(ValueError):
                cc.build(c.catalog(profile))
        self.assertEqual((self.root / "note.txt").read_text(), "one\ntwo\n")
