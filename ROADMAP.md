# HelioTail Community roadmap

[Русский](#ru) · [Open issues](https://github.com/artemisfox112/HelioTail-Community/issues) · [Contribution guide](CONTRIBUTING.md)

## Cumulative beta.16 · release candidate checks

[Agent Teams](docs/AGENT_TEAMS.md) brings planning, Codex and Gemini quotas,
parallel file assignments, automated checks, repair rounds and owner review
together. One test selection covers Python and JavaScript with unittest,
pytest with optional plugins, node:test, Jest, Vitest and Playwright.
The editor supports TypeScript and React projects.
Keep subsequent beta work on this track and test it together before
one release. Use the same Windows acceptance checks for all parts. Before
publishing, verify upgrades from beta.15, offline packages, cancellation,
recovery and both UI languages.

## Available in beta.15

[HelioTail Connect · LAN and internet sessions / Обмен через локальную сеть и интернет](docs/CONNECT.md)

[Agent handoffs, large local copies and video previews · Обмен заданиями, копирование и превью](docs/WORKFLOWS.md)

The [Windows x64 release](https://github.com/artemisfox112/HelioTail-Community/releases/tag/v1.0.0-beta.15) includes English and Russian installers, an MCPB with an optional compact read catalog, five access profiles, project groups, terminal sessions, a local process manager and desktop control. [Windows checks](https://github.com/artemisfox112/HelioTail-Community/actions/runs/50747335863) cover all three packages, a synthetic window and local client discovery.

## Connect milestones

Proposed sequence, subject to field testing. Each milestone has a release check.

| Target | Work | Ready when |
|---|---|---|
| beta.10 | Optional Internet relay alongside LAN | Two separate processes exchange a task, a reply and an approved file over the deployed relay. |
| beta.11 | Reliability and delivery status | Retry interrupted HTTPS requests, suppress duplicates and confirm peer storage. Pending field test — sleep and wake on two physical PCs on different networks. |
| beta.14 | Optional trusted devices | Owners can verify and revoke a device, restrict projects and delete saved pairings. |
| beta.14 | Direct internet connections | Experimental Direct uses a reachable TCP port and explicit relay fallback. Home and mobile NAT tests remain pending. |
| beta.14 | Resumable transfers | Resume an interrupted multi-gigabyte direct transfer, check free space, verify SHA-256 and reject changed sources. |
| beta.15 | Shared task view | Show assignee, status, last update and linked artifacts. External tasks never imply permission to execute. |
| 1.0 RC | Release readiness | Complete Windows 10/11 and client matrix, independent security review, rollback drills and capacity tests. |

## Now · Make the first connection reliable

A first-time user should be able to install the MSI, connect a client, read a sample note, stop access and remove the entry without losing other settings. Record the Windows and client versions, profile and outcome. Keep sensitive data private.

- **First contribution** — [Cursor walkthrough](https://github.com/artemisfox112/HelioTail-Community/issues/1), [stdio example](https://github.com/artemisfox112/HelioTail-Community/issues/2), [Gemini folder trust](https://github.com/artemisfox112/HelioTail-Community/issues/3), [translation tests](https://github.com/artemisfox112/HelioTail-Community/issues/4).
- **Client verification** — [Claude Desktop](https://github.com/artemisfox112/HelioTail-Community/issues/5), [ChatGPT tunnel](https://github.com/artemisfox112/HelioTail-Community/issues/6), [LM Studio](https://github.com/artemisfox112/HelioTail-Community/issues/7).
- **Windows testing** — [Mixed DPI displays](https://github.com/artemisfox112/HelioTail-Community/issues/9), [manual checks](docs/TESTING.md) and [release checklist](docs/RELEASE.md).

## Next · Proposals open for review

- [VS Code adapter](https://github.com/artemisfox112/HelioTail-Community/issues/8), [MCPB client testing](https://github.com/artemisfox112/HelioTail-Community/issues/10) and [update preferences](https://github.com/artemisfox112/HelioTail-Community/issues/11).
- [German](https://github.com/artemisfox112/HelioTail-Community/issues/12) and [Spanish](https://github.com/artemisfox112/HelioTail-Community/issues/13) setup translations.

## Later · Research

Linux and macOS need platform-specific permission, terminal and capture designs. For faster desktop interaction, measure capture latency, text legibility and the reliability of stopping before considering local recognition. These are research directions without release dates.

<a name="ru"></a>

## Дорожная карта

В [бете для Windows x64](https://github.com/artemisfox112/HelioTail-Community/releases/tag/v1.0.0-beta.15) уже есть два языка, MCPB с выбором компактного каталога, пять профилей доступа, группы проектов, терминал, диспетчер процессов и управление экраном.

### Накопительная beta.16 · в разработке

В одном обновлении [команды агентов](docs/AGENT_TEAMS.md) получат планирование,
контроль квот Codex и Gemini, параллельную работу с файлами, автоматические
проверки, исправления и подтверждение владельцем. Тесты Python и JavaScript
можно объединять в одном задании. Доступны unittest, pytest с плагинами
pytest-asyncio и pytest-mock, node:test, Jest и Vitest. Следующие изменения
собираем в этой же ветке. Перед единым выпуском проверим обновление с
beta.15, автономные пакеты, отмену, восстановление и оба языка интерфейса.

### Этапы HelioTail Connect

Это предложенная последовательность. Сроки зависят от испытаний.

| Версия | Задача | Критерий готовности |
|---|---|---|
| beta.10 | Интернет через ретранслятор, LAN остаётся доступен | Два независимых процесса обмениваются задачей, ответом и подтверждённым файлом через опубликованный узел. |
| beta.11 | Надёжность и статусы доставки | Повтор прерванных запросов, защита от дублей и подтверждение доставки. Осталось проверить выход из сна на двух физических ПК в разных сетях. |
| beta.14 | Запоминание доверенных устройств по выбору владельца | Устройство можно проверить, ограничить проектом, отозвать и удалить. |
| beta.14 | Прямой обмен через интернет | Экспериментальный Direct требует доступного порта. Переход на Relay требует согласия. Проверки за домашним и мобильным NAT ещё впереди. |
| beta.14 | Докачка больших файлов | Прямая передача нескольких гигабайт переживает обрыв. Проверяются свободное место, неизменность источника и SHA-256. |
| beta.15 | Общая панель задач | Видны исполнитель, статус, время ответа и результаты. Входящая задача сама по себе не даёт разрешения на исполнение. |
| 1.0 RC | Подготовка к стабильному выпуску | Завершены тесты на Windows 10/11 и в клиентах, внешний аудит безопасности, проверка отката и нагрузки. |

### Сейчас проверяем первое подключение

Новый пользователь должен суметь установить MSI, подключить клиента, прочитать тестовую заметку, остановить доступ и удалить подключение без потери других настроек. Укажите версии Windows и клиента, режим доступа и результат. Личные данные не публикуйте.

- **Первый вклад** — [инструкция для Cursor](https://github.com/artemisfox112/HelioTail-Community/issues/1), [пример stdio](https://github.com/artemisfox112/HelioTail-Community/issues/2), [доверие к папкам в Gemini](https://github.com/artemisfox112/HelioTail-Community/issues/3), [проверка переводов](https://github.com/artemisfox112/HelioTail-Community/issues/4).
- **Клиенты** — [Claude Desktop](https://github.com/artemisfox112/HelioTail-Community/issues/5), [туннель ChatGPT](https://github.com/artemisfox112/HelioTail-Community/issues/6), [LM Studio](https://github.com/artemisfox112/HelioTail-Community/issues/7).
- **Windows** — [мониторы с разным масштабом](https://github.com/artemisfox112/HelioTail-Community/issues/9), [ручное тестирование](docs/TESTING.md) и [подготовка выпуска](docs/RELEASE.md).

### Дальше обсуждаем

- [VS Code](https://github.com/artemisfox112/HelioTail-Community/issues/8), [проверку MCPB в клиентах](https://github.com/artemisfox112/HelioTail-Community/issues/10) и [настройки обновлений](https://github.com/artemisfox112/HelioTail-Community/issues/11).
- [Немецкую](https://github.com/artemisfox112/HelioTail-Community/issues/12) и [испанскую](https://github.com/artemisfox112/HelioTail-Community/issues/13) версии мастера.

### Долгосрочные исследования

Для Linux и macOS предстоит отдельно спроектировать разрешения, терминал и захват экрана. Перед внедрением локального распознавания нужно измерить задержку захвата, читаемость текста и надёжность остановки. Сроки этих работ пока не определены.
