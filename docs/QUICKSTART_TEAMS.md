# Agent Teams · Codex + Gemini

[English](#english) · [Русский](#russian)

## English

**Set up your first task in about five minutes** once the clients are ready. Model response times vary. [Watch the demo](https://artemisfox112.github.io/HelioTail-Community/media/demo.mp4?v=3) or follow along on one Windows PC.

A search for `desktop-screenshot` missed `desktop_screenshot` in the HelioTail tool catalog. You'll give Codex the original search code, run tests on its draft and have Gemini review the fix. Your copy stays unchanged until you approve it.

The video uses actual Agent Teams windows from a Windows run, edited for time. Codex prepared one change, all six tests passed and Gemini approved it. [Inspect the published code](assets/catalog.js).

### Before you start

- Install the [HelioTail Community MSI for Windows x64](../README.md#install-on-windows-x64). Open the app directly. You can skip Connect and the ChatGPT tunnel.
- Install Codex CLI (`codex.exe`) and sign in with ChatGPT. For Gemini, install Google Antigravity CLI (`agy.exe`) and sign in with access to a Gemini model. The demo used Codex CLI 0.179.0. To check your version in beta.17, open **Room → Edit → Check CLI** in the Codex profile. HelioTail selects the logging option automatically. The Gemini CLI option in MCP setup serves a different purpose.
- This example needs Node.js 24 and uses only built-in modules. Install Node outside the project. HelioTail looks for `%ProgramFiles%\nodejs\node.exe` by default. For a different location, set `HELIOTAIL_NODE` to the absolute path of a trusted `node.exe` before opening the app.

### Run the example

1. [Download the example ZIP](https://artemisfox112.github.io/HelioTail-Community/media/agent-teams-catalog.zip) and extract it to an empty folder. It contains the original [catalog.js](https://github.com/artemisfox112/HelioTail-Community/blob/83dd4e84de40a56e967f8111fc6aa967d059101b/docs/assets/catalog.js) and [catalog.test.cjs](assets/catalog.test.cjs). Inspect both files, then run `node --test catalog.test.cjs` in that folder. Three of the six tests should fail on the original code.
2. On the HelioTail home screen, open **Agent Teams** and select that folder. In **Clients**, check the executable paths for Codex and Gemini. Choose **Check** for each trusted client, then close the window and choose **Quick start**.
3. Pick **File… → catalog.js**. Use **Tests…** to select **catalog.test.cjs** separately. Leave JavaScript on **node:test** and set **Rounds** to **2** to allow one retry.
4. Open **Room**. Check the default team for this new project. Fox should be the **Writer** using Codex and Owl the **Reviewer** using Gemini. Paste the task below into the message field and select **Pin**. The goal stays visible above the chat.

   > Fix catalog search so desktop-screenshot finds desktop_screenshot. Treat runs of whitespace, hyphens and underscores as equivalent separators in both queries and rows. Keep case-insensitive multiword matching, profile restrictions and reset. Prefill the search input from an explicit ?q= URL parameter on load only, without adding what the user types to the URL. Keep the patch minimal and use plain JS.

5. Leave the message field empty and choose **Run with lineup** to use the pinned goal. Select the trusted client executables if prompted. Review the files, roles, test selection and token estimate before confirming. Both providers may receive the task, selected source, drafts and feedback. Calls use your accounts' quotas. Keep secrets out of the project.
6. Return to **Agent Teams**. HelioTail runs the tests on the draft. A failed check can send the work back for another attempt. Gemini reviews the proposal after the checks pass. Select **View edits**, inspect the changes and press **Apply** only if you want to save them.

**Verify the fix.** Run `node --test catalog.test.cjs` again after applying. All six tests should now pass. Only your local example changes.

[Try the published fix](https://artemisfox112.github.io/HelioTail-Community/tools/?q=desktop-screenshot). The link should find `desktop_screenshot`. Switch to the read-only profile and the result should disappear.

**If the run pauses**, check both client sign-ins and the available quotas. HelioTail needs the weekly window for Codex and both the weekly and five-hour windows for Gemini. A missing reading can pause work. The estimate and reserve cannot guarantee a spending cap. [Limits](AGENT_TEAMS.md#project-mode-and-limits) · [Resume a task](AGENT_TEAMS.md#checkpoints-and-owner-updates)

**Using a single provider?** In [Room](AGENT_TEAMS.md#agent-room), choose **Edit** and set both profiles to the same provider. HelioTail starts a separate review session. You can also name your agents, choose models and save the lineup for reuse.

<a name="russian"></a>

## Русский

**На подготовку первого задания уйдёт около пяти минут**, если вы уже установили клиенты и вошли в них. Время ответа моделей зависит от сервиса. [Посмотрите видео](https://artemisfox112.github.io/HelioTail-Community/media/demo-ru.mp4?v=3) или повторите пример на одном ПК.

В каталоге HelioTail запрос `desktop-screenshot` не находил инструмент `desktop_screenshot`. Вы поручите исправление Codex, запустите тесты на черновике и получите отзыв Gemini. До вашего подтверждения исходный файл останется прежним.

### Что понадобится

- Установите [HelioTail Community для Windows x64 из MSI](../README.ru.md#установка-на-windows-x64). Откройте приложение. Настраивать Connect и туннель ChatGPT для этого примера не нужно.
- Установите Codex CLI (`codex.exe`) и войдите через ChatGPT. Для Gemini установите Google Antigravity CLI (`agy.exe`) и войдите в аккаунт с доступом к модели Gemini. Для демо мы использовали Codex CLI 0.179.0. Для проверки клиента в beta.17 откройте профиль Codex в **Комната → Изменить → Проверить CLI**. HelioTail выберет параметры журнала автоматически. Пункт Gemini CLI в мастере относится к отдельному подключению по MCP.
- Для тестов нужен Node.js 24. Хватит встроенных модулей. Установите Node вне проекта. По умолчанию HelioTail ищет `%ProgramFiles%\nodejs\node.exe`. Если программа установлена в другом месте, до запуска HelioTail укажите в переменной `HELIOTAIL_NODE` полный путь к доверенному `node.exe`.

В ролике показаны настоящие окна Agent Teams в Windows. Время ожидания сокращено. Codex подготовил правку, все шесть тестов прошли, и Gemini её одобрил. [Посмотреть опубликованный код](assets/catalog.js).

### Запуск

1. [Скачайте ZIP с примером](https://artemisfox112.github.io/HelioTail-Community/media/agent-teams-catalog.zip) и распакуйте в пустую папку. Внутри исходный [catalog.js](https://github.com/artemisfox112/HelioTail-Community/blob/83dd4e84de40a56e967f8111fc6aa967d059101b/docs/assets/catalog.js) и [catalog.test.cjs](assets/catalog.test.cjs). Изучите оба файла, затем выполните в этой папке `node --test catalog.test.cjs`. На исходной версии три теста из шести должны завершиться с ошибкой.
2. На главном экране HelioTail откройте **Команда ИИ** и выберите эту папку. В разделе **Подключение** сверьте пути к Codex и Gemini. Нажмите **Проверить** для каждого доверенного клиента. Закройте окно и нажмите **Быстрый старт**.
3. Через **Файл…** выберите **catalog.js**, а через **Тесты…** отдельно добавьте **catalog.test.cjs**. Для JavaScript оставьте **node:test**. Укажите **2** в поле **Раунды**, чтобы у команды была вторая попытка.
4. Откройте **Комнату** и проверьте начальный состав команды. У Fox должна быть роль «Исполнитель» и клиент Codex, у Owl — роль «Ревьюер» и клиент Gemini. Вставьте в поле сообщения текст задания и нажмите **Закрепить**. Цель появится над чатом.

   > Исправь поиск в каталоге, чтобы по запросу desktop-screenshot находился desktop_screenshot. Считай любые сочетания пробелов, дефисов и подчёркиваний одним разделителем в запросе и в строках каталога. Сохрани поиск по нескольким словам без учёта регистра, фильтр по профилям и сброс. При загрузке заполни поле поиска из параметра ?q=, если он есть в ссылке. Текст, который вводит пользователь, в адрес не добавляй. Ограничься минимальными правками на чистом JavaScript.

5. Оставьте поле сообщения пустым и нажмите **Запустить составом**, чтобы использовать закреплённую цель. Если приложение запросит пути к клиентам, укажите проверенные файлы программ. До подтверждения сверьте исходники, роли, тесты и прогноз расхода токенов. Оба провайдера могут получить задание, выбранный код, черновики и замечания. Запросы расходуют квоты ваших аккаунтов. Исключите секреты из проекта.
6. Вернитесь в **Agent Teams**. HelioTail запустит тесты на черновике. При ошибке команда сможет доработать код и повторить проверку. После успешных тестов Gemini проверит правку. Нажмите **К правкам** и сравните результат с исходником. Если всё устраивает, нажмите **Применить**.

**Как проверить результат.** После применения правок снова выполните `node --test catalog.test.cjs`. Теперь должны пройти все шесть тестов. Изменится только ваша копия примера.

[Проверьте исправление на сайте](https://artemisfox112.github.io/HelioTail-Community/ru/tools/?q=desktop-screenshot). По ссылке должен найтись `desktop_screenshot`. Выберите профиль «Чтение», и результат исчезнет.

**Если задание приостановилось**, проверьте вход в оба клиента и остаток квот. Для Codex нужны данные о недельном лимите, для Gemini ещё и о пятичасовом. Если данных нет, запуск может приостановиться. Фактический расход может превысить прогноз и выйти за пределы резерва. [Лимиты](AGENT_TEAMS.md#режим-и-лимиты-проекта) · [Продолжение работы](AGENT_TEAMS.md#контрольные-точки-и-уточнения)

**Пользуетесь одним сервисом?** В [Комнате](AGENT_TEAMS.md#комната-агентов) нажмите **Изменить** и укажите один и тот же сервис в обоих профилях. HelioTail запустит проверку в отдельном сеансе. Там же можно дать агентам имена, выбрать модели и сохранить состав.
