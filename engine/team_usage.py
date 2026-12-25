"""Compact token counts for the Agent Teams window."""

def usage_label(history, lang):
    label = "Токены: " if lang == "ru" else "Tokens: "
    total = 0
    known = 0
    for r in history:
        usage = r.get("usage")
        count = usage.get("totalTokens") if isinstance(usage, dict) else None
        if type(count) is int and count >= 0:
            total += count
            known += 1
    if history and not known:
        return label + "?"
    suffix = " + ?" if known < len(history) else ""
    return label + f"{total:,}".replace(",", " ") + suffix
