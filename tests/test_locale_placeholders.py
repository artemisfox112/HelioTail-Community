"""Check locale paths and Python format fields without importing the desktop app."""

from collections import Counter
import json
from pathlib import Path
from string import Formatter
import unittest


LOCALES = Path(__file__).resolve().parents[1] / "locales"


def fields(message):
    # Anonymous fields have the empty name. Only literal text has name None.
    return Counter(name for _, name, _, _ in Formatter().parse(message) if name is not None)


def differences(en, ru, path=()):
    if isinstance(en, dict) and isinstance(ru, dict):
        for key in sorted(en.keys() | ru.keys()):
            child = path + (key,)
            if key not in en or key not in ru:
                missing = "en" if key not in en else "ru"
                yield f"{'.'.join(child)}: missing in {missing}"
            else:
                yield from differences(en[key], ru[key], child)
        return

    label = ".".join(path)
    if not isinstance(en, str) or not isinstance(ru, str):
        yield f"{label}: expected strings in both locales"
        return
    try:
        left, right = fields(en), fields(ru)
    except ValueError:
        yield f"{label}: invalid format string"
        return
    if left != right:
        yield f"{label}: placeholders differ (en={dict(left)}, ru={dict(right)})"


class LocalePlaceholders(unittest.TestCase):
    def test_production_locales(self):
        def read(language):
            return json.loads((LOCALES / f"{language}.json").read_text(encoding="utf-8"))

        problems = list(differences(read("en"), read("ru")))
        self.assertFalse(problems, "\n".join(problems))

    def test_missing_nested_key_in_either_language(self):
        full = {"setup": {"prompt": "Continue"}}
        empty = {"setup": {}}
        self.assertEqual(list(differences(full, empty)), ["setup.prompt: missing in ru"])
        self.assertEqual(list(differences(empty, full)), ["setup.prompt: missing in en"])

    def test_changed_fields(self):
        for en, ru in [("Restart {}", "Restart"), ("{name}", "{user}"),
                       ("{} {}", "{}"), ("{0}", "{1}"), ("{name} {name}", "{name}")]:
            with self.subTest(en=en, ru=ru):
                problems = list(differences({"setup": {"label": en}}, {"setup": {"label": ru}}))
                self.assertEqual(len(problems), 1)
                self.assertIn("setup.label: placeholders differ", problems[0])

    def test_reordering_and_literal_braces(self):
        en = {"label": "{name} {count:d} {{example}}"}
        ru = {"label": "{{пример}} {count:d} {name}"}
        self.assertEqual(list(differences(en, ru)), [])
