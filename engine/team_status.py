"""Localized task progress and recovery advice, without raw client errors."""
import math
import time
import team_metrics
from team_usage import duration_label


def stage_label(code,tr):
    labels={
        "OWNER_SWITCH":tr("по вашему выбору","your choice"),
        "AMBIGUOUS_EDIT":tr("нет однозначного совпадения","no unique match"),
        "OVERLAPPING_EDIT":tr("правки пересекаются","overlapping edits"),
        "BAD_EDIT_TARGET":tr("недопустимая цель правки","invalid edit target"),
        "BAD_EDITS":tr("ошибка формата правок","invalid edits"),
        "integrating":tr("интеграция","integration"),
        "preflight":tr("подключение","connecting"),
        "connecting":tr("подключение","connecting"),
        "starting":tr("запуск","starting"),
        "asking":tr("ждём ответ","waiting"),
        "testing":tr("выполняются тесты","running tests"),
        "tests_failed":tr("доработка после тестов","revising after tests"),
        "TESTS_INCOMPLETE":tr("набор тестов пуст, пропущен или неполон","empty, skipped or incomplete suite"),
        "TEST_CONTAINER_FAILED":tr("сбой изолированного запуска","isolated run failed"),
        "BAD_TEST_RESULT":tr("ответ тестов не подтверждён","invalid test report"),
        "TEST_TIMEOUT":tr("время проверки истекло","test timeout"),
        "TESTS_CHANGED":tr("тесты изменились","test files changed"),
        "checked":tr("проверено","checked"),
        "quota":tr("проверка квоты","checking quota"),
        "PAGE_BUDGET":tr("нужно подтвердить дополнительные страницы проверки","approve additional review pages"),
        "RECOVERY_CHANGED":tr("проверьте параметры восстановления","review recovery settings"),
        "AUTO_EXPIRED":tr("время автопродолжения истекло","auto-resume expired"),
        "LOW_MEMORY":tr("мало свободной оперативной памяти","low available RAM"),
        "BAD_FALLBACK":tr("проверьте выбор агента для автозамены","check your fallback agent"),
        "EDGE_MEMORY_LOW":tr("мало памяти для Edge, освободите память и продолжите","low memory for Edge, free memory and resume"),
        "BROWSER_FAILED_LAUNCH":tr("Edge не запустился после двух попыток","Edge failed to start twice"),
        "BROWSER_FAILED_CLOSED":tr("Edge закрылся во время проверки","Edge closed during the check"),
        "MODEL_UNAVAILABLE":tr("проверьте выбранную модель и усилие","check selected model and effort"),
        "QUEUE_CHANGED":tr("проверьте файлы задания","check task inputs"),
        "NPM_CHANGED":tr("изменились пакеты npm","npm packages changed"),
        "BROWSER_FAILED":tr("сбой проверки в Edge","Edge check failed"),
        "QUOTA_BUSY":tr("резерв занят другими запросами","quota held by concurrent requests"),
        "TOKEN_BUDGET":tr("не хватает бюджета на запрос","insufficient token budget"),
        "RESERVE_REACHED":tr("достигнут резерв","reserve reached"),
        "OWNER_PAUSE":tr("по запросу","by owner"),
        "RUN_INTERRUPTED":tr("сеанс прерван","run interrupted"),
        "GEMINI_UNAVAILABLE_HERE":tr("сервис недоступен в регионе","service unavailable in region"),
        "STALE_REVISION":tr("исходный файл изменился","source changed"),
        "INVALID_SYNTAX":tr("ошибка синтаксиса","syntax error"),
        "BAD_REVIEW_TARGETS":tr("ошибка в списке файлов для доработки","invalid revision targets"),
        "BAD_RESPONSE":tr("некорректный ответ модели","invalid response"),
        "BAD_PLAN":tr("модель не вернула подходящий план","no valid plan returned"),
        "QUOTA_MISSING":tr("нет данных о квоте","quota unavailable"),
        "QUOTA_STALE":tr("данные устарели","stale quota"),
        "CLI_CLOSED":tr("клиент закрылся","client closed"),
        "CLI_TIMEOUT":tr("клиент не ответил вовремя","client timed out"),
        "CODEX_PROBE_FAILED":tr("не удалось проверить параметры Codex CLI","could not check Codex CLI options"),
        "CODEX_PROBE_TIMEOUT":tr("истекло время проверки Codex CLI","Codex CLI check timed out"),
        "CODEX_UNSUPPORTED":tr("Codex CLI не поддерживает нужные параметры запуска","Codex CLI lacks required startup options"),
        "CODEX_START_FAILED":tr("не удалось запустить Codex CLI","could not start Codex CLI"),
        "CODEX_PROTOCOL":tr("сбой подключения к Codex app-server","Codex app-server handshake failed"),
        "DESKTOP_WAITING":tr("ждём вызов из чата","waiting for a chat request"),
        "DESKTOP_WORKING":tr("задание в чате","working in chat"),
        "DESKTOP_TIMEOUT":tr("нет ответа Claude Desktop","Claude Desktop timed out"),
        "DESKTOP_REJECTED":tr("задание отклонено в Claude Desktop","Claude Desktop declined the task"),
        "DESKTOP_BUSY":tr("Claude Desktop занят","Claude Desktop is busy"),
        "DESKTOP_TOO_LARGE":tr("слишком большой запрос или ответ Claude Desktop","Claude Desktop request or reply too large"),
        "CLAUDE_LOGIN_REQUIRED":tr("нужен вход в Claude Code","Claude Code sign-in required"),
        "CLAUDE_UNSUPPORTED":tr("несовместимая версия Claude Code","incompatible Claude Code version"),
        "CLAUDE_START_FAILED":tr("не удалось запустить Claude Code","could not start Claude Code"),
        "CLAUDE_LIMIT":tr("достигнут лимит Claude","Claude usage limit reached"),
        "CLAUDE_USAGE_UNAVAILABLE":tr("нет данных о квоте Claude","Claude quota unavailable"),
        "CLAUDE_INCOMPLETE":tr("неполный ответ Claude","incomplete Claude reply"),
        "CLAUDE_BILLING":tr("нужна подписка Claude","Claude subscription required"),
        "CLAUDE_TIMEOUT":tr("Claude Code не ответил вовремя","Claude Code timed out"),
        "CLAUDE_REQUEST_FAILED":tr("ошибка запроса к Claude","Claude request failed"),
        "CLI_INSIDE_PROJECT":tr("выберите клиент вне проекта","select a client outside the project"),
        "LEASE_EXPIRED":tr("истекло время ожидания агента","agent lease expired"),
        "STAGE_LIMIT":tr("исчерпан лимит запросов","call limit reached"),
        "CHECK_CLI_PATH":tr("клиент недоступен","client unavailable"),
        "CLI_CHANGED":tr("файл клиента изменился","client binary changed"),
        "GOOGLE_ACCESS_DENIED":tr("нет доступа к Gemini","Gemini access denied"),
        "ACP_VERSION":tr("несовместимая версия протокола ACP у клиента Gemini","Gemini client uses an incompatible ACP version"),
        "SELECT_GEMINI":tr("в клиенте не выбрана модель Gemini","no Gemini model selected in the client"),
        "CHATGPT_LOGIN_REQUIRED":tr("нужен вход в ChatGPT","ChatGPT login required"),
        "MODEL_MISMATCH":tr("клиент выбрал другую модель","client chose another model"),
        "PERMISSION_DENIED":tr("клиент запросил дополнительные права","client requested more permissions"),
        "TOOLS_DENIED":tr("заблокирован вызов инструмента","tool request blocked"),
        "EDGE_UNAVAILABLE":tr("Edge недоступен","Edge unavailable"),
        "NODE_UNAVAILABLE":tr("Node.js недоступен","Node.js unavailable"),
        "NPM_UNAVAILABLE":tr("пакеты npm недоступны","npm packages unavailable"),
        "NODE_CHANGED":tr("версия Node.js изменилась","Node.js changed"),
        "BAD_DRAFT":tr("неверный формат черновика","invalid draft"),
        "BATCH_TOO_LARGE":tr("превышен размер пакета","batch too large"),
        "GEMINI_REQUEST_FAILED":tr("ошибка запроса к Gemini","Gemini request failed"),
        "GEMINI_INCOMPLETE":tr("неполный ответ Gemini","incomplete Gemini reply"),
        "CODEX_INCOMPLETE":tr("неполный ответ Codex","incomplete Codex reply"),
        "CHECK_CODEX_PROVIDER":tr("проверьте провайдера Codex","check Codex provider"),
        "CHECK_MCP_CONFIG":tr("проверьте конфигурацию MCP","check MCP configuration"),
        "STOPPED":tr("выполнение прервано","execution interrupted")}
    return labels.get(code,tr("не удалось завершить этап","could not complete the step"))


