"""Catalog text must never change which requests the server accepts."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import community as c
from tool_help import DESCRIPTIONS


def without_help(value):
    if isinstance(value, dict):
        return {k: without_help(v) for k, v in value.items() if k != "description"}
    if isinstance(value, list):
        return [without_help(item) for item in value]
    return value


class CatalogHelp(unittest.TestCase):
    def check_fields(self, schema):
        for key, prop in schema.get("properties", {}).items():
            self.assertTrue(prop.get("description", "").strip(), key)
            self.check_fields(prop)
        if "items" in schema:
            self.check_fields(schema["items"])

    def test_profiles(self):
        before = json.dumps(c.TOOLS, sort_keys=True)
        for profile, count in dict(read=25, edit=35, develop=49, desktop=6, full=55).items():
            with self.subTest(profile=profile):
                tools = c.catalog(profile)
                self.assertEqual(len(tools), count)
                self.assertEqual(len({t["description"] for t in tools.values()}), count)
                for name, tool in tools.items():
                    self.assertTrue(tool["description"].startswith(DESCRIPTIONS[name]))
                    self.check_fields(tool["inputSchema"])
                    if name in c.SCHEMAS:
                        self.assertEqual(without_help(tool["inputSchema"]), without_help(c.SCHEMAS[name]))
        self.assertEqual(set(c.catalog("full")), set(DESCRIPTIONS))
        self.assertEqual(json.dumps(c.TOOLS, sort_keys=True), before)

    def test_context(self):
        tools = c.catalog("full")
        def field(name, key):
            return tools[name]["inputSchema"]["properties"][key]["description"]
        self.assertIn("byte", field("read_output", "cursor").lower())
        self.assertIn("next_cursor", field("search_files", "cursor"))
        self.assertIn("entry", field("list_directory", "offset"))
        self.assertIn("character", field("read_file", "offset"))
        self.assertNotEqual(field("move_file", "path"), field("move_file", "destination"))
        self.assertIn("full session", tools["edit_file"]["description"])
        self.assertIn("this call", c.catalog("edit")["edit_file"]["description"])
        self.assertTrue(tools["credential_check"]["annotations"]["openWorldHint"])
        self.assertFalse(tools["desktop_request"]["annotations"]["readOnlyHint"])
