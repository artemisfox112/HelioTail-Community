"""Local owner controls for a running batch. No tool or chat can submit a switch."""
import time

from team_clients import PROVIDERS
from team_failover import _route


def bind(run, j):
    from team_backlog import providers
    # A queue can have binaries for other jobs. A provider with no remaining
    # files may still be selected again until this run ends.
    approved = providers(j)
    j["switch_pool"] = [p for p in PROVIDERS if p in approved and run.binaries.get(p)]


def choices(j):
    """Return CLI work that still has at least one unsubmitted request."""
    state = j.get("state")
    if (state not in ("writer", "reviewer", "paused") or j.get("checkpoint") != 1
            or j.get("local") or not j.get("round") or j.get("stage") == "TESTS_INCOMPLETE"
            or len(j["notes"]) != j["version"]):
        return []
    if state != "paused" and (not j.get("runner") or
                              time.time() >= min(j["watch_until"], j["deadline"])):
        return []
    blocked = set()
    for row in j["history"][j.get("resume_from_call", 0):]:
        if row.get("decision") or row.get("revoked"):
            continue
        # A lost answer requires a separate owner decision before any rerouting.
        if state == "paused":
            return []
        if (row["round"], row["version"]) != (j["round"], j["version"]):
            continue
        # A submitted fragment/page finishes with its original agent.
        if row.get("part", 1) >= row.get("total", 1) and row.get("page", 1) >= row.get("pages", 1):
            blocked.add((row["role"], row["path"]))
    pool = j.get("switch_pool", ())
    result = []

    def offer(role, source, path=""):
        targets = tuple(p for p in pool if p in PROVIDERS and p != source)
        if source in PROVIDERS and targets and (role, path) not in blocked:
            result.append((role, path, source, targets))

    architect = j["crew"].get("architect")
    if architect and not j.get("advice"):
        offer("architect", architect["provider"])
    for path in j["active"]:
        if path not in j["partial"]:
            offer("writer", j["assignments"][path], path)
    if j["integrator"] and not j["integrated"]:
        offer("integrator", j["integrator"]["provider"])
    offer("reviewer", j["reviewer"])
    return result


def request(q, expected, role, path, target):
    """Record the new route before dispatch. Do not start a client or change any budget."""
    from team_recovery import disarm
    with q.transaction() as j:
        # A long Desktop turn can refresh only its watchdog during confirmation.
        if not expected or dict(j,watch_until=None) != dict(expected,watch_until=None):
            raise ValueError("STALE_CHECKPOINT")
        for kind, name, source, targets in choices(j):
            if (role, path) == (kind, name) and target in targets:
                break
        else:
            raise ValueError("BAD_ASSIGNMENT")
        event = dict(role=role, path=path, source=source, target=target, at=time.time(),
                     version=j["version"], round=j["round"], reason="OWNER_SWITCH",
                     switch=j.get("switch_count", 0) + 1)
        _route(j, event, owner=True)
        disarm(j)
        j.update(switch_count=event["switch"],
                 failovers=[*j.get("failovers", ()), event])
        return event


def changed(run, j):
    return j.get("switch_count", 0) != getattr(run, "switch_count", 0)


def superseded(run, j, event):
    return changed(run, j) and any(
        e.get("switch", 0) > getattr(run, "switch_count", 0)
        and (e["role"], e["path"]) == (event["role"], event["path"])
        for e in reversed(j["failovers"]))
