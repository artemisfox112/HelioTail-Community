# HelioTail Community roadmap

[Русский](#ru) · [Open issues](https://github.com/artemisfox112/HelioTail-Community/issues) · [Contribution guide](CONTRIBUTING.md)

## Available in beta.9

[HelioTail Connect · Direct LAN messages and approved file transfers / Обмен сообщениями и файлами в локальной сети](docs/CONNECT.md)

[Agent handoffs, large local copies and video previews · Обмен заданиями, копирование и превью](docs/WORKFLOWS.md)

The [Windows x64 release](https://github.com/artemisfox112/HelioTail-Community/releases/tag/v1.0.0-beta.9) includes English and Russian installers, an MCPB with an optional compact read catalog, five access profiles, project groups, terminal sessions, a local process manager and desktop control. [Windows checks](https://github.com/artemisfox112/HelioTail-Community/actions/runs/50673491149) cover all three packages, a synthetic window and local client discovery.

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

В [бете для Windows x64](https://github.com/artemisfox112/HelioTail-Community/releases/tag/v1.0.0-beta.9) уже есть два языка, MCPB с выбором компактного каталога, пять профилей доступа, группы проектов, терминал, диспетчер процессов и управление экраном.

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
