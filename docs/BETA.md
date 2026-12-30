## Windows x64 · Stability and privacy

- **Optional statistics.** Help improve HelioTail by sharing usage counters. Reporting is off by default. Open Manage → Privacy to review pending reports or turn sharing off. Turning it off clears the queue. Reports already sent cannot be withdrawn. We store totals without IP addresses, identifiers, paths, prompts or command text. Cloudflare handles delivery and may log your IP address. [Details / Подробнее](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.18.1/usage/README.md)

### Performance in beta.18

- **Fewer requests for small edits.** Agent Teams sends the changed sections and nearby context to the integrator and reviewer. In a test that inserted one line into a 7,000-line file, the review took one page instead of ten. Savings vary with the edits. Work resumed from beta.17 keeps its original review pages.
- **Faster terminal and search.** The terminal reuses recent output when you ask for the last few lines. File name and content searches use less repeated work on large projects.
- **Updates.** This version also recognizes intermediate beta releases such as beta.18.1.

Choose one unsigned installer, **-en.msi** or **-ru.msi**, to install or upgrade. Python is included. Check the download against **SHA256SUMS.txt** and read **THIRD-PARTY-NOTICES.txt**. Windows may show an unknown publisher warning. For compatible desktop clients, the separate **.mcpb** bundle includes its own runtime. Review the notices before entering `ACCEPT`.

Start with a disposable project and read-only access. Full control can run commands as your Windows user and expose desktop data. Review the files you share with each provider, including backup agents. Run only trusted tests. ChatGPT requires a separate OpenAI tunnel. Live ChatGPT and Claude Desktop connections were not retested for this release.

[Setup and removal](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.18.1/README.md) · [Agent Teams guide](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.18.1/docs/AGENT_TEAMS.md) · [Security](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.18.1/SECURITY.md)

## Windows x64 · Стабильность и конфиденциальность

- **Добровольная статистика.** Помогите улучшить HelioTail, поделившись статистикой использования. По умолчанию сбор выключен. В разделе «Управление → Конфиденциальность» можно проверить очередь и отключить отправку. Очередь очистится. Уже отправленные данные отозвать нельзя. Мы храним только суммы без IP-адресов, идентификаторов, путей, запросов и текста команд. Данные передаются через Cloudflare, который может сохранять IP-адрес в своих журналах. [Details / Подробнее](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.18.1/usage/README.md)

### Быстродействие в beta.18

- **Меньше запросов на небольшие правки.** Для объединения и проверки кода агенты получают изменённые участки вместе с ближайшими строками. В тесте со вставкой одной строки в файл из 7 000 строк для проверки хватило одной страницы вместо десяти. Экономия зависит от правок. При продолжении заданий из beta.17 сохраняется прежняя разбивка на страницы.
- **Быстрее работают терминал и поиск.** Чтобы показать последние строки, терминал повторно использует уже обработанный вывод. Поиск по именам и содержимому файлов в больших проектах выполняет меньше повторных операций.
- **Обновления.** Приложение распознаёт промежуточные версии вроде beta.18.1.

Для установки или обновления выберите **-ru.msi** или **-en.msi**. Python уже внутри. Сверьте SHA-256 с **SHA256SUMS.txt** и прочитайте **THIRD-PARTY-NOTICES.txt**. Установщики без цифровой подписи, поэтому Windows может показать предупреждение о неизвестном издателе. Для совместимых клиентов доступен отдельный пакет **.mcpb** со встроенным Python. Перед вводом `ACCEPT` изучите условия использования компонентов.

Начните с тестовой папки и доступа на чтение. Полное управление позволяет выполнять команды с вашими правами Windows и видеть личные данные на экране. Проверьте, какие файлы получит каждый провайдер, включая резервных агентов. Запускайте только доверенные тесты. Для ChatGPT нужен отдельный туннель OpenAI. Реальные подключения ChatGPT и Claude Desktop в этом выпуске повторно не проверялись.

[Установка и удаление](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.18.1/README.ru.md) · [Команда агентов](https://github.com/artemisfox112/HelioTail-Community/blob/v1.0.0-beta.18.1/docs/AGENT_TEAMS.md) · [Сообщить об ошибке без личных данных](https://github.com/artemisfox112/HelioTail-Community/issues)
