"""Owner-visible progress across the current round."""
from team_terms import revision_terms, terms
from team_usage import part_label


def progress_line(job, lang):
    round_label, files_label, requests_label = terms(lang)
    current_round = job["round"]
    paths = job["paths"]
    active = job.get("active", paths)
    allowed = set(paths)
    selected = set(active)
    selective = selected < allowed
    if selective:
        allowed = selected
    done = set()
    for row in job["history"]:
        if (
            isinstance(row, dict)
            and row.get("role") == "writer"
            and type(row.get("round")) is int
            and row.get("round") == current_round
            and row.get("version",0)==job.get("version",0)
            and row.get("decision") == "draft"
        ):
            path = row.get("path")
            if isinstance(path, str) and path in allowed:
                done.add(path)
    if selective:
        rework_label, carried_label = revision_terms(lang)
        progress = (
            f"{rework_label} {len(done)}/{len(active)}"
            f" · {carried_label} {len(paths) - len(active)}"
        )
    else:
        progress = f"{files_label} {len(done)}/{len(paths)}"
    line = (
        f"{round_label} {current_round}/{job['rounds']}"
        f" · {progress}"
        f" · {requests_label} {job['calls']}/{job['limit']}"
    )
    label = part_label(job, lang)
    if label:
        line += " · " + label
    return line
