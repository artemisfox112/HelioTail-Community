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
    if lang == "ru":
        return f"{seconds},{hundredths:02d} с"
    return f"{seconds}.{hundredths:02d} s"
