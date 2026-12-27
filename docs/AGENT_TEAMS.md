# Agent Teams

**Build a team of agents on one PC** · [Watch Codex, Gemini and Claude Desktop](https://artemisfox112.github.io/HelioTail-Community/media/teams17-en.mp4) · [Try a two-agent example](QUICKSTART_TEAMS.md#english)

Open **Agent Teams** on the HelioTail home screen or in the ChatGPT panel.
A team can have two to six profiles and up to three concurrent writers.
Automatic mode supports Codex, Claude Code and Gemini. You can also pair a CLI
with [Claude Desktop via local MCP](#claude-on-windows), including a Free chat.
Other compatible MCP clients can take a writer or reviewer role in manual mode.

Select a project folder. **Clients** shows installed CLI candidates. If a
client is missing, use **Browse…**. Read the full path and choose **Check**
only for programs you trust. This runs local diagnostics without sending
project files to a model. Codex and Gemini checks establish compatibility.
Claude Code also checks sign-in. Claude Desktop shows the MCP connection
for this project. A compatible CLI stays selected until you close Agent Teams.
Use **Light** or **Dark** to save the team window theme for this project.

**Quick start** switches to **Automatic** without starting a task.
To try the example in the video, choose **Quick start**. Set **Writers** to Codex
and **Review** to Gemini. Select sources manually or use **Plan…**. Pick
tests separately. HelioTail runs them on the draft before sending it for
review. You can also use one provider for both roles in separate sessions.

Sign in to Codex CLI with ChatGPT and to Google Antigravity CLI for Gemini.
Check the files, assignments and token estimate
before you confirm. Each selected provider may receive the selected source code.
Opening Agent Teams grants no MCP permissions. Select **View edits** to
compare the proposal with the original. **Apply** writes the changes.

[Roles and chat](#agent-room) · [Planning](#plan-a-task) · [Limits](#project-mode-and-limits) · [Tests](#automatic-checks-on-windows) · [Queue](#project-queue) · [Recovery](#checkpoints-and-owner-updates) · [Statistics](#task-statistics-and-connection-diagnostics)

**Соберите команду агентов на одном ПК** · [Посмотреть работу Codex, Gemini и Claude Desktop](https://artemisfox112.github.io/HelioTail-Community/media/teams17-ru.mp4) · [Попробовать пример с двумя агентами](QUICKSTART_TEAMS.md#russian)

Откройте **Команда ИИ** на главном экране HelioTail или **Agent Teams** в панели ChatGPT.
В команде от двух до шести участников. До трёх исполнителей могут
работать параллельно. Автоматический режим поддерживает Codex, Claude Code и Gemini.
К ним можно подключить [Claude Desktop через локальный MCP](#claude-на-windows),
в том числе с бесплатным аккаунтом.
Другие совместимые MCP-клиенты могут взять роль исполнителя или
ревьюера в ручном режиме.

Выберите папку проекта. Откройте **Подключение** и сверьте полные пути
к программам. Если нужного клиента нет в списке, нажмите **Обзор…**.
Нажимайте **Проверить** только для доверенных программ. Проверка запускает
клиент без отправки файлов проекта модели. Для Codex и Gemini она показывает
совместимость, а для Claude Code ещё и состояние входа. У Claude Desktop
видна связь с проектом по MCP. Выбранный совместимый клиент запоминается
до закрытия окна Agent Teams. Кнопки **Светлая** и **Тёмная** сохраняют
тему окон команды для этого проекта.

**Быстрый старт** включает автоматический режим без отправки задания.
Чтобы повторить пример из видео, нажмите **Быстрый старт**. В поле **Правки**
выберите Codex, в поле **Проверка** — Gemini. Укажите исходники вручную или
нажмите **Составить план…**. Отдельно укажите тесты. HelioTail запустит
их на черновике перед отправкой на ревью. Можно поручить обе роли одному
сервису. Тогда проверка пройдёт в отдельном сеансе.

Для Codex войдите в Codex CLI через ChatGPT, для Gemini — в Google
Antigravity CLI. Перед подтверждением сверьте назначения, файлы
и прогноз расхода токенов. Каждый выбранный провайдер может получить код.
Открытие окна не выдаёт права клиенту MCP. Нажмите **К правкам** для
сравнения с исходником. **Применить** записывает изменения на диск.

[Роли и чат](#комната-агентов) · [План](#как-составить-план) · [Лимиты](#режим-и-лимиты-проекта) · [Тесты](#проверка-и-исправление-ошибок) · [Очередь](#очередь-проекта) · [Восстановление](#контрольные-точки-и-уточнения) · [Статистика](#статистика-задачи-и-диагностика-связи)

## Монитор команды

Откройте **Монитор** в Agent Teams. В окне видны назначенные клиенты,
роли, этапы и текущие файлы. Выберите строку, чтобы увидеть полный путь
внутри проекта, имя агента и модель, если они известны. Окно можно оставить
открытым рядом с заданием.

* **Остаток** показывает наименьший процент среди окон квоты по последней
  проверке клиента. Это общая квота провайдера для работающих через него
  агентов. Для устаревших или недоступных данных показан прочерк.
* **ЦП** и **МиБ** учитывают процесс CLI и его дочерние процессы на этом
  компьютере. Измеряется частная память, находящаяся в ОЗУ. Для Claude
  Desktop через MCP расход ресурсов и остаток квоты неизвестны.
* **Передать…** позволяет назначить другую программу из уже разрешённых
  для этого задания. Выберите ещё не отправленный этап или следующую часть
  большого файла. Проверьте нового получателя и подтвердите передачу.
  Ему станут доступны выбранные файлы и рабочий контекст. Используется
  модель клиента по умолчанию. Уже отправленный запрос завершает прежний
  агент. Ручная передача отключает автопродолжение. При передаче на паузе
  нажмите **Продолжить**, когда будете готовы. Claude Desktop участвует
  через отдельный чат и недоступен для такой замены.
* **История передач** объединяет ручные назначения, срабатывания
  автозамены и передачу доработок эксперту. После применения правок
  откройте запись в **Очереди**.
* **Уведомления** действуют для этого окна Agent Teams. Если окно в фоне,
  заголовок и кнопка на панели задач сообщат о готовом результате или
  необходимости действия. Названия файлов и текст задачи в них не попадают.

После трёх последовательных замеров загрузки ЦП от 90% HelioTail
ограничивает следующую группу одним исполнителем. После двух замеров
до 70% вновь действует выбранный предел с учётом свободной памяти.
Замеры выполняются примерно раз в секунду во время работы CLI.
Запущенные запросы продолжаются, настройки параллелизма сохраняются.

## Team monitor

Open **Monitor** in Agent Teams to see client assignments, roles, steps
and current files. Select a row for its project-relative path, agent name
and model when available. You can keep this window open alongside the task.

* **Quota left** is the lowest remaining percentage across windows at the
  last provider check. Agents using the same account share this quota.
  A dash indicates missing or expired data.
* **CPU** and **MiB** include the local CLI process and its descendants.
  Memory is the private resident working set. CPU, RAM and account quota
  are unavailable for Claude Desktop over MCP.
* Choose **Reassign…** to switch an unsent step or an upcoming file part to
  another CLI already approved for this job. Confirm the recipient before
  sharing selected files and working context. The replacement uses its
  default model. Requests already sent finish with the original agent.
  A manual switch turns off Auto-resume. A paused task stays paused until
  you select **Resume**. Claude Desktop uses its own chat workflow and
  cannot be switched this way.
* **Handoff history** combines manual changes, automatic fallback and
  expert repair assignments. After applying edits, see the record in **Queue**.
* **Notifications** apply to this Agent Teams window. The background window
  title and taskbar button signal results and requests for attention without
  disclosing the task or filenames.

After three consecutive system CPU readings at or above 90%, HelioTail
limits the next batch to one writer. After two readings at or below 70%,
the chosen limit applies again, subject to available RAM. Samples are taken
about once a second during CLI sessions. In-flight requests continue and
your parallelism preference stays unchanged.

## Память и автозамена

В автоматическом режиме поле **Автозамена** по умолчанию выключено.
Выберите один резервный клиент для этого задания — Codex, Gemini или
Claude Code. Перед запуском укажите программы всех выбранных клиентов.
Подтверждая запуск, вы разрешаете передать резервному провайдеру выбранный
код и контекст. Для Claude Desktop с бесплатным аккаунтом сохраняется
отдельный порядок работы через чат.

Если основной клиент не прошёл проверку или достиг резерва квоты,
HelioTail проверит лимиты запасного и продолжит с ближайшего незавершённого
шага. Замену, роль и причину видно в задании. Сохраняются цель, ваши
уточнения, готовые правки, заметки ревьюера и результаты проверок.
Модель выбирает резервный клиент. История личных чатов не передаётся.
После явного отказа возможна одна дополнительная попытка на этом шаге.
Резерв токенов за отклонённый запрос сохраняется. Если ответ потерян
или второй клиент недоступен, задание встанет на паузу.

Если рецензент закрылся, пока исполнители писали код, HelioTail проверит
соединение перед отправкой на ревью. Резервный клиент получит готовые
правки и результаты тестов. Выполненные шаги повторять не потребуется.

Если связь оборвалась после отправки запроса, провайдер мог уже списать
токены. HelioTail дождётся ответов остальных исполнителей и сохранит их
правки. Проверьте контрольную точку и нажмите **Продолжить**, если готовы
повторить незавершённый шаг. Оценка расхода за потерянный запрос останется
в бюджете. Остановка задания вручную по-прежнему прерывает всю команду.

Перед запуском очередной группы исполнителей HelioTail сверяется с доступной
физической памятью Windows. На каждый поток требуется 768 МиБ, максимум
три потока в пределах выбранного числа. Ниже 768 МиБ работа приостанавливается.
Для передачи этапа отключённому Claude Desktop требуется 1536 МиБ.
Перед автоматическим открытием чата без подключения MCP программа дополнительно
проверяет, свободно ли 2816 МиБ. Пока памяти меньше или показания недоступны,
можно открыть чат вручную или скопировать запрос. Показания в задании
относятся к моментам проверок.
Программа не завершает запущенные приложения и не ограничивает их расход ОЗУ.
Если Windows не вернула показание, действует выбранный предел потоков.

### Автопродолжение

Перед запуском автоматического задания включите **Автопродолжение** и
подтвердите состав команды, файлы и проверки. По умолчанию оно выключено.
Разрешение действует до 24 часов и допускает до 12 возобновлений текущего
задания в рамках исходного лимита запросов. Применение правок остаётся за вами.

Если не хватает памяти, HelioTail ждёт её освобождения. При исчерпании
доступной квоты он ждёт известного времени сброса и заново проверяет лимиты.
После перезапуска Windows откройте HelioTail обычным способом. Он найдёт
активное задание и продолжит с сохранённого шага, если это безопасно.
Автозапуск Windows при этом не меняется. Нажмите **Оставить на паузе**,
чтобы отменить ожидание.

Если клиент завис при подготовке, возможен один повторный запуск до отправки
запроса. При потере ответа, прерванном тесте или изменении файлов, тестов
либо программы клиента нужна ваша проверка. Ручная пауза или уточнение
отменяет разрешение на автоматическое продолжение.

## Memory and fallback

In Automatic mode, **Fallback** is off by default. Choose one backup CLI
for this job — Codex, Gemini or Claude Code. Locate the selected clients
before starting. Confirming the run allows the backup provider to receive
the selected code and task context. Claude Desktop, including free accounts,
keeps its separate chat workflow.

If a client fails a supported preflight check or reaches its quota reserve,
HelioTail checks the backup's limits and resumes at the unfinished step.
The job shows the affected role and reason. The replacement uses its default
model and gets relevant context from the goal, owner updates, drafts, review
notes and checks. Private chat history stays out of the handoff.
An explicit refusal permits one extra attempt at that step. The declined
call keeps its token reservation. An uncertain reply or unavailable backup
pauses the job.

If the reviewer exits while writers are working, HelioTail checks the
connection before sending the review. The backup receives the drafts and
test results. Completed steps stay complete.

If a connection drops after dispatch, the provider may already have charged
for the request. HelioTail waits for other writers to finish and saves their
drafts. Inspect the checkpoint and select **Resume** to retry the unfinished
step. The lost request still counts toward the estimated token budget.
Stopping the job manually continues to interrupt the whole team.

Before each group of writers, HelioTail allows one worker per 768 MiB of
available physical RAM on Windows, up to three and within your chosen limit.
Below 768 MiB the job pauses. A disconnected Claude Desktop handoff needs
1536 MiB. Without an MCP connection, Auto-open also checks for 2816 MiB
free immediately before launching the chat. If RAM is low or the reading
is missing, you can still open the chat manually or copy the prompt.
The job shows samples taken at
dispatch boundaries. HelioTail neither terminates applications nor caps their
memory usage. If Windows supplies no reading, your worker limit still applies.

### Auto-resume

Enable **Auto-resume** before starting an automatic job and confirm the team,
files and checks. It is off by default. Approval covers up to 12 resumptions
of the active job within 24 hours. The original call limit still applies.
You decide whether to apply the edits.

HelioTail waits for available RAM or a known quota reset and rechecks limits
before work resumes. After restarting Windows, open HelioTail as usual.
It finds the active job and continues at a safe checkpoint. Windows startup
settings stay unchanged. Choose **Stay paused** to cancel a scheduled retry.

A client that times out during setup can restart once before dispatch.
Review the task yourself if a reply is missing, a test was interrupted or
sources, tests or client executables changed. Pausing manually or updating
the task revokes automatic recovery.

## Очередь проекта

1. В Agent Teams выберите файлы и тесты, введите задачу. Откройте «Очередь»,
   выберите приоритет и нажмите «В очередь». Это подготовка без вызовов ИИ.
   В проекте помещается до 32 задач, включая текущую и отложенные черновики.
2. «Запустить очередь» показывает список заданий, файлов, исполнителей
   и проверок. Проверьте его перед подтверждением. Тесты Playwright Test
   выполняются с правами вашей учётной записи Windows. Выбирайте только
   доверенный код. Разрешение действует на показанные задания до конца сеанса.
3. Сначала выполняются задания с высоким приоритетом, при равном приоритете
   первым идёт добавленное раньше. «Пауза после задачи» останавливает переход
   к следующей. При перезапуске список восстанавливается. Автопродолжение
   действует только для активного задания. Подтвердите оставшуюся очередь
   заново. При изменении исходников, тестов или пакетов
   проверьте остановленное задание перед продолжением.
4. Готовые варианты остаются в очереди. Нажмите «Открыть», проверьте
   изменения и нажмите «Применить» либо верните вариант через «Отложить».
   Следующая задача читает файлы с диска. Независимые задачи можно запускать
   одной группой. Если одна задача зависит от другой, сначала примените первую.
5. Поиск работает по заданию и именам файлов и тестов. «Повторить» заново
   читает текущие файлы. У новой задачи нет прежних разрешений и результатов.
   В локальной истории остаются до 100 применённых или остановленных
   автоматических задач, включая текст задания, имена файлов и параметры.
   Удаляйте записи по одной или нажмите «Очистить историю».

«Усиление…» выключено по умолчанию. Выберите для проекта модель и усилие
из сохранённого состава или введите их вручную до добавления задач. При
2–3 раундах после неуспешной проверки повторную правку получит выбранный
исполнитель. После замечаний ревьюера ему поручат только указанные файлы.
Число раундов и лимиты сохраняются. Локальные команды обходятся без ИИ.

При нехватке памяти HelioTail ждёт до шести секунд перед запуском Edge.
Если ожидание не помогло, освободите память и продолжите задачу. При
неудачном старте до загрузки тестов допускается одна повторная попытка
в рамках исходного времени. Обрыв проверки останавливает задачу.

## Project queue

Pick sources and tests in Agent Teams, enter a goal and choose Queue → Add to
queue. Set a priority before adding or select a waiting item and use Change.
A project holds 32 tasks including active and parked drafts. Run queue asks
for approval of the listed tasks only. Inspect the provider choices, files
and test options. Only accept trusted Playwright Test files as they run
under your Windows account. New items need fresh approval. After a restart,
only the active job can auto-resume. Approve the remaining queue again.

One job runs at a time, highest priority first and oldest first within a
priority. Pause after task stops dispatch. Reopen the project to recover
the list. Inspect a paused task if its inputs have changed. Open a result to
review the diff, then Apply or use Put back. Pending tasks read files from
disk. Apply prerequisites before queuing dependent work.

Filter by goal, source or test name. Repeat reads current inputs into a new
job without old results or approval. History stores the last 100 applied or
stopped automatic tasks, including goals, paths and settings. Select Remove
for a single record or Clear history for the project.

Expert… optionally sets the project repair writer for new automatic jobs.
Select a saved writer or enter the model ID and effort. With two or three
rounds, failed checks can transfer repair work to this writer. Review requests
transfer only the named files. The original quotas and round limit still
apply. Local operations skip providers.

If memory is low, Edge waits up to six seconds. Free memory and resume if
prompted. A launch failure before loading a suite can retry once within the
original deadline. Browser loss during a run pauses the job. A failed
assertion does not trigger a browser retry.

## Статистика задачи и диагностика связи

В Agent Teams откройте «Статистика» для текущего задания или выберите
задачу в «Очереди» и нажмите «Статистика». Для новых записей в истории
сохраняются сводные показатели. Старые записи могут их не содержать.

- Номер участника соответствует его первому запросу. Сводка разделяет
  роли, клиентов, модели и уровни усилия. Знак «?» означает неполные данные.
- Прогноз охватывает первый раунд. Сравнение с диапазоном доступно, когда
  число запросов совпало с планом и все клиенты сообщили расход. Общая
  сумма включает доработки. Чат и планирование в отчёт по задаче не входят.
- Активное время охватывает интервалы с запросами. Параллельное время
  показывает, как долго выполнялись хотя бы два запроса одновременно.
  Средняя параллельность равна сумме длительностей, делённой на активное
  время. Для оценки выигрыша в скорости нужен отдельный последовательный запуск.
- Итоги проверок включают повторные прогоны. Если задание остановилось,
  проверьте причину в отчёте и подсказку в окне текущей задачи.

В панели ChatGPT нажмите «Диагностика». HelioTail опрашивает локальный
клиент Secure MCP Tunnel. Видны доступность сервиса, состояние MCP, наличие
маршрута IPv4 и, если клиент их отдаёт, ошибки и давность успешного опроса.
Задержка от 45 секунд отмечается отдельно. Она сама по себе не доказывает
обрыв. Проверка маршрута использует таблицу Windows без внешних запросов.

Видны 12 последних изменений. При доступном хранилище до 100 событий
сохраняются в %LOCALAPPDATA%\LocalCommanderCommunity\tunnel-health.json.
Журнал содержит время, статусы и счётчики. Ключи, адреса, команды и содержимое
запросов в него не попадают. «Очистить журнал» удаляет историю. Наблюдение
продолжается, пока работает туннель.

## Task statistics and connection diagnostics

Open Statistics in Agent Teams or select a job in Queue and press Statistics.
New history records retain aggregate results. Older jobs can lack metrics.

- Agents are numbered by first call. Profiles, roles, clients, models and
  effort levels are grouped separately. A question mark flags missing data.
- The estimate covers round one. A range comparison requires the planned
  number of calls and complete usage data. Totals include repairs. Chat
  and planning calls are outside the task report.
- Active time counts intervals with a model call in progress. Concurrent
  time counts intervals with two or more calls. Mean concurrency divides
  summed call duration by active time. Measuring speedup requires a separate
  sequential run.
- Check totals include retries. For a stopped job, see the report for the
  reason and the active task view for suggested next steps.

In the ChatGPT panel, open Diagnostics. HelioTail queries the local Secure
MCP Tunnel client for service availability, MCP state and available polling
metrics. A delay of 45 seconds triggers a warning. A delay alone does not
prove a disconnect. The IPv4 route check reads the Windows routing table
without sending external requests.

The panel lists the latest 12 changes. When storage is available, up to 100
events are kept in %LOCALAPPDATA%\LocalCommanderCommunity\tunnel-health.json.
Only timestamps, status flags and counters are logged. Keys, addresses,
commands and request bodies are excluded. Clear history removes saved
events. Monitoring continues while the tunnel runs.

## Claude на Windows

**Claude Desktop и Codex на одном ПК.** Для этого варианта нужен вход в
Claude Desktop с доступом к локальным инструментам MCP. Подписка Claude Code
и ключ API не нужны. В чате действуют лимиты вашего тарифа. HelioTail
не видит их остаток. Квоты подключённого CLI проверяются отдельно.

1. В **Agent Teams** откройте нужную папку, включите **Автоматически** и
   выберите **Codex** для правок и **Claude Desktop** для проверки. Можно
   поменять их местами. Claude Desktop выполняет одну роль и получает по
   одному заданию за раз. Модель выберите в самом чате.
2. Откройте **Claude Desktop · MCP… → Подключить**. Сверьте папку и
   подтвердите запись. Полностью закройте и снова запустите Claude Desktop.
   Повторять подключение для каждой задачи в той же папке не нужно.
3. Проверьте индикатор **MCP доступен**. Он означает, что клиент запустил
   сервер для этой папки. Вход в аккаунт и доступный лимит проверяйте в Claude.
   Чтобы новый чат открылся сам, включите **Авточат** в этом окне.
4. Опишите задачу, выберите исходники и тесты. Для автоматической доработки
   укажите два или три раунда. Проверьте назначения и подтвердите запуск.
   Когда очередь дойдёт до Claude, нажмите **Открыть чат**, если выключили
   автозапуск. Проверьте готовый запрос и отправьте его. Если Windows не
   открыла ссылку, используйте **Копировать запрос** в новом чате.
   Разрешите вызовы `team_turn`, если Claude попросит.
5. HelioTail проверит черновик, передаст его на ревью и вернёт замечания
   исполнителю, если остались раунды. Откройте **К правкам**, сравните
   результат и нажмите **Применить**, если хотите сохранить его.

Авточат передаёт Windows ссылку на [новый чат Claude Desktop](https://support.claude.com/en/articles/14729294-open-claude-desktop-with-a-link)
один раз за запуск, даже если открыто несколько окон проекта.
В ссылке только общая инструкция. Через `team_turn`
Claude может вернуть ответ и сразу получить следующий этап этой же задачи.
Для нового задания или возобновления нужен новый запрос.

После передачи ссылки Windows дождитесь подключения MCP. Когда Claude вызовет
`team_turn` и заберёт задание, начнётся отсчёт времени на ответ. Если время
вышло, откройте причину паузы. Когда Claude не забрал задание, проверьте
подключение и отправьте новый запрос после возобновления. Если он успел
получить задание, проверьте чат перед повтором, чтобы не потратить лимит дважды.

Если поле ввода пустое, нажмите **Копировать запрос** и вставьте текст в Claude.
Если Claude уже получил этап, а чат потерян, нажмите **Новый чат…** и подтвердите
повтор. HelioTail отзовёт прежний запрос и откроет чат для того же этапа.
Отправьте подготовленный текст. Ответ из старого чата больше не принимается.
Готовые правки сохраняются. Повтор расходует лимит Claude и учитывается в
бюджете задачи. При потере связи HelioTail сам повтор не запускает.

В истории **До получения** показывает, сколько времени задание ждало вызова
из чата. **До ответа** отсчитывается с получения задания и включает ожидание
разрешения на отправку ответа.

Сервер `heliotail-desktop` предоставляет только `team_turn`. Он передаёт
текст порученного этапа, включая код из выбранных файлов. Через этот сервер
нельзя запускать команды или записывать файлы. **Отключить** удаляет
подключение текущего проекта. Перезапустите Claude Desktop после изменения.

На получение этапа отводится до 10 минут, на ответ после получения до 5 минут
в пределах времени задачи. Если чат остановился, проверьте запросы разрешений
и лимиты Claude. После паузы нажмите **Продолжить** и отправьте запрос заново.
При возобновлении HelioTail проверяет исходники и тесты. Ответы от предыдущего
запуска не принимаются.

**Автоматический режим с Claude Code.** Войдите в официальный Claude Code
в терминале от своего пользователя Windows. Если вход уже выполнен, повторять
его не нужно. Откройте **Agent Teams → Комната**, выберите участника,
нажмите **Изменить** и укажите клиент **Claude Code**. Нажмите **Проверить CLI**
и сверьте путь. Проверка покажет версию и состояние входа без запроса к модели.
Нажмите **Получить модели клиента** или оставьте значения по умолчанию.
Можно назначить Claude архитектором, исполнителем, интегратором или ревьюером.
Сохраните состав, выберите файлы и проверьте назначения перед запуском.

HelioTail ищет `claude.exe` в `%USERPROFILE%\.local\bin`, в каталоге npm
и в PATH. Можно выбрать файл вручную, если клиент не найден, или заранее задать
`HELIOTAIL_CLAUDE` с полным путём к программе вне проекта. Не выбирайте
приложение Claude Desktop. При обновлении файла снова откройте Agent Teams.

Для работы через CLI нужен аккаунт с доступом к Claude Code и данными
о квотах за пять часов и неделю. Бесплатный чат такого доступа не даёт.
HelioTail не принимает пароли и ключи API. Для входа используйте
`claude auth login` в терминале. Проверьте лимиты и настройки дополнительных
расходов в самом Claude. Если данных о квоте нет, задание приостановится.

**Ручной режим с Claude Desktop.** Отключите «Автоматически», нажмите
**Claude Desktop…**, выберите роль и скопируйте JSON. В настройках Claude
Desktop откройте файл `claude_desktop_config.json`. Если уже есть
`mcpServers`, добавьте в него только запись выбранной роли, сохранив
остальные серверы. Перезапустите Claude Desktop. Подключите второго
участника с другой ролью к той же папке. Выберите один файл и начните
задание. Когда настанет очередь Claude, попросите его в чате вызвать
`delegate_task` с `action=claim`. Клиент получает текст выбранного файла
и возвращает результат в очередь. Применение остаётся за вами.
Сервер этой роли предоставляет только `delegate_task`. Автоматические
задания ему недоступны.

## Комната агентов

На главном экране откройте **Agent Teams**, выберите проект и нажмите **Комната**.
Выберите участника и нажмите «Изменить». Укажите имя, аватар и роль.
В профиле Codex нажмите **Проверить CLI** и сверьте путь к программе.
Проверка покажет версию и поддерживаемые параметры запуска. Она не
обращается к модели и не проверяет вход в аккаунт или остаток квоты.
Перед запуском HelioTail автоматически проверяет `app-server --help`.
Нужны `--stdio` и `-c`. Если нет `--log-dir`, HelioTail передаёт каталог
журналов через `-c log_dir` только этому процессу. Если клиент обновился,
откройте Agent Teams заново и проверьте путь к файлу.

Кнопка «Получить модели клиента» запрашивает список у выбранного CLI.
Выберите модель и уровень усилия либо оставьте настройки по умолчанию.
Для своего аватара нажмите «Загрузить…» в профиле. Подойдут статичные PNG,
JPEG и WebP до 16 МБ и 20 Мп. Проверьте круглую миниатюру и нажмите
«Применить». Для возврата к значку нажмите «Сбросить» или выберите эмодзи.
Введите имя состава и нажмите «Сохранить». Для восстановления выберите
имя и нажмите «Открыть». Изменения профилей сохраняются по кнопке.

В чате можно обратиться ко всем или к одному участнику. Все ответы общие.
Последние 100 сообщений сохраняются локально для проекта, в том числе
при смене состава. В запрос входят до 10 последних сообщений и профиль
отвечающего. Ответы идут по очереди. «Стоп» прерывает обсуждение.
«Очистить чат» очищает историю проекта. Не вставляйте секреты.

Для работы выберите исходники и при необходимости тесты в Agent Teams.
Чтобы закрепить цель проекта, введите её в поле сообщения и нажмите
«Закрепить». Она сохранится при очистке чата и смене состава. «Заменить»
берёт новый текст из того же поля. «Снять» удаляет цель. Цель передаётся
вместе с сообщением в чате и с новой задачей из комнаты. В сумме цель и
задача могут занимать до 2000 символов. Пустое поле запускает закреплённую
цель, а при её отсутствии берёт задачу из Agent Teams. Для уже запущенного
задания используйте «Уточнить…». Кнопка «В конец» возвращает к новым ответам.
Нажмите «Запустить составом» и проверьте распределение перед подтверждением.
История чата автоматически в задачу не входит. Один архитектор по желанию
даёт рекомендации, исполнители получают файлы по очереди, один ревьюер
проверяет общий результат. Для согласования правок между файлами можно
добавить одного интегратора и настроить его модель и инструкции. Любому
из участников может передаваться текст каждого выбранного файла. Остановка задания, просмотр и применение правок доступны в Agent Teams.

## Claude on Windows

**Claude Desktop with Codex on one PC.** Sign in to Claude Desktop with access
to local MCP tools. This works with a Free chat without Claude Code or an API
key. Chat limits still apply. HelioTail cannot see your remaining chat quota.
The CLI has its own separate quota checks.

1. In **Agent Teams**, open your project and enable **Automatic**. Select
   **Codex** under **Writers** and **Claude Desktop** under **Review**, or
   swap them. Claude Desktop handles one role and one turn at a time.
   Choose its model in the chat.
2. Select **Claude Desktop · MCP… → Connect**. Check the project folder
   and confirm the change. Fully quit and reopen Claude Desktop. The
   connection stays configured for this project across tasks.
3. Look for **MCP available**. This indicates a client initialized the
   server for this folder. Check sign-in and chat limits in Claude.
   Select **Auto-open** in this window to launch the chat automatically.
4. Describe the goal and choose sources and tests. Allow two or three rounds
   for automatic repairs. Check assignments and confirm the run. On Claude’s
   turn, select **Open chat** if Auto-open is off. Review and send the
   prepared prompt. If Windows cannot open the link, use **Copy prompt**
   in a new chat. Allow `team_turn` calls when Claude asks.
5. HelioTail checks the draft before review and sends any requested changes
   back to the writer while rounds remain. Select **View edits** to compare
   the result, then **Apply** to save it.

Auto-open sends Windows a link to a [new Claude Desktop chat](https://support.claude.com/en/articles/14729294-open-claude-desktop-with-a-link)
once per run, even across multiple project windows.
The link carries only fixed instructions. Claude can use one
`team_turn` call to return a reply and pick up the next turn of the same job.
New jobs and resumed runs need a fresh prompt.

Once Windows receives the link, wait for the MCP connection. The reply
timer starts when Claude picks up the task through `team_turn`. If the job
times out, check the pause reason. If Claude never picked up the task, check
the connection and send a fresh prompt after resuming. If it already picked
up the task, check the chat before retrying to avoid duplicate usage.

If the input is empty, select **Copy prompt** and paste the text into Claude.
If Claude picked up a turn and you lost the chat, select **New chat…** and
confirm the retry. HelioTail revokes the previous request and opens a new chat
for that turn. Send the prepared prompt. The previous chat can no longer
answer. Completed edits are preserved. The extra request counts toward your
Claude limit and task budget. A connection loss never triggers a retry by itself.

In the history, **Pickup** measures the wait for the chat to collect a turn.
**Reply** measures the interval from pickup to submission, including the
time spent waiting for any approval to send the answer.

The `heliotail-desktop` server exposes only `team_turn`. The assigned prompt
can include code from the selected files. This connection cannot run commands
or write files. **Disconnect** removes the matching project entry. Restart
Claude Desktop after changing the connection.

The chat has up to ten minutes to claim a turn and five minutes to reply,
subject to the job deadline. If the chat stops, check pending approvals and
your Claude limits. After a pause, select **Resume** and send the prompt
again. HelioTail rechecks sources and tests and rejects replies from the
previous run.

**Automatic with Claude Code.** Use an existing signed-in installation of
the official Claude Code CLI. Open **Agent Teams → Room**, edit a profile
and choose **Claude Code**. Select **Check CLI** and confirm the executable.
This checks the version and sign-in state without sending a model prompt.
Fetch the model list or keep the defaults. Claude can plan, write, integrate
or review alongside Codex and Gemini. Save the lineup and confirm which
providers will receive the selected files.

HelioTail looks for `claude.exe` under `%USERPROFILE%\.local\bin`, the npm
installation directory and PATH. If needed, use the file picker or set
`HELIOTAIL_CLAUDE` to an absolute path outside the project. Choose the CLI
executable. Reopen Agent Teams after a binary update to reconfirm it.

Use `claude auth login` in your own terminal if needed. The automatic
adapter requires Claude Code access under a Claude subscription with
five-hour and weekly usage data. Free chat alone does not include that access.
Check the account's extra usage settings in Claude. HelioTail never asks for
an API key or password. Missing quota data pauses the job.

**Manual with Claude Desktop.** Turn **Automatic** off and choose
**Claude Desktop…**. Select a role and copy its JSON. If your
`claude_desktop_config.json` already contains `mcpServers`, merge the single
role entry into that object and keep the other servers. Restart Claude
Desktop. Connect the other role to the same project and follow
[Manual mode](#manual-mode-on-windows). Ask Claude to claim the task in
chat on its turn. The role exposes only `delegate_task` and receives the
selected file. This manual connection cannot access automatic jobs.

## Agent room

Open Agent Teams → Room for a project. Edit a profile, fetch installed client
models, select effort and choose an avatar. Default uses the CLI model with
low effort for Codex and the current Gemini setting. Explicit choices must
match the client catalog. Enter a lineup name and save. Select a saved name
and press Load to restore it. Each project can store up to 32 lineups.

In a Codex profile, select **Check CLI** and confirm the executable.
The check reports the version and startup options without asking a model,
checking sign-in or reading quotas. HelioTail checks `app-server --help`
automatically before launch. The client must support `--stdio` and `-c`.
If `--log-dir` is missing, HelioTail sets `-c log_dir` for that process only.
If the binary has changed, reopen Agent Teams and verify the selected path.

Choose Upload… for a still PNG, JPEG or WebP up to 16 MiB and 20 megapixels.
Check the centered crop, then Apply and save the lineup. Reset restores a
built-in icon. Only a 112 px thumbnail is stored locally. Source paths and
photo metadata are discarded. Pictures are excluded from model prompts.
Past messages keep their icons until cleared or evicted. The original file
can be removed after saving. An image is never required to load older teams.

The last 100 messages stay in the local queue database across lineups.
Send to everyone or one member. All messages are shared. Each agent sees up
to ten recent messages including earlier replies, plus its own role notes.
No source files are attached to chat. Stop interrupts discussion. Clear chat
removes the local conversation. Keep secrets out of messages and role notes.

Enter a project goal in the message field and press Pin. The goal survives
clearing chat and switching lineups. Replace uses new text from that field.
Unpin removes the goal. It accompanies chat prompts and new room tasks.
Use Update… for a running job. Latest jumps to the newest messages.

Select files and optional tests in Agent Teams. The combined goal and task
limit is 2,000 characters. An empty field uses the pinned goal, falling
back to the Agent Teams task if no goal is pinned. Run with lineup overrides
the main provider assignments for that run only. Confirm the request and
file routing. Job context excludes chat. An optional architect proposes a
plan, writers take files round-robin and one reviewer checks the whole batch.
You can assign one integrator with a separate model and instructions.
Any selected source can be shared with each participating agent. Use Agent Teams to
stop jobs, review diffs and approve changes. Run the offline interface check
with `python -I -B tests/room_smoke.py`.

## Режим и лимиты проекта

В Agent Teams включите «Автоматически». Справа от «Комната» нажмите
«Свой режим…». После выбора на кнопке появится название режима. Параметры
сохраняются для проекта. Проверьте состав и распределение при подтверждении.

- **Свой режим** сохраняет ручной выбор числа исполнителей и ролей.
- **Автоподбор** выбирает от одного до трёх потоков. Для архитектурных
  задач и больших наборов может добавить архитектора, для согласования
  кода — интегратора. При выборе «Оба» учитывает число частей файлов.
- **Экономия** обрабатывает файлы по очереди и сокращает контекст других
  файлов для небольших правок. Проверка остаётся обязательной.
- **Макс. скорость** использует до трёх потоков, если файлов достаточно.

Роли из комнаты и ручные назначения сохраняют приоритет. Автоподбор
не подключает дополнительные сервисы. Даже в режиме экономии каждый файл
или часть требует запроса. Для каждой модели важны заявленные ею лимиты.

Порог паузы и предупреждение задаются отдельно для Codex, Claude и Gemini.
При остатке на уровне порога паузы или ниже новые запросы блокируются.
Ноль означает общий резерв для паузы и отключение для предупреждения.
Предупреждения отображаются в окне задания. Остаток проверяется и для
чата и планирования. При одновременных запросах в общей базе HelioTail
учитывает по одному процентному пункту на каждый уже активный запрос
к тому же сервису. Это запас, а не измерение фактической стоимости.

Прогноз до старта учитывает объём данных, роли и части файлов. Повторы
показаны отдельно. После трёх подходящих успешных первых раундов применяется
медианная поправка по последним 20 наблюдениям. Бюджет задания учитывает
отчёты клиентов и резерв под ещё не завершённые запросы. Для ответов
без счётчика сохраняется оценка. Фактический расход может превысить бюджет.
Чат и предварительное уточнение плана оплачиваются отдельно. При нехватке
бюджета нажмите «Продолжить» и подтвердите новый общий лимит задания.

Для локальной правки выберите файлы вручную и введите одну команду в поле
задачи. Команды не вызывают модели. Перед записью проверьте все изменения.
Выбранные проверки выполняются один раз. Для Playwright нужен Edge.

- Заменить точно ["было","стало"] — ровно одно совпадение в каждом файле.
- JSON поле ["enabled",true] — существующее поле верхнего уровня.
  JSON сериализуется заново, форматирование может измениться.
- CSS значение ["color","red","teal"] — одна подходящая декларация.
- Переименовать ["old_name","new_name"] — текстовая замена целого имени,
  включая совпадения в комментариях и строках.

## Project mode and limits

Enable Automatic and open **Custom…** next to Room. The button then shows
the selected mode. Settings persist per project. Check the assignments
and providers before accepting a new job.

- **Custom** keeps manual worker and role selection.
- **Auto team** picks up to three concurrent writers. It can add an architect
  for complex work or an integrator for related code. Both balances work by
  part count. Explicit assignments and room roles take priority.
- **Economy** uses one writer at a time and less surrounding context for
  whole-file edits. Review still runs.
- **Max speed** uses up to three concurrent writers when enough files exist.

Set separate remaining-quota thresholds for Codex, Claude and Gemini. Zero inherits
the shared pause threshold or disables the warning. Warnings appear in the
job window. Chat and plan refinement also check provider reserves. Each
other active call to the same provider in the local queue database adds
one percentage point of headroom. Abandoned slots expire after four minutes.
The provider can charge more than this allowance.

First-round estimates include source sizes, file parts and roles. Retries
are separate. After three comparable successful first rounds the median
of up to 20 local usage ratios adjusts the range. A task budget uses reported
totals and estimated usage for unmetered or pending calls. It excludes chat
and plan refinement. Actual usage can exceed the budget. Resume lets the
owner explicitly raise a paused task's total budget.

For local transformations, pick files manually without a lineup or plan.
Use Replace exactly ["old","new"], JSON field ["enabled",true],
CSS value ["color","red","teal"] or Rename identifier ["old","new"].
Exact text and CSS matches must be unique in each file. JSON edits rewrite
the document and can change formatting. Identifier replacement is textual,
including strings and comments. Selected tests run once. No model is called.
Inspect the diff before applying.

## Manual mode on Windows

1. From this checkout run `python -I -B configure.py` and open **Agent Teams**.
   Select a disposable project outside the checkout. Leave **Automatic** off.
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

- One active task per project. Manual mode accepts one file of up to
  48,000 UTF-8 bytes. Automatic mode accepts 1–48 files, up to 480,000
  UTF-8 bytes per file and 1,200,000 bytes per set
  (originals and proposals counted separately). Allowed extensions are
  .txt, .md, .py, .json, .css, .js, .mjs, .cjs, .ts, .tsx, .jsx and .html. Python compilation and JSON
  parsing do not execute the proposal. Other types get text checks only.
- Each claim lasts five minutes without progress. After expiry another claim
  consumes a stage. The entire task expires in an hour. Reopen the same
  project to inspect or stop it. A stage cap does not bound tokens or money.
- The queue is stored in the user's LocalCommanderCommunity directory under
  LOCALAPPDATA in teams16.sqlite. Pending jobs and history are plain text.
  Applying or stopping discards the draft and keeps the automatic task recipe
  until removed or evicted. Protect this account and its backups.
- Role selection is local routing, not authenticated identity. Only use trusted
  clients under your Windows account. Other clients on this account may claim a
  role. The team server exposes no general file or shell tools. Other tools
  available to a client independently remain outside this control.
- Stop cannot cancel an external model call already in flight or recall data.
  Incoming Connect messages never enqueue work. No unattended remote execution.

## Verification

The synthetic checks below require no provider accounts.

Run from the checkout with the project's Windows dependencies installed.

```powershell
python -I -B -X utf8 -m unittest discover -s tests -v
python -I -B -X utf8 tests/ui_smoke.py
python -I -B -X utf8 tests/team_smoke.py
```

The last check uses two separate local MCP servers and deterministic clients
in both languages. It tests the manual and automatic windows, per-file
assignments, a targeted revision, combined review and applying the result
to temporary JSON files with simulated local consent.

## Automatic checks on Windows

In **Automatic** mode, click **Tests…** to choose trusted files from the
project. Select **unittest** (default) or **pytest** for all Python files.
For JavaScript choose **node:test** (default), **Jest** or **Vitest**.
Choose one runner per language for each job. You can select both
languages in the same round. Test selection is optional. It
activates a second round if the limit was one. Choose a limit of 1–3
rounds before **Start**. One round allows a single attempt. **Clear tests**
disables checks. The confirmation lists the selected tests.

- Select up to 12 existing UTF-8 test files, up to 48,000 bytes each
  and 96,000 bytes combined. They must be separate from the editing list.
  Each runner receives the drafts and its own named tests in a fresh
  directory. Every selected file needs at least one executed, non-skipped
  test. Both runners must pass before review.
- Python 3.13 uses the standard library and optionally the pinned pytest
  bundle. For a source checkout, follow [test setup](TESTING.md) once.
  No downloads happen during a run. Parameters, fixtures declared in
  the test file and tmp_path work. For selected Python files in pytest
  mode, enable **pytest-asyncio** for async tests and **pytest-mock** for
  the mocker fixture. Both are off by default. Only these pinned plugins
  are offered. There is no environment discovery or project configuration.
  The runner skips conftest.py, rejects pytest_plugins declarations and
  disables the logging and cache plugins. Output and parameter IDs stay local.
- JavaScript uses an existing trusted Node.js 24 installation in
  %ProgramFiles%\nodejs or an absolute HELIOTAIL_NODE path outside
  the project. Select .js, .mjs or .cjs files. Jest runs in band with
  Node globals and no transforms. For Jest ESM use .mjs and import
  jest from @jest/globals. Vitest supports ES modules, imports from
  vitest and globals. Its worker uses a thread in the same process.
  By default only the pinned framework bundle, Node built-ins and selected
  files are staged. See the npm option below for additional dependencies.
  HelioTail does not run npm scripts or load custom runner config.
  The Node binary must remain unchanged during the run.
- **Example** — select tests/test_score.py and tests/score.test.mjs,
  set Python to pytest, enable pytest-mock, choose Vitest and check the
  proposed runners in the confirmation. Changes to the runner or plugin
  selection invalidate a previous result. To use Jest, start another job.
- Each round checks Python and JSON syntax, then runs the full selection
  before review. A failed check sends the draft back to the writers.
  They receive up to eight diagnostics with relative test names,
  identifiers, line numbers and error types. No raw test output, exception
  messages or test source are included. Give tests descriptive names.
  A reviewer revision also requires another complete check.
- Results appear per round. The numerator excludes skipped tests and
  expected failures. An empty or skipped suite, timeout, invalid report
  or unavailable container stops progress. Reaching the round limit
  blocks applying the draft. If a checked file changes, start again.
  Application requires matching sources, tests, a passing result bound
  to the final draft, positive review and owner confirmation.
- The compiler, Python, node:test, Jest and Vitest use a temporary Windows AppContainer without
  requested capabilities. A Windows Job limits the child to one process
  and 256 MiB. Each runner has 30 seconds. HelioTail gives the
  container read and execute rights on its temporary directory, then
  removes the directory and profile. It never falls back to running tests
  on the host. Each runner shares a process with the code it checks.
  Results are a development check, not proof against malicious code.
  Review the diff before applying. Use only trusted projects.

## TypeScript, React and Playwright

Try the [quota counter](../examples/agent-teams-web) in a disposable copy.
Open its folder as the project. Select Budget.tsx and remaining.ts as sources,
then usage.test.tsx and budget.pw.json as tests. Change “Spend 25” to “Use 25”
without changing the calculation. Expect two source checks, three Vitest tests
and two browser runs. The counter should go from 100 to 75 and back to 100.

Select .ts, .tsx or .jsx sources in Automatic mode. HelioTail runs the
bundled TypeScript compiler even without selected tests (strict, no emit,
ES2022, React JSX, syntax only for JS/JSX). Select every local import.
There is no project tsconfig, package installation or dev server.
Select .ts, .tsx or .jsx **test files** for Vitest. The JavaScript runner
selector still applies to .js, .mjs and .cjs tests. Use distinct filenames
on Windows, e.g. Budget.tsx and remaining.ts.

For a browser check, first select a standalone HTML file or a React
component with a default export. Then choose a separate .pw.json test.
The entry is relative to the project. Example for Budget.tsx

```json
{"entry":"Budget.tsx","steps":[["text","output","100"],["click","#spend"],["text","output","75"],["click","#reset"],["text","output","100"]]}
```

Use 1–24 steps with CSS selectors. click and visible take a selector,
fill and text also take a string. Include a visible or exact trimmed text
assertion. This subset does not execute Playwright spec scripts. A pinned
Node controller runs outside AppContainer and serves selected web files
from memory to a temporary headless Edge profile. Scenarios use offline
contexts with the Chromium sandbox enabled at 1366×768 and 390×844.
Page errors and horizontal overflow above one pixel fail the check.
Only the scenario name, width and step identify a failed browser assertion
in agent feedback. Review and approve only trusted inputs.

### Trusted Playwright Test files and npm packages

Use **Tests…** to select trusted JS or TS tests, then choose **JavaScript →
Playwright** explicitly. A .spec.ts filename alone does not grant host execution.
**Selected test code runs in Node with your Windows account permissions outside
AppContainer. It can access files and the network.** Review the warning and
file list before starting or resuming. Keep the JSON mode for offline scenarios.

Use @playwright/test and page.goto('/') for a local preview. Select the app
sources too. HelioTail builds the React entry in AppContainer with Vite
(main, index, App in TSX or JSX, or one component with a default export).
A selected HTML page or a standalone test using page.setContent also works.
The temporary server listens on loopback. The runner uses its own config,
one worker and Edge at 1366×768 and 390×844. Each selected test file needs
a passing test at both sizes. Focused tests are forbidden. The limits are
12 seconds per test and 50 seconds per suite. Project plugins, npm scripts
and custom Playwright configs are outside this mode.

Enable **npm packages** separately for an installed project with package.json,
package-lock.json (v2 or v3) and node_modules at its root. HelioTail copies
supported files for runtime dependencies, transitive packages, required peers,
installed optional packages and matching declared @types packages. It checks
package names and versions, then binds the check to the manifests and copied
bytes. Changes invalidate approval. This does not verify registry provenance.
No automatic installation. Links, junctions and alternate lockfile formats
are unsupported. Limits are 400 packages, 16,000 files, 96 MiB overall and
12 MiB per file. See examples/agent-teams-npm and docs/TESTING.md.

## Plan a task

Enable **Automatic**, describe the change, then click **Plan…**. The first
pass runs locally and matches words in the goal to paths and text. It
suggests existing files only. The scan stops after 3,000 entries, 256 reads,
about 4 MB or a soft four-second deadline, whichever comes first. It returns
up to 64 candidates. Hidden files, common secrets, caches and build outputs
are filtered by name. Review the list because filters can miss private files.

- Check files to include them in the job. Select a row to edit its writer
  and optional one-line task. **Both** balances local suggestions by size.
- Optionally choose **Refine with…** to have the selected reviewer propose
  files and tasks. This costs one separate request and checks the reserve
  first. Confirm only after reviewing the list. The prompt contains the goal
  and **all remaining relative paths**, including unchecked rows. Use
  **Remove from list** to exclude a path. No source text is sent in this step.
- Review suggestions, edit as needed, then select **Use plan**. The plan
  replaces the previous selection. **Start** separately confirms sharing
  all selected sources. Replan if the goal or contents have changed.
  Changing the file list manually clears the planned tasks. Changing
  the default writer resets individual assignments.

## Automatic mode

In Agent Teams select **Automatic**. Select **+ Files…** to
add files from one or more folders in the project. **File** replaces your
selection and **Clear** removes it. Check the full list and assignments
in the confirmation window. Leave private files out of the selection.
Large files can have abbreviated surrounding context. The integrator (when
enabled) and reviewer receive every changed range, including deleted text.
The queue sends additional pages for large diffs and checkpoints progress
for that exact draft. A requested revision on any page blocks approval.
Each additional page uses a model call and counts toward the task budget.

- Choose Codex, Claude or Gemini to write changes. **Codex + Gemini** alternates between
  Codex and Gemini in selection order. **Assign…** overrides the writer for
  individual files. **Auto** restores the default for that path. Confirm
  the resulting list before starting. Each file or part gets its own writer session.
- The initial part count is the file length in characters divided by 6,000,
  rounded up, with at least one per file and at most 128 across the job.
  Splits favor headings and paragraphs and preserve CRLF pairs. Writers get
  neighboring text for context. Each completed part has its own checkpoint.
- After assembly an integrator can repair mismatched imports, names or calls
  before tests and review. For more than six files or any split file, a job
  without an assigned integrator uses a separate session with the reviewer's
  provider and model. Part edits and integration edits must match unique,
  non-overlapping text in their respective inputs.
- Choose one reviewer for the combined proposal. The reviewer gets a
  separate session even if it uses the same provider as a writer.
- Choose 1–3 concurrent writers and 1–3 rounds. Each round budgets one
  request per part, one for integration if enabled and one for review.
  Add one planning request if an architect participates. For example, two
  small files and one review use three requests without the optional roles. If just one file needs a fix, one more writer
  and another full review bring the total to five. Writers receive their
  original, their last draft, the review feedback and the previous drafts
  of other files. Only the files named by the reviewer go back to writers.
  The next review covers all drafts, including unchanged files. If the reviewer omits the list, all writers run again. An
  invalid list pauses the task without dispatching more prompts.
- Review all diffs and select **Apply**. The app checks every revision and
  saves local backups in the queue before changing any file. Writes happen
  sequentially. An error triggers reverse-order rollback. If the process
  exits during writes, reopen Agent Teams and select **Roll back**.
  An intervening external edit prevents restoration over that file.
  Review the backups before choosing **Keep files**, which discards the
  remaining recovery records without changing files on disk.

Provider snapshots can lag. Other applications and machines do not
share the local reservations. Reduce parallelism near a quota threshold. The default 10% reserve blocks new requests if any reported
window has 10% or less left. Stop discards the job. A stopped provider may
already have received the prompt and counted the request.

Use the signed-in Codex CLI (ChatGPT account, app-server stdio) and Google
Antigravity CLI (Gemini model, ACP plan mode). This preview was tested on
Windows with Codex CLI 0.178.0-alpha.5 and 0.179.0, and agy 1.6.2. Select the local codex.exe and
agy.exe when prompted, or set HELIOTAIL_CODEX and HELIOTAIL_AGY to absolute
paths outside the project before launching configure.py. Select only trusted
binaries. HELIOTAIL_AGY_HTTPS_PROXY and HELIOTAIL_AGY_NO_PROXY optionally
specify existing network settings for ACP, scoped to that child process.
No personal paths or proxy addresses are built into the branch.

The app gives the clients temporary working directories, requests text only,
declines permission requests and aborts on unexpected tool calls. The clients
run as the current Windows user. HelioTail cannot isolate a malicious CLI or
control what the providers retain. File contents, the goal, the relative path,
the draft and feedback can be sent to all selected providers. Never include secrets.
Provider sign-in, logs, prices and retention are managed by those providers.

Quotas shown in the window are snapshots taken before requests. They are
separate from token counts reported by the model. A question mark indicates
unknown usage. Weekly Codex data is required, and the five-hour window is
checked where reported. For Gemini and Claude both weekly and five-hour data are
required. Unknown, stale or disappearing windows block dispatch. A reserve
is a preflight check, not an absolute billing cap. The current request or
another session can use more than the remaining margin.

Automatic jobs cannot be claimed over MCP. The owner must review and apply
changes. Failed or interrupted requests are never silently resubmitted.
## Checkpoints and owner updates

For new automatic jobs, each validated file, architecture plan and completed
test pass is checkpointed locally in the project queue. Pause preserves work.
Stop discards it. If Auto-resume is off or requires review after a
disconnect or restart, reopen Agent Teams for the
same project. Detection of an interrupted run may take up to five minutes.
Review the saved drafts and choose Resume. Verify the file list, executables,
test selection and remaining call allowance. Confirm only after checking
previous activity. Unanswered requests may already have consumed quota.
Completed files are reused. The resumed job gets a fresh hour, subject to
quota checks and input verification. A changed source or test blocks resume.
An interrupted write has its own rollback workflow. Manual MCP jobs, ordinary
chat and jobs created by earlier builds do not gain automatic checkpoints.

Use Update in Agent Teams or the room for an active or paused job.
Each update allows up to 1,000 characters, ten updates and 3,000 characters
total. The next safe boundary starts a fresh pass with previous drafts,
updated instructions and a new review. This can spend additional quota.
Chat messages do not modify an active job. No job writes files until Apply.

## Контрольные точки и уточнения

В новых автоматических заданиях «Пауза» сохраняет работу, а «Остановить»
удаляет задание. Если после сбоя автопродолжение выключено или требуется
проверка, откройте тот же проект в Agent Teams.
Если программа не может сразу определить состояние процесса, обнаружение
обрыва занимает до пяти минут. Нажмите «Продолжить» и проверьте список
файлов, клиентов, тестов и число запросов. Запрос без ответа мог уже
израсходовать квоту. Готовые файлы и успешная проверка сохраняются.
При внешнем изменении исходников или тестов создайте новое задание.
Для прерванной записи на диск используйте восстановление резервных копий.

«Уточнить…» доступно во время работы и на паузе, в том числе в комнате.
Можно добавить до десяти уточнений по 1 000 знаков, суммарно до 3 000.
Текущий ответ может завершиться. Команда возьмёт черновики за основу,
заново выполнит правки с уточнениями и проверит результат. Это может
потребовать дополнительных запросов. Обычная переписка в чате не меняет
задание. Для записи изменений на диск требуется «Применить».

## Проверка и исправление ошибок

В режиме «Автоматически» нажмите «Тесты…» и выберите файлы проекта.
Для Python выберите unittest (по умолчанию) или pytest. Для JavaScript
доступны node:test (по умолчанию), Jest и Vitest. В одном задании можно
использовать оба языка и по одному движку для каждого.
Кнопка «Снять» отключает проверку. Если был выбран
один раунд, после выбора тестов станет два. Перед запуском можно выбрать
от одного до трёх раундов. При одном раунде повтора не будет.

- До 12 тестовых файлов UTF-8 по 48 000 байт, всего до 96 000 байт.
  Каждый движок получает копии черновиков и выбранных для него тестов в
  отдельной папке. Тесты недоступны для правок. В каждом файле должен
  выполниться хотя бы один тест без пропуска. Для ревью нужны успешные
  результаты всех выбранных движков.
- В Python 3.13 доступны стандартная библиотека и комплект pytest.
  Для работы из исходников один раз [скачайте зависимости](TESTING.md).
  Во время работы ничего не скачивается. Поддерживаются параметры,
  фикстуры внутри тестового файла и tmp_path. Выбрав pytest и файлы Python,
  включите нужные плагины. **pytest-asyncio** позволяет проверять асинхронный
  код, **pytest-mock** даёт фикстуру mocker для подмены зависимостей.
  Оба по умолчанию выключены. В этой версии доступны только эти два плагина.
  Плагины из окружения, конфигурация проекта, conftest.py, журналирование
  и кеш pytest отключены. Объявление pytest_plugins в тестах вызовет ошибку.
- Для тестов .js, .mjs, .cjs установите Node.js 24 в %ProgramFiles%\nodejs
  или укажите абсолютный путь к доверенному node.exe вне проекта
  в HELIOTAIL_NODE. Доступны встроенные модули, CommonJS и ES-модули.
  Jest запускается в одном процессе без трансформаций. В .mjs импортируйте
  jest из @jest/globals. Vitest использует один рабочий поток, поддерживает
  глобальные функции и импорт из vitest. Используются зависимости из комплекта
  HelioTail. Можно отдельно включить пакеты npm. Скрипты npm и
  настройки тестового движка из проекта не загружаются.
- Например, выберите tests/test_score.py и tests/score.test.mjs, включите
  pytest и pytest-mock, выберите Vitest и проверьте список в окне подтверждения.
  Для смены движка или плагинов нужно новое задание с повторной проверкой.
- После каждого раунда HelioTail проверяет синтаксис Python и JSON и запускает выбранные
  тесты до передачи кода на ревью. При ошибке исполнителям возвращаются
  черновики и до восьми замечаний с относительным путём, именем теста,
  строкой и типом ошибки. Исходники тестов, их консольный вывод и текст
  исключений моделям не отправляются. Давайте тестам содержательные имена.
- Все выбранные тесты запускаются заново и после замечаний проверяющего.
  В счётчике успешных тестов не учитываются пропуски и ожидаемые ошибки.
  Пустой или полностью пропущенный набор, сбой изоляции и тайм-аут
  останавливают задание. Если закончились раунды, применить непроверенный
  код нельзя. При изменении исходников или тестов запустите задание заново.
- Компилятор, Python, node:test, Jest и Vitest используют Windows AppContainer с правами
  на чтение и запуск во временном каталоге. Лимит составляет 30 секунд
  на запуск, один процесс и 256 МиБ памяти. Запуска без изоляции нет.
  Тесты и проверяемый код работают в одном интерпретаторе. Используйте
  доверенные проекты и просматривайте правки перед применением.

## TypeScript, React и Playwright

Для пробы откройте копию [папки примера](../examples/agent-teams-web)
как проект. Выберите Budget.tsx и remaining.ts, а в «Тесты…» добавьте
usage.test.tsx и budget.pw.json. Попросите заменить «Spend 25» на
«Потратить 25», сохранив расчёт. Всего должно пройти семь проверок.
В браузере счётчик меняется со 100 до 75 и после сброса возвращается к 100.

В автоматическом режиме выберите исходники .ts, .tsx или .jsx и все
локальные зависимости. HelioTail автоматически проверит типы TypeScript
без записи результата сборки. Для JSX проверяется синтаксис. Файлы тестов
.ts, .tsx и .jsx запускает Vitest. Поддерживается встроенный React.
Настройки tsconfig и зависимости из проекта не подхватываются.

Для Playwright сначала выберите HTML или React-компонент с экспортом
по умолчанию, затем в «Тесты…» добавьте файл .pw.json по примеру выше.
Путь entry отсчитывается от корня проекта. Допускается от 1 до 24 шагов
с CSS-селекторами. click нажимает кнопку, fill заполняет поле, visible
проверяет видимость, text сверяет текст без пробелов по краям. Нужна хотя
бы одна проверка visible или text. В режиме JSON скрипты Playwright не запускаются. Сценарием управляет встроенный контроллер Node вне AppContainer.
Он передаёт выбранные файлы из памяти в отдельный профиль Edge. Страница
работает в песочнице браузера в автономном режиме. На размерах 1366×768
и 390×844 проверяются также ошибки страницы и горизонтальная прокрутка.

У больших файлов окружающий контекст может быть сокращён. Интегратор
и проверяющий получают все изменённые участки, включая удаления. Каждая
дополнительная страница расходует запрос. Прогресс сохраняется для
текущего черновика. Замечание на любой странице блокирует одобрение.

### Свои тесты Playwright и пакеты npm

Добавьте доверенные тесты JS или TS через «Тесты…» и явно выберите
«JavaScript → Playwright». Одного расширения .spec.ts недостаточно.
**Код тестов выполняется в Node вне AppContainer с правами вашей учётной
записи Windows. Он может менять файлы и обращаться к сети.** Перед запуском
или возобновлением проверьте список файлов и предупреждение.
Для автономных сценариев можно по-прежнему использовать JSON.

Импортируйте @playwright/test и откройте локальную страницу через page.goto('/').
Выберите исходники приложения. Vite собирает React в AppContainer. Точкой
входа служит main, index или App в TSX или JSX либо единственный компонент
с экспортом по умолчанию. Можно выбрать HTML или использовать page.setContent
в самом тесте. Временный сервер слушает только локальный адрес. HelioTail
использует свою конфигурацию, один рабочий процесс и Edge на 1366×768 и
390×844. Каждый выбранный файл должен пройти хотя бы один тест на каждом
размере. Запуск с test.only запрещён. Лимиты составляют 12 секунд на тест
и 50 секунд на набор. Настройки Playwright, плагины и скрипты npm проекта
не запускаются автоматически.

Отдельно включите «Пакеты npm». В корне проекта нужны package.json,
package-lock.json версии 2 или 3 и уже установленный node_modules.
HelioTail копирует поддерживаемые файлы основных и вложенных зависимостей,
обязательных peer-пакетов, установленных необязательных пакетов и объявленных
для них типов @types. Проверяются имена и версии. При изменении манифестов
или скопированных файлов нужна новая проверка. Подлинность пакетов по реестру
не проверяется. Автоустановки нет. Ссылки, соединения каталогов и другие
форматы lock-файлов не поддерживаются. Лимиты составляют 400 пакетов,
16 000 файлов, 96 МиБ суммарно и 12 МиБ на файл. Пример лежит в
examples/agent-teams-npm, инструкция в docs/TESTING.md.

## Как составить план

Включите «Автоматически», опишите задачу и нажмите «Составить план…».
HelioTail на компьютере ищет совпадения в именах и тексте файлов. Поиск
ограничен 3 000 записями, 256 чтениями, примерно 4 МБ и ориентировочно
четырьмя секундами. В списке появятся до 64 подходящих файлов. Скрытые
файлы, кеши, сборки и типичные имена файлов с секретами отфильтровываются.
Перед отправкой проверьте список, фильтры могут пропустить личные данные.

- Отметьте файлы для правок. В строке файла можно заменить исполнителя
  и указать подзадачу до 400 символов. В режиме «Оба» при подборе
  учитывается размер файлов.
- По желанию нажмите «Уточнить через…». Проверяющий предложит план
  за один отдельный запрос после проверки квоты. Он увидит задание
  и **все оставшиеся имена и пути**, включая строки без галочки.
  Для исключения пути нажмите «Убрать из списка». Содержимое исходников
  на этом этапе остаётся на компьютере.
- Проверьте подзадачи и нажмите «Использовать план». Он заменит прежний
  выбор. Для передачи исходников нужно отдельно нажать «Начать» и
  подтвердить запуск. При изменении задачи или исходников составьте
  план заново. Ручное изменение списка файлов сбрасывает подзадачи,
  а смена общего исполнителя сбрасывает индивидуальные назначения.

## Автоматический режим

Откройте Agent Teams и включите «Автоматически». Кнопка
«+ Файлы…» добавляет файлы, в том числе из разных папок проекта. «Файл…»
заменяет выбор. Можно выбрать от 1 до 48 файлов UTF-8, до 480 000 байт
на файл и до 1 200 000 байт на задание. Исключите конфиденциальные данные.
В больших заданиях агенты могут получать выдержки из других файлов.
Это касается и интегратора, и проверяющего.

На каждые начатые 6 000 символов исходника планируется одна часть.
Даже пустой файл занимает одну часть. На задание доступно до 128 частей.
HelioTail по возможности делит текст по заголовкам и абзацам, сохраняет
пары CRLF и показывает исполнителю соседний текст для справки.
После обработки каждой части сохраняется контрольная точка.

После сборки черновиков интегратор согласует импорты, имена и вызовы
до запуска тестов и ревью. Если в составе нет интегратора, а файлов
больше шести или хотя бы один разбит на части, HelioTail создаёт отдельную
сессию с провайдером и моделью проверяющего. Для правок в частях и при
интеграции принимаются только однозначные замены без пересечений.

Для правок выберите Codex, Claude, Gemini или «Codex + Gemini». В последнем случае файлы
распределяются по очереди, начиная с Codex. Кнопка «Назначить…» позволяет
сменить исполнителя для отдельных файлов. Пункт «Авто» возвращает
распределение по общему правилу. Перед запуском сверьте назначения
в окне подтверждения. Одновременно могут работать до трёх исполнителей.
Можно выбрать от одного до трёх раундов. В каждом раунде предусмотрено
по запросу на часть, один на интеграцию при её наличии и один на ревью.
Если участвует архитектор, добавляется один запрос на планирование.

Проверяющий получает все изменения в отдельной сессии. На доработку
возвращаются только указанные им файлы. Исполнитель видит исходник,
замечания и черновики прошлого раунда. После каждой доработки проверка
снова охватывает все файлы. Например, для двух коротких файлов с одной доработкой
без архитектора и интегратора потребуется пять запросов. Если проверяющий пропустит список файлов,
доработку получат все исполнители. Ошибка в списке приостановит задание.

Перед применением проверьте все изменения. При сбое записи HelioTail
пытается вернуть исходные файлы в обратной последовательности. Если работа
прервалась, снова откройте проект и нажмите «Откатить». При конфликте
проверьте резервные копии в окне. «Оставить файлы» удалит эти копии,
сохранив текущее содержимое файлов на диске.

Параллельные запросы могут увидеть одну и ту же квоту до списания.
Когда остаток близок к резерву, выберите один поток.
Резерв по умолчанию составляет 10%. Перед запросом проверяются доступные
окна квот. При неизвестном остатке или достижении резерва новые запросы
блокируются. Проценты отражают данные на момент проверки. Счётчик токенов
показывает отдельно известный расход по ответам, знак вопроса обозначает
неполные данные. Резерв не гарантирует жёсткого ограничения расходов.
При ошибке не происходит повторной отправки. Перед остановкой сохраните
нужные фрагменты черновика. Остановка удаляет черновик. В истории остаются
параметры автоматического задания. Провайдер может учесть уже отправленный запрос.

## Cross-device scope

Automatic teams run on one PC.
Connect messages remain outside the execution queue.