def client_label(provider):
    return "Claude Code" if provider=="Claude" else provider


def role_label(role,tr):
    return {"writer":tr("Правка","Writing"),"reviewer":tr("Ревью","Review"),
            "integrator":tr("Интеграция","Integration"),"architect":tr("План","Plan")}.get(
                role,tr("Замена","Switch"))


def transfers(job,tr):
    """Newest first. Old jobs have no timestamp or source for repair rounds."""
    events=[]
    for event in job.get("failovers",()):
        role=role_label(event["role"],tr)
        if event.get("path"):
            role+=" · "+event["path"]
        events.append((event,client_label(event["source"])+" → "+client_label(event["target"]),
                       role+" · "+stage_label(event["reason"],tr)))
    repairs=job.get("repairs",job.get("handoffs",()))
    for event in repairs if isinstance(repairs,(tuple,list)) else ():
        sources=event.get("sources",{})
        origin=", ".join(dict.fromkeys(client_label(p) for p in sources.values()))
        route=(origin+" → " if origin else "")+client_label(event["provider"])
        reason=(tr("после ревью","after review") if event["reason"]=="revise"
                else tr("после тестов","after checks"))
        events.append((event,route,tr("Усиление","Expert")+" · "+reason+" · "+", ".join(event["paths"])))
    lines=[]
    for event,route,why in sorted(reversed(events),key=lambda e:(e[0]["round"],e[0].get("at",0)),reverse=True):
        stamp=event.get("at")
        when=time.strftime("%H:%M:%S · ",time.localtime(stamp)) if stamp else ""
        lines.append(when+route+tr(" · раунд {} · "," · round {} · ").format(event["round"])+why)
    return lines


