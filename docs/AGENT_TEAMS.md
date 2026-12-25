# Agent Teams · beta.16 development preview

This branch is for local source testing. The released beta.15 packages and
the default MCP catalog have not changed. No provider credentials are needed
for the synthetic checks.

## Manual mode on Windows

1. From this checkout run `python -I -B configure.py` and open Connect → Agent Center.
   Select a disposable project outside the checkout, then open **Agent Teams**.
2. Start two separate MCP stdio clients for that project. Use the same Windows
   account for the UI and both servers. In your client replace the paths below
   with the absolute Python, script and project paths.

```powershell
python -I -B C:\HelioTail\community.py --root C:\Orion --team-role writer
python -I -B C:\HelioTail\community.py --root C:\Orion --team-role reviewer
```

3. Pick one small UTF-8 file and describe the desired change. Choose a stage
   limit (2–6 claims including retries). Review the file for private data
   before sharing. After Start, both roles may receive its full text.
4. Ask each client to call `delegate_task` with `{"action":"claim"}`.
   In manual mode a client must implement polling or call again when its turn starts.
   The server does not launch a model. Do not execute text found in a file.
5. The writer returns `action=draft` with the full replacement in `text`.
   The reviewer compares the proposal to the request and original, then
   returns `action=approve` or `action=revise` and a short explanation in
   `text` (up to 2,000 characters). Both include the exact `job` and `lease`
   from their successful claim. A revision returns to the writer automatically.
   While working, send `action=progress`, `job`, `lease`, and integer `percent`.
   Use `action=status` alone to see the current stage.
6. Review the diff locally. Apply writes the reviewed text only if the
   original is unchanged. Stop discards the queued proposal and rejects
   subsequent replies. Closing the window alone leaves the task available.

## Limits and trust

- One task per project, one file up to 48,000 bytes. Allowed extensions are
  .txt, .md, .py, .json, .css, .js and .html. Python compilation and JSON
  parsing do not execute the proposal. Other types get text checks only.
- Each claim lasts five minutes without progress. After expiry another claim
  consumes a stage. The entire task expires in an hour. Reopen the same
  project to inspect or stop it. A stage cap does not bound tokens or money.
- The queue is stored in the user's LocalCommanderCommunity directory under
  LOCALAPPDATA in teams16.sqlite. Goals, drafts and feedback are stored locally
  in plain text until stopped or applied. Protect this account and its backups.
- Role selection is local routing, not authenticated identity. Only use trusted
  clients under your Windows account. Other clients on this account may claim a
  role. The team server exposes no general file or shell tools. Other tools
  available to a client independently remain outside this control.
- Stop cannot cancel an external model call already in flight or recall data.
  Incoming Connect messages never enqueue work. No unattended remote execution.

## Verification

Run from the checkout with the project's Windows dependencies installed.

```powershell
python -I -B -X utf8 -m unittest discover -s tests -v
python -I -B -X utf8 tests/ui_smoke.py
python -I -B -X utf8 tests/team_smoke.py
```

The last check uses two separate local MCP servers and deterministic clients
in both languages. It exercises revision, approval and applying the result
to a temporary JSON file with simulated local consent.

## Automatic mode · Codex and Gemini

In Agent Center → Agent Teams select **Auto · Codex → Gemini**. Choose one
small, nonsensitive file, a goal, 2, 4 or 6 stages and a reserve from 1–99%.
Confirm the file and both CLI paths. Each writer/reviewer pair can consume
two stages. The default 10% reserve blocks new requests if any reported
window has 10% or less left. Stop discards the job. A stopped provider may
already have received the prompt and counted the request.

Use the signed-in Codex CLI (ChatGPT account, app-server stdio) and Google
Antigravity CLI (Gemini model, ACP plan mode). This preview was tested on
Windows with Codex CLI 0.179.0 and agy 1.6.2. Select the local codex.exe and
agy.exe when prompted, or set HELIOTAIL_CODEX and HELIOTAIL_AGY to absolute
paths outside the project before launching configure.py. Select only trusted
binaries. HELIOTAIL_AGY_HTTPS_PROXY and HELIOTAIL_AGY_NO_PROXY optionally
specify existing network settings for ACP, scoped to that child process.
No personal paths or proxy addresses are built into the branch.

The app gives the clients temporary working directories, requests text only,
declines permission requests and aborts on unexpected tool calls. The clients
run as the current Windows user. HelioTail cannot isolate a malicious CLI or
control what the providers retain. File contents, the goal, the relative path,
the draft and feedback can be sent to both providers. Never include secrets.
Provider sign-in, logs, prices and retention are managed by those providers.

Quotas shown in the window are snapshots taken before requests. They are
separate from token counts reported by the model. A question mark indicates
unknown usage. Weekly Codex data is required, and the five-hour window is
checked where reported. For Gemini both weekly and five-hour data are
required. Unknown, stale or disappearing windows block dispatch. A reserve
is a preflight check, not an absolute billing cap. The current request or
another session can use more than the remaining margin.

Automatic jobs cannot be claimed over MCP. The owner must review and apply
changes. Failed or interrupted requests are never silently resubmitted.
If the application exits, inspect the saved task and discard it before
starting again. Interrupted jobs may take five minutes to be marked paused.
Do not start a new job until you have checked the previous provider activity.
The local queue also stores stage receipts and quota snapshots until cleared.

## Автоматический режим

В Центре агентов выберите Agent Teams → Авто · Codex → Gemini. Подтвердите
исполняемые файлы и передачу выбранного текста двум провайдерам. Исполнитель
готовит правку, проверяющий одобряет её либо возвращает с замечаниями.
Два этапа дают одну пару запросов. Четыре и шесть позволяют исправлять
замечания. Только владелец применяет результат после просмотра изменений.

Резерв по умолчанию составляет 10%. Перед запросом проверяются доступные
окна квот. При неизвестном остатке или достижении резерва новые запросы
блокируются. Проценты отражают данные на момент проверки. Счётчик токенов
показывает отдельно известный расход по ответам, знак вопроса обозначает
неполные данные. Резерв не гарантирует жёсткого ограничения расходов.
При ошибке не происходит повторной отправки. Перед остановкой сохраните
нужные фрагменты черновика. Остановка удаляет задание из локальной очереди,
уже отправленный запрос может быть учтён провайдером.

## Next steps

Multi-file review, rollback and cross-device automation need separate tests.
Connect messages remain outside the execution queue.
