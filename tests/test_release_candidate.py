"""Check release inputs in source and the actual payload in extracted MSI tests."""
import ast
import json
from pathlib import Path
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "packaging/build.py"


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def literal_version(name):
    tree = ast.parse(read(name))
    return next(ast.literal_eval(stmt.value) for stmt in tree.body
                if isinstance(stmt, ast.Assign) and isinstance(stmt.targets[0], ast.Name)
                and stmt.targets[0].id == "VERSION")


class ReleaseCandidate(unittest.TestCase):
    def test_server_and_diagnostics_report_the_same_version(self):
        version = literal_version("community.py")
        self.assertRegex(version, r"^1\.0\.0-beta\.\d+(?:\.\d+)?$")
        self.assertIn(f'const version="{version}"', read("tests/sdk.cjs"))
        diagnostics = [node for node in ast.walk(ast.parse(read("execution.py")))
                       if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Subscript)
                       and isinstance(node.targets[0].slice, ast.Constant)
                       and node.targets[0].slice.value == "localcommander"]
        self.assertEqual(len(diagnostics), 1)
        reported = next(kw.value for kw in diagnostics[0].value.keywords if kw.arg == "version")
        self.assertEqual(ast.literal_eval(reported), version)

    def test_release_identity(self):
        version = literal_version("community.py")
        if not BUILD.exists():
            self.assertTrue((ROOT / "python313._pth").is_file())
            self.assertTrue((ROOT / "tunnel/tunnel-client-runtime.exe").is_file())
            return
        self.assertEqual(literal_version("packaging/build.py"), version)
        self.assertEqual(json.loads(read("packaging/manifest.json"))["version"], version)
        registry = json.loads(read("packaging/registry.json"))
        self.assertEqual(registry["version"], version)
        package, = registry["packages"]
        self.assertTrue(package["identifier"].endswith(
            f"/download/v{version}/HelioTail-Community-{version}-win-x64.mcpb"))
        self.assertNotIn("fileSha256", package)  # Only known after packaging.
        self.assertIn('Version="0.10.19"', read("packaging/build.py"))  # Monotonic MSI sequence, independent of beta suffix.
        self.assertIn(f"tag=v{version}", read(".github/workflows/windows.yml"))

    def test_upgrade_inputs(self):
        for path in ("QUICKSTART_TEAMS.md", "assets/catalog.js", "assets/catalog.test.cjs"):
            self.assertTrue((ROOT / "docs" / path).is_file(), path)
        if not BUILD.exists():
            return
        version = literal_version("community.py")
        prefix, number = version.rsplit(".", 1)
        prior = prefix if version.count(".")==4 and number=="1" else f"{prefix}.{int(number) - 1}"
        lifecycle = read("packaging/lifecycle.ps1")
        self.assertIn(version, read("docs/RELEASE.md"))
        self.assertIn(f"published {prior.split('-',1)[1]} installers", read("docs/RELEASE.md"))
        self.assertIn(f"/blob/v{version}/docs/AGENT_TEAMS.md", read("docs/BETA.md"))
        self.assertNotIn(f"/blob/v{prior}/", read("docs/BETA.md"))
        self.assertIn(f"/download/v{prior}'", lifecycle)
        self.assertIn(f"HelioTail-Community-{prior}-x64-$lang.msi", lifecycle)
        self.assertIn(f"HelioTail-Community-{version}-x64-$lang.msi", lifecycle)
        self.assertIn(f'community.VERSION == "{version}"', lifecycle)
        product = read("packaging/build.py").split('sub(doc,"Product",Id="', 1)[1].split('"', 1)[0]
        self.assertRegex(product, r"^[A-F0-9-]{36}$")
        self.assertIn("{" + product + "}", read("packaging/verify.py"))
        self.assertIn(product, lifecycle)

    def test_offline_dependencies(self):
        if BUILD.exists():
            lock = read("packaging/windows.lock").splitlines()
            self.assertEqual([line.split(" ")[0] for line in lock], read("requirements.txt").splitlines())
            for line in lock:
                self.assertRegex(line, r" --hash=sha256:[a-f0-9]{64}$")
            packages = json.loads(read("packaging/test-js/package-lock.json"))["packages"]
            self.assertIn("node_modules/@playwright/test", packages)
            for name, row in packages.items():
                if name:
                    self.assertTrue(row["resolved"].startswith("https://registry.npmjs.org/"), name)
                    self.assertTrue(row["integrity"].startswith("sha512-"), name)
                    self.assertTrue(row.get("license"), name)
        else:
            with zipfile.ZipFile(ROOT / "test-js.zip") as bundle:
                self.assertEqual(bundle.read("TEST-JS-NOTICES.txt"),
                                 (ROOT / "notices/TEST-JS-NOTICES.txt").read_bytes())
            for lock in ("engine/test-wheels.lock", "engine/test-plugins.lock"):
                for line in read(lock).splitlines():
                    name = line.split("==")[0].replace("-", "_")
                    self.assertTrue(any((ROOT / "notices" / name).iterdir()), name)

    def test_engine_payload(self):
        if BUILD.exists():
            # Compare the fixed copy list to the engine directory. Do not copy
            # new files automatically, even if they have a recognised suffix.
            tree = ast.parse(read("packaging/build.py"))
            staged = {s.value for node in tree.body if isinstance(node, ast.For)
                      and isinstance(node.iter, ast.List) for s in node.iter.elts
                      if isinstance(s, ast.Constant) and s.value.startswith("engine/")}
            expected = {f"engine/{p.name}" for p in (ROOT / "engine").iterdir()
                        if p.suffix in {".py", ".cjs", ".lock"}}
            self.assertEqual(staged, expected)
        else:
            for module in ("team_view", "team_theme", "team_connections", "team_discovery", "team_metrics", "team_schedule", "owner_report", "link_health"):
                self.assertTrue((ROOT / f"engine/{module}.py").is_file(), module)