def call_limit(count,fallback,tr):
    label=tr("Базовый лимит запросов","Base call limit") if fallback else tr("Запросов до","Max calls")
    return f"{label} {count}"


def resource_lines(job,tr):
    """Last RAM sample, strongest limit and approved role changes. No prompts."""
    lines=[]
    if job.get("auto_count"):
        lines.append(tr("Автопродолжений · ","Automatic resumptions · ")+str(job["auto_count"]))
    if job.get("cli_restarts"):
        event=job["last_cli_restart"]
        lines.append(tr("Перезапусков клиента · ","Client restarts · ")+str(job["cli_restarts"])
                     +" · "+client_label(event["provider"])+" · "+stage_label(event["reason"],tr))
    memory=job.get("memory") or {}
    if memory.get("available_mib") is not None:
        line=tr("ОЗУ · свободно {} МиБ","RAM · {} MiB available").format(memory["available_mib"])
        if memory.get("min_available_mib",memory["available_mib"])<memory["available_mib"]:
            line+=tr(" · минимум {} МиБ"," · low {} MiB").format(memory["min_available_mib"])
        if memory.get("limited"):
            line+=tr(" · потоков {} из {}"," · {} of {} workers").format(memory["workers"],memory["requested"])
        elif "peak_workers" in memory:
            line+=tr(" · ранее потоков {} из {}"," · previously {} of {} workers").format(
                memory["peak_workers"],memory["peak_requested"])
        lines.append(line)
    if job.get("fallback"):
        lines.append(tr("Автозамена · ","Fallback · ")+client_label(job["fallback"]))
    guard=job.get("cpu_guard",{})
    if guard.get("active"):
        lines.append(tr("Экономный режим · высокая загрузка ЦП","Economy mode · high CPU usage"))
    lines.extend(transfers(job,tr))
    return lines


