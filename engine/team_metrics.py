"""Content-free statistics from automatic task receipts, independent of the UI."""
from team_clients import TEAM_PROVIDERS as _PROVIDERS
from team_usage import duration_label


_ROLES = {"writer": ("Правки", "Writer"), "reviewer": ("Ревью", "Review"),
          "architect": ("Архитектура", "Architect"), "integrator": ("Интеграция", "Integration"),
          "other": ("Прочие", "Other")}
_EFFORTS = ("low", "medium", "high", "xhigh", "max")
_MAX_AGENTS = 12  # Six roster members plus replacements. Pool any further identities.


def _count(n):
    return type(n) is int and 0 <= n < 2**63


def _interval(row):
    a, b = row.get("started"), row.get("finished")
    if type(a) in (float, int) and type(b) in (float, int) and 0 <= a <= b < 10**10:
        return round(a * 1000), round(b * 1000)


def _coverage(events):
    # Sweep half-open intervals. Three simultaneous requests contribute only
    # one millisecond of overlap per millisecond of wall time, never three.
    active = overlap = running = previous = 0
    for now, delta in sorted(events):
        if running:
            active += now - previous
            if running >= 2:
                overlap += now - previous
        running += delta
        previous = now
    return active, overlap


def _agent(groups, row, index):
    p, role, effort = row.get("provider"), row.get("role"), row.get("effort")
    if p not in _PROVIDERS:
        p = ""
    if not isinstance(role, str) or role not in _ROLES:
        # Older single-file receipts lack a role.
        decision = row.get("decision")
        role = "writer" if decision == "draft" else (
            "reviewer" if decision in ("revise", "approve") else "other")
    if effort not in _EFFORTS:
        effort = ""
    # Names and model IDs distinguish profiles in memory only. Use the first
    # request number to link each agent to the local activity list.
    identity = tuple(v if isinstance(v, str) else "" for v in (row.get("name"), row.get("model")))
    key = p, role, effort, identity
    if key not in groups and len(groups) >= _MAX_AGENTS:
        p, role, effort, key = "", "other", "", None
    if key not in groups:
        groups[key] = dict(provider=p, role=role, effort=effort, first_call=index,
                           calls=0, timed=0, duration_ms=0, metered=0, tokens=0)
    return groups[key]


def summary(job):
    """Keep only numbers and allowlisted identifiers. Never guess a missing end time."""
    history = job.get("history") if isinstance(job, dict) else None
    if not isinstance(history, list) or not history:
        return {}
    groups, events = {}, []
    first = dict(calls=0, metered=0, tokens=0)
    for index, item in enumerate(history, 1):
        row = item if isinstance(item, dict) else {}
        agent = _agent(groups, row, index)
        agent["calls"] += 1
        initial = type(row.get("round")) is int and row["round"] == 1
        if initial:
            first["calls"] += 1
        usage = row.get("usage")
        n = usage.get("totalTokens") if isinstance(usage, dict) else None
        if _count(n):
            agent["metered"] += 1
            agent["tokens"] += n
            if initial:
                first["metered"] += 1
                first["tokens"] += n
        interval = _interval(row)
        if interval:
            a, b = interval
            agent["timed"] += 1
            agent["duration_ms"] += b - a
            events.extend(((a, 1), (b, -1)))
    active, overlap = _coverage(events)
    agents = list(groups.values())
    stats = {k: sum(row[k] for row in agents)
             for k in ("calls", "timed", "duration_ms", "metered", "tokens")}
    stats.update(agents=agents, active_ms=active, overlap_ms=overlap)
    # The estimate covers the initial round, excluding planning and later repairs.
    forecast = job.get("forecast")
    if first["calls"] and isinstance(forecast, dict):
        low, high, planned = (forecast.get(k) for k in ("low", "high", "first"))
        if _count(low) and _count(high) and low <= high and _count(planned) and planned:
            stats["first"] = dict(first, low=low, high=high, planned=planned)
    return stats


def _number(n):
    if not _count(n):
        raise ValueError()
    return f"{n:,}".replace(",", " ")


def _amount(row, key, known, formatter):
    n = row[known]
    if not _count(n) or not _count(row["calls"]) or n > row["calls"]:
        raise ValueError()
    if not n:
        return "?"
    return formatter(row[key]) + (" + ?" if n < row["calls"] else "")


def describe(data, lang):
    """Render a fresh or archived summary without interpolating free-form strings."""
    if not data:
        return ""
    ru = lang == "ru"
    def tr(a, b):
        return a if ru else b

    def tokens(row):
        return _amount(row, "tokens", "metered", _number)

    def duration(ms):
        return duration_label(ms, lang)

    try:
        if not isinstance(data["agents"], list) or len(data["agents"]) > _MAX_AGENTS + 1:
            return ""
        lines = [tr("Запросов ", "Calls ") + _number(data["calls"]) +
                 tr(" · Токенов ", " · Tokens ") + tokens(data)]
        if "first" in data:
            f = data["first"]
            comparison = (tr("Первый раунд · прогноз ", "First round · estimate ") +
                          _number(f["low"]) + "–" + _number(f["high"]) +
                          tr(" · факт ", " · actual ") + tokens(f))
            if f["calls"] != f["planned"]:
                comparison += (tr(" · запросов ", " · calls ") + _number(f["calls"]) +
                               tr(", план ", ", planned ") + _number(f["planned"]))
            elif f["metered"] == f["calls"]:
                delta = f["tokens"] - max(f["low"], min(f["high"], f["tokens"]))
                if delta:
                    comparison += tr(" · выше на ", " · above by ") if delta > 0 else tr(" · ниже на ", " · below by ")
                    comparison += _number(abs(delta))
                else:
                    comparison += tr(" · в пределах", " · in range")
            lines.append(comparison)
        if data["timed"]:
            active, overlap = data["active_ms"], data["overlap_ms"]
            if not all(_count(n) for n in (active, overlap, data["duration_ms"])):
                return ""
            timing = tr("Активное время ", "Active time ") + duration(active)
            timing += tr(" · параллельно ", " · concurrent ") + duration(overlap)
            if active:
                ratio = f'{data["duration_ms"] / active:.2f}'
                timing += tr(" · средняя параллельность ", " · mean concurrency ") + (
                    ratio.replace(".", ",") if ru else ratio)
            lines.append(timing)
        if data["timed"] != data["calls"]:
            lines.append(tr("Известна длительность запросов ", "Timed calls ") +
                         _number(data["timed"]) + "/" + _number(data["calls"]))
        for row in data["agents"]:
            provider, effort = row["provider"], row["effort"]
            title = "#" + _number(row["first_call"])
            if provider in _PROVIDERS:
                title += " " + provider
            title += " · " + _ROLES[row["role"]][0 if ru else 1]
            if effort in _EFFORTS:
                title += " · " + effort
            lines.append(title + tr(" · запросов ", " · calls ") + _number(row["calls"]) +
                         " · " + _amount(row, "duration_ms", "timed", duration) +
                         tr(" · токенов ", " · tokens ") + tokens(row))
        return "\n".join(lines)
    except (TypeError, KeyError, ValueError):
        return ""
