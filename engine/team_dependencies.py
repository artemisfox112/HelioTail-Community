"""Pinned, offline test dependencies shared by the Windows builder and runner."""
import hashlib
from pathlib import Path
import re


ENGINE = Path(__file__).resolve().parent
ROOT = ENGINE.parent


def archives():
    wheels = ROOT / "test-wheels"
    if not wheels.exists():
        wheels = ROOT / ".venv" / "test-wheels"
    seen = set()
    for line in (ENGINE / "test-wheels.lock").read_text("ascii").splitlines():
        match = re.fullmatch(r"([a-z]+)==([0-9.]+) --hash=sha256:([a-f0-9]{64})", line)
        if not match:
            raise ValueError("BAD_TEST_LOCK")
        package, version, expected = match.groups()
        candidates = list(wheels.glob(f"{package}-{version}-*-none-any.whl"))
        if package in seen or len(candidates) != 1:
            raise ValueError("PYTEST_UNAVAILABLE")
        path = candidates[0]
        if path.resolve() != path or path.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("PYTEST_UNAVAILABLE")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("PYTEST_UNAVAILABLE")
        seen.add(package)
        yield path.name, data
    if seen != {"pytest", "pluggy", "iniconfig", "packaging", "colorama", "pygments"}:
        raise ValueError("BAD_TEST_LOCK")