def reason(job,tr):
    """What stopped the run. Archived items must not suggest live actions."""
    state=job.get("prior_state",job["state"])
    code=job.get("stage")
    if state=="expired":
        return tr("Истёк срок проверки черновика.","The draft review window expired.")
    if state=="limit":
        if code=="tests_failed":
            return tr("Тесты не прошли. Раундов для исправления не осталось.",
                      "Checks failed and there are no repair rounds left.")
        if code=="checked":
            return tr("Ревьюер запросил правки в последнем раунде.",
                      "The reviewer requested changes in the final round.")
        return tr("Не осталось запросов для завершения задачи.","No calls remain to complete this task.")
    if state=="paused":
        return tr("Причина","Reason")+" · "+stage_label(code,tr)
    if state=="recovery":
        return tr("Внешние изменения помешали откату.","External changes prevented rollback.")
    return ""


def desktop_hint(job,tr,*,connected=None,link=""):
    turn=job.get("desktop_turn")
    if not job and connected is not None:
        return tr("MCP доступен","MCP available") if connected else tr("Нет связи с MCP","MCP offline")
    if job.get("state")=="ready":
        return tr("Готово. Проверьте правки.","Ready. Review the edits.")
    if job.get("state") in ("paused","limit","expired","recovery","applying"):
        return tr("Сеанс в чате завершён.","Chat session ended.")
    if not turn:
        if job:
            return tr("Дождитесь очереди Claude.","Wait for Claude’s turn.")
        return tr("Отправьте запрос, когда наступит очередь Claude.",
                  "Send the prompt on Claude’s turn.")
    if "reply" in turn or turn.get("rejected"):
        return tr("Ответ получен.","Reply received.")
    if turn.get("retry"):
        return tr("Готовим новый чат…","Preparing new chat…")
    left=max(0,math.ceil(turn["until"]-time.time()))
    if link=="low_memory":
        label=tr("Ждём ОЗУ","Waiting for RAM")
    elif link=="failed":
        label=tr("Сбой открытия","Open failed")
    elif connected is False:
        label=tr("Нет связи с MCP","MCP offline")
    elif turn.get("lease"):
        label=tr("Ждём ответ в чате","Waiting for reply")
    elif turn.get("followup"):
        label=tr("Ждём вызов из чата","Waiting for pickup")
    elif link=="copied":
        label=tr("Вставьте запрос","Paste the prompt")
    else:
        label=tr("Отправьте запрос","Send the prompt")
    return f"{label} · {left//60}:{left%60:02d}"


