# Agent Teams · beta.16 development preview

This branch is for local source testing. The released beta.15 packages and
the default MCP catalog have not changed. No provider credentials are needed
for the synthetic checks.

## Test a task on Windows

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
   A client must implement polling or call again when its turn starts.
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

## Следующий этап

Подключить циклы работы реальных клиентов, контроль расхода по данным провайдера
и проверку несколькими исполнителями. Отдельно проверить прерывание работы на двух
ПК, работу с несколькими файлами и откат при конфликте. До этого входящие задания
Connect остаются сообщениями. Применение изменений доступно только владельцу.
