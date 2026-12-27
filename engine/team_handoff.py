"""Reassign repair work inside an already approved round, without spending a call."""
import time
import team_avatar
from team_clients import PROVIDERS
from team_room import AVATARS, EFFORTS, member, title, valid_model


def validate(value):
    """Only an explicitly selected writer may receive the project's context."""
    if value is None:
        return None
    try:
        row = member(**value)
        row["name"] = title(row["name"])
        if (row["role"] != "writer" or row["provider"] not in PROVIDERS
                or not valid_model(row["model"], row["effort"]) or not isinstance(row["notes"], str)
                or len(row["notes"]) > 500 or not isinstance(row["avatar"], str)):
            raise ValueError()
        if row["avatar"] not in AVATARS:
            team_avatar.decode(row["avatar"])
    except (TypeError, ValueError) as exc:
        raise ValueError("BAD_HANDOFF") from exc
    return row


def writer(j, path):
    """A custom job without a room keeps its earlier anonymous receipts."""
    if j.get("crew"):
        return j["crew"]["writers"][path]
    if any(path in event["paths"] for event in j.get("handoffs", ())):
        expert = j["stronger"]
        provider = j["assignments"][path]
        if provider != expert["provider"]:
            return dict(expert, provider=provider, model="", effort="")
        return expert
    return None


def _upgrade(j, path, target):
    if j["assignments"][path] != target["provider"]:
        return True
    current = writer(j, path)
    if not current or not current["model"]:
        # Default CLIs report their actual model only after preparation.
        current = next((h for h in reversed(j["history"])
                        if h["role"] == "writer" and h["path"] == path), {})
    model, effort = current.get("model", ""), current.get("effort", "")
    if not effort:
        if target["provider"] == "Codex":
            effort = "low"
        elif target["provider"] == "Gemini" and model.startswith(target["model"] + "-"):
            model, _, effort = model.rpartition("-")
    # Between different models only the owner's choice determines which is stronger.
    return (model != target["model"] or effort not in EFFORTS
            or EFFORTS.index(effort) < EFFORTS.index(target["effort"]))


def transfer(j, active, reason):
    """Called under the same queue transaction as the failed check or review."""
    if not j.get("stronger") or j.get("local") or j["round"] >= j["rounds"]:
        return
    target = j["stronger"]
    paths = [p for p in active if _upgrade(j, p, target)]
    if not paths:
        return
    sources = {p:j["assignments"][p] for p in paths}
    j["assignments"] = {**j["assignments"], **dict.fromkeys(paths, target["provider"])}
    if j["crew"]:
        writers = {**j["crew"]["writers"], **dict.fromkeys(paths, target)}
        j["crew"] = {**j["crew"], "writers": writers}
    event = {key: target[key] for key in ("provider", "model", "effort", "name")}
    event.update(round=j["round"] + 1, reason=reason, paths=paths, sources=sources, at=time.time())
    j["handoffs"] = [*j.get("handoffs", []), event]
