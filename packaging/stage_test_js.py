"""Assemble the offline JavaScript and Playwright payload from npm ci, without lifecycle scripts."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "packaging" / "test-js"
OUTPUT = ROOT / ".venv" / "test-js.zip"


def prepare(source):
    lock = (CONFIG / "package-lock.json").read_bytes()
    if any((source / name).read_bytes() != (CONFIG / name).read_bytes()
           for name in ("package-lock.json", "package.json")):
        raise ValueError("Unexpected test dependency inputs")
    items = json.loads(lock)["packages"]
    notices = []
    members = []
    modules = source / "node_modules"
    for path in modules.rglob("*"):
        if path.is_symlink() or path.is_junction():
            raise ValueError("Link in test dependency tree")
        if not path.is_file() or path.name == ".package-lock.json":
            continue
        name = path.relative_to(source).as_posix()
        if path.suffix in (".js", ".json", ".cjs", ".mjs", ".node", ".wasm") or name.endswith(".d.ts"):
            members.append(name)
        elif path.name.upper().startswith(("LICENSE", "LICENCE", "NOTICE", "COPYING", "THIRDPARTYNOTICE")) or path.name.endswith(".LICENSE"):
            notices.append(name)
    summary = []
    for key, entry in sorted(items.items()):
        if not key:
            continue
        if not entry["resolved"].startswith("https://registry.npmjs.org/") or not entry["integrity"].startswith("sha512-"):
            raise ValueError("Unpinned package")
        if (source / key).is_dir():
            summary.append(key+" "+entry["version"]+" "+entry.get("license", "see package notices"))
        elif not entry.get("optional"):
            raise ValueError("Required module missing: "+key)
    if not notices or not members:
        raise ValueError("Missing test modules or notices")
    # Fixed paths, timestamps and order. The runtime verifies the exact payload
    # before opening it. Compression is handled by the outer installer or ZIP.
    with zipfile.ZipFile(OUTPUT, "w") as archive:
        def add(name, data):
            info = zipfile.ZipInfo(name)
            info.create_system = 0
            info.external_attr = 0x20
            archive.writestr(info, data)
        for name in sorted(members):
            add(name, (source / name).read_bytes())
        text = "\n".join(summary)+"\n"
        for name in sorted(notices):
            text += "\n===== "+name+" =====\n"+(source / name).read_bytes().decode("utf-8-sig", "replace")+"\n"
        add("TEST-JS-NOTICES.txt", text.encode("utf8"))
    print(len(summary), "packages", len(members), "files", len(notices), "notices")
    sys.path.insert(0,str(ROOT / "engine"))
    from team_dependencies import JS_DIGEST
    digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()
    if digest != JS_DIGEST:
        raise ValueError(f"Unverified JavaScript payload {digest}")
    print(digest)


if __name__ == "__main__":
    prepare(Path(sys.argv[1]).resolve())
