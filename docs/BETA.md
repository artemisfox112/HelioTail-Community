## Windows x64 · Public beta

Beta.4 improves descriptions and parameter guidance across all 55 single-project tools and both group tools. Existing configurations keep their tool names and permissions. In Windows setup, click **Catalog: standard (25)** to switch to **compact (13)**. In the unsigned MCPB, set **Tool catalog** to `compact` with `read` and `single`. All 25 read operations remain available. Review THIRD-PARTY-NOTICES.txt before entering `ACCEPT` in the extension.

Connect a compatible AI client to your Windows projects over MCP. Choose one project or a group, run commands in an interactive terminal and share a window or the desktop when needed.

1. Download one installer ending in **-en.msi** or **-ru.msi**. Python is included. Both installers are unsigned.
2. Review **THIRD-PARTY-NOTICES.txt** before installing. Compare the SHA-256 of your download with **SHA256SUMS.txt**. Windows may show an unknown publisher warning.
3. Start with a disposable project and the read-only profile. Full control can run arbitrary commands as your Windows user and access private data across your desktop. Only grant it to a trusted client.

[Setup and removal](https://github.com/artemisfox112/LocalCommander-Community/blob/v1.0.0-beta.4/README.md) · [Security](https://github.com/artemisfox112/LocalCommander-Community/blob/v1.0.0-beta.4/SECURITY.md)

MCP discovery has been tested with Gemini CLI and Claude Code. ChatGPT requires a separate OpenAI tunnel and credentials. Live ChatGPT and Claude Desktop connections remain unverified in this beta. This is an independent community project. The MIT license covers the original project code. Third-party terms are included in each installer.

## Windows x64 · Публичная бета

В beta.4 уточнили описания и параметры всех 55 инструментов для одного проекта и двух дополнительных инструментов для групп. Имена и права в прежних конфигурациях сохранены. В мастере Windows нажмите «Каталог: обычный (25)», чтобы выбрать компактный режим (13). В MCPB без цифровой подписи укажите `compact` в поле Tool catalog при настройках `read` и `single`. Все 25 операций чтения сохранены. Перед вводом `ACCEPT` изучите THIRD-PARTY-NOTICES.txt.

Выберите установщик с окончанием **-ru.msi** или **-en.msi**. Python уже включён. Установщики без цифровой подписи, поэтому Windows может показать предупреждение о неизвестном издателе. Перед установкой прочитайте **THIRD-PARTY-NOTICES.txt** и сверьте SHA-256 с **SHA256SUMS.txt**.

Начните с тестовой папки и доступа на чтение. Полное управление даёт агенту возможность выполнять команды с вашими правами Windows и видеть личные данные на экране. Предоставляйте его только доверенным клиентам.

Проверено подключение по MCP в Gemini CLI и Claude Code. Для ChatGPT нужен собственный туннель OpenAI. Реальные подключения ChatGPT и Claude Desktop в этой версии пока не проверены.

[Инструкция](https://github.com/artemisfox112/LocalCommander-Community/blob/v1.0.0-beta.4/README.ru.md) · [Сообщить об ошибке без личных данных](https://github.com/artemisfox112/LocalCommander-Community/issues)
