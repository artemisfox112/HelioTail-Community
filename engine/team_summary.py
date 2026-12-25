"""Owner-visible progress across the current round."""
from team_terms import terms


def progress_line(job, lang):
    round_label, files_label, requests_label = terms(lang)
    current_round = job["round"]
    paths = job["paths"]
    allowed = set(paths)
    done = set()
    for row in job["history"]:
        if (
            isinstance(row, dict)
            and row.get("role") == "writer"
            and type(row.get("round")) is int
            and row.get("round") == current_round
            and row.get("decision") == "draft"
        ):
            path = row.get("path")
            if isinstance(path, str) and path in allowed:
                done.add(path)
    return (
        f"{round_label} {current_round}/{job['rounds']}"
        f" · {files_label} {len(done)}/{len(paths)}"
        f" · {requests_label} {job['calls']}/{job['limit']}"
    )