def _waiting(turn,tr,connected,link):
    if link=="low_memory":
        from team_chat import AUTO_OPEN_MIB
        return tr("Авточат ждёт свободной памяти. Для запуска Claude Desktop нужно {} МиБ. "
                  "Таймер получения задания уже идёт.",
                  "Auto-open needs {} MiB of free RAM to launch Claude Desktop. "
                  "The pickup timer is running.").format(AUTO_OPEN_MIB)
    if link=="failed":
        launch=tr("Windows не смогла открыть ссылку. Запустите Claude Desktop вручную.",
                  "Windows could not open the link. Start Claude Desktop manually.")
    elif link=="opened":
        launch=tr("Ссылка передана Windows. Claude ещё не забрал задание.",
                  "The link was sent to Windows. Claude has not picked up the task yet.")
    else:
        launch=""
    if connected is False:
        tip=tr("Ждём подключения MCP. Если Claude Desktop уже открыт, проверьте heliotail-desktop "
               "в настройках клиента. После изменения подключения перезапустите Claude Desktop.",
               "Waiting for MCP. If Claude Desktop is already open, check heliotail-desktop "
               "in the client settings. Restart Claude Desktop after changing the connection.")
    elif turn.get("followup"):
        tip=tr("Ждём следующий вызов из того же чата. Если чат остановился, скопируйте запрос и отправьте его снова.",
               "Waiting for the next call from the same chat. If it has stopped, copy and resend the prompt.")
    elif link=="copied":
        tip=tr("Вставьте запрос в чат Claude Desktop и отправьте его один раз. Разрешите team_turn, если потребуется.",
               "Paste the prompt into Claude Desktop and send it once. Allow team_turn if prompted.")
    else:
        tip=tr("Отправьте запрос один раз. Если поле пустое, нажмите «Копировать запрос» и вставьте его в чат. "
               "Разрешите team_turn, если потребуется.",
               "Send the prompt once. If the field is empty, select Copy prompt and paste it into the chat. "
               "Allow team_turn if prompted.")
    return " ".join(filter(None,(launch,tip)))


