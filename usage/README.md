# Optional activity counters · beta.18.1

With consent, counters go to the Cloudflare Worker at `https://heliotail-usage.localcommander-2b4c2404.workers.dev/v1/count`. Workers Logs and traces are disabled. Cloudflare may process and log IP addresses at the network level. A dedicated D1 database stores only aggregate totals. The shared rate limit per location does not use a client identifier. Counts are approximate and may include fabricated submissions. [Client](../usage_stats.py) · [Consent and preview](../privacy_view.py) · [Receiver](worker.mjs) · [Aggregate schema](schema.sql) · [Offline report](report.py).

Nothing is counted before consent. Choose Manage → Privacy to inspect the queue or disable collection. Declining leaves every feature available. Disabling deletes local counters and consent dates, keeping only the off preference. It cannot retract an in-flight message or remove a contribution from a combined total. A change of destination invalidates consent and old counters cannot be forwarded.

Each proposed POST to /v1/count holds a single counter, for example
```json
{"version":"1.0.0-beta.18.1","day":"2026-12-30","metric":"day","count":1}
```

- first, day, week, month count the first observed activity after consent and the first activity per UTC day, ISO week or calendar month. Opening the application counts. Sum week and month flags within their respective calendar periods. These estimate participating Windows profiles. Separate devices, resets or re-enabling can count more than once.
- d7 and d30 count activity exactly 7 and 30 days after the first observed day. Compare with first on the corresponding earlier date. Small samples and missing reports can distort ratios.
- connect, teams, codex, gemini, claude_code and claude_desktop are daily indicators. These cover instrumented connections, team actions and provider responses.
- commands and errors count successful process completions and selected internal failures. Daily totals close at UTC midnight and appear on later activity, capped at 10,000 per metric. Counters expire after seven days on next activity. Delivery is best effort. A failed send is not replayed.

No installation ID, account, file, path, prompt, command text, output, exact time or error message is included. This applies to the counter pipeline only. The receiver writes sums by date, version and metric. Transport infrastructure sees source IPs and timing. Disabling Worker logs alone cannot rule out infrastructure-level processing.

## Internal VPS receiver (loopback only)

The [Python HTTPS service](receiver.py) and [systemd unit](heliotail-usage.service) are for an isolated local test. They bind only to 127.0.0.1:9443. This service is isolated from the public Worker and receives no app traffic.

Install receiver.py, schema.sql and a locally generated server.pem under /opt/heliotail-usage. Provision the private key separately under /etc/heliotail-usage/key.pem with mode 0600. Never commit the key. Use a disposable loopback certificate for QA. The service uses a dynamic account with a private state directory, 10% CPU quota, 128 MiB memory cap, 16 tasks, 20 MiB per file and 4096 database pages. The eight-worker pool shares a token bucket with burst 24 and refill 12 per second. Excess connections may close before TLS. This bounds workload but does not prevent fabricated reports or provide network-level isolation.

Run source checks with `python -I -B -m unittest discover -s usage -p test_receiver.py`. Inspect the service state and aggregate integrity after restart. Before public activation, provision a dedicated address and trusted certificate, bind only to that address, review all logs and retention, test the actual client from outside and obtain new consent. Do not proxy through the existing VPN listener.

## Private verification

Run on Windows from the repository root with project dependencies. Use Node 24 for the in-memory SQLite receiver test.
```
python -I -B tests/privacy_smoke.py
python -I -B -m unittest discover -s tests -p test_usage_privacy.py
node usage/test.mjs
node usage/test_http.mjs
# Requires miniflare 4.20260730.0 installed separately on NODE_PATH
node usage/test_workerd.cjs
python -B usage/report.py totals.json report.html --github PATH_TO_PRIVATE_GITHUB_STATS
```
Use a private JSON export of SELECT day,version,metric,total FROM totals restricted to the candidate version. The report reads optional release dates from history.json and catalog labels from events.json. Add --ru for Russian. Keep exports and reports outside the source tree. No remote scripts or public read endpoint.

Before each deployment, review infrastructure logging and retention, document the provider, verify abuse controls without tracking identifiers, capture actual test traffic, check the deployed schema and review source links. Use a separate database. Never reuse preview consent. Do not publish small cohorts.

## Добровольная статистика

После согласия данные поступают в Cloudflare Workers. Журналы Worker и трассировка выключены. Cloudflare может сохранять IP на сетевом уровне. В отдельной базе D1 остаются только суммы. По умолчанию сбор выключен. В разделе «Управление → Конфиденциальность» можно проверить формат записи, посмотреть очередь и отключить сбор. При отключении удаляются локальные счётчики и даты активности. Отказ сохраняется. При смене адреса потребуется новое согласие.

Каждая запись содержит только дату UTC, версию, тип счётчика и число. Учитываются первая активность после согласия, активные дни, недели и месяцы, возвраты ровно на 7-й и 30-й день, Connect, команды агентов и сервисы ИИ. Число успешных команд и внутренних ошибок за день попадает в очередь на следующие сутки при следующей активности. Предел составляет 10 000 на показатель за день. Записи старше семи дней исключаются.

Открытие приложения считается активностью. Итоги приблизительно отражают число участвующих профилей Windows. Переустановка со сбросом данных, повторное согласие и несколько устройств могут дать повторы. Получатель складывает числа без идентификаторов. Вклад в общую сумму нельзя отозвать. Сетевой провайдер при передаче видит IP и время подключения. Общий лимит запросов в каждой точке присутствия не исключает накрутку. Графики предназначены для внутреннего использования.

Внутренний HTTPS-приёмник на VPS доступен только на 127.0.0.1:9443. Приложение с ним не связывается. Для внешнего приёма нужны отдельный адрес, доверенный сертификат и повторная проверка конфиденциальности. Код приёмника и настройки изоляции доступны в [receiver.py](receiver.py) и [heliotail-usage.service](heliotail-usage.service).
