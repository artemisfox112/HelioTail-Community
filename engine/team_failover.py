"""One owner-selected CLI backup. Keep the queue as the only source of task context."""
from contextlib import contextmanager
import time

from team_clients import PROVIDERS, ProviderError
from team_files import read_set
import team_tests

# A timeout during setup has no task payload. Once sent, require a positive
# denial. Never infer a refusal from an interrupted stream or invalid JSON.
DENIED = {"GEMINI_UNAVAILABLE_HERE", "GOOGLE_ACCESS_DENIED", "CLAUDE_LIMIT",
          "CLAUDE_LOGIN_REQUIRED"}
BEFORE = DENIED | {
    "RESERVE_REACHED", "QUOTA_MISSING", "QUOTA_STALE", "QUOTA_BUSY",
    "CHATGPT_LOGIN_REQUIRED", "MODEL_UNAVAILABLE", "CHECK_CLI_PATH",
    "CODEX_PROBE_FAILED", "CODEX_PROBE_TIMEOUT", "CODEX_START_FAILED",
    "CODEX_UNSUPPORTED", "CLAUDE_UNSUPPORTED", "CLAUDE_START_FAILED",
    "CLAUDE_USAGE_UNAVAILABLE", "CLAUDE_TIMEOUT", "CLI_TIMEOUT", "CLI_CLOSED",
    "ACP_VERSION", "SELECT_GEMINI",
}


class Switch(Exception):
    """The coordinator handles rerouting after all in-flight siblings have settled."""
    def __init__(self, events):
        self.events = events
        super().__init__(events[0]["reason"])


def refusal(j, role, path, source, error, index=None, usage=None):
    target = j.get("fallback")
    reason = str(error)
    eligible = BEFORE if index is None else DENIED
    if (source not in PROVIDERS or target not in PROVIDERS or source == target
            or reason not in eligible or j.get("local")):
        return
    event = dict(source=source, target=target, reason=reason, role=role, path=path,
                 round=j["round"], version=j["version"])
    if index is not None:
        event["attempt"] = index
        if isinstance(usage,dict) and type(usage.get("totalTokens")) is int and usage["totalTokens"]>0:
            event["tokens"] = usage["totalTokens"]
    raise Switch([event]) from error


@contextmanager
def preflight(j, role, path, source):
    try:
        yield
    except ProviderError as exc:
        refusal(j, role, path, source, exc)
        raise


def _profile(profile, target):
    # Preserve the role and its instructions. Model IDs and effort are client specific.
    return dict(profile, provider=target, model="", effort="")


def _route(j, event, *, owner=False):
    role, path = event["role"], event["path"]
    source, target = event["source"], event["target"]
    crew = j["crew"]
    if role == "writer":
        current = j["assignments"][path]
    elif role == "reviewer":
        current = j["reviewer"]
    elif role == "integrator":
        current = j["integrator"]["provider"]
    else:
        current = crew["architect"]["provider"]
    if (current != source or (not owner and j.get("fallback") != target) or source == target
            or event["round"] != j["round"] or event["version"] != j["version"]):
        raise InterruptedError()
    if role == "writer":
        j["assignments"][path] = target
        if crew:
            crew["writers"][path] = _profile(crew["writers"][path], target)
    else:
        if role == "reviewer":
            j["reviewer"] = target
        if role == "integrator":
            j["integrator"] = _profile(j["integrator"], target)
        if crew.get(role):
            crew[role] = _profile(crew[role], target)


def transfer(run, events, *, interrupted=False):
    """Atomically reroute a failed wave, keeping checks, drafts, pages and deadlines."""
    import team_switch
    with run.queue.transaction() as j:
        if (run.cancel.is_set() or not run.key or j.get("runner") != run.key
                or j.get("job") != run.job or j.get("state") not in ("writer", "reviewer")
                or time.time() >= min(j["deadline"], j["watch_until"])):
            raise InterruptedError()
        read_set(run.queue.ws, j["paths"], j["revisions"])
        team_tests.inputs(run.queue.ws, j)
        if j["tested"]:
            team_tests.check_ready(run.queue.ws, j)
        applied = []
        # Queue.transaction keeps a shallow snapshot for change detection.
        history = list(j["history"])
        # A low-memory or quota pause can coincide with a proven refusal.
        # Preserve its replacement unless another live call lost its answer.
        denied = {e["attempt"] for e in events if "attempt" in e}
        receipts_only = interrupted and any(
            not row.get("decision") and not row.get("revoked") and i not in denied
            for i, row in enumerate(history) if i >= j.get("resume_from_call", 0))
        for event in events:
            # An operator may have moved a later fragment while the original
            # client was still on the wire. Its refusal still needs a receipt.
            if not receipts_only and not team_switch.superseded(run, j, event):
                _route(j, event)
                applied.append(dict(event, at=time.time()))
            if "attempt" in event:
                rec = history[event["attempt"]].copy()
                if ("finished" in rec or rec["provider"] != event["source"]
                        or rec["role"] != event["role"] or rec["path"] != event["path"]):
                    raise InterruptedError()
                rec.update(finished=time.time(), decision="declined", reason=event["reason"])
                rec["reserved_tokens"]=max(rec["reserved_tokens"],event.get("tokens",0))
                history[event["attempt"]] = rec
                # Only a recorded refusal restores this stage. Its token reservation
                # stays in history, so the replacement still has to fit the task cap.
                if not receipts_only:
                    j["limit"] += 1
        j["history"] = history
        if receipts_only:
            # A different peer failed ambiguously. Persist only the known
            # denials, without reassignment, extra calls or a fresh dispatch.
            return
        j.update(state="writer", stage="preflight", failovers=[*j.get("failovers", ()), *applied])


def context(j, role, path=""):
    """Build bounded, untrusted handoff data without CLI logs, keys or raw transcripts."""
    prior = next((e for e in reversed(j.get("failovers", ()))
                  if e["role"] == role and e["path"] == path), None)
    if (not prior or prior["round"]!=j["round"] or prior["version"]!=j["version"]
            or (role=="writer" and prior["target"]!=j["assignments"][path])):
        return {}
    meta = {k:prior[k] for k in ("source", "target", "reason")}
    meta["completed"] = list(j.get("partial", {}))
    if path:
        parts = j.get("fragments", {}).get(path, [])
        if parts:
            meta["parts_done"] = len(parts)
            meta["previous_edit_tail"] = parts[-1][-600:]
    if j.get("coverage", {}).get("role") == role:
        meta["pages_done"] = j["coverage"]["next"] - 1
    if j.get("checks"):
        check = j["checks"][-1]
        meta["checks"] = {k:check[k] for k in ("ran","skipped","passed","round") if k in check}
    return {"handoff":meta}
