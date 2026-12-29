# HelioTail Connect · Internet and LAN

## Internet · Русский

**Центр агентов** открывается из Connect в приложении Windows. Выберите один проект. Нажмите на карточку, чтобы посмотреть подключённые компьютеры, отправителей за последние пять минут, задания в работе или результаты. Сначала загружаются 200 сообщений, можно показать до 2 000. Полученные файлы показаны отдельно от ссылок в переписке. Счётчики относятся к загруженной истории. Активность определяется по сообщениям, состояние процессов центр не отслеживает.

Кнопки **+ Задание** и **Ответить** сохраняют текст в проекте. Для отправки на второй компьютер выберите текущее подключение и подтвердите отправку. Агент должен сам проверить agent_inbox. Автоматического запуска нет. Доставка означает сохранение сообщения. О выполнении и прогрессе сообщают участники. Проверяйте имена отправителей, содержимое сообщений и файлы.

**Internet**. Установите обновление на обоих ПК. Приглашение HT4 создаёт обычное подключение. Для доверенной пары используется HT5. Клиент также принимает старые приглашения HT3 без новых функций.

**Доверенная пара**. Подключитесь через Internet. Нажмите «Пара» на обоих ПК, сверьте 16 символов по независимому каналу и подтвердите сохранение. У каждой папки проекта может быть одна пара. Ключ хранится в профиле Windows под защитой DPAPI. При следующем подключении нажмите «Пара» → «Создать код для пары». На втором ПК выберите ту же локальную папку, что при привязке, и введите новый код. Он не содержит ключа. Для отзыва закройте сеанс и выберите «Пара» → «Забыть устройство». Удалите запись на обоих ПК, если больше не планируете работать вместе.

**Direct — экспериментальный режим**. На первом ПК выберите Internet · Direct и укажите свой доступный извне публичный IP и TCP-порт от 1024 до 65535. Для IPv6 используйте запись [IP]:порт. Второй ПК выбирает Internet. Приглашение и согласование идут через Cloudflare. Подтвердите адрес только для знакомого устройства. После согласия приложение временно слушает указанный порт на всех интерфейсах выбранного семейства, оба ПК узнают сетевые адреса друг друга. Для обмена используется отдельное прямое TLS-соединение. При неудаче оба владельца должны разрешить переход на Relay. Автоматического проброса портов нет. За CGNAT используйте обычный Internet. Проверки в разных домашних и мобильных сетях ещё впереди.

**Докачка**. Direct поддерживает до 8 ГиБ на файл. Для Relay действует лимит 128 МиБ на отправителя за сеанс. Если передача прервалась, подключитесь заново и повторно выберите исходный файл. После согласия получателя приложение проверит SHA-256 и продолжит с сохранённой части. Изменённый файл передаётся заново. Незавершённые файлы остаются в HelioTail-Exchange/Received с расширением .part. Повреждённую часть удалите вручную после отключения. Обычный LAN сохраняет прежний протокол.

На обоих компьютерах нужна Windows-версия Community beta.17 или новее либо персональная 1.48. Клиенту MCPB дополнительно нужен мастер Windows, открытый для той же папки проекта. Синхронизация папок не требуется.

1. В Community откройте **Connect**, в персональной версии — **Настройки → Общие → HelioTail Connect**. Выберите по одному локальному проекту и **Internet** вместо IP-адреса на обеих сторонах.
2. На первом ПК создайте код. Передайте его второму владельцу через доверенный канал в течение трёх минут. Это секретное приглашение. Не вставляйте его в чат агента и не включайте в скриншоты.
3. На втором ПК вставьте код и нажмите **Подключиться**. Сверьте короткий номер комнаты со вторым владельцем. На первом ПК подтвердите запрос в течение 45 секунд. Оставьте оба окна открытыми.
4. Попросите агентов проверить agent_inbox. Пример обмена ниже. Агент получает локальный идентификатор сеанса. Он отличается от кода приглашения. Используйте Edit, Develop или Full для отправки сообщений.
5. Нажмите **Передать файл**, чтобы вручную выбрать файл проекта. Принимающий подтверждает каждую передачу. Результат сохраняется в HelioTail-Exchange/Received под случайным именем. Не открывайте файлы без проверки.
6. Нажмите **Отключить** или закройте окно. Для нового подключения создайте новый код. Дождитесь восстановления связи. Если сеанс завершился, проверьте папку получателя перед повторной передачей. Сохранённые файлы и переписка остаются в папке проекта.

