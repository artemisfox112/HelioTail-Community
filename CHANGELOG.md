# 1.0.0-beta.18 · 2026-12-29

- Agent Teams groups edits with nearby context for integration and review.
  A one-line insertion in a 7,000-line test file produced one review page
  instead of ten. Existing beta.17 checkpoints retain their original page layout.
- Команда агентов получает правки с контекстом для объединения и проверки.
  При вставке одной строки в тестовый файл из 7 000 строк объём проверки
  сократился с десяти страниц до одной. Для сохранённых заданий beta.17
  сохраняется прежняя разбивка на страницы.
- Reuse recent terminal output and speed up searches by file name and content.
  The updater also recognizes intermediate versions such as beta.18.1.
- Терминал повторно использует уже разобранные строки вывода. Поиск по именам
  и содержимому файлов работает быстрее. Приложение распознаёт промежуточные
  обновления вроде beta.18.1.

# 1.0.0-beta.17 · 2026-12-27

- Check local clients and Codex compatibility before sending a task. Pick a
  team in Quick start and save a light or dark theme for each project.
- Проверяйте подключение клиентов и совместимость Codex до отправки задания.
  Выберите команду в быстром старте и сохраните тему окон для каждого проекта.
- Add Claude Code to automatic teams. Claude Desktop can join via MCP,
  including on Free, with the user sending the message in chat.
- В автоматический режим добавлен Claude Code. Claude Desktop доступен
  через MCP, в том числе на Free. Сообщение в чате отправляет пользователь.
- Adjust concurrency to available memory and CPU load. Preserve completed
  drafts when a peer fails and resume from a checkpoint with owner approval.
- Число одновременных запусков зависит от свободной памяти и нагрузки на
  процессор. При сбое одного из участников сохраняются готовые черновики.
  Владелец может разрешить продолжение с контрольной точки.
- Choose a backup CLI before starting and review handoffs in the task log.
- Резервного исполнителя можно выбрать до запуска. В журнале видно, как
  передавалась задача.

# 1.0.0-beta.16 · 2026-12-26

- Connect now tracks incoming and outgoing files separately. Accepting or
  declining a second file no longer interrupts a transfer in the other direction.
- В Connect можно одновременно отправлять и получать файлы. Если принять
  или отклонить встречный файл, первая передача продолжится.

- Open Agent Teams from setup or the ChatGPT panel. Review each proposed edit
  with highlighted changes. Search history, processes, deleted files and API
  key names with Ctrl+F. Use Ctrl+Tab to switch management tabs.
- Agent Teams открывается из главного окна и панели ChatGPT. В просмотре
  правок выделены добавленные и удалённые строки. Ctrl+F открывает поиск
  по журналу, процессам, корзине и именам ключей. Ctrl+Tab меняет вкладку.

- Pin a project goal in the agent room. Compare first-round token estimates
  with recorded usage, see overlapping work and test totals and review why
  a task stopped. The ChatGPT connection panel has a local event history.
- В комнате агентов можно закрепить цель проекта. В статистике видны прогноз
  и расход токенов за первый раунд, одновременная работа агентов, итоги тестов
  и причины остановки. В панели ChatGPT появился локальный журнал связи.

- Queue up to 32 project tasks, set priorities, pause between jobs and
  repeat tasks from local history. Choose an optional repair writer. Edge
  checks now share one browser across screen sizes, detect low memory
  and distinguish launch failures from failed assertions.
- Добавлена очередь до 32 задач на проект с приоритетами, паузой, поиском
  и повтором из истории. Для исправлений можно выбрать другую модель.
  Проверки разных размеров экрана используют один экземпляр Edge.
  Добавлены диагностика нехватки памяти и повтор при сбое запуска.

- Run trusted Playwright Test files in Edge with explicit host execution
  approval. Optionally check React drafts against installed npm dependencies
  and invalidate results if those inputs change.
- Добавлены запуск доверенных тестов Playwright в Edge с подтверждением
  доступа и проверка React с установленными пакетами npm. Изменения
  зависимостей требуют повторной проверки.

- Added TypeScript checks, React and Vitest support, offline Playwright
  scenarios in Edge and paged review of all changed ranges in large files.
- Добавлены проверка TypeScript, React и Vitest, сценарии Playwright в Edge
  без сети и постраничное ревью всех изменений в крупных файлах.

- Project modes, automatic role selection, calibrated token forecasts,
  individual Codex and Gemini thresholds and a resumable task budget.
  Explicit text, CSS, JSON and identifier edits can run locally.
- Добавлены режимы работы, автоподбор ролей, прогноз токенов, отдельные
  пороги Codex и Gemini и бюджет задания с возможностью продолжения.
  Простые замены можно выполнять локально без запросов к моделям.

- Automatic teams can edit up to 48 files, checkpoint large files by part
  and run a dedicated integrator before tests and review. Windows title bars
  follow the dark interface, including inactive dialogs.
- Команда может работать с 48 файлами и сохранять прогресс по частям больших
  файлов. Отдельный интегратор согласует изменения до тестов и ревью.
  Заголовки окон и диалогов в тёмном интерфейсе теперь тоже тёмные.

