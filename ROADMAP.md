# HelioTail Community roadmap

[Русский](#ru) · [Open issues](https://github.com/artemisfox112/HelioTail-Community/issues) · [Contribution guide](CONTRIBUTING.md)

**Public release** · [beta.18.1 for Windows x64](https://github.com/artemisfox112/HelioTail-Community/releases/tag/v1.0.0-beta.18.1)

## beta.18.1 · Stability and privacy · Available

Help improve HelioTail by sharing usage counters. Reporting is off by default. Open Manage → Privacy to review pending reports or turn sharing off. Turning it off clears the queue. Reports already sent cannot be withdrawn. We store totals without IP addresses, identifiers, paths, prompts or command text. Cloudflare handles delivery and may log your IP address. [Details / Подробнее](usage/README.md)

## Performance in beta.18

- Agent Teams groups edits with nearby lines. In our 7,000-line test, inserting one line produced a single review page instead of ten. The number of requests depends on the change.
- The terminal reuses recent output so you can follow a long run without waiting for the whole log to be processed again.
- Search finds files and matches in large projects faster. The updater recognizes intermediate builds such as beta.18.1.

## Ecosystem · Open to contributors

We welcome contributions at any time. Try [Cursor setup](https://github.com/artemisfox112/HelioTail-Community/issues/1), [test a local model with LM Studio](https://github.com/artemisfox112/HelioTail-Community/issues/7) or [help with the VS Code adapter](https://github.com/artemisfox112/HelioTail-Community/issues/8). Comment on the issue before you start. A short test report is useful even if you don't write code.

Ideas for discussion include Ollama support, automatic client discovery, a shared CLI adapter, connection diagnostics and update channels. These have no assigned release date.

[Browse open issues](https://github.com/artemisfox112/HelioTail-Community/issues?q=is%3Aissue%20is%3Aopen) · [How to contribute](CONTRIBUTING.md)

## Agent Teams on one PC in beta.17

- Check local clients and Codex compatibility before sending code. Build an automatic team with Codex, Claude Code or Gemini via Antigravity CLI.
- Invite Claude Desktop over local MCP, including on Free. You send the prepared message and approve tool calls when prompted. Claude Code requires separate access.
- Choose a backup CLI before starting. If an agent reaches its quota reserve or fails a supported check, HelioTail can pass the unfinished step and its context to the backup. The backup provider may receive selected files.
- Keep completed drafts when a job pauses. HelioTail adjusts parallel work to available memory and CPU load. You can allow it to resume from a checkpoint.

[Agent Teams guide](docs/AGENT_TEAMS.md) · [Quick start](docs/QUICKSTART_TEAMS.md#english)

## Next · Proposals open for review

These are proposed milestones. Scope and order may change as we test them.

| Milestone | What we want to make possible |
|---|---|
| **beta.19** · Agent Teams 2.0 | Carry project knowledge across tasks. Route work between local and cloud models, extend quota-based handoffs and show who did what. Compare results, time, tokens and memory use. |
| **beta.20** · Reliability | Reduce memory use and improve screen capture. Test long jobs, Windows restarts, sleep and unstable networks. Practice rolling back an interrupted update. |
| **1.0 RC** · Release candidate | Test supported clients on physical Windows 10 and 11 PCs. Complete load tests, an independent security review and a review of the interface, documentation and installer signing. Invite public testing. |
| **1.0** · Stable | Resolve release blockers found during testing and verify the final packages against the [release checklist](docs/RELEASE.md). |

## Now · Make the first connection reliable

Install the MSI, connect a client in read-only mode, read a sample note, stop sharing and remove the connection. Check that unrelated settings survive. Report versions, profile and outcome without sharing private data.

- **Guides** · [Cursor](https://github.com/artemisfox112/HelioTail-Community/issues/1), [stdio example](https://github.com/artemisfox112/HelioTail-Community/issues/2), [Gemini folder trust](https://github.com/artemisfox112/HelioTail-Community/issues/3).
- **Client tests** · [Claude Desktop setup and removal](https://github.com/artemisfox112/HelioTail-Community/issues/5), [ChatGPT tunnel](https://github.com/artemisfox112/HelioTail-Community/issues/6), [LM Studio](https://github.com/artemisfox112/HelioTail-Community/issues/7), [MCPB installation and cleanup](https://github.com/artemisfox112/HelioTail-Community/issues/10).
- **Windows** · [VS Code adapter](https://github.com/artemisfox112/HelioTail-Community/issues/8), [mixed DPI displays](https://github.com/artemisfox112/HelioTail-Community/issues/9), [update preferences](https://github.com/artemisfox112/HelioTail-Community/issues/11), [manual checks](docs/TESTING.md).
- **Languages** · [German](https://github.com/artemisfox112/HelioTail-Community/issues/12) and [Spanish](https://github.com/artemisfox112/HelioTail-Community/issues/13) setup translations are proposals. [English and Russian translation tests](https://github.com/artemisfox112/HelioTail-Community/issues/4) are complete.

## Available in beta.16

[Agent Teams](docs/AGENT_TEAMS.md) plans work, tracks Codex and Gemini quotas and prepares edits in parallel. It runs tests, retries fixes and saves checkpoints. You decide which edits to apply. Supported projects include TypeScript and React. Test runners include unittest, pytest with optional plugins, node:test, Jest, Vitest and Playwright.

### Also included since beta.15

English and Russian installers, MCPB with an optional compact read catalog, five permission profiles, project groups, terminal sessions, local process management and desktop control. [Windows checks](https://github.com/artemisfox112/HelioTail-Community/actions/runs/51998220898) · [Handoffs, file copies and video previews](docs/WORKFLOWS.md)

### Connect milestones

[HelioTail Connect](docs/CONNECT.md) supports LAN and internet relay sessions, delivery tracking, trusted devices, resumable direct transfers and a shared task view. Each owner controls access. Receiving a task grants no permission to run it.

**Field tests remaining** · Sleep and wake on two physical PCs on different networks. Test experimental Direct behind home and mobile NAT. Direct requires a reachable TCP port and permission to fall back to Relay.

## Later · Research

Explore Linux and macOS permissions, terminals and screen capture. Measure latency, readability and stop reliability before experimenting with local recognition. Benchmark selected components before considering Rust.

---

<a name="ru"></a>

## Дорожная карта

[English](#heliotail-community-roadmap) · [Открытые задачи](https://github.com/artemisfox112/HelioTail-Community/issues) · [Как помочь](CONTRIBUTING.md)

**Доступна для скачивания** · [beta.18.1 для Windows x64](https://github.com/artemisfox112/HelioTail-Community/releases/tag/v1.0.0-beta.18.1)

### beta.18.1 · Стабильность и приватность · Доступна

Помогите улучшить HelioTail, поделившись статистикой использования. По умолчанию сбор выключен. В разделе «Управление → Конфиденциальность» можно проверить очередь и отключить отправку. Очередь очистится. Уже отправленные данные отозвать нельзя. Мы храним только суммы без IP-адресов, идентификаторов, путей, запросов и текста команд. Данные передаются через Cloudflare, который может сохранять IP-адрес в своих журналах. [Details / Подробнее](usage/README.md)

### Быстродействие в beta.18

- Агенты получают изменённые участки кода вместе с соседними строками. В тесте со вставкой одной строки в файл из 7 000 строк для проверки хватило одной страницы вместо десяти. Число запросов зависит от самих правок.
- Терминал сохраняет последние обработанные строки. За выводом долгой команды можно следить без повторного разбора всего журнала.
- Поиск по именам и содержимому файлов в больших проектах стал быстрее. Приложение распознаёт промежуточные версии вроде beta.18.1.

### Экосистема · Открыта для участников

Можно [проверить инструкцию для Cursor](https://github.com/artemisfox112/HelioTail-Community/issues/1), [испытать локальную модель в LM Studio](https://github.com/artemisfox112/HelioTail-Community/issues/7) или [помочь с адаптером для VS Code](https://github.com/artemisfox112/HelioTail-Community/issues/8). Перед началом оставьте комментарий в выбранной задаче. Помочь можно и без программирования. Даже короткий отчёт о проверке пригодится.

Обсуждаем поддержку Ollama, автоматический поиск клиентов, общий адаптер для командной строки, диагностику подключений и выбор канала обновлений. Сроки этих работ пока открыты.

[Все открытые задачи](https://github.com/artemisfox112/HelioTail-Community/issues?q=is%3Aissue%20is%3Aopen) · [Как помочь](CONTRIBUTING.md)

### Команда агентов на одном ПК в beta.17

- До отправки кода можно проверить подключение клиентов и совместимость Codex. В автоматическом режиме доступны Codex, Claude Code и Gemini через Antigravity CLI.
- Claude Desktop подключается отдельно через локальный MCP, в том числе на тарифе Free. Вы отправляете подготовленное сообщение и при необходимости подтверждаете вызовы инструментов. Для Claude Code нужен отдельный доступ.
- Перед запуском можно выбрать резервного исполнителя. Если агент достигнет заданного порога квоты или не пройдёт одну из предусмотренных проверок, HelioTail сможет передать незавершённый этап и контекст резервному исполнителю. Резервный провайдер может получить выбранные файлы.
- HelioTail учитывает свободную память и загрузку процессора при распределении работы. Во время паузы готовые черновики сохраняются. Можно разрешить автоматическое продолжение с контрольной точки.

[Руководство по командам](docs/AGENT_TEAMS.md) · [Быстрый старт](docs/QUICKSTART_TEAMS.md#russian)

### Дальше обсуждаем

Это предварительный план. По результатам испытаний состав и порядок этапов могут измениться.

| Этап | Что хотим сделать |
|---|---|
| **beta.19** · Agent Teams 2.0 | Сохранять общую базу знаний проекта между задачами. Распределять работу между локальными и облачными моделями, расширить передачу задач при нехватке квоты. Показывать вклад каждого участника на схеме и сравнивать результаты, время, расход токенов и памяти. |
| **beta.20** · Надёжность | Снизить расход памяти и улучшить захват экрана. Проверить длительные задачи, перезапуск Windows, выход из сна и нестабильную связь. Испытать откат прерванного обновления. |
| **1.0 RC** · Кандидат в релиз | Проверить поддерживаемые клиенты на физических ПК с Windows 10 и 11. Провести нагрузочные тесты и независимый аудит безопасности. Проверить интерфейс и документацию, решить вопрос с подписью установщиков. Пригласить пользователей к открытому тестированию. |
| **1.0** · Стабильный выпуск | Устранить критические замечания тестировщиков и проверить итоговые пакеты по [списку проверок перед выпуском](docs/RELEASE.md). |

### Сейчас проверяем первое подключение

Установите MSI, подключите клиент в режиме чтения, прочитайте тестовую заметку, остановите доступ и удалите подключение. Убедитесь, что остальные настройки сохранились. В отчёте укажите версии Windows и клиента, профиль доступа и результат. Личные данные не публикуйте.

- **Инструкции** · [Cursor](https://github.com/artemisfox112/HelioTail-Community/issues/1), [пример stdio](https://github.com/artemisfox112/HelioTail-Community/issues/2), [доверие к папкам в Gemini](https://github.com/artemisfox112/HelioTail-Community/issues/3).
- **Проверка клиентов** · [Настройка и отключение Claude Desktop](https://github.com/artemisfox112/HelioTail-Community/issues/5), [туннель ChatGPT](https://github.com/artemisfox112/HelioTail-Community/issues/6), [LM Studio](https://github.com/artemisfox112/HelioTail-Community/issues/7), [установка и удаление MCPB](https://github.com/artemisfox112/HelioTail-Community/issues/10).
- **Windows** · [Адаптер VS Code](https://github.com/artemisfox112/HelioTail-Community/issues/8), [мониторы с разным масштабом](https://github.com/artemisfox112/HelioTail-Community/issues/9), [настройки обновлений](https://github.com/artemisfox112/HelioTail-Community/issues/11), [ручные проверки](docs/TESTING.md).
- **Языки** · Обсуждаем перевод мастера на [немецкий](https://github.com/artemisfox112/HelioTail-Community/issues/12) и [испанский](https://github.com/artemisfox112/HelioTail-Community/issues/13). Задача по [тестам английской и русской локализаций](https://github.com/artemisfox112/HelioTail-Community/issues/4) выполнена.

### Накопительная beta.16

[Команды агентов](docs/AGENT_TEAMS.md) планируют работу, отслеживают квоты Codex и Gemini, параллельно готовят правки, запускают тесты и повторяют проверки после исправлений. Работу можно продолжить с контрольной точки. Вы решаете, какие правки применить. Поддерживаются проекты TypeScript и React, тесты unittest, pytest с плагинами, node:test, Jest, Vitest и Playwright.

### Что вошло ещё в beta.15

Русский и английский установщики, MCPB с компактным каталогом для чтения по выбору пользователя, пять профилей доступа, группы проектов, терминал, диспетчер процессов и управление экраном. [Проверки Windows](https://github.com/artemisfox112/HelioTail-Community/actions/runs/51998220898) · [Обмен заданиями, копирование и видеопревью](docs/WORKFLOWS.md)

### Этапы HelioTail Connect

[HelioTail Connect](docs/CONNECT.md) поддерживает работу в локальной сети и через интернет, отслеживание доставки, доверенные устройства, докачку файлов при прямой передаче и общий список задач. Доступом управляет владелец. Получение задачи само по себе не даёт разрешения на её выполнение.

**Осталось проверить** выход из сна на двух физических ПК в разных сетях и экспериментальный режим Direct за домашним и мобильным NAT. Для прямого соединения нужен доступный TCP-порт. На переход к ретранслятору требуется согласие владельца.

### Долгосрочные исследования

Для Linux и macOS предстоит отдельно спроектировать разрешения, терминал и захват экрана. Перед внедрением локального распознавания нужно оценить задержку захвата, читаемость текста и надёжность остановки. Возможность переноса отдельных компонентов на Rust оценим по результатам измерений.
