## Windows x64 · Public beta

Beta limitation. On one test connection the question and reply arrived but further traffic timed out. A separate Windows runner exchanged messages and a 1,048,832-byte file through the same relay. The cause is still under investigation. Check receipt and review the inbox before retrying to avoid duplicate work.

HelioTail Connect can pair two Windows projects over the internet. Select Internet on both PCs and share the invitation privately. Traffic goes through a Cloudflare relay with an inner TLS 1.3 connection. Approve the peer and each file. Sessions last up to an hour with 128 MiB of uploads per side. [Setup](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.10/docs/CONNECT.md)

For MCPB, review THIRD-PARTY-NOTICES.txt before entering `ACCEPT`.

Connect a compatible AI client to your Windows projects over MCP. Choose one project or a group, run commands in an interactive terminal and share a window or the desktop when needed.

1. Download one installer ending in **-en.msi** or **-ru.msi**. Python is included. Both installers are unsigned.
2. Review **THIRD-PARTY-NOTICES.txt** before installing. Compare the SHA-256 of your download with **SHA256SUMS.txt**. Windows may show an unknown publisher warning.
3. Start with a disposable project and the read-only profile. Full control can run arbitrary commands as your Windows user and access private data across your desktop. Only grant it to a trusted client.

[Setup and removal](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.10/README.md) · [Security](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.10/SECURITY.md)

MCP discovery has been tested with Gemini CLI and Claude Code. ChatGPT requires a separate OpenAI tunnel and credentials. Live ChatGPT and Claude Desktop connections remain unverified in this beta. This is an independent community project. The MIT license covers the original project code. Third-party terms are included in each installer.

## Windows x64 · Публичная бета

Ограничение беты. На одном из тестовых подключений первый вопрос и ответ прошли, а затем передача остановилась по тайм-ауту. На другой Windows-машине через тот же узел успешно прошли сообщения и файл размером 1 048 832 байта. Причина расхождения пока не установлена. Для важных задач проверяйте получение. Если соединение прервалось, сначала проверьте историю, чтобы не продублировать задачу.

HelioTail Connect теперь работает через интернет. Выберите Internet на обоих ПК и передайте код лично. Трафик проходит через ретранслятор Cloudflare со сквозным шифрованием TLS 1.3. Сеанс длится до часа, на отправку файлов доступно до 128 МиБ с каждой стороны. [Инструкция](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.10/docs/CONNECT.md)

Для MCPB изучите THIRD-PARTY-NOTICES.txt перед вводом `ACCEPT`.

Выберите установщик с окончанием **-ru.msi** или **-en.msi**. Python уже включён. Установщики без цифровой подписи, поэтому Windows может показать предупреждение о неизвестном издателе. Перед установкой прочитайте **THIRD-PARTY-NOTICES.txt** и сверьте SHA-256 с **SHA256SUMS.txt**.

Начните с тестовой папки и доступа на чтение. Полное управление даёт агенту возможность выполнять команды с вашими правами Windows и видеть личные данные на экране. Предоставляйте его только доверенным клиентам.

Проверено подключение по MCP в Gemini CLI и Claude Code. Для ChatGPT нужен собственный туннель OpenAI. Реальные подключения ChatGPT и Claude Desktop в этой версии пока не проверены.

[Инструкция](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.10/README.ru.md) · [Сообщить об ошибке без личных данных](https://github.com/artemisfox112/HelioTail-Community/issues)