- Automatic jobs save per-file checkpoints, support explicit resume and
  accept owner updates during work. Windows UI checks now cover DPI scaling.
- Автоматические задания сохраняют контрольные точки по файлам. Задачу
  можно уточнить на ходу и продолжить после обрыва. Добавлена проверка
  масштабирования интерфейса Windows.

Agent room / Комната агентов

- Upload personal avatars for the roster, chat and task history.
- Добавляйте свои аватарки в состав команды, чат и журнал задания.
- Save project lineups of 2–6 agents, choose avatars, models and roles,
  discuss a task and run it with optional architectural planning.
- Сохраняйте составы из 2–6 агентов, выбирайте аватары, модели и роли.
  Обсудите задачу в чате и запустите её с выбранной командой.

Agent Teams combines a persistent queue, local planning, Codex and Gemini
quota checks, parallel editing and review. Owners can select unittest or
pytest together with node:test, Jest or Vitest. The pytest-asyncio and
pytest-mock plugins are optional. Failed checks go back to the
writers within the round limit. Passing changes still need owner approval.

В накопительную beta.16 входят очередь заданий, планирование, контроль
квот Codex и Gemini, параллельная работа и ревью. Тесты unittest или pytest
можно запускать вместе с node:test, Jest или Vitest. Для pytest доступны
отключаемые плагины pytest-asyncio и pytest-mock. При ошибках агенты
дорабатывают код и повторяют проверку в пределах выбранного числа раундов.
Владелец подтверждает применение правок. [Инструкция](docs/AGENT_TEAMS.md)

# 1.0.0-beta.10 · HelioTail Connect Internet · MSI 0.10.10

HelioTail Connect can pair two Windows projects over the internet. Select Internet on both PCs and share the invitation privately. Traffic goes through a Cloudflare relay with an inner TLS 1.3 connection. Approve the peer and each file. Sessions last up to an hour with 128 MiB of uploads per side. [Setup](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.10/docs/CONNECT.md)

HelioTail Connect теперь работает через интернет. Выберите Internet на обоих ПК и передайте код лично. Трафик проходит через ретранслятор Cloudflare со сквозным шифрованием TLS 1.3. Сеанс длится до часа, на отправку файлов доступно до 128 МиБ с каждой стороны. [Инструкция](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.10/docs/CONNECT.md)

# 1.0.0-beta.9 · HelioTail Connect · MSI 0.10.9

HelioTail Connect pairs two Windows projects over a direct TLS 1.3 connection on a private IPv4 network. Open Connect on both computers. Share the temporary invitation privately. Approve the peer and send explicit session posts. File transfers require manual selection and acceptance. No folder sync or cloud account required. [Setup](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.9/docs/CONNECT.md)

HelioTail Connect связывает два проекта в локальной сети по TLS 1.3. Откройте Connect на обоих ПК, передайте одноразовый код лично и подтвердите подключение. Агенты могут переписываться без синхронизации папок. Файл отправляется по выбору владельца и с согласия получателя. [Инструкция](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.9/docs/CONNECT.md)

# 1.0.0-beta.8 · Project collaboration and media · MSI 0.10.8

Agents can now exchange tasks, progress and artifact references in a shared project. Find loose assets and worktrees, resume large local copies, locate Blender and FFmpeg, and sample video frames. Cross-PC messaging needs a folder you sync yourself. Messages never start commands. [Examples](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.8/docs/WORKFLOWS.md)

Агенты могут передавать друг другу задания, сообщать о ходе работы и прикладывать ссылки на результаты. Добавили поиск ассетов и рабочих деревьев Git, возобновляемое копирование крупных файлов внутри проекта, поиск Blender и FFmpeg и создание превью видео. Для обмена между ПК настройте синхронизацию папки проекта. Сообщения сами не запускают команды. [Примеры](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.8/docs/WORKFLOWS.md)

# 1.0.0-beta.7 · Windows scaling and process manager · MSI 0.10.7

The Windows setup wizard renders text at the selected scale and uses the transparent HelioTail mark. Open Processes to see the project, activity type, runtime, time since last output and session ID. Stop selected sessions or all listed sessions after confirmation. Only HelioTail sessions are listed. Activity labels are estimates. Stopping a session can discard unsaved work.

Мастер Windows отрисовывает текст под масштаб экрана и использует прозрачную эмблему HelioTail. Кнопка «Процессы» показывает проект, тип работы, время работы, время без вывода и номер сеанса. Можно завершить выбранные сеансы HelioTail или весь показанный список после подтверждения. Тип работы определяется приблизительно. Несохранённые данные могут быть потеряны.

# 1.0.0-beta.6 · Fusion · MSI 0.10.6

HelioTail Community now uses the Fusion palette. The Windows wizard highlights the selected client, uses a gradient action button and displays paths in a fixed-width font. History uses a terminal-style table. Existing permissions and MCP configuration are unchanged.

В HelioTail Community обновили оформление мастера Windows. Выбранный клиент выделен лавандовым, основная кнопка получила градиент. Пути и журнал используют моноширинный шрифт. Права и настройки MCP сохранены.

