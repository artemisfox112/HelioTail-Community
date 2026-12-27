"""Compact token counts for the Agent Teams window."""

def usage_label(history, lang):
    label = "Токены: " if lang == "ru" else "Tokens: "
    total = 0
    known = 0
    for r in history:
        usage = r.get("usage") if isinstance(r, dict) else None
        count = usage.get("totalTokens") if isinstance(usage, dict) else None
        if type(count) is int and count >= 0:
            total += count
            known += 1
    if history and not known:
        return label + "?"
    suffix = " + ?" if known < len(history) else ""
    return label + f"{total:,}".replace(",", " ") + suffix


def checks_label(checks, lang):
    if not checks:
        return ""
    last = checks[-1]
    if not isinstance(last, dict):
        return ""
    passed = last.get("passed")
    if passed is False:
        return "Тесты не пройдены" if lang == "ru" else "Tests failed"
    if passed is not True:
        return ""
    ran = last.get("ran")
    skipped = last.get("skipped")
    if (
        type(ran) is not int
        or type(skipped) is not int
        or ran < 0
        or skipped < 0
        or skipped > ran
    ):
        return ""
    label = "Тесты" if lang == "ru" else "Tests"
    return f"{label} {ran - skipped}/{ran}"


def duration_label(ms, lang):
    if type(ms) is not int or ms < 0:
        return "?"
    if ms < 1000:
        unit = "мс" if lang == "ru" else "ms"
        return f"{ms} {unit}"
    seconds, hundredths = divmod((ms + 5) // 10, 100)
    if seconds >= 60:
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        separator = "," if lang == "ru" else "."
        if hours:
            return f"{hours}:{minutes:02d}:{seconds:02d}{separator}{hundredths:02d}"
        return f"{minutes}:{seconds:02d}{separator}{hundredths:02d}"
    if lang == "ru":
        return f"{seconds},{hundredths:02d} с"
    return f"{seconds}.{hundredths:02d} s"


def chat_timing_label(record, lang):
    if not isinstance(record, dict):
        return ""
    wait_ms = record.get("wait_ms")
    reply_ms = record.get("reply_ms")
    if type(wait_ms) is not int or type(reply_ms) is not int or wait_ms < 0 or reply_ms < 0:
        return ""
    wait = duration_label(wait_ms, lang)
    reply = duration_label(reply_ms, lang)
    if lang == "ru":
        return f"До получения {wait} · До ответа {reply}"
    return f"Pickup {wait} · Reply {reply}"


def runner_label(report):
    backends = report.get("backends") if isinstance(report, dict) else None
    if not isinstance(backends, list):
        return ""
    names = {
        "unittest": "unittest", "pytest": "pytest",
        "node:test": "node:test", "jest": "Jest", "vitest": "Vitest", "typescript":"TypeScript", "playwright":"Playwright","specs":"Playwright Test",
    }
    plugins = report.get("plugins")
    extras = ("pytest-asyncio", "pytest-mock")
    parts = []
    for item in backends:
        label = names.get(item) if isinstance(item, str) else None
        if not label or label in parts:
            continue
        parts.append(label)
        if item == "pytest" and isinstance(plugins, list):
            for p in plugins:
                if isinstance(p, str) and p in extras and p not in parts:
                    parts.append(p)
    return " + ".join(parts)


def member_label(row, *, display=False):
    if not isinstance(row, dict):
        return "? / ?"

    def clean(key):
        value = row.get(key)
        return value.strip() if isinstance(value, str) else ""

    provider = clean("provider") or "?"
    model = clean("model") or "?"
    name = clean("name")
    effort = clean("effort")
    label = ("Claude Code" if display and provider == "Claude" else provider) + f" / {model}"
    if provider.lower() in ("codex", "claude") and effort:
        label += f" / {effort}"
    if name:
        return f"{name} · {label}"
    return label


def checkpoint_label(job, lang):
    active = job.get("active")
    if not active:
        return ""
    saved = len(job.get("partial", {}))
    label = "Сохранено" if lang == "ru" else "Saved"
    suffix = ""
    if len(job.get("notes", [])) > job.get("version", 0):
        suffix = " · есть уточнение" if lang == "ru" else " · update pending"
    return f"{label} {saved}/{len(active)}{suffix}"


def part_label(job, lang):
    parts = job.get("parts", {})
    if not any(count > 1 for count in parts.values()):
        return ""
    partial = job.get("partial", {})
    fragments = job.get("fragments", {})
    active=set(job.get("active",parts))
    if job.get("state") in ("ready","applying","recovery","limit"):
        active.clear()
    completed = sum(
        count if path in partial or path not in active else len(fragments.get(path, []))
        for path, count in parts.items()
    )
    label = "Части" if lang == "ru" else "Parts"
    return f"{label} {completed}/{sum(parts.values())}"


def forecast_label(f, lang):
    if not isinstance(f, dict):
        return ""
    low = f.get("low")
    high = f.get("high")
    if type(low) is not int or type(high) is not int or low < 0 or low > high:
        return ""

    from team_terms import forecast_terms

    title, unit = forecast_terms(lang)
    bounds = f"{low:,}–{high:,}".replace(",", " ")
    return f"{title} · {bounds} {unit}"


def queue_totals(rows):
    """Return (active, waiting, archived) counts from an iterable of row dicts."""
    active = 0
    waiting = 0
    archived = 0
    for row in rows:
        if row.get("archived"):
            archived += 1
        else:
            active += 1
            if row.get("state") == "waiting":
                waiting += 1
    return (active, waiting, archived)


def check_totals(checks):
    """Return (rounds, ran, skipped, failures, errors, duration_ms) totals."""
    fields = ("ran", "skipped", "failures", "errors", "duration_ms")
    totals = [0] * len(fields)
    rounds = 0
    for item in checks:
        if not isinstance(item, dict):
            continue
        rounds += 1
        for index, key in enumerate(fields):
            value = item.get(key)
            if type(value) is int and value >= 0:
                totals[index] += value
    return (rounds, *totals)
