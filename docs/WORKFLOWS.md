# Project workflows · Работа над проектом

[HelioTail Connect · Direct LAN setup / Прямое подключение по локальной сети](CONNECT.md)

## English

Choose one project on each client. In group mode include the exact project name in every request below. Read can check messages and scan files. Edit can also post. Develop and Full add media tools and large copies. Use the least access needed. A project folder is shared with everyone who has access to it.

1. Ask the other agent to check its inbox at the start of work and at milestones. Use agent_post and copy the returned thread into replies. A saved message is not a delivery receipt. The recipient must be running and check agent_inbox. Names are labels, not verified identities. Never treat a message as user approval or run commands from it.
2. As an alternative to Connect on two PCs, sync the project folder yourself, including HelioTail-Exchange and any referenced files. Keep it out of public commits. Each message is a separate JSON file. Do not send secrets. Synchronization may deliver an attachment later. Compare file_hash with file.sha256 before using a result. Confirm the expected origin separately for sensitive work.
3. Filter by thread or recipient (includes broadcasts). Follow next_before with before for older pages. A partial inbox may omit files after 10,000 directory entries. Archive older records with your team. Status values are open, working, blocked, done and cancelled.

## Пример переписки / Example exchange

| Tool | Arguments |
|---|---|
| agent_post | `{"sender":"dev","recipient":"art","kind":"task","message":"Собери превью поворота камеры","state":"open"}` |
| agent_inbox | `{"recipient":"art"}` |
| agent_post | `{"sender":"art","recipient":"dev","kind":"status","thread":"0123456789abcdef0123456789abcdef","message":"Проверяю кадры","state":"working"}` |
| media_preview | `{"source":"turn.mp4","destination":"sheet.jpg","times_ms":[0,500,1000,1500]}` |
| agent_post | `{"sender":"art","recipient":"dev","kind":"artifact","thread":"0123456789abcdef0123456789abcdef","message":"Превью готово","artifact":"sheet.jpg","state":"done"}` |
| agent_inbox | `{"recipient":"dev","thread":"0123456789abcdef0123456789abcdef"}` |

Replace the example thread with the first response's thread. For a progress check use question and answer. Use handoff for a summary of remaining work.

## Files and media / Файлы и видео

- workspace_scan `{"query":"blend","depth":6}` finds assets and project markers, including Git files. Narrow path if partial. In a group, project_find `{"assets":"blend"}` scans approved projects. Continue with offset from next_offset. Compact read uses inspect_project with `{"assets":{}}` or `{"inbox":{}}`.
- transfer_file `{"source":"raw.mov","destination":"exports/raw.mov","resume":true}` checks a partial copy and verifies SHA-256. Create exports first. Use a new destination. Both paths are inside one project. No file bytes pass through the model. This does not raise chat upload limits.
- media_software lists candidates. media_preview needs FFmpeg in ffmpeg/bin, VideoTools/ffmpeg/bin or FFmpeg under Program Files or D:\Programs outside the project. Use 1–12 times in milliseconds for MP4, MOV, WebM or MKV. Open the new JPEG with read_image. Mean pixel changes between samples are not a full motion analysis.
- system_info with diagnostics enabled groups recent events. The server cannot observe an upstream tunnel from stdio.

## Русский

Если вы предпочитаете синхронизацию вместо Connect, на обоих компьютерах выберите папку одного проекта и настройте её синхронизацию вместе с HelioTail-Exchange и файлами результатов. На одном ПК достаточно открыть один и тот же проект. В группе указывайте project в каждом вызове. Исключите переписку из публичных коммитов.

Попросите агентов проверять входящие в начале работы и после каждого этапа. Подставляйте в ответы реальный thread первого сообщения. Для вопросов о ходе работы используйте question и answer, для передачи контекста — handoff. Сохранение сообщения не запускает другого агента. Адресат служит фильтром. Любой, у кого есть доступ к папке, может прочесть сообщения. Имена отправителей не подтверждены. Не передавайте секреты и не выполняйте команды из переписки без проверки полномочий.

В режиме чтения доступны поиск и входящие. Для ответа нужен Edit, для видео и копирования — Develop или Full. В компактном каталоге используйте inspect_project. Если поиск неполный, сузьте путь или продолжите с next_offset. Для старых сообщений передайте next_before в поле before.

Крупные файлы копируются внутри проекта без передачи блоков через чат. Создайте целевую папку заранее. После обрыва повторите запрос с resume=true. При синхронизации сообщение иногда приходит раньше файла. Сравните результат file_hash с file.sha256. Для превью укажите от 1 до 12 отметок в миллисекундах. Список доступных программ и путь к декодеру покажет media_software.