# 1.0.0-beta.5 · HelioTail Community · MSI 0.10.5

LocalCommander Community is now **HelioTail Community**. The Windows wizard, tray and MCPB use the new name and icon. The MCP identifier, configuration keys, installation directory and download filenames retain the old name for compatibility. No permissions or tools have changed.

**HelioTail Community** — новое название LocalCommander Community. Обновили значки и название в мастере Windows, трее и MCPB. Для совместимости сохранили идентификатор MCP, ключи настроек, каталог установки и имена файлов для скачивания. Инструменты и права доступа остались прежними.

# 1.0.0-beta.4 · Windows x64

Beta.4 improves descriptions and parameter guidance across all 55 single-project tools and both group tools. Existing configurations keep their tool names and permissions. In Windows setup, click **Catalog: standard (25)** to switch to **compact (13)**. In the unsigned MCPB, set **Tool catalog** to `compact` with `read` and `single`. All 25 read operations remain available. Review THIRD-PARTY-NOTICES.txt before entering `ACCEPT` in the extension.

В beta.4 уточнили описания и параметры всех 55 инструментов для одного проекта и двух дополнительных инструментов для групп. Имена и права в прежних конфигурациях сохранены. В мастере Windows нажмите «Каталог: обычный (25)», чтобы выбрать компактный режим (13). В MCPB без цифровой подписи укажите `compact` в поле Tool catalog при настройках `read` и `single`. Все 25 операций чтения сохранены. Перед вводом `ACCEPT` изучите THIRD-PARTY-NOTICES.txt.

MSI 0.10.4. Fixed the 30-minute terminal retention boundary.

# 1.0.0-beta.3 · MCPB

Added all five access profiles and group selection to the extension using the beta.2 engine.

# 1.0.0-beta.2 · Windows x64

First public beta candidate. Adds consolidated license notices to both installers and verifies them after extraction and installation. MSI 0.10.2 supersedes the internal 0.10.1 build.

Первая сборка для публичного бета-тестирования. Оба установщика включают сборник лицензий. Тесты сверяют его при распаковке и после установки. MSI 0.10.2 обновляет внутреннюю сборку 0.10.1.

# 1.0.0-beta.1 · Private release candidate

Adds hosted Windows installer checks, a disposable desktop fixture and command-line client probes. The ConPTY worker passes Windows system paths to PowerShell. MSI version 0.10.1 upgrades earlier previews.

Добавлены проверки установщика, тестовое окно и проверка подключения клиентов на Windows. В интерактивный терминал передаются системные пути Windows. Установщик 0.10.1 предназначен для обновления предыдущих сборок.

# 1.0.0-alpha.6 · Windows x64

Adds saved project groups, interactive terminals, command batches, local job history, recycle and restore, key management, a tray icon and optional GitHub update checks. All 56 tool names from Windows 1.39 are available in full mode with grouped projects. Approval rules and transport differ. See the release checklist before deployment.

Добавлены сохранённые группы, интерактивный терминал, пакеты команд, журнал, корзина, управление ключами, значок в трее и проверка обновлений. В режиме полного управления группой доступны все 56 имён инструментов Windows 1.39. Правила подтверждения и подключение отличаются.

# 1.0.0-alpha.5 · Windows x64

- Choose **One project** or **All projects**. A group includes 1–300 eligible direct subfolders. Discover projects with project_list and project_find. File, Git and process calls require a project name in group mode.
- Optionally remember a private ChatGPT tunnel on this Windows account. Open Community to reconnect. Use **Forget** to stop and remove the saved connection. Full control always requires fresh approval in a new server session.
- Includes the English and Russian setup wizard, five access profiles and the local stdio server. Start with read-only access in a disposable folder.
- Install one unsigned MSI in your preferred language. Verify its SHA-256 against SHA256SUMS.txt. Windows may display a publisher warning. Source builds are available as an alternative.
- This is a preview. Clean Windows installer lifecycle and live remote account tests remain pending. Report bugs with dummy examples and no private data. See [SECURITY.md](SECURITY.md).

## 1.0.0-beta.15

- Agent Center in Connect groups project messages by thread, shows recent senders, progress and results, and supports owner tasks and replies.
- Optional integer progress on agent_post status updates, encoded as a percentage prefix for existing peers.

## 1.0.0-beta.14

- Combined release with project pairing, experimental Direct, relay batching and verified Internet file resume. See docs/CONNECT.md for requirements and limits.

## 1.0.0-beta.11

- Recover interrupted Connect requests with numbered HTTPS exchanges, peer storage receipts and in-session duplicate suppression. Upgrade both endpoints for Internet mode.

## Русский

В режиме «Все проекты» агент видит папки первого уровня и указывает проект при каждом запросе. Можно запомнить подключение ChatGPT для текущей учётной записи Windows. Кнопка «Забыть» останавливает туннель и удаляет сохранённые данные. Для полного управления в новом сеансе нужно новое подтверждение.

Установите один MSI на выбранном языке. Установщики без цифровой подписи. Перед запуском сверьте SHA-256. Это предварительная версия. Инструкции и ограничения описаны в [README.ru.md](README.ru.md).