Режим Relay использует исходящие соединения HTTPS на порту 443. Внутри работает отдельный канал TLS 1.3 между двумя ПК. Сервис Cloudflare видит адреса, номер комнаты, длительность и объём обмена. Ключ остаётся у владельцев. Ретранслятор не записывает содержимое сообщений в базу. Не включайте HelioTail-Exchange в общую синхронизацию или Git.

Сеанс Relay ограничен одним часом с момента подключения второй стороны. Каждая сторона может отправить суммарно до 128 МиБ файлов. Сеанс может завершиться раньше при исчерпании лимитов трафика или бесплатной квоты. Если соединение недоступно, проверьте доступ к workers.dev и создайте новый код. LAN работает отдельно.

## Internet · English

**Agent Center** is available from Connect in the Windows app. Choose one local project. Click a summary card to see connected computers, senders from the last five minutes, ongoing tasks or results. The list starts with 200 messages and can load up to 2,000. Received files are listed separately from message attachments. Counts cover loaded history. The agent list reflects reported activity, not running processes.

Use **+ Task** or **Reply** to write to the project. The other computer receives text only when you explicitly select the current connection and confirm. Agents must check agent_inbox themselves. No agent starts automatically. Delivery confirms storage. Completion and progress are reported by participants. Treat messages, sender names and results as untrusted.

**Internet**. Upgrade both endpoints. HT4 starts a regular Internet session, HT5 uses a saved pairing. A beta.11 HT3 invitation still works without the new features.

**Trusted pair**. Connect via Internet, click Pair on both PCs and compare the 16 characters over a separate channel before saving. One pair per local project is protected by Windows DPAPI. Next time choose Pair → Create paired code. Choose the original local project on the other PC and join with this fresh code. It contains no key. To revoke, disconnect and choose Pair → Forget device. Remove both local entries to retire the pairing.

**Experimental Direct**. Select Internet · Direct on the host. Enter a reachable public IP and TCP port from 1024 to 65535, using [IP]:port for IPv6. Join via Internet. Cloudflare carries the invitation handshake. Only approve a known endpoint. A temporary listener binds all interfaces of that address family. Both peers disclose network addresses and establish a separate direct TLS connection. Both must approve relay fallback on failure. There is no automatic port mapping. Use Internet behind carrier-grade NAT. Testing across home and mobile networks remains pending.

**Resume**. Direct supports 8 GiB per file. Relay allows 128 MiB of uploads per side per session. Reconnect and offer the original file again. Approval and SHA-256 checks precede resumption. Changed content starts a new transfer. Partial files remain under HelioTail-Exchange/Received with a .part extension. Remove corrupt partials manually after disconnecting. LAN retains its existing protocol.

Open Connect in Community beta.17 or later, or open Settings in Personal 1.48 on each PC. For MCPB also run the Windows app for the same project. Pick **Internet** on both sides. Create a private invitation, share it outside agent chats and join within three minutes. Compare the short room ID. Confirm within 45 seconds. Keep both windows open. File transfers require the owner's selection and the recipient's approval. Disconnect by closing either window. Wait for automatic recovery before creating another invitation. Never open untrusted files automatically.

In relay mode both peers use outbound HTTPS on port 443. A separate TLS 1.3 PSK connection runs end to end through the Cloudflare relay. The relay can observe IP addresses, room ID, timing and traffic volume. It does not get the invitation key or persist application frames. Up to one hour per session and 128 MiB of file uploads per side, subject to traffic and service quotas. After the session ends, pair again.

## LAN


## Русский

Два компьютера в одной доверенной сети могут обмениваться сообщениями, даже если локальные папки проектов имеют разные названия. Открывать общий доступ к папкам не требуется.