def guidance(job,tr,*,connected=None,link=""):
    if job["state"] in ("writer","reviewer") and not job.get("archived"):
        turn=job.get("desktop_turn") or {}
        if turn.get("retry") or "reply" in turn or turn.get("rejected"):
            return ""
        if job.get("stage")=="DESKTOP_WAITING":
            return _waiting(turn,tr,connected,link)
        if job.get("stage")=="DESKTOP_WORKING":
            if connected is False:
                return tr("Claude получил задание. Связь с MCP потеряна. Проверьте чат и подключение, прежде чем повторять запрос.",
                          "Claude picked up the task. MCP disconnected. Check the chat and connection before retrying.")
            return tr("Claude получил задание. Подтвердите отправку ответа, если потребуется. Если чат потерян, нажмите «Новый чат…».",
                      "Claude has the task. Approve sending the reply if prompted. If you lost the chat, select New chat…")
    text=reason(job,tr)
    if not text or job.get("archived"):
        return text
    code=job.get("stage")
    if job["state"]=="recovery":
        return text
    if job.get("auto_wait"):
        if code=="LOW_MEMORY":
            msg=tr("Продолжим автоматически, когда освободится память.","Will resume when enough RAM is available.")
        elif code=="RESERVE_REACHED":
            stamp=time.strftime("%d.%m %H:%M",time.localtime(job["auto_wait"]["at"]))
            msg=tr("Повторная проверка квоты · ","Next quota check · ")+stamp
        else:
            msg=tr("Продолжим автоматически с контрольной точки.","Will resume automatically from the checkpoint.")
        return text+"\n"+msg
    if job["state"]!="paused" or code in ("STALE_REVISION","TESTS_CHANGED","TESTS_INCOMPLETE",
                                          "QUEUE_CHANGED","NODE_CHANGED","NPM_CHANGED","STAGE_LIMIT"):
        tip=tr("Сохраните нужный текст. Проверьте файлы и тесты перед новым запуском.",
               "Copy any text you need. Check the files and tests before starting a new task.")
    elif code=="LOW_MEMORY":
        tip=tr("Задача сохранена. Освободите память и нажмите «Продолжить».",
               "Free up RAM and select Resume to continue from the checkpoint.")
        if (job.get("memory") or {}).get("cold_desktop"):
            tip=tr("Запуск Claude Desktop отложен. ","Claude Desktop launch deferred. ")+tip
    elif code=="RESERVE_REACHED":
        tip=tr("Дождитесь сброса квоты. Если время известно, оно указано ниже.",
               "Wait for the quota reset. Known reset times are listed below.")
    elif code=="QUOTA_BUSY":
        tip=tr("Дождитесь завершения параллельных запросов.","Wait for the other requests to finish.")
    elif code=="TOKEN_BUDGET":
        tip=tr("Кнопка «Продолжить» предложит увеличить лимит для этой задачи.",
               "Resume lets you raise the token cap for this task.")
    elif code in ("QUOTA_MISSING","QUOTA_STALE"):
        tip=tr("Проверьте вход в клиент. Для продолжения нужны свежие данные о квоте.",
               "Check the client login. Resuming requires up-to-date quota information.")
    elif code=="DESKTOP_TIMEOUT":
        last=(job.get("history") or [{}])[-1]
        phase=last.get("desktop_timeout")
        if phase=="pickup":
            tip=tr("Claude не забрал задание. Проверьте подключение heliotail-desktop. Нажмите «Продолжить» и отправьте новый запрос в чате.",
                   "Claude did not pick up the task. Check heliotail-desktop, select Resume and send a fresh prompt in the chat.")
        elif phase=="reply":
            tip=tr("Claude забрал задание, но ответ не поступил вовремя. Проверьте чат перед продолжением. Повторный запрос расходует лимит.",
                   "Claude picked up the task but the answer did not arrive in time. Check the chat before resuming. A retry uses quota.")
        else:
            tip=tr("Проверьте чат и подключение heliotail-desktop перед продолжением.",
                   "Check the chat and the heliotail-desktop connection before resuming.")
    elif code in ("DESKTOP_BUSY","DESKTOP_REJECTED"):
        tip=tr("Проверьте подключение heliotail-desktop и лимит в чате. Нажмите «Продолжить» и отправьте запрос ещё раз.",
               "Check heliotail-desktop and your chat limit. Select Resume and send the prompt again.")
    elif code=="DESKTOP_TOO_LARGE":
        tip=tr("Разделите задачу на части и выберите меньше файлов.",
               "Split the task into smaller steps and choose fewer files.")
    elif code=="CLAUDE_LOGIN_REQUIRED":
        tip=tr("Войдите через claude auth login. На Free выберите Claude Desktop для правок или проверки.",
               "Run claude auth login. On Free, choose Claude Desktop as writer or reviewer.")
    elif code in ("CLAUDE_UNSUPPORTED","CLAUDE_START_FAILED"):
        tip=tr("Проверьте путь к claude.exe и версию Claude Code. В профиле агента нажмите «Проверить CLI».",
               "Verify the claude.exe path and Claude Code version. Select Check CLI in the agent profile.")
    elif code=="CLAUDE_LIMIT":
        tip=tr("Проверьте лимиты в Claude Code и дождитесь обновления квоты.",
               "Check your limits in Claude Code and wait for quota to reset.")
    elif code=="CLAUDE_USAGE_UNAVAILABLE":
        tip=tr("Откройте /usage в Claude Code. Для запуска нужны данные за 5 часов и за неделю.",
               "Open /usage in Claude Code. Both five-hour and weekly quota data are required.")
    elif code=="CLAUDE_BILLING":
        tip=tr("Проверьте активную подписку и учётную запись в Claude Code.",
               "Verify the active subscription and account in Claude Code.")
    elif code in ("CLI_CLOSED","CLI_TIMEOUT","CODEX_INCOMPLETE","GEMINI_INCOMPLETE",
                  "CLAUDE_TIMEOUT","CLAUDE_INCOMPLETE","CLAUDE_REQUEST_FAILED",
                  "LEASE_EXPIRED","RUN_INTERRUPTED","GEMINI_REQUEST_FAILED","BrokenPipeError"):
        tip=tr("Проверьте клиент и связь. Запрос без ответа мог израсходовать квоту.",
               "Check the client and connection. An unanswered request may have used quota.")
    elif code=="CODEX_UNSUPPORTED":
        tip=tr("Обновите Codex CLI. В справке app-server нужны параметры --stdio и -c.",
               "Update Codex CLI. Its app-server help should list --stdio and -c.")
    elif code in ("CODEX_PROBE_FAILED","CODEX_PROBE_TIMEOUT","CODEX_START_FAILED","CODEX_PROTOCOL"):
        tip=tr("Проверьте запуск codex.exe. В профиле агента нажмите «Проверить CLI».",
               "Check that codex.exe runs. Select Check CLI in the agent profile.")
    elif code in ("CHECK_CLI_PATH","CLI_CHANGED"):
        tip=tr("Откройте Agent Teams заново и проверьте путь к клиенту.",
               "Reopen Agent Teams and verify the client path.")
    elif code in ("GOOGLE_ACCESS_DENIED","CHATGPT_LOGIN_REQUIRED","MODEL_MISMATCH","MODEL_UNAVAILABLE",
                  "CHECK_CODEX_PROVIDER","SELECT_GEMINI"):
        tip=tr("Проверьте вход в клиент и выбранную модель.","Verify the client login and selected model.")
    elif code in ("TEST_TIMEOUT","TEST_CONTAINER_FAILED","BROWSER_FAILED_CLOSED","BROWSER_FAILED_LAUNCH",
                  "EDGE_UNAVAILABLE","BROWSER_FAILED","EDGE_MEMORY_LOW","BAD_TEST_RESULT"):
        tip=tr("Проверьте среду запуска. Для продолжения потребуется повторная проверка.",
               "Check the test environment. Resuming will require a new check.")
    elif code=="OWNER_PAUSE":
        tip=tr("Продолжите с сохранённой точки, когда будете готовы.",
               "Resume from the checkpoint when ready.")
    elif code=="PAGE_BUDGET":
        tip=tr("Проверьте число дополнительных запросов перед продолжением.",
               "Check the extra call count before resuming.")
    else:
        tip=tr("Проверьте параметры задачи и последнее действие перед продолжением.",
               "Review task settings and the last action before continuing.")
    return text+"\n"+tip


