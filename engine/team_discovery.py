"""Bounded local search for planning. Never return source snippets."""
from collections import deque
import os
from pathlib import Path
import re
import stat
import time

from agent_teams import digest
from team_parts import MAX_FILE as MAX_BYTES


MAX_ENTRIES, MAX_READS, MAX_TOTAL, MAX_RESULTS = 3000, 256, 4_000_000, 64
EXTENSIONS = {".md", ".txt", ".css", ".js", ".cjs", ".mjs", ".ts", ".tsx", ".jsx", ".html", ".json", ".py"}
SKIP = set("""node_modules vendor venv env __pycache__ build dist target out coverage cache
              generated package-lock.json config.json desktop.ini bower_components""".split())
SENSITIVE = re.compile(r"secret|credential|password|passwd|private|api[_-]?key|token|keychain|"
                       r"service[_-]?account|cookie|vault|id_rsa|^(auth|keys?|sessions?|access)[_.-]")
IGNORE = set("""add show change display update fix support please make new for the and into file files
                добавь добавить сделай замени исправь обнови покажи выводи файлы файл для при как чтобы""".split())
# Query roots and related names. Only terms from the goal are displayed.
ALIASES = (
    ("темн dark тема тему темы теме темой theme", "theme dark style color palette"),
    ("прогресс progress", "progress percent summary"),
    ("агент agent", "agent agents"),
    ("команд team", "team teams"),
    ("перевод локализ локализац translation locale", "locales locale i18n translations translate lang"),
    ("русск russian", "ru russian"),
    ("английск english", "en english"),
    ("настройк setting", "settings config preferences"),
    ("тест test", "tests test"),
)


def allowed_part(part):
    part = part.casefold()
    return (part and part.isprintable() and not part.startswith(".") and part not in SKIP
            and not part.endswith((" ", ".")) and not SENSITIVE.search(part)
            and not re.search(r'[<>:"\\|?*~\x00-\x1f\u202a-\u202e\u2066-\u2069]', part)
            and ".min." not in part and ".bundle." not in part)


def eligible(path):
    """Filter names only. Workspace.path enforces filesystem boundaries."""
    return (isinstance(path, str) and all(allowed_part(p) for p in path.split("/"))
            and Path(path).suffix.casefold() in EXTENSIONS)


def words(s):
    return re.findall(r"[^\W_]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", s).casefold().replace("ё", "е"))


def query(goal):
    terms = {}
    for word in words(goal):
        if (len(word) < 3 and word not in ("ru", "en", "ui", "js")) or word in IGNORE or word.isnumeric():
            continue
        related = {word}
        for roots, synonyms in ALIASES:
            if any(word.startswith(root) for root in roots.split()):
                related.update(synonyms.split())
        terms[word] = related
        if len(terms) >= 24:
            break
    return terms


def rank(name, goal, terms, text=""):
    path = Path(name)
    filename = set(words(path.stem))
    folders = set(words(str(path.parent)))
    body = set(words(text))
    exact = name.casefold() in goal or path.name.casefold() in goal
    score = 2000 if "/" in name and name.casefold() in goal else 1000 if exact else 0
    hits = [path.name] if exact else []
    for word, related in terms.items():
        weight = 12 if related & filename else 6 if related & folders else 0
        if "theme" in related:
            if path.suffix.lower() == ".css":
                weight += 10
            elif path.name.lower() in ("index.html", "main.js", "app.js", "app.tsx", "main.tsx", "index.ts", "app.jsx", "index.js", "ui.js"):
                weight += 7
        if related & body:
            weight += 4
        if weight:
            score += weight
            hits.append(word)
    if not exact:
        # Mentions in documentation and tests often outnumber the implementation.
        if (path.suffix.lower()==".md" and not any(
                w.startswith(("докум", "описан", "readme", "doc")) for w in terms)):
            score //= 3
        if ("tests" in folders or "test" in filename) and not any(
                "test" in related for related in terms.values()):
            score //= 3
        if any("locale" in related for related in terms.values()) and (
                folders & {"locales","translations","i18n"}):
            score += 15
        if any("progress" in related for related in terms.values()):
            if "progress" in body and filename & {"view","panel","summary","ui"}:
                score += 16
    return score, ", ".join(hits[:4])[:80]


def discover(ws, goal, stop=None):
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 2000:
        raise ValueError("INVALID_REQUEST")
    deadline = time.monotonic() + 4
    terms = query(goal)
    goal = goal.casefold().replace("\\", "/")
    folders = deque(["."])
    candidates, rows = [], []
    entries = total = 0
    truncated = False

    def expired(reserve=0):
        if stop is not None and stop.is_set():
            raise InterruptedError()
        return time.monotonic() >= deadline - reserve

    while folders and entries < MAX_ENTRIES and not expired(2):
        rel = folders.popleft()
        try:
            with os.scandir(ws.path(rel)) as items:
                for item in items:
                    if entries >= MAX_ENTRIES or expired(2):
                        truncated = True
                        break
                    entries += 1
                    if not allowed_part(item.name):
                        continue
                    name = (Path(rel) / item.name).as_posix()
                    try:
                        info = item.stat(follow_symlinks=False)
                        if getattr(info, "st_file_attributes", 0) & (
                                stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM):
                            continue
                        if stat.S_ISDIR(info.st_mode):
                            folders.append(name)
                        elif stat.S_ISREG(info.st_mode) and eligible(name) and info.st_size <= MAX_BYTES:
                            candidates.append((-rank(name, goal, terms)[0], name, info.st_size))
                    except OSError:
                        truncated = True
        except InterruptedError:
            raise
        except (ValueError, OSError):
            truncated = True
    truncated |= bool(folders)
    for i, (_, name, size) in enumerate(sorted(candidates)):
        if expired() or i >= MAX_READS or total + size > MAX_TOTAL:
            truncated = True
            break
        total += size
        try:
            raw, text = ws.read(ws.path(name))
        except (OSError, ValueError):
            continue
        if len(raw) != size or len(raw) > MAX_BYTES or "\x00" in text:
            continue
        score, reason = rank(name, goal, terms, text)
        rows.append(dict(path=name, size=size, revision=digest(raw), score=score, reason=reason))
    rows.sort(key=lambda r: (-r["score"], r["path"]))
    expired()  # Honour cancellation during the last read.
    return rows[:MAX_RESULTS], truncated or len(rows) > MAX_RESULTS
