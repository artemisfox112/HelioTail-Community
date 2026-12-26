"""Pinned, offline test dependencies shared by the Windows builder and runner."""
import hashlib
from pathlib import Path
import re


ENGINE = Path(__file__).resolve().parent
ROOT = ENGINE.parent
PLUGINS = ("pytest-asyncio", "pytest-mock")
JS_FRAMEWORKS = ("jest", "vitest")
JS_DIGEST = "991c409ffffe154682805802b2f2cb65a3e1b86aff679a81633caf4b77b1082a"
_BASE = {"pytest", "pluggy", "iniconfig", "packaging", "colorama", "pygments"}


def validate_plugins(plugins):
    if (type(plugins) not in (tuple, list) or len(plugins) > len(PLUGINS)
            or any(type(p) is not str or p not in PLUGINS for p in plugins)
            or len(set(plugins)) != len(plugins)):
        raise ValueError("BAD_TEST_SELECTION")
    return tuple(p for p in PLUGINS if p in plugins)


def _archives(lock, allowed, selected):
    wheels = ROOT / "test-wheels"
    if not wheels.exists():
        wheels = ROOT / ".venv" / "test-wheels"
    seen = set()
    for line in (ENGINE / lock).read_text("ascii").splitlines():
        match = re.fullmatch(r"([a-z-]+)==([0-9.]+) --hash=sha256:([a-f0-9]{64})", line)
        if not match:
            raise ValueError("BAD_TEST_LOCK")
        package, version, expected = match.groups()
        if package not in allowed or package in seen:
            raise ValueError("BAD_TEST_LOCK")
        seen.add(package)
        if package not in selected:
            continue
        prefix = package.replace("-", "_")
        candidates = list(wheels.glob(f"{prefix}-{version}-*-none-any.whl"))
        if len(candidates) != 1:
            raise ValueError("PYTEST_UNAVAILABLE")
        path = candidates[0]
        if path.resolve() != path or path.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("PYTEST_UNAVAILABLE")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("PYTEST_UNAVAILABLE")
        yield path.name, data
    if seen != set(allowed):
        raise ValueError("BAD_TEST_LOCK")


def archives():
    yield from _archives("test-wheels.lock", _BASE, _BASE)


def plugin_archives(plugins):
    selected = validate_plugins(plugins)
    if selected:
        yield from _archives("test-plugins.lock", PLUGINS, selected)


def js_archive():
    path = ROOT / "test-js.zip"
    if not path.exists():
        path = ROOT / ".venv" / "test-js.zip"
    try:
        if path.resolve(strict=True) != path or path.stat().st_size > 144 * 1024 * 1024:
            raise ValueError("JS_RUNTIME_UNAVAILABLE")
        data = path.read_bytes()
    except OSError:
        raise ValueError("JS_RUNTIME_UNAVAILABLE") from None
    if hashlib.sha256(data).hexdigest() != JS_DIGEST:
        raise ValueError("JS_RUNTIME_UNAVAILABLE")
    return data
