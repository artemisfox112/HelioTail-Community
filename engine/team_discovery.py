"""Bounded local search for planning and opt-in client diagnostics."""
from collections import deque
from itertools import islice
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import threading
import time

from agent_teams import digest
import team_clients as clients
from team_parts import MAX_FILE as MAX_BYTES
import team_presence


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


def _local(path, project):
    return (path.is_absolute() and not path.anchor.startswith(("\\", "//"))
            and ".." not in path.parts and not path.is_relative_to(project))


def _locations(project, provider):
    key, name = clients.CLI_NAMES[provider]
    if value := os.environ.get(key):
        yield Path(value.strip('"'))
    try:
        home = Path.home()
    except RuntimeError:
        home = None
    if home:
        yield home / ".local/bin" / name
        if provider == "Gemini":
            yield home / ".antigravity/bin" / name
    if provider == "Codex" and os.environ.get("LOCALAPPDATA"):
        folder = Path(os.environ["LOCALAPPDATA"]) / "OpenAI/Codex/bin"
        yield folder / name
        try:
            if _local(folder, project) and folder.resolve(strict=True) == folder:
                # Codex Desktop can retain several numbered CLI installations.
                with os.scandir(folder) as entries:
                    versions = [e.name for e in islice(entries, 64)
                                if re.fullmatch(r"(?:[0-9][a-zA-Z0-9.-]{0,80}|[a-fA-F0-9]{8,64})", e.name)]
                for version in sorted(versions, key=lambda v: tuple(map(int, re.findall(r"\d+", v))),
                                      reverse=True):
                    yield folder / version / name
        except (OSError, RuntimeError, ValueError):
            pass
    folders = []
    if os.environ.get("APPDATA"):
        folders.append(Path(os.environ["APPDATA"]) / "npm")
    folders.extend(Path(s.strip('"')) for s in os.get_exec_path()[:128] if s)
    for folder in dict.fromkeys(folders):
        yield folder / name
        if provider == "Claude":
            npm = folder / "node_modules/@anthropic-ai"
            for package in ("claude-code-win32-x64", "claude-code-win32-arm64", "claude-code/bin"):
                yield npm / package / name
        if provider == "Codex":
            npm = folder / "node_modules/@openai/codex"
            for arch in ("x86_64", "aarch64"):
                vendor = Path("vendor") / (arch + "-pc-windows-msvc") / "codex" / name
                yield npm / vendor
                package = "codex-win32-" + ("x64" if arch == "x86_64" else "arm64")
                yield npm / "node_modules/@openai" / package / vendor


def _candidate(path, project, provider):
    from team_claude import desktop_app
    try:
        return (_local(path, project) and path.name.lower() == clients.CLI_NAMES[provider][1]
                and path.is_file() and path.resolve(strict=True) == path
                and not (provider == "Claude" and desktop_app(path)))
    except (OSError, RuntimeError, ValueError):
        return False


def client_candidates(project, provider):
    """Picker suggestions only. Never run or approve a discovered executable."""
    if provider not in clients.CLI_NAMES:
        return []
    paths = []
    for path in _locations(project, provider):
        if path not in paths and _candidate(path, project, provider):
            paths.append(path)
            if len(paths) == 16:
                break
    return [str(path) for path in paths]


def _check_gemini(binary, stop):
    clients._verify("Gemini", binary)
    with tempfile.TemporaryDirectory(prefix="ht-check-", ignore_cleanup_errors=True) as folder:
        client = clients.Gemini(binary[0], folder, stop)
        # agy 1.6.4 prints help on stderr. Do not initialize ACP or start a session.
        help_text = client._probe("acp", "--help", prefix="GEMINI",
                                  options=dict(client.options, stderr=subprocess.STDOUT))
    flags = set(re.findall(r"(?m)^[ \t]*(?:-\w,[ \t]+)?(--[\w-]+)(?=\s|=|$)", help_text))
    if not flags:
        raise clients.ProviderError("GEMINI_PROBE_FAILED")
    if not {"--stdio", "--sandbox", "--disable-telemetry", "--include-default-customizations"} <= flags:
        raise clients.ProviderError("GEMINI_UNSUPPORTED")


