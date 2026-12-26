"""Private CPython runtime for the read-only Windows test container."""
from functools import lru_cache
import hashlib
import io
from itertools import chain
import json
import os
from pathlib import Path
import stat
import sys
import zipfile


def _plain(path, kind):
    info = path.lstat()
    return (kind(info.st_mode) and not getattr(info, "st_file_attributes", 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _sources(folder, top=True):
    # Walk checked directories only. Do not recurse into site-packages.
    for path in folder.iterdir():
        if top and path.stem not in sys.stdlib_module_names:
            continue
        if path.name in {"__pycache__", "test", "tests", "idlelib", "venv",
                          "ensurepip", "turtledemo", "lib2to3"}:
            continue
        if _plain(path, stat.S_ISDIR):
            yield from _sources(path, False)
        elif path.suffix == ".py" and _plain(path, stat.S_ISREG):
            yield path


@lru_cache(maxsize=1)
def _stdlib(base):
    packed = base / "python313.zip"
    try:
        regular = _plain(packed, stat.S_ISREG)
    except FileNotFoundError:
        regular = None
    if regular:
        return packed.read_bytes()
    source = base / "Lib"
    if regular is False or not _plain(source, stat.S_ISDIR):
        raise ValueError("TEST_RUNTIME_UNAVAILABLE")
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        for path in _sources(source):
            archive.write(path, path.relative_to(source).as_posix())
    return data.getvalue()


def node_runtime(project=None):
    """Read an owner-configured Node installation. Never search PATH or the project."""
    default = Path(os.environ.get("ProgramFiles", "")) / "nodejs" / "node.exe"
    path = Path(os.environ.get("HELIOTAIL_NODE", str(default)))
    try:
        if (not path.is_absolute() or path.drive.startswith("\\\\") or path.name.lower() != "node.exe"
                or path.resolve(strict=True) != path or not _plain(path, stat.S_ISREG)
                or project is not None and path.is_relative_to(project)
                or path.stat().st_size > 256 * 1024 * 1024):
            raise ValueError("NODE_UNAVAILABLE")
        data = path.read_bytes()
        return data, hashlib.sha256(data).hexdigest()
    except OSError:
        raise ValueError("NODE_UNAVAILABLE") from None


def stage_runtime(folder: Path, runner="unittest", node_hash=None, plugins=()) -> Path:
    """Stage a private interpreter and only the selected, trusted test libraries."""
    from team_dependencies import JS_FRAMEWORKS, archives, js_archive, plugin_archives, validate_plugins
    selected = validate_plugins(plugins)
    if selected and runner != "pytest":
        raise ValueError("BAD_TEST_SELECTION")
    if runner in ("node:test","typescript") or runner in JS_FRAMEWORKS:
        data, fingerprint = node_runtime()
        if node_hash is not None and fingerprint != node_hash:
            raise ValueError("NODE_CHANGED")
        exe = folder / "node.exe"
        exe.write_bytes(data)
        if runner in (*JS_FRAMEWORKS,"typescript"):
            with zipfile.ZipFile(io.BytesIO(js_archive())) as bundle:
                if runner=="typescript":
                    prefixes=("node_modules/typescript/","node_modules/@types/react","node_modules/csstype/")
                    bundle.extractall(folder,[n for n in bundle.namelist() if n.startswith(prefixes)])
                else:
                    bundle.extractall(folder)
        return exe
    base = Path(sys.base_prefix)
    if (sys.version_info[:2] != (3, 13) or base.resolve() != base
            or folder.resolve() != folder or not _plain(base / "DLLs", stat.S_ISDIR)):
        raise ValueError("TEST_RUNTIME_UNAVAILABLE")
    runtime = folder / "runtime"
    runtime.mkdir()
    dlls = runtime / "DLLs"
    dlls.mkdir()
    for name in ("python.exe", "python313.dll", "python3.dll",
                 "vcruntime140.dll", "vcruntime140_1.dll"):
        if not _plain(base / name, stat.S_ISREG):
            raise ValueError("TEST_RUNTIME_UNAVAILABLE")
        (runtime / name).write_bytes((base / name).read_bytes())
    for path in (base / "DLLs").iterdir():
        if (path.suffix == ".pyd" and path.stem in sys.stdlib_module_names
                or path.name in {"libcrypto-3.dll", "libssl-3.dll", "libffi-8.dll",
                                 "sqlite3.dll", "tcl86t.dll", "tk86t.dll"}):
            if _plain(path, stat.S_ISREG):
                (dlls / path.name).write_bytes(path.read_bytes())
    (runtime / "python313.zip").write_bytes(_stdlib(base))
    search = b"python313.zip\r\nDLLs\r\n"
    if runner == "pytest":
        for _, data in chain(archives(), plugin_archives(selected)):
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                archive.extractall(runtime / "pytest-packages")
        search += b"pytest-packages\r\n"
        (folder / "pytest.ini").write_bytes(b"[pytest]\n")
        (folder / "pytest-plugins.json").write_bytes(json.dumps(selected).encode("ascii"))
    (runtime / "python313._pth").write_bytes(search)
    return runtime / "python.exe"
