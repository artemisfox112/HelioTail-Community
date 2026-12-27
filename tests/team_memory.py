"""Report private working set samples from one local Agent Teams QA run.

Usage: python -I -B -X utf8 tests/team_memory.py samples.jsonl --lang en
Each JSON line supplies ms (elapsed), free (system bytes), groups (private
resident bytes by client), and optionally miss (unreadable processes).
Use one log per run. Do not mix independent runs or sum per-client peaks.
"""
import json


_ALLOWED_GROUPS = {"runner", "codex", "gemini", "client", "helpers"}


def _is_nonnegative_int(value):
    return type(value) is int and value >= 0


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def iter_samples(lines):
    """Yield complete, valid memory samples in input order."""
    for line in lines:
        if not isinstance(line, str):
            continue
        try:
            row = json.loads(line, object_pairs_hook=_reject_duplicate_keys)
        except (ValueError, RecursionError):
            continue

        if not isinstance(row, dict):
            continue
        miss = row.get("miss", 0)
        if type(miss) is not int or miss != 0:
            continue

        ms = row.get("ms")
        free = row.get("free")
        groups = row.get("groups")
        if not _is_nonnegative_int(ms) or not _is_nonnegative_int(free):
            continue
        if not isinstance(groups, dict) or not groups:
            continue
        if not groups.keys() <= _ALLOWED_GROUPS:
            continue
        if not all(_is_nonnegative_int(value) for value in groups.values()):
            continue

        yield {"ms": ms, "free": free, "groups": groups}


def summarize(samples):
    """Return the first total peak, minimum free bytes and per-group peaks."""
    count = 0
    peak = 0
    at_ms = None
    min_free = None
    peaks = {}

    for sample in samples:
        count += 1
        total = 0
        for name, value in sample["groups"].items():
            total += value
            peaks[name] = max(peaks.get(name, 0), value)

        if count == 1 or total > peak:
            peak = total
            at_ms = sample["ms"]
        if count == 1 or sample["free"] < min_free:
            min_free = sample["free"]

    if count == 0:
        return None

    return {
        "count": count,
        "peak": peak,
        "at_ms": at_ms,
        "min_free": min_free,
        "peaks": peaks,
    }


def render(stats, lang="en"):
    """Format memory peak statistics as a single-line plain-text report."""
    if stats is None:
        return "Нет данных" if lang == "ru" else "No data"

    peak_mib = f"{stats['peak'] / 1048576:.1f}"
    min_free_mib = f"{stats['min_free'] / 1048576:.1f}"
    at_ms = stats["at_ms"]

    if lang == "ru":
        peak_mib = peak_mib.replace(".", ",")
        min_free_mib = min_free_mib.replace(".", ",")
        return f"Пик {peak_mib} МиБ на {at_ms} мс · Мин. доступно {min_free_mib} МиБ"

    return f"Peak {peak_mib} MiB at {at_ms} ms · Min free {min_free_mib} MiB"


def main():
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--lang", choices=("ru", "en"), default="en")
    args = parser.parse_args()
    with args.log.open(encoding="utf-8-sig") as stream:
        stats = summarize(iter_samples(stream))
    print(render(stats, args.lang))
    return 0 if stats is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
