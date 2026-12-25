"""Private CPython runtime for the read-only Windows test container."""
from functools import lru_cache
import io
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


def stage_runtime(folder: Path) -> Path:
    """Stage only interpreter files, never application modules or third-party packages."""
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
    (runtime / "python313._pth").write_bytes(b"python313.zip\r\nDLLs\r\n")
    return runtime / "python.exe"
