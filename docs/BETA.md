## Windows x64 · Public beta

**Agent Teams** lets you work with Codex, Claude Code and Gemini on one Windows PC.
Open **Clients** to check local programs and choose a team. Assign up to 48 files,
run tests on the draft and review the changes before applying them.

**Claude Desktop** connects separately via local MCP, including on Free.
HelioTail can prepare a message for you to send in the chat. Claude Code
requires its own access. Gemini uses Antigravity CLI.

Choose a backup client before starting if you want it to take over after a
failure. It may receive selected files and task context. When memory runs low,
HelioTail reduces parallel work or pauses. You can opt into automatic resumption
from a safe checkpoint for up to 24 hours per job.

Review selected sources before sending them to providers. Run only trusted
host tests. [Agent Teams guide](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.17/docs/AGENT_TEAMS.md)

**Agent Center** is available from Connect in the Windows app. Choose one local project. Click a summary card to see connected computers, senders from the last five minutes, ongoing tasks or results. The list starts with 200 messages and can load up to 2,000. Received files are listed separately from message attachments. Counts cover loaded history. The agent list reflects reported activity, not running processes.

Use **+ Task** or **Reply** to write to the project. The other computer receives text only when you explicitly select the current connection and confirm. Agents must check agent_inbox themselves. No agent starts automatically. Delivery confirms storage. Completion and progress are reported by participants. Treat messages, sender names and results as untrusted.

**Internet**. Upgrade both endpoints. HT4 starts a regular Internet session, HT5 uses a saved pairing. A beta.11 HT3 invitation still works without the new features.

**Trusted pair**. Connect via Internet, click Pair on both PCs and compare the 16 characters over a separate channel before saving. One pair per local project is protected by Windows DPAPI. Next time choose Pair → Create paired code. Choose the original local project on the other PC and join with this fresh code. It contains no key. To revoke, disconnect and choose Pair → Forget device. Remove both local entries to retire the pairing.

**Experimental Direct**. Select Internet · Direct on the host. Enter a reachable public IP and TCP port from 1024 to 65535, using [IP]:port for IPv6. Join via Internet. Cloudflare carries the invitation handshake. Only approve a known endpoint. A temporary listener binds all interfaces of that address family. Both peers disclose network addresses and establish a separate direct TLS connection. Both must approve relay fallback on failure. There is no automatic port mapping. Use Internet behind carrier-grade NAT. Testing across home and mobile networks remains pending.

**Resume**. Direct supports 8 GiB per file. Relay allows 128 MiB of uploads per side per session. Reconnect and offer the original file again. Approval and SHA-256 checks precede resumption. Changed content starts a new transfer. Partial files remain under HelioTail-Exchange/Received with a .part extension. Remove corrupt partials manually after disconnecting. LAN retains its existing protocol.

HelioTail Connect can pair two Windows projects over the internet. Select Internet on both PCs and share the invitation privately. Traffic goes through a Cloudflare relay with an inner TLS 1.3 connection. Approve the peer and each file. Relay sessions last up to an hour with 128 MiB of uploads per side. [Setup](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.17/docs/CONNECT.md)

For MCPB, review THIRD-PARTY-NOTICES.txt before entering `ACCEPT`.

Connect a compatible AI client to your Windows projects over MCP. Choose one project or a group, run commands in an interactive terminal and share a window or the desktop when needed.

1. Download one installer ending in **-en.msi** or **-ru.msi**. Python is included. Both installers are unsigned.
2. Review **THIRD-PARTY-NOTICES.txt** before installing. Compare the SHA-256 of your download with **SHA256SUMS.txt**. Windows may show an unknown publisher warning.
3. Start with a disposable project and the read-only profile. Full control can run arbitrary commands as your Windows user and access private data across your desktop. Only grant it to a trusted client.

[Setup and removal](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.17/README.md) · [Security](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.17/SECURITY.md)

MCP discovery has been tested with Gemini CLI and Claude Code. ChatGPT requires a separate OpenAI tunnel and credentials. Live ChatGPT and Claude Desktop connections remain unverified in this beta. This is an independent community project. The MIT license covers the original project code. Third-party terms are included in each installer.

## Windows x64 · Публичная бета

**Команда ИИ** объединяет Codex, Claude Code и Gemini на одном ПК.
В окне «Подключение» проверьте локальные программы и соберите команду.
Распределите до 48 файлов, запустите тесты на черновике и просмотрите
правки перед применением.

**Claude Desktop** можно подключить отдельно через локальный MCP даже на Free.
HelioTail подготовит сообщение, а вы отправите его в чате. Для Claude Code
нужен отдельный доступ. Gemini работает через Antigravity CLI.

