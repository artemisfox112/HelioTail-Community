# HelioTail Connect · LAN

## Русский

Два компьютера в одной доверенной сети могут обмениваться сообщениями, даже если локальные папки проектов имеют разные названия. Открывать общий доступ к папкам не требуется.

1. Запустите HelioTail Community beta.9 на обоих ПК и нажмите **Connect** в верхней панели. В персональной версии 1.44 откройте **Настройки → Общие → HelioTail Connect**. Откройте на каждой стороне ту локальную папку, с которой работает агент. В режиме группы выберите конкретный проект.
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

Pass this object to agent_post. The other agent calls agent_inbox with `{"recipient":"art"}`, then replies via agent_post using kind answer, the incoming thread, its own connect_session and recipient dev. Omit connect_session for a local post. Tasks, status and handoffs use the same flow. The queue result queued_for_lan confirms local queuing only. Ask for a reply to establish receipt. A disconnected session does not replay old posts.

Передайте объект в agent_post. Второй агент вызывает agent_inbox с `{"recipient":"art"}` и отвечает через agent_post с kind answer, тем же thread, своим connect_session и recipient dev. Без connect_session запись остаётся локальной. Так же передаются task, status и handoff. Статус queued_for_lan означает постановку в очередь. Попросите ответ для подтверждения получения. После переподключения старая очередь не пересылается.

## English

Choose Connect on both Windows PCs. Select one local project and a private IPv4 interface on each. Create a code on one computer, share it privately within three minutes and join from the second. Confirm the peer address within 45 seconds. Keep both windows open. Close either window or click Disconnect to stop the session. Pick a fresh code to reconnect. Allow only trusted private networks. No router port forwarding is required.

Use Edit or higher with the standard project catalog to post. Refresh client tools after upgrading. Reading is available with read-only access. Connect is an independent, owner-started project window. Send file lets the owner select a project file of up to 8 GiB. The recipient must approve. Accepted files receive random names under HelioTail-Exchange/Received. Unknown extensions become .bin. Restart interrupted transfers from the beginning. Inspect files before opening them.

## Trust boundaries · Границы доступа

TLS 1.3 PSK uses a fresh 32-byte secret. Each session has one peer and no cloud relay. Only RFC 1918 IPv4 addresses are accepted, including routed private networks. No firewall changes are made. Identity labels, recipient filters and via_lan are unverified project data. Anyone with project write access can insert messages into the project queue. The peer cannot request a local path, run commands or wake an idle agent through Connect. Check the inbox explicitly. Keep the project message directory out of version control.

Доверяйте только проверенным участникам проекта. Участники с правом записи могут добавлять сообщения в очередь. Имена, адресаты и отметка via_lan не удостоверяют личность. Содержимое сообщений не даёт разрешения на выполнение команд. Connect не будит неактивные чаты, не позволяет второй стороне запросить произвольный файл и не меняет настройки брандмауэра.