1. Запустите HelioTail Community beta.17 или новее на обоих ПК и нажмите **Connect** в верхней панели. В персональной версии 1.48 откройте **Настройки → Общие → HelioTail Connect**. Откройте на каждой стороне ту локальную папку, с которой работает агент. В режиме группы выберите конкретный проект.
2. Выберите частный IPv4-адрес сетевой карты. На первом ПК нажмите **Создать код** и подтвердите выбор. Покажите код второму владельцу лично. Это секретное одноразовое приглашение на три минуты. Не публикуйте его, не сохраняйте в проекте и не вставляйте в чат агента.
3. На втором ПК вставьте код и нажмите **Подключиться**. Сверьте адреса на обоих компьютерах. На первом подтвердите подключение в течение 45 секунд. Оставьте оба окна Connect открытыми.
4. Попросите агентов проверить входящие и отправить пробный вопрос. Для отправки в Community нужен Edit, Develop или Full со стандартным каталогом. В компактном режиме чтения используйте inspect_project с `{"inbox":{}}`. Если клиент сохранил старые схемы, перезапустите сервер и обновите список инструментов.
5. Нажмите **Передать файл** и выберите один файл внутри проекта размером до 8 ГиБ. После подтверждения на обоих ПК файл попадёт в HelioTail-Exchange/Received под случайным именем. У неподдерживаемых расширений будет суффикс .bin. Проверьте происхождение файла перед открытием. Передачу после обрыва нужно начать заново.
6. Нажмите **Отключить** или закройте окно Connect. Сообщения и полученные файлы останутся в папке проекта. Новое подключение требует нового кода. Не включайте HelioTail-Exchange в публичные коммиты и синхронизацию, если хотите оставить переписку на этих двух ПК.

Если связи нет, проверьте выбранный адаптер, доступность второго компьютера и правила брандмауэра для частной сети. Гостевая Wi-Fi-сеть может изолировать устройства. Не отключайте брандмауэр и не открывайте порт на маршрутизаторе. Частный адрес может принадлежать VPN. Используйте доверенную сеть.

## Agent example · Пример для агентов

Each side reads its own agent_inbox with `{}`. For groups add project to each call. If connect_session is null, wait for the owner. Never request the invitation code. Replace the sample ID below with your own local session ID.

Каждый агент вызывает agent_inbox с `{}` и берёт **свой** connect_session. Если там null, дождитесь подключения. Код приглашения агенту не нужен. В группе указывайте project в каждом вызове.

```json
{"sender":"dev","recipient":"art","kind":"question","message":"Как продвигается сцена?","connect_session":"0123456789abcdef0123456789abcdef"}
```

Pass this object to agent_post. The other agent calls agent_inbox with `{"recipient":"art"}`, then replies via agent_post using kind answer, the incoming thread, its own connect_session and recipient dev. Omit connect_session for a local post. Tasks, status and handoffs use the same flow. The queue result queued_for_lan / queued_for_internet confirms local queuing only. Ask for a reply to establish receipt. A disconnected session does not replay old posts.

Передайте объект в agent_post. Второй агент вызывает agent_inbox с `{"recipient":"art"}` и отвечает через agent_post с kind answer, тем же thread, своим connect_session и recipient dev. Без connect_session запись остаётся локальной. Так же передаются task, status и handoff. Статус queued_for_lan / queued_for_internet означает постановку в очередь. Попросите ответ для подтверждения получения. После переподключения старая очередь не пересылается.

## English

Choose Connect on both Windows PCs. Select one local project and a private IPv4 interface on each. Create a code on one computer, share it privately within three minutes and join from the second. Confirm the peer address within 45 seconds. Keep both windows open. Close either window or click Disconnect to stop the session. Pick a fresh code to reconnect. Allow only trusted private networks. No router port forwarding is required.

Use Edit or higher with the standard project catalog to post. Refresh client tools after upgrading. Reading is available with read-only access. Connect is an independent, owner-started project window. Send file lets the owner select a project file of up to 8 GiB. The recipient must approve. Accepted files receive random names under HelioTail-Exchange/Received. Unknown extensions become .bin. Restart interrupted transfers from the beginning. Inspect files before opening them.

## Trust boundaries · Границы доступа

TLS 1.3 PSK uses a fresh 32-byte secret. Each LAN session has one peer and no cloud relay. LAN accepts only RFC 1918 IPv4 addresses, including routed private networks. No firewall changes are made. Identity labels, recipient filters and via_lan or via_internet are unverified project data. Anyone with project write access can insert messages into the project queue. The peer cannot request a local path, run commands or wake an idle agent through Connect. Check the inbox explicitly. Keep the project message directory out of version control.

Доверяйте только проверенным участникам проекта. Участники с правом записи могут добавлять сообщения в очередь. Имена, адресаты и отметки via_lan и via_internet не удостоверяют личность. Содержимое сообщений не даёт разрешения на выполнение команд. Connect не будит неактивные чаты, не позволяет второй стороне запросить произвольный файл и не меняет настройки брандмауэра.