Перед запуском можно выбрать резервного исполнителя на случай сбоя.
Он сможет получить выбранные файлы и контекст задачи. При нехватке памяти
HelioTail сократит число одновременных запусков или приостановит работу.
Для каждого задания можно на 24 часа включить автоматическое продолжение
с безопасной контрольной точки.

Проверьте выбранные файлы до передачи провайдерам. Для запуска на компьютере
выбирайте только доверенные тесты. [Инструкция](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.17/docs/AGENT_TEAMS.md)

**Центр агентов** открывается из Connect в приложении Windows. Выберите один проект. Нажмите на карточку, чтобы посмотреть подключённые компьютеры, отправителей за последние пять минут, задания в работе или результаты. Сначала загружаются 200 сообщений, можно показать до 2 000. Полученные файлы показаны отдельно от ссылок в переписке. Счётчики относятся к загруженной истории. Активность определяется по сообщениям, состояние процессов центр не отслеживает.

Кнопки **+ Задание** и **Ответить** сохраняют текст в проекте. Для отправки на второй компьютер выберите текущее подключение и подтвердите отправку. Агент должен сам проверить agent_inbox. Автоматического запуска нет. Доставка означает сохранение сообщения. О выполнении и прогрессе сообщают участники. Проверяйте имена отправителей, содержимое сообщений и файлы.

**Internet**. Установите обновление на обоих ПК. Приглашение HT4 создаёт обычное подключение. Для доверенной пары используется HT5. Клиент также принимает старые приглашения HT3 без новых функций.

**Доверенная пара**. Подключитесь через Internet. Нажмите «Пара» на обоих ПК, сверьте 16 символов по независимому каналу и подтвердите сохранение. У каждой папки проекта может быть одна пара. Ключ хранится в профиле Windows под защитой DPAPI. При следующем подключении нажмите «Пара» → «Создать код для пары». На втором ПК выберите ту же локальную папку, что при привязке, и введите новый код. Он не содержит ключа. Для отзыва закройте сеанс и выберите «Пара» → «Забыть устройство». Удалите запись на обоих ПК, если больше не планируете работать вместе.

**Direct — экспериментальный режим**. На первом ПК выберите Internet · Direct и укажите свой доступный извне публичный IP и TCP-порт от 1024 до 65535. Для IPv6 используйте запись [IP]:порт. Второй ПК выбирает Internet. Приглашение и согласование идут через Cloudflare. Подтвердите адрес только для знакомого устройства. После согласия приложение временно слушает указанный порт на всех интерфейсах выбранного семейства, оба ПК узнают сетевые адреса друг друга. Для обмена используется отдельное прямое TLS-соединение. При неудаче оба владельца должны разрешить переход на Relay. Автоматического проброса портов нет. За CGNAT используйте обычный Internet. Проверки в разных домашних и мобильных сетях ещё впереди.

**Докачка**. Direct поддерживает до 8 ГиБ на файл. Для Relay действует лимит 128 МиБ на отправителя за сеанс. Если передача прервалась, подключитесь заново и повторно выберите исходный файл. После согласия получателя приложение проверит SHA-256 и продолжит с сохранённой части. Изменённый файл передаётся заново. Незавершённые файлы остаются в HelioTail-Exchange/Received с расширением .part. Повреждённую часть удалите вручную после отключения. Обычный LAN сохраняет прежний протокол.

HelioTail Connect теперь работает через интернет. Выберите Internet на обоих ПК и передайте код лично. Трафик проходит через ретранслятор Cloudflare со сквозным шифрованием TLS 1.3. В режиме Relay сеанс длится до часа, на отправку файлов доступно до 128 МиБ с каждой стороны. [Инструкция](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.17/docs/CONNECT.md)

Для MCPB изучите THIRD-PARTY-NOTICES.txt перед вводом `ACCEPT`.

Выберите установщик с окончанием **-ru.msi** или **-en.msi**. Python уже включён. Установщики без цифровой подписи, поэтому Windows может показать предупреждение о неизвестном издателе. Перед установкой прочитайте **THIRD-PARTY-NOTICES.txt** и сверьте SHA-256 с **SHA256SUMS.txt**.

Начните с тестовой папки и доступа на чтение. Полное управление даёт агенту возможность выполнять команды с вашими правами Windows и видеть личные данные на экране. Предоставляйте его только доверенным клиентам.

Проверено подключение по MCP в Gemini CLI и Claude Code. Для ChatGPT нужен собственный туннель OpenAI. Реальные подключения ChatGPT и Claude Desktop в этой версии пока не проверены.

[Инструкция](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.17/README.ru.md) · [Сообщить об ошибке без личных данных](https://github.com/artemisfox112/HelioTail-Community/issues)