def report(parent,board,ident,tr):
    import owner_report
    lang=tr("ru","en")
    def sections():
        row=next((r for r in board.rows() if r["job"]==ident),None)
        if not row:
            return [(tr("Запись недоступна","Record unavailable"),[])]
        data=row.get("metrics") or {}
        lines=team_metrics.describe(data,lang).splitlines()
        items=[]
        why=reason(row,tr)
        if why:
            items.append((tr("Состояние","Status"),[why]))
        resources=resource_lines(row,tr)
        if resources:
            items.append((tr("Память и автозамена","Memory and fallback"),resources))
        overview=[s for s in lines if not s.startswith("#")]
        people=[s for s in lines if s.startswith("#")]
        if not overview:
            overview=[tr("Нет данных о запросах к моделям.","No model call data.")]
        items.append((tr("Работа моделей","Model activity"),overview))
        if people:
            items.append((tr("Участники","Agents"),people))
        if row.get("totals"):
            runs,ran,skipped,failed,errors,ms=row["totals"]
            if runs:
                items.append((tr("Проверки за все раунды","Checks across all rounds"),[
                    tr("Прогонов {} · всего {} · пропущено {} · не прошли {} · ошибок {}",
                       "Runs {} · total {} · skipped {} · failed {} · errors {}").format(
                           runs,ran,skipped,failed,errors)+" · "+duration_label(ms,lang)]))
        if people:
            items.append((tr("Как читать отчёт","Reading the report"),[
                tr("Номер участника совпадает с номером его первого запроса. Знак ? означает неполные данные.",
                   "Each agent is numbered by its first call. A ? indicates missing data."),
                tr("Параллельное время учитывает пересечение двух и более запросов. Чат и составление плана не входят в отчёт.",
                   "Concurrent time counts periods with at least two active calls. Chat and planning are excluded.")]))
        return items
    prior=getattr(parent,"stats_window",None)
    if prior and prior.winfo_exists():
        prior.destroy()
    parent.stats_window=owner_report.show(parent,tr("Статистика задачи","Task statistics"),lang,sections)
    return parent.stats_window