def _problem(code, tr):
    if code in ("CLAUDE_BILLING", "CLAUDE_LOGIN_REQUIRED"):
        label = tr("Нужна подписка", "Subscription needed") if code == "CLAUDE_BILLING" else tr("Войдите", "Sign in")
        hint = tr("Войдите через claude auth login по подписке. Для Free выберите Claude Desktop.",
                  "Run claude auth login with a subscription. For Free, use Claude Desktop.")
    elif code in ("CHECK_CLI_PATH", "CLI_CHANGED"):
        label = tr("Проверьте файл", "Check file")
        hint = tr("Заново выберите доверенный файл CLI вне проекта.",
                  "Reselect a trusted CLI executable outside the project.")
    elif code in ("CODEX_UNSUPPORTED", "CLAUDE_UNSUPPORTED", "GEMINI_UNSUPPORTED"):
        label = tr("Несовместим", "Incompatible")
        hint = {"CODEX_UNSUPPORTED": tr("Обновите Codex CLI с поддержкой app-server.",
                                        "Update Codex CLI to a version with app-server."),
                "CLAUDE_UNSUPPORTED": tr("Выберите актуальный Claude Code CLI.",
                                         "Select an up-to-date Claude Code CLI."),
                "GEMINI_UNSUPPORTED": tr("Обновите Antigravity CLI с поддержкой ACP.",
                                         "Update Antigravity CLI to a version with ACP.")}[code]
    elif code in ("CODEX_PROBE_TIMEOUT", "GEMINI_PROBE_TIMEOUT", "CLAUDE_TIMEOUT"):
        label = tr("Нет ответа", "Timed out")
        hint = tr("Закройте зависший клиент и повторите проверку.", "Close the unresponsive client and retry.")
    else:
        # Unknown errors can contain arbitrary program output or local paths.
        code = "PROBE_FAILED"
        label = tr("Не проверен", "Not verified")
        hint = tr("Проверьте установку CLI и повторите проверку.", "Check the CLI installation and retry.")
    return dict(state="attention", label=label, hint=hint, code=code)


def client_status(q, provider, tr, *, binary=None, stop=None, probe=False):
    """Passive discovery by default. Only probe a separately approved (path, hash) in a worker."""
    if stop is not None and stop.is_set():
        raise InterruptedError()
    if provider == clients.DESKTOP:
        if team_presence.connected(q):
            return dict(state="ok", label=tr("MCP на связи", "MCP online"), code="MCP_ONLINE",
                        hint=tr("Откройте чат Claude Desktop для участия в задаче.",
                                "Open a Claude Desktop chat to participate in the task."), path="")
        return dict(state="missing", label=tr("Нет связи", "Offline"), code="MCP_OFFLINE",
                    hint=tr("Подключите проект к MCP и перезапустите Claude Desktop.",
                            "Connect the project via MCP and restart Claude Desktop."), path="")
    if provider not in clients.CLI_NAMES:
        return _problem("CHECK_CLI_PATH", tr)
    project = q.ws.root
    if not probe:
        paths = client_candidates(project, provider)
        if paths:
            return dict(state="found", label=tr("Найден", "Found"), code="CLI_FOUND", path=paths[0],
                        hint=tr("Подтвердите файл для проверки CLI.", "Confirm the file to check the CLI."))
        name = clients.CLI_NAMES[provider][1]
        app = {"Gemini": "Antigravity CLI", "Codex": "Codex CLI", "Claude": "Claude Code"}[provider]
        return dict(state="missing", label=tr("Не найден", "Not found"), code="CLI_MISSING", path="",
                    hint=tr(f"Установите {app} или выберите {name}.", f"Install {app} or select {name}."))
    if (not isinstance(binary, tuple) or len(binary) != 2 or not isinstance(binary[0], str)
            or not _candidate(Path(binary[0]), project, provider)):
        return _problem("CHECK_CLI_PATH", tr)
    stop = stop or threading.Event()
    try:
        if provider == "Codex":
            result = clients.check_codex(binary, stop)
            hint = (tr("Поддерживается --log-dir.", "Supports --log-dir.") if result.get("native_log") else
                    tr("Совместим через настройки app-server.", "Compatible via app-server settings."))
            hint += tr(" Вход не проверялся.", " Sign-in not checked.")
        elif provider == "Claude":
            result = clients.check_claude(binary, stop)
            if not result["authenticated"]:
                return _problem("CLAUDE_LOGIN_REQUIRED", tr)
            hint = tr("Вход в Claude Code подтверждён.", "Claude Code sign-in confirmed.")
        else:
            _check_gemini(binary, stop)
            result = {}
            hint = tr("Параметры ACP доступны. Вход не проверялся.", "ACP flags supported. Sign-in not checked.")
    except InterruptedError:
        raise
    except clients.ProviderError as exc:
        return _problem(str(exc), tr)
    except OSError:
        return _problem("PROBE_FAILED", tr)
    version = result.get("version")
    return dict(state="ok", label=tr("Совместим", "Compatible"), code="CLI_COMPATIBLE",
                hint=(version + " · " if version else "") + hint)
