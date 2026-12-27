"""Local-only consent and proposal review for Agent Teams."""
import difflib
from datetime import datetime
import json
import os
import sys
from team_auto import Run
from team_backlog import providers as task_providers
from team_usage import member_label,checkpoint_label
import team_checkpoint as cp
import team_run_view
import team_schedule
import team_chat
import team_recovery
import team_alerts
import team_monitor
import team_connections
import team_theme
import team_presence
from team_chat import prompt as desktop_prompt
import team_status
from team_files import prepare
import team_budget as budget
import team_budget_view as resources
import team_local
import team_npm
from team_specs import TRUST_RU, TRUST_EN
from team_room_view import Room
from team_room import routes
from team_clients import CLI_NAMES, DESKTOP, DESKTOP_BIN, executable
from team_dependencies import PLUGINS
from team_usage import usage_label, checks_label, duration_label, runner_label, chat_timing_label
from team_tests import check_ready, groups, load_tests_for_job, typed
import tkinter as tk
from controls import BG,PANEL,INK,MUTED,team_geometry,ui_px,dark_frames,work_area
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
from agent_teams import Queue, digest
from team_files import assignments, read_set
from team_panel import Panel,settings_area
from team_plan_view import PlanWindow
from team_summary import progress_line

ACCENT="#6448d7"
MINT="#65e3c2"
FIELD="#161428"


def desktop_json(q,role):
    """Describe a single scoped MCP role. Never inspect or modify client settings."""
    if role not in ("reviewer","writer","desktop") or q.identity()!=q.root:
        raise ValueError("BAD_TEAM_SCOPE")
    root=q.ws.path(".")
    server=Path(__file__).resolve().parents[1]/"community.py"
    python=Path(sys.executable)
    if python.name.lower()=="pythonw.exe":  # MSI shortcut launches the GUI interpreter.
        python=python.with_name("python.exe")
    if (root.drive.startswith("\\") or root.is_relative_to(server.parent)
            or any(not p.is_absolute() or p.drive.startswith("\\") or not p.is_file()
                   or p.resolve()!=p or p.is_relative_to(root) for p in (server,python))):
        raise ValueError("BAD_TEAM_SCOPE")
    entry=dict(command=str(python),args=["-I","-B","-X","utf8",str(server),
                                        "--root",str(root),"--team-role",role])
    return json.dumps({"mcpServers":{"heliotail-"+role:entry}},indent=2,ensure_ascii=False)


def configure_desktop(parent,q,tr,disconnect=False):
    """Read the client config only on click. Confirm both the operation and project."""
    import clients
    try:
        path=clients.locations()["claude"]
        entry=json.loads(desktop_json(q,"desktop"))["mcpServers"]["heliotail-desktop"]
        change=clients.plan_desktop(path,entry,disconnect=disconnect)
        if disconnect and change.conflict:
            raise ValueError("WRONG_PROJECT")
        if change.old==change.new:
            text=(tr("Этот проект уже отключён.","This project is already disconnected.") if disconnect else
                  tr("Проект уже подключён. После изменения настроек перезапустите Claude Desktop.",
                     "This project is connected. Restart Claude Desktop after changing its settings."))
            messagebox.showinfo(DESKTOP,text,parent=parent)
            return
        if disconnect:
            question=tr("Удалить подключение heliotail-desktop для этого проекта?",
                        "Remove the heliotail-desktop connection for this project?")
        elif change.conflict:
            question=tr("Заменить существующую запись heliotail-desktop? Прежнее подключение перестанет работать.",
                        "Replace the existing heliotail-desktop entry? Its previous connection will stop working.")
        else:
            question=tr("Добавить в Claude Desktop сервер heliotail-desktop для этого проекта?",
                        "Add the heliotail-desktop server to Claude Desktop for this project?")
        if not disconnect:
            question+="\n"+tr("Через team_turn клиент сможет получить задания и выбранный код при запуске с Claude Desktop.",
                                "The client can receive assigned tasks and selected code via team_turn when you run with Claude Desktop.")
        question+="\n\n"+str(q.ws.path("."))+"\n"+str(path)
        if not messagebox.askyesno(DESKTOP,question,parent=parent,default="no"):
            return
        change.apply(replace=change.conflict)
    except (OSError,ValueError,KeyError,RecursionError):
        messagebox.showerror(DESKTOP,tr("Проверьте проект и запись heliotail-desktop в настройках Claude. Если файл изменился, повторите действие.",
                                       "Check the project and heliotail-desktop entry in Claude settings. Retry if the file changed."),parent=parent)
        return
    messagebox.showinfo(DESKTOP,tr("Настройки сохранены. Полностью закройте и снова откройте Claude Desktop.",
                                  "Settings saved. Fully quit and reopen Claude Desktop."),parent=parent)


def desktop_dialog(win,q,tr,hybrid=False):
    """Preview a role before the owner explicitly copies the configuration."""
    def config(role):
        if role=="prompt":
            return desktop_prompt(tr)
        try:
            return desktop_json(q,role)
        except (OSError,ValueError):
            raise ValueError(tr("Проверьте установку HelioTail и выберите отдельную локальную папку проекта.",
                                "Check the HelioTail installation and select a separate local project folder.")) from None
    default="desktop" if hybrid else "reviewer"
    initial=config(default)
    dlg=tk.Toplevel(win,bg=BG)
    dlg.title("Claude Desktop · MCP")
    dlg.transient(win)
    team_geometry(dlg,590,500)
    dlg.grab_set()
    dlg.bind("<Escape>",lambda event:dlg.destroy())
    pad=tk.Frame(dlg,bg=BG)
    pad.pack(fill="both",expand=True,padx=16,pady=12)
    head=tk.Frame(pad,bg=BG)
    head.pack(fill="x")
    role=tk.StringVar(dlg,default)
    tk.Label(head,bg=BG,fg=INK,font=("Segoe UI",11,"bold"),
             text=DESKTOP if hybrid else tr("Роль Claude","Claude role")).pack(side="left",padx=(0,12))
    tabs=(("desktop",tr("Настройка","Setup")),("prompt",tr("Запрос","Prompt"))) if hybrid else (
        ("reviewer",tr("Проверка","Reviewer")),("writer",tr("Исполнитель","Writer")))
    for key,name in tabs:
        tk.Radiobutton(head,bg=BG,fg=INK,selectcolor=PANEL,activebackground=BG,
                       activeforeground=INK,text=name,value=key,variable=role,
                       command=lambda:render()).pack(side="left",padx=4)
    actions=tk.Frame(pad,bg=BG)
    actions.pack(side="bottom",fill="x",pady=(10,0))
    copied=tr("Скопировано","Copied")
    label=tr("Копировать JSON","Copy JSON")
    def copy():
        try:
            text=config(role.get())
            dlg.clipboard_clear()
            dlg.clipboard_append(text)
            button.configure(text=copied)
        except (ValueError,tk.TclError):
            messagebox.showerror("HelioTail",tr("Не удалось скопировать. Проверьте проект и буфер обмена.",
                                               "Copy failed. Check the project and clipboard."),parent=dlg)
    if hybrid:
        for remove,caption in ((False,tr("Подключить","Connect")),(True,tr("Отключить","Disconnect"))):
            tk.Button(actions,text=caption,command=lambda d=remove:configure_desktop(dlg,q,tr,d),
                      bg=PANEL if remove else "#146c60",fg=INK,padx=8,pady=6,relief="flat").pack(side="left",padx=(0,6))
    button=tk.Button(actions,text=label,command=copy,bg=ACCENT,fg=INK,padx=14,pady=6,relief="flat")
    button.pack(side="left")
    tk.Button(actions,text=tr("Закрыть","Close"),command=dlg.destroy,bg=PANEL,fg=INK,
              padx=12,pady=6,relief="flat").pack(side="right")
    def note(ru,en):
        w=tk.Label(pad,bg=BG,fg=MUTED,justify="left",anchor="w",wraplength=ui_px(dlg,540),text=tr(ru,en))
        w.pack(fill="x",pady=6)
        w.bind("<Configure>",lambda e:w.configure(wraplength=max(1,e.width-6)))
    if hybrid:
        note("Нажмите «Подключить» и перезапустите Claude Desktop. Для ручной настройки добавьте heliotail-desktop в mcpServers файла claude_desktop_config.json, сохранив другие серверы.",
             "Click Connect and restart Claude Desktop. For manual setup, add heliotail-desktop to mcpServers in claude_desktop_config.json, keeping other servers.")
        note("«Авточат» откроет запрос в начале этапа Claude. Проверьте и отправьте его. Разрешите team_turn, если чат попросит. HelioTail не видит остаток квоты Free.",
             "Auto-open prepares the chat on Claude’s turn. Review and send the prompt. Allow team_turn if asked. HelioTail cannot see the remaining Free quota.")
    else:
        note("В ручном режиме Claude получает выбранный файл целиком. Сервер открывает только delegate_task. Правки применяете вы.",
             "In manual mode Claude receives the entire selected file. This server only exposes delegate_task. You apply the edits.")
        note("Добавьте запись в mcpServers файла claude_desktop_config.json, сохранив другие серверы. Перезапустите Claude Desktop. Когда наступит очередь Claude, попросите вызвать delegate_task с action=claim.",
             "Add the entry to mcpServers in claude_desktop_config.json, keeping other servers. Restart Claude Desktop. On Claude’s turn, ask it to call delegate_task with action=claim.")
    preview=tk.Text(pad,bg=FIELD,fg=INK,font=("Consolas",10),height=3,width=1,wrap="char",
                    bd=0,padx=8,pady=6,relief="flat")
    bar=ttk.Scrollbar(pad,command=preview.yview)
    preview.configure(yscrollcommand=bar.set)
    bar.pack(side="right",fill="y")
    preview.pack(fill="both",expand=True)
    def render(text=None):
        try:
            text=text or config(role.get())
        except ValueError as exc:
            messagebox.showerror("HelioTail",str(exc),parent=dlg)
            dlg.destroy()
            return
        preview.configure(state="normal",wrap="word" if role.get()=="prompt" else "char")
        preview.delete("1.0","end")
        preview.insert("1.0",text)
        preview.configure(state="disabled")
        preview.yview_moveto(0)
        button.configure(text=tr("Копировать запрос","Copy prompt") if role.get()=="prompt" else label)
    render(initial)
    return dlg


def diff_text(name,original,draft,first,changes):
    """Mark just the spans from difflib. Agent comments never count as edits."""
    lines=list(difflib.unified_diff([repr(x) for x in original.splitlines(True)],
                                    [repr(x) for x in draft.splitlines(True)],
                                    fromfile=name,tofile="draft",lineterm=""))
    tags={"+":"add","-":"remove","@":"chunk"}
    for row,line in enumerate(lines[2:],first+2):
        tag=tags.get(line[:1])
        if tag:
            if changes and changes[-1][0]==tag and changes[-1][2]==row:
                changes[-1][2]+=1
            else:
                changes.append([tag,row,row+1])
    return "\n".join(lines)+"\n"


def show(parent, ws, lang):
    def tr(ru, en):
        return ru if lang=="ru" else en

    if not ws:
        messagebox.showinfo("HelioTail",tr("Выберите проект","Select a project"),parent=parent)
        return
    try:
        q=Queue(ws)
    except ValueError as exc:
        messagebox.showerror("HelioTail",str(exc),parent=parent)
        return
    dark_frames(parent._root())
    win=tk.Toplevel(parent)
    win.title("HelioTail · Agent Teams")
    theme=win.team_theme=team_theme.Theme(win)
    alerts=team_alerts.Notifier(win,tr)
    alerts_enabled=tk.BooleanVar(master=win,value=True)
    team_geometry(win,920,710)
    screen_w,screen_h=work_area(win)
    win.minsize(min(ui_px(win,760),screen_w-30),min(ui_px(win,500),screen_h-60))
    win.configure(bg=BG)
    pad=tk.Frame(win,bg=BG)
    pad.pack(fill="both",expand=True,padx=14,pady=10)
    def button(row,caption,fn,color="#353050"):
        w=tk.Button(row,text=caption,command=lambda:safe(fn),fg=INK,bg=color,
                    padx=9,pady=5,relief="flat",cursor="hand2")
        w.pack(side="left",padx=3)
        return w
    def safe(fn):
        try:
            fn()
        except Exception as exc:
            message={
                "STALE_LEASE":tr("Этап уже изменился. Проверьте текущее задание.",
                                 "This turn has changed. Check the current task."),
                "TOKEN_BUDGET":tr("На повторный запрос не хватает бюджета. Текущий чат остаётся активным.",
                                  "Not enough tokens for another request. The current chat remains active."),
                "QUEUE_FULL":tr("Очередь заполнена. Освободите одно место.","Queue full. Free a slot first."),
                "BAD_FALLBACK":team_status.stage_label("BAD_FALLBACK",tr),
                "BAD_LOCAL_OPERATION":tr("Не удалось однозначно выполнить локальную команду. Проверьте аргументы и файлы.",
                                         "Local operation was ambiguous or invalid. Check arguments and selected files."),
                "LOCAL_CONFLICT":tr("Для локальной команды выберите файлы вручную и запустите без состава.",
                                    "For a local command, pick files manually and start without a lineup."),
                "PART_LIMIT":tr("Выбрано больше 128 частей. Уменьшите набор файлов.",
                                "Over 128 parts selected. Choose fewer files."),
                "FILE_LIMIT":tr("До 480 000 байт на исходник и 1 200 000 байт на весь набор.",
                                "Source limit is 480,000 bytes per file and 1,200,000 bytes in total.")
            }.get(str(exc),str(exc))
            messagebox.showerror("HelioTail",message,parent=win)
    header=tk.Frame(pad,bg=BG)
    header.pack(fill="x",pady=(0,8))
    nav=tk.Frame(header,bg=BG)
    nav.pack(side="right")
    tk.Label(header,text="Agent Teams",bg=BG,fg=INK,font=("Segoe UI",15,"bold")).pack(side="left")
    path=tk.Entry(header,width=1,fg=MUTED,readonlybackground=BG,relief="flat",bd=0,font=("Segoe UI",9))
    path.insert(0,str(ws.root))
    path.configure(state="readonly")
    path.pack(side="left",fill="x",expand=True,padx=12)
    path.bind("<Configure>",lambda _:path.xview_moveto(1))

    editor=tk.Frame(pad,bg=BG)
    editor.pack(fill="x",pady=(0,8))
    title=tk.Frame(editor,bg=BG)
    title.pack(fill="x",pady=(0,4))
    tk.Label(title,text=tr("Задание","Task"),bg=BG,fg=INK,font=("Segoe UI",10,"bold")).pack(side="left")
    tk.Label(title,text=tr("Что нужно изменить и как проверить результат?",
                           "What should change and how can we verify it?"),
             bg=BG,fg=MUTED).pack(side="left",padx=10)
    counter=tk.Label(title,bg=BG,fg=MUTED)
    counter.pack(side="right")
    goal=tk.Text(editor,height=3,width=1,font=("Segoe UI",10),wrap="word",undo=True,
                 bg=FIELD,fg=INK,insertbackground=INK,padx=10,pady=6,relief="flat",bd=0,
                 highlightthickness=1,highlightbackground="#433956",highlightcolor="#bca7ff")
    goal_bar=ttk.Scrollbar(editor,command=goal.yview)
    goal.configure(yscrollcommand=goal_bar.set)
    goal_bar.pack(side="right",fill="y")
    goal.pack(fill="x",expand=True)
    def update_count(*_):
        used=len(goal.get("1.0","end-1c").strip())
        counter.configure(text=f"{used:,} / 2 000".replace(","," "),fg="#ffac9e" if used>2000 else MUTED)
        goal.edit_modified(False)
    goal.bind("<<Modified>>",update_count)
    update_count()

    actions=tk.Frame(pad,bg=BG)
    actions.pack(side="bottom",fill="x",pady=(8,0))
    def available():
        # Leave space for the result, even if a small display needs a scrollable setup.
        used=header.winfo_reqheight()+editor.winfo_reqheight()+actions.winfo_reqheight()+24
        return pad.winfo_height()-used-ui_px(win,136)
    card=settings_area(pad,available)
    mode=tk.Frame(card,bg=PANEL)
    mode.pack(fill="x",pady=3)
    automatic=tk.BooleanVar(value=False)
    reserve=tk.IntVar(value=10)
    toggle=tk.Checkbutton(mode,variable=automatic,bg=PANEL,fg=INK,selectcolor="#353050",
                          text=tr("Автоматически","Automatic"),
                          activebackground="#211e36",activeforeground="white")
    toggle.pack(side="left")
    quota=tk.Frame(mode,bg=PANEL)
    tk.Label(quota,text=tr("Резерв квоты, %","Quota reserve, %"),bg=PANEL,fg=MUTED).pack(side="left",padx=6)
    quota_spin=tk.Spinbox(quota,from_=1,to=99,textvariable=reserve,width=4,state="disabled")
    quota_spin.pack(side="left")
    manual=tk.Frame(mode,bg=PANEL)
    manual.pack(side="left")
    limit=tk.IntVar(value=4)
    tk.Label(manual,text=tr("Лимит этапов","Stage limit"),bg=PANEL,fg=MUTED).pack(side="left",padx=6)
    spin=tk.Spinbox(manual,from_=2,to=6,textvariable=limit,width=3)
    spin.pack(side="left")
    desktop=button(manual,"Claude Desktop…",lambda:desktop_dialog(win,q,tr))
    prefs=budget.profile(q)
    notices=tk.Frame(card,bg=PANEL)
    notices.pack(fill="x",pady=(0,3))
    backup_row=tk.Frame(notices,bg=PANEL)
    tk.Label(backup_row,text=tr("Автозамена","Fallback"),bg=PANEL,fg=MUTED).pack(side="left",padx=(0,5))
    backup_keys=(None,*CLI_NAMES)
    backup=ttk.Combobox(backup_row,state="readonly",width=13,
                        values=(tr("Выкл.","Off"),*(team_status.client_label(p) for p in CLI_NAMES)))
    backup.current(0)
    backup.pack(side="left")
    selected_backup=None
    auto_resume=tk.BooleanVar(master=win,value=False)
    resume_toggle=tk.Checkbutton(backup_row,text=tr("Автопродолжение","Auto-resume"),variable=auto_resume,
               bg=PANEL,fg=INK,selectcolor=FIELD,activebackground=PANEL,activeforeground=INK,
               command=lambda:explain())
    resume_toggle.pack(side="left",padx=(8,0))
    def choose_backup(_):
        nonlocal selected_backup
        if not view and backup.current()>=0:
            selected_backup=backup_keys[backup.current()]
            refresh()
    backup.bind("<<ComboboxSelected>>",choose_backup)
    hint=tk.Label(notices,bg=PANEL,fg=MUTED,anchor="w",justify="left",width=1,wraplength=ui_px(win,600))
    hint.pack(side="left",fill="x",expand=True)
    def explain(*_):
        if automatic.get() and auto_resume.get():
            hint.configure(text=tr("До 24 ч · после паузы или перезапуска HelioTail",
                                   "Up to 24 h · after a wait or HelioTail restart"))
        elif automatic.get() and selected_backup:
            hint.configure(text=tr("При сбое резервный агент получит файлы и контекст.",
                                   "The fallback can receive the files and task context."))
        elif automatic.get():
            hint.configure(text=tr("Опишите задачу и нажмите «Составить план…» или выберите до 48 файлов вручную.",
                                   "Describe your task and choose Plan… or pick up to 48 files manually."))
        else:
            hint.configure(text=tr("Вручную через MCP · роли writer и reviewer. Для CLI нажмите «Быстрый старт».",
                                   "Manual MCP · writer and reviewer roles. Choose Quick start for CLI agents."))
        quota_spin.configure(state="normal" if automatic.get() else "disabled")
    automatic.trace_add("write",explain)
    explain()
    binaries={}
    pending_clients={}
    running=[]
    panel=Panel(card,ws,tr,button,automatic,mode)
    desktop_row=tk.Frame(card,bg=PANEL)
    setup=button(desktop_row,"Claude Desktop · MCP…",lambda:desktop_dialog(win,q,tr,True))
    launch=team_chat.ChatLaunch(q)
    recovery=team_recovery.Supervisor(q)
    auto_chat=tk.BooleanVar(master=win,value=False)
    open_text=tr("Открыть чат","Open chat")
    retry_text=tr("Новый чат…","New chat…")
    def open_prompt():
        job=q.snapshot()
        if job.get("desktop_turn")!=view.get("desktop_turn"):
            refresh()
            return
        if team_chat.working(job):
            import team_desktop
            question=tr("Отправить текущий этап в новый чат? HelioTail сохранит готовые правки "
                        "и перестанет принимать ответы из прежнего чата.",
                        "Send this turn to a new chat? HelioTail will keep completed edits "
                        "and stop accepting replies from the previous chat.")
            cost=tr("Повторный запрос расходует лимит Claude.",
                    "The extra request counts toward your Claude limit.")
            if team_run_view.confirm_text(win,question,tr("Повторить этап?","Retry this turn?"),
                                          tr("Новый чат","New chat"),tr,notice=cost):
                epoch=team_desktop.retry_chat(q,job)
                launch.request_retry(job,epoch)
        else:
            launch.launch(job,tr)
        refresh()
    chat_button=button(desktop_row,open_text,open_prompt,ACCENT)
    chat_button.configure(state="disabled")
    copy_text=tr("Копировать запрос","Copy prompt")
    def copy_prompt():
        if team_chat.waiting(view) and not launch.copied(view):
            refresh()
            return
        win.clipboard_clear()
        win.clipboard_append(desktop_prompt(tr))
        quick_copy.configure(text=tr("Скопировано","Copied"))
        win.after(1800,lambda:quick_copy.configure(text=copy_text))
    quick_copy=button(desktop_row,copy_text,copy_prompt,"#304d6c")
    open_toggle=tk.Checkbutton(desktop_row,text=tr("Авточат","Auto-open"),variable=auto_chat,
                fg=INK,bg=PANEL,selectcolor=FIELD,activebackground=PANEL,activeforeground=INK)
    desktop_hint=tk.Label(desktop_row,bg=PANEL,fg=MINT,anchor="w",justify="left",
                          text=team_status.desktop_hint({},tr))
    def chat_status(j):
        queued=schedule.session.current if schedule.session else None
        owned=any(run and run.key and run.key==j.get("runner") for run in (*running,queued,recovery.current))
        launch.track(j,owned,auto_chat.get(),tr)
        working=team_chat.working(j)
        chat_button.configure(text=retry_text if working else open_text,
                              state="normal" if working or launch.can_open(j) else "disabled",
                              bg="#304d6c" if working else ACCENT)
        connected=team_presence.connected(q)
        link=launch.prompt_status(j)
        notice=team_status.desktop_hint(j,tr,connected=connected,link=link)
        healthy=connected and link not in ("failed","low_memory")
        desktop_hint.configure(text=notice,fg=MINT if healthy else "#ffce88")
        return connected,link
    buttons=(setup,chat_button,quick_copy,open_toggle)
    def show_desktop(*_):
        if automatic.get() and DESKTOP in (panel.writer.get(),panel.reviewer.get()):
            if not desktop_row.winfo_manager():
                desktop_row.pack(after=notices,fill="x",pady=2)
                for widget in buttons:
                    widget.pack(side="left",padx=3)
                desktop_hint.pack(side="left",fill="x",expand=True,padx=5)
                if not panel.locked:
                    chat_status({})
        else:
            for widget in (*buttons,desktop_hint,desktop_row):
                widget.pack_forget()
    for switch in (automatic,panel.writer,panel.reviewer):
        switch.trace_add("write",show_desktop)
    show_desktop()
    test_hashes={}
    test_row=tk.Frame(card,bg=PANEL)
    test_choices=tk.Frame(test_row,bg=PANEL)
    test_choices.pack(fill="x")
    test_details=tk.Frame(test_row,bg=PANEL)
    test_details.pack(fill="x")
    js_names={"node:test":"node:test","jest":"Jest","vitest":"Vitest","playwright":"Playwright"}
    plugin_flags={name:tk.BooleanVar(value=False) for name in PLUGINS}
    def selected_plugins():
        if python_runner.get()!="pytest" or not any(p.endswith(".py") for p in test_hashes):
            return []
        return [name for name,flag in plugin_flags.items() if flag.get()]
    def selected_runners():
        runners=groups(test_hashes,python_runner.get(),js_runner.get().lower(),selected_plugins(),panel.paths)
        return runner_label(dict(backends=list(runners),plugins=selected_plugins()))
    def select_tests():
        selected=filedialog.askopenfilenames(parent=win,title=tr("Тесты проекта","Project tests"),
                                              initialdir=ws.root,filetypes=[
                                                  ("Python + JavaScript + TypeScript + Playwright","*.py *.js *.mjs *.cjs *.ts *.tsx *.jsx *.pw.json"),
                                                  ("TypeScript + React","*.ts *.tsx *.jsx"),("Playwright","*.pw.json"),
                                                  ("Python","*.py"),("JavaScript","*.js *.mjs *.cjs")])
        if not selected:
            return
        names=[Path(f).relative_to(ws.root).as_posix() for f in selected]
        try:
            _,hashes=load_tests_for_job(ws,panel.paths,names)
        except (ValueError,OSError) as exc:
            if str(exc)=="BAD_BROWSER_TEST":
                raise ValueError(tr("Проверьте entry и steps в .pw.json. Сначала выберите HTML или компонент React.",
                                    "Check entry and steps in .pw.json. Select the HTML or React component first.")) from exc
            raise ValueError(tr("Выберите до 12 файлов тестов отдельно от файлов для правок.",
                                "Choose up to 12 test files separate from the files to edit.")) from exc
        test_hashes.clear()
        test_hashes.update(hashes)
        if panel.rounds.get()=="1":
            panel.rounds.set("2")
        refresh()
    def clear_tests():
        test_hashes.clear()
        js_runner.set("node:test")
        refresh()
    test_buttons=tk.Frame(test_choices,bg=PANEL)
    test_buttons.pack(side="left")
    pick_tests=button(test_buttons,tr("Тесты…","Tests…"),select_tests)
    reset_tests=button(test_buttons,tr("Снять","Clear tests"),clear_tests)
    def runner_box(title,values):
        tk.Label(test_choices,text=title,bg=PANEL,fg=MUTED).pack(side="left",padx=(8,4))
        box=ttk.Combobox(test_choices,values=values,state="readonly",width=11 if title=="JavaScript" else 9)
        box.current(0)
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>",lambda _:refresh())
        return box
    python_runner=runner_box("Python",("unittest","pytest"))
    js_runner=runner_box("JavaScript",tuple(js_names.values()))
    npm_flag=tk.BooleanVar(value=False)
    npm_toggle=tk.Checkbutton(test_details,text=tr("Пакеты npm","npm packages"),variable=npm_flag,
                              bg=PANEL,fg=INK,selectcolor="#353050",disabledforeground="#908aa8",
                              activebackground="#211e36",activeforeground="white")
    npm_toggle.pack(side="left")
    plugin_boxes={}
    for name in reversed(PLUGINS):
        box=tk.Checkbutton(test_details,text=name,variable=plugin_flags[name],command=lambda:refresh(),
                           bg=PANEL,fg=INK,selectcolor="#353050",disabledforeground="#908aa8",
                           activebackground="#211e36",activeforeground="white")
        box.pack(side="right",padx=3)
        plugin_boxes[name]=box
    test_note=tk.Label(test_details,bg=PANEL,fg=MUTED,anchor="w",justify="left")
    test_note.pack(side="left",padx=3,fill="x",expand=True)
    activity=tk.Frame(pad,bg=BG)
    activity.pack(fill="x",pady=(7,5))
    status=tk.Label(activity,bg=BG,fg=MINT,anchor="w",font=("Segoe UI",10,"bold"),justify="left")
    status.pack(side="left",fill="x",expand=True)
    def wrap(event):
        length=max(1,event.width-5)
        if str(event.widget.cget("wraplength"))!=str(length):
            event.widget.configure(wraplength=length)
    for caption in (hint,test_note,status,desktop_hint):
        caption.bind("<Configure>",wrap)
    review=tk.Frame(pad,bg=FIELD)
    review.pack(fill="both",expand=True)
    preview=tk.Text(review,bg=FIELD,fg=INK,font=("Consolas",10),wrap="word",state="disabled",
                    relief="flat",padx=10,pady=8,width=1,height=3)
    preview_bar=ttk.Scrollbar(review,command=preview.yview)
    preview.configure(yscrollcommand=preview_bar.set)
    preview_bar.pack(side="right",fill="y")
    preview.pack(fill="both",expand=True)
    preview.tag_configure("add",foreground="#90efd2",background="#143232")
    preview.tag_configure("remove",foreground="#ffb5ad",background="#3a2032")
    preview.tag_configure("chunk",foreground="#c0aaff")
    preview.tag_configure("empty",foreground=MUTED,font=("Segoe UI",10))
    def jump():
        preview.yview("first_change")
    jump_button=button(activity,tr("К правкам","View edits"),jump)
    jump_button.pack_forget()
    view={}
    source_cache={}
    def binary(provider,owner):
        if provider in pending_clients:
            # Never fall back to PATH, an environment variable or an old approval
            # while the user is choosing a different client for this session.
            if owner.grab_current() is None:
                dialog=open_clients()
                if not dialog.checking:
                    dialog.select(provider)
                    dialog.action.focus_set()
                    return None
            name=team_status.client_label(provider)
            messagebox.showwarning("HelioTail",tr(
                f"В разделе «Подключение» проверьте файл {name} или отмените выбор.",
                f"Open Clients to check the selected {name} file or clear the selection."),parent=owner)
            return None
        if provider==DESKTOP:
            binaries[provider]=DESKTOP_BIN
        elif provider not in binaries:
            var,exe=CLI_NAMES[provider]
            file=os.environ.get(var)
            if provider=="Claude" and not file:
                from team_claude import installed
                file=installed(ws.root)
            if not file:
                # A PATH hit is a suggestion, never an authorization to run it.
                paths=team_connections.client_candidates(ws.root,provider)
                initial=dict(initialdir=Path(paths[0]).parent,initialfile=exe) if paths else {}
                file=filedialog.askopenfilename(parent=owner,title=team_status.client_label(provider),
                                                filetypes=[(team_status.client_label(provider),exe)],**initial)
            if not file:
                return None
            if provider in pending_clients:
                return None
            if Path(file).resolve().is_relative_to(ws.root):
                raise ValueError("CLI_INSIDE_PROJECT")
            binaries[provider]=executable(file,provider)
            dialog=getattr(win,"clients",None)
            if dialog and dialog.window.winfo_exists() and dialog.provider==provider:
                dialog.scan()
        return binaries[provider]

    def bounded(var,lo,hi,label):
        try:
            n=var.get()
        except tk.TclError:
            n=None
        if n is None or not lo<=n<=hi:
            raise ValueError(f"{label} · {lo}–{hi}")
        return n

    def reserve_pct():
        return bounded(reserve,1,99,tr("Резерв квоты, %","Quota reserve, %"))

    def plan():
        request=goal.get("1.0","end").strip()
        if not request or len(request)>2000:
            raise ValueError(tr("Опишите задачу в пределах 2 000 символов.","Enter a task of up to 2,000 characters."))
        def accept(paths,owners,tasks,revisions,receipt):
            if panel.locked or q.snapshot():
                raise ValueError("BUSY")
            panel.set_paths(paths)
            panel.overrides=owners
            panel.planned=dict(goal=request,instructions=tasks,revisions=revisions,planning=receipt)
            panel.describe()
            refresh()
        if team_local.parse(request):
            raise ValueError("LOCAL_CONFLICT")
        floor=budget.floor(prefs,panel.reviewer.get(),reserve_pct())
        planner_window=PlanWindow(win,ws,tr,lang,request,panel.settings(),floor,binary,accept,test_hashes)
        planner_window.queue=q
        panel.dialog=planner_window.window

    def open_room():
        if getattr(win,"room",None) and win.room.window.winfo_exists():
            win.room.window.lift()
            return
        if not q.snapshot():
            automatic.set(True)
        def selection():
            return (tr("Файлы из Agent Teams","Agent Teams files")+f" · {len(panel.paths)}"
                    +tr(" · тесты "," · tests ")+str(len(test_hashes))
                    +"\n"+tr("Пустое поле берёт задачу из Agent Teams.","Leave blank to use the Agent Teams task."))
        win.room=Room(win,q,tr,binary,reserve,submit,selection,has_files=lambda:bool(panel.paths))

    def open_clients():
        clients=getattr(win,"clients",None)
        if clients and clients.window.winfo_exists():
            clients.window.deiconify()
            clients.window.lift()
            return clients
        win.clients=team_connections.Clients(win,q,tr,binaries,
                                    lambda owner:safe(lambda:desktop_dialog(owner,q,tr,True)),
                                    pending=pending_clients)
        return win.clients

    button(nav,tr("Подключение","Clients"),open_clients)

    button(nav,tr("Комната","Room"),open_room,ACCENT)
    monitor=win.monitor=team_monitor.Monitor(win,q,tr,alerts,alerts_enabled)
    button(nav,tr("Монитор","Monitor"),monitor.open)

    def resource_changed(values):
        prefs.update(values)
        resource_button.configure(text=resources.labels(tr)[prefs["mode"]]+"…")
        refresh()
    resource_button=button(mode,resources.labels(tr)[prefs["mode"]]+"…",
                           lambda:resources.settings(win,q,tr,resource_changed),"#304d6c")
    resource_button.pack_forget()

    with q.transaction(room=True) as saved:
        expert=saved.get("stronger")

    def expert_changed(target):
        nonlocal expert
        expert=target
        if target and panel.rounds.get()=="1":
            panel.rounds.set("2")
        refresh()

    expert_button=button(mode,tr("Усиление…","Expert…"),
                         lambda:team_schedule.configure(win,q,tr,expert_changed),"#304d6c")

    def submit(lineup=None,task="",*,enqueue=None):
        nonlocal selected_backup
        if enqueue is not None:
            if q.snapshot():
                raise ValueError("CLEAR_PREVIOUS_JOB")
            automatic.set(True)
        if lineup:
            if q.snapshot():
                raise ValueError("CLEAR_PREVIOUS_JOB")
            automatic.set(True)
        use_auto=automatic.get()
        percent=reserve_pct() if use_auto else None
        paths=panel.paths.copy()
        request=task or goal.get("1.0","end").strip()
        if not paths or not request:
            raise ValueError(tr("Выберите файл и введите задание.","Select a file and enter the task."))
        if len(request)>2000:
            raise ValueError(tr("Сократите задание до 2 000 символов.","Shorten the task to 2,000 characters."))
        if use_auto:
            options=panel.settings()
            if lineup:
                crew=routes(lineup,paths)
                options.update(lineup=lineup,writer=crew["writers"][paths[0]]["provider"],
                               overrides={p:m["provider"] for p,m in crew["writers"].items()},
                               reviewer=crew["reviewer"]["provider"])
            originals=read_set(ws,paths)
            revisions={k:digest(v.encode()) for k,v in originals.items()}
            planned=panel.planned
            if planned:
                if planned["goal"]!=request or planned["revisions"]!=revisions:
                    raise ValueError(tr("Изменилась задача или исходники. Составьте план заново либо очистите выбор.",
                                        "The task or sources changed. Plan again or clear the selection."))
                options.update(instructions=planned["instructions"],planning=planned["planning"])
            options.update(expected_revisions=revisions)
            if test_hashes:
                try:
                    load_tests_for_job(ws,paths,list(test_hashes),test_hashes)
                except (ValueError,OSError) as exc:
                    raise ValueError(tr("Тесты изменились, недоступны или включены в правки. Выберите их заново.",
                                        "Tests changed, are unavailable or selected for editing. Choose them again.")) from exc
                options.update(tests=list(test_hashes),test_revisions=test_hashes.copy(),
                               python_runner=python_runner.get(),js_runner=js_runner.get().lower(),
                               plugins=selected_plugins())
            if npm_flag.get():
                try:
                    options["npm"]=team_npm.snapshot(ws.root)[0]
                except ValueError as exc:
                    raise ValueError(tr("Проверьте package.json, package-lock.json и установленные пакеты npm.",
                                        "Check package.json, package-lock.json and installed npm packages.")) from exc
            local=team_local.parse(request)
            if local:
                if planned or lineup:
                    raise ValueError("LOCAL_CONFLICT")
                team_local.transform(request,originals)
                options["rounds"]=1
            options["resources"]=prefs.copy()
            routing=budget.select(originals,request,options,prefs)
            estimate=budget.forecast(q,originals,request,routing,options["rounds"])
            if not local and expert and options["rounds"]>1:
                options["stronger"]=expert
            if not local and auto_resume.get():
                options["auto_resume"]=True
            if not local and selected_backup:
                options["fallback"]=selected_backup
            required=task_providers(dict(routing,local=bool(local),stronger=options.get("stronger"),
                                         fallback=options.get("fallback")))
            if enqueue is not None:
                prepared=prepare(q,paths,request,reserve=percent,**options)
                schedule.board.enqueue(prepared,enqueue)
                selected_backup=None
                auto_resume.set(False)
                return
            selected_bins={}
            for provider in sorted(required):
                selected_bins[provider]=binary(provider,win)
                if not selected_bins[provider]:
                    return
            if local:
                prompt=tr("Локальная операция без ИИ и ревью. 0 запросов. Проверить правку?",
                          "Run locally without AI or model review? Zero calls. Inspect the diff before applying.")
                prompt+="\n"+request+"\n"+"\n".join(paths)
            else:
                prompt=resources.describe(estimate,prefs,percent,tr,lang,required)+"\n\n"+panel.confirmation(paths,options,percent,originals,routing)
                if prefs["cap"] and estimate["high"]>prefs["cap"]:
                    prompt=tr("Возможна пауза из-за бюджета.\n","The budget may pause this task.\n")+prompt
            if lineup:
                prompt=request+"\n\n"+prompt+"\n"+tr("Чат не передаётся.","Chat is excluded.")
            if options.get("fallback"):
                prompt=team_schedule.backup_notice(options["fallback"],tr)+"\n\n"+prompt
            if options.get("auto_resume"):
                prompt=team_schedule.resume_notice(tr)+"\n\n"+prompt
            if typed(paths):
                prompt=tr("Проверить TypeScript и JSX в AppContainer с Node.js 24.",
                                 "Check TypeScript and JSX in AppContainer with Node.js 24.")+"\n"+prompt
            browser=any(p.endswith(".pw.json") for p in test_hashes)
            if browser:
                prompt=tr("Запустить выбранные страницы и компоненты через Playwright в отдельном профиле Edge без доступа к сети? Только для доверенного кода.",
                                  "Run selected pages and components via Playwright in a separate offline Edge profile? Trusted code only.")+"\n"+prompt
            if test_hashes and local:
                prompt+="\n"+tr("Проверить локально? ","Run locally? ")+selected_runners()+" · "+", ".join(test_hashes)
            elif test_hashes:
                prompt+="\n\n"+tr(
                    "Запустить проверки? "
                    "При сбое агенты получат имена тестов, строки и типы ошибок. "
                    "Проверяйте только доверенные проекты. Раундов до ",
                    "Run checks? "
                    "On failure agents receive test names, line numbers and error types. "
                    "Use trusted projects only. Max rounds: ")+str(options["rounds"])
                prompt+="\n"+selected_runners()+" · "+", ".join(test_hashes)
            backends=groups(test_hashes,python_runner.get(),options.get("js_runner","node:test"),
                            selected_plugins(),paths) if test_hashes else {}
            if set(backends)-{"playwright","specs","typescript"}:
                prompt+="\n"+tr("Тесты в Windows AppContainer","Tests in Windows AppContainer")
            if options.get("npm"):
                prompt=tr("Установленные пакеты npm","Installed npm packages")+f" · {options['npm']['count']}\n"+prompt
            if "specs" in backends:
                prompt=tr(TRUST_RU,TRUST_EN)+"\n"+", ".join(backends["specs"])+"\n\n"+prompt
            if options.get("stronger"):
                prompt+="\n"+team_schedule.expert_text(options["stronger"],tr)
            if planned:
                prompt+="\n"+tr("Проверьте подзадачи в основном окне перед запуском.",
                                 "Review the tasks in the main window before starting.")
            if DESKTOP in required:
                prompt=team_schedule.desktop_notice(tr)+"\n\n"+prompt
            prompt+="\n"+"\n".join(selected_bins[name][0] for name in sorted(required))
        else:
            if len(paths)!=1:
                raise ValueError(tr("Для нескольких файлов включите автоматический режим.",
                                    "Enable automatic mode for multiple files."))
            steps=bounded(limit,2,6,tr("Лимит этапов","Stage limit"))
            prompt=tr("Передать файл обоим агентам? Они могут использовать облачные модели.",
                      "Share the file with both agents? They may use cloud models.")+"\n"+paths[0]
        owner=win.room.window if lineup else win
        large=use_auto and ("specs" in backends or len(paths)>6 or len(prompt)>1250 or any(len(v)>6000 for v in originals.values()))
        if (team_run_view.confirm_text(owner,prompt,tr("Начать задание?","Start task?"),tr("Начать","Start"),tr)
                if large else messagebox.askyesno("HelioTail",prompt,parent=owner,default="no")):
            if use_auto:
                if any(binaries.get(p)!=b for p,b in selected_bins.items()):
                    raise ValueError(tr("Выбор клиентов изменился. Подтвердите запуск заново.",
                                        "Client selection changed. Confirm the launch again."))
                try:
                    ident=q.start_many(paths,request,reserve=percent,**options)
                except ValueError as exc:
                    if str(exc) in ("BAD_NPM_SELECTION","NPM_UNAVAILABLE","NPM_CHANGED"):
                        raise ValueError(tr("Проверьте пакеты npm. Исключите манифесты и node_modules из правок.",
                                            "Check npm packages. Exclude manifests and node_modules from edits.")) from exc
                    if str(exc)=="AMBIGUOUS_ENTRY":
                        raise ValueError(tr("Выберите один корневой компонент или App.tsx.",
                                            "Choose one root component or App.tsx.")) from exc
                    if str(exc)=="EDGE_UNAVAILABLE":
                        raise ValueError(tr("Для Playwright нужен Microsoft Edge.","Playwright requires Microsoft Edge.")) from exc
                    if str(exc)=="NODE_UNAVAILABLE":
                        raise ValueError(tr("Для тестов JavaScript установите Node.js 24 вне проекта.",
                                            "Install Node.js 24 outside the project for JavaScript tests.")) from exc
                    if str(exc)=="JS_RUNTIME_UNAVAILABLE":
                        raise ValueError(tr("Проверьте комплект Jest и Vitest по инструкции Agent Teams.",
                                            "Check the Jest and Vitest bundle in the Agent Teams guide.")) from exc
                    if str(exc) in ("PYTEST_UNAVAILABLE","BAD_TEST_LOCK"):
                        raise ValueError(tr("Проверьте комплект тестов и плагины по инструкции Agent Teams.",
                                            "Check the test bundle and plugins in the Agent Teams guide.")) from exc
                    if str(exc)=="BAD_TEST_SELECTION":
                        raise ValueError(tr("Проверьте выбранные файлы тестов, движки и плагины.",
                                            "Check the selected test files, runners and plugins.")) from exc
                    raise
            else:
                ident=q.start(paths[0],request,steps)
            if use_auto:
                running[:]=[Run(q,ident,selected_bins).start()]
                if lineup and task:
                    goal.delete("1.0","end")
                    goal.insert("1.0",task)
            refresh()
    schedule=win.schedule=team_schedule.Schedule(win,q,tr,lang,binary,
                        lambda priority:submit(enqueue=priority),lambda:refresh())
    button(nav,tr("Очередь","Queue"),schedule.open)
    stats=button(nav,tr("Статистика","Statistics"),
                 lambda:team_status.report(win,schedule.board,view["job"],tr))

    def change_theme(*,remember=True):
        if remember:
            with q.transaction(room=True) as data:
                if theme.light:
                    data.pop("light_theme",None)
                else:
                    data["light_theme"]=True
        theme.toggle()
        appearance.configure(text=tr("Тёмная","Dark") if theme.light else tr("Светлая","Light"))
    appearance=button(nav,tr("Светлая","Light"),change_theme)

    def stop():
        current=view["job"]
        if view.get("state")=="recovery":
            conflicts=list(view["conflicts"])
            text=tr("Оставить текущие файлы на диске и удалить резервные копии этого задания?",
                    "Keep current files on disk and discard the backups for this task?")
            if messagebox.askyesno("HelioTail",text+"\n"+"\n".join(conflicts),parent=win,default="no"):
                q.keep_conflicts(current,conflicts)
                refresh()
            return
        if messagebox.askyesno("HelioTail",tr("Отозвать задание и удалить черновик?","Revoke task and discard draft?"),parent=win,default="no"):
            q.stop(current)
            if running and running[0].job==current:
                running[0].cancel.set()
            refresh()
    def apply():
        job=view["job"]
        if view["state"] in ("applying","recovery"):
            if messagebox.askyesno("HelioTail",tr("Вернуть исходные файлы? Сторонние правки сохранятся.",
                                                  "Restore original files? External changes will be preserved."),parent=win,default="no"):
                q.recover(job)
                refresh()
            return
        draft=view["drafts"] if "paths" in view else view["draft"]
        names="\n".join(view["paths"]) if "paths" in view else view["path"]
        if messagebox.askyesno("HelioTail",tr("Применить показанные изменения?","Apply the displayed changes?")
                               +"\n"+names,parent=win,default="no"):
            q.apply(job,draft)
            refresh()
    def quick_start():
        if not view and not q.snapshot():
            automatic.set(True)
            refresh()
            goal.focus_set()
    quick=button(actions,tr("Быстрый старт","Quick start"),quick_start,ACCENT)
    planner=button(actions,tr("Составить план…","Plan…"),plan)
    start=button(actions,tr("Начать","Start"),submit,ACCENT)
    start.configure(font=("Segoe UI",10,"bold"),padx=20)
    cancel=button(actions,tr("Остановить","Stop"),stop,"#4b273c")
    save=button(actions,tr("Применить","Apply"),apply,"#126759")
    shortcut=tk.Label(actions,text="Ctrl + Enter",fg=MUTED,bg=BG)
    def submit_key(_):
        if not view:
            start.invoke()
        return "break"
    goal.bind("<Control-Return>",submit_key)
    goal.bind("<Control-KP_Enter>",submit_key)
    def checkpoint_action():
        snapshot=q.snapshot()
        if snapshot.get("job")!=view.get("job") or snapshot.get("state")!=view.get("state"):
            refresh()
            return
        if snapshot["state"]!="paused" or snapshot.get("auto_wait"):
            cp.pause(q,snapshot["job"])
            if running and running[0].job==snapshot["job"]:
                running[0].cancel.set()
            refresh()
            return
        required=task_providers(snapshot)
        bins={}
        for p in sorted(required):
            bins[p]=binary(p,win)
            if not bins[p]:
                return
        raised=None
        shown=snapshot
        if snapshot["stage"]=="TOKEN_BUDGET":
            from tkinter import simpledialog
            old=snapshot["resources"]["cap"]
            raised=simpledialog.askinteger("HelioTail",tr(
                "Бюджет исчерпан. Новый общий лимит токенов для этого задания",
                "Budget exhausted. New total token budget for this job")+f" (> {old})",
                parent=win,minvalue=old+1,maxvalue=100000000)
            if raised is None:
                return
            shown={**snapshot,"resources":{**snapshot["resources"],"cap":raised}}
        if not team_run_view.confirm(win,shown,bins,lang,tr):
            return
        if any(binaries.get(p)!=b for p,b in bins.items()):
            raise ValueError(tr("Выбор клиентов изменился. Подтвердите запуск заново.",
                                "The selected clients changed. Confirm the run again."))
        try:
            run=cp.resume(Run(q,snapshot["job"],bins),snapshot,raised_cap=raised)
        except ValueError as exc:
            raise ValueError(tr("Проверьте исходники, тесты и актуальность задания. ",
                                "Check source files, tests and current job. ")+str(exc)) from exc
        running[:]=[run.start()]
        refresh()
    checkpoint=button(actions,tr("Пауза","Pause"),checkpoint_action,"#304d6c")
    amend=button(actions,tr("Уточнить…","Update…"),
                 lambda:team_run_view.clarify(win,q,view.copy(),tr,refresh),ACCENT)

    def footer(j):
        # Show only actions that apply to the currently displayed job.
        current=[]
        if not j:
            current=[start,shortcut]
            current.append(planner if automatic.get() else quick)
        else:
            current=[cancel]
            if j["state"] in ("ready","applying","recovery"):
                current.append(save)
            if j.get("checkpoint")==1 and j["state"] in ("writer","reviewer","paused") and j["stage"]!="TESTS_INCOMPLETE":
                checkpoint.configure(text=tr("Оставить на паузе","Stay paused") if j.get("auto_wait")
                                     else tr("Продолжить","Resume") if j["state"]=="paused" else tr("Пауза","Pause"))
                current.append(checkpoint)
                if not j.get("local"):
                    current.append(amend)
        if actions.pack_slaves()!=current:
            for control in actions.pack_slaves():
                control.pack_forget()
            for control in current:
                control.pack(side="left" if control in (cancel,planner,quick) else "right",padx=3)

    automatic_buttons=(pick_tests,reset_tests,expert_button)
    def controls(*_):
        if automatic.get():
            backup_row.pack(side="left",before=hint,padx=(0,10))
            desktop.pack_forget()
            manual.pack_forget()
            quota.pack(side="left")
            resource_button.pack(side="right",padx=3)
            test_row.pack(after=panel.line,fill="x",pady=4)
            for widget in automatic_buttons:
                if not widget.winfo_manager():
                    widget.pack(side="left",padx=3)
        else:
            backup_row.pack_forget()
            resource_button.pack_forget()
            quota.pack_forget()
            test_row.pack_forget()
            for widget in automatic_buttons:
                widget.pack_forget()
            manual.pack(side="left")
            desktop.pack(side="left",padx=3)
        footer(view)
    controls()
    automatic.trace_add("write",controls)
    names={"applying":tr("Нужен откат","Recovery pending"),"recovery":tr("Конфликт при откате","Rollback conflict"),
           "writer":tr("Исполнитель","Writer"),"reviewer":tr("Проверка","Reviewer"),
           "ready":tr("Ждёт подтверждения","Awaiting approval"),"expired":tr("Время истекло","Expired"),
           "limit":tr("Лимит исчерпан","Limit reached"), "paused":tr("Пауза","Paused")}
    last_chat=None
    def refresh():
        nonlocal selected_backup,last_chat
        q.call("writer",{"action":"status"})
        j=q.snapshot()
        chat=(None,"")
        if desktop_row.winfo_manager() or j.get("desktop_turn"):
            chat=chat_status(j)
        # Local MCP presence can change without a queue write. Redraw the
        # instructions for that transition, but not on each countdown tick.
        if j==view and view and chat==last_chat:
            return
        last_chat=chat
        same_job=bool(j and j.get("job")==view.get("job"))
        if j or view:
            auto_resume.set(bool(j.get("auto_resume")))
        resume_toggle.configure(state="disabled" if j else "normal")
        view.clear()
        view.update(j)
        if j or not panel.paths:
            source_cache.clear()
        if j:
            selected_backup=None
            automatic.set("reserve" in j)
            if automatic.get():
                reserve.set(j["reserve"])
        quota_spin.configure(state="normal" if automatic.get() and not j else "disabled")
        backup.current(backup_keys.index(j.get("fallback") if j else selected_backup))
        backup.configure(state="disabled" if j else "readonly")
        panel.lock(j)
        stats.configure(state="normal" if j and "reserve" in j else "disabled")
        enhanced=j.get("stronger") if j else expert
        expert_button.configure(state="disabled" if j else "normal",
               text=tr("Усиление","Expert")+(" ✓" if enhanced and panel.rounds.get()!="1" else "…"))
        resource_button.configure(state="disabled" if j else "normal",
                                  text=resources.labels(tr)[j.get("resources",prefs)["mode"]]+"…")
        if automatic.get() and j.get("resources",prefs)["mode"]!="custom":
            panel.controls[2].configure(state="disabled")
            if not j and panel.writer.get()!=DESKTOP:
                panel.parallel.set(str({"economy":1,"auto":min(3,max(1,len(panel.paths))),"speed":3}[prefs["mode"]]))
        if j:
            test_hashes.clear()
            test_hashes.update(j.get("test_revisions") or {})
            python_runner.set(j.get("python_runner","unittest"))
            js_runner.set(js_names[j.get("js_runner","node:test")])
            npm_flag.set(bool(j.get("npm")))
            for name,flag in plugin_flags.items():
                flag.set(name in j.get("plugins",[]))
        has_python=any(p.endswith(".py") for p in test_hashes)
        has_js=any(p.endswith((".js",".mjs",".cjs",".jsx",".tsx",".ts")) for p in test_hashes)
        can_npm=has_js or typed(panel.paths) or any(t.endswith(".pw.json") for t in test_hashes)
        npm_toggle.configure(state="normal" if can_npm and not j else "disabled")
        if not can_npm:
            npm_flag.set(False)
        python_runner.configure(state="disabled" if j or test_hashes and not has_python else "readonly")
        js_runner.configure(state="disabled" if j or test_hashes and not has_js else "readonly")
        enable_plugins=has_python and python_runner.get()=="pytest"
        for name,box in plugin_boxes.items():
            if not enable_plugins and plugin_flags[name].get():
                plugin_flags[name].set(False)
            box.configure(state="normal" if enable_plugins and not j else "disabled")
            if enable_plugins:
                box.pack(side="right",padx=3)
            else:
                box.pack_forget()
        if can_npm:
            npm_toggle.pack(side="left",before=test_note)
        else:
            npm_toggle.pack_forget()
        pick_tests.configure(state="disabled" if j else "normal")
        reset_tests.configure(state="normal" if test_hashes and not j else "disabled")
        note=tr("Тесты не выбраны","No tests selected")
        if test_hashes:
            note=tr("Файлов ","Files ")+str(len(test_hashes))+" · "+(tr("один раунд без повтора","one round, no retry")
                if panel.rounds.get()=="1" else tr("исправлять и повторять","fix and retest"))
        if typed(panel.paths) or typed(test_hashes) or js_runner.get()=="Playwright" and has_js or any(t.endswith(".pw.json") for t in test_hashes):
            note=selected_runners()
        if len(note)>32:
            note=tr("Проверки","Checks")+f" · {len(test_hashes)}"
        test_note.configure(text=note)
        for w in (planner,start,goal,spin,toggle):
            w.configure(state="disabled" if j else "normal")
        start.configure(state="normal" if panel.paths and not j else "disabled",
                        bg=ACCENT if panel.paths and not j else "#353050")
        cancel.configure(state="normal" if j else "disabled",text=tr("Остановить","Stop"))
        save.configure(state="disabled",text=tr("Применить","Apply"))
        footer(j)
        status.configure(fg="#ffce88" if j.get("state") in ("paused","expired","limit","applying","recovery") else MINT)
        body=""
        changes=[]
        if (test_hashes or typed(panel.paths)) and automatic.get():
            body+=selected_runners()+" · "+", ".join(test_hashes)+"\n"
            for report in j.get("checks",[]):
                body+=tr("Раунд ","Round ")+str(report["round"])+" · "+checks_label([report],lang)
                body+=" · "+duration_label(report["duration_ms"],lang)+"\n"
                for issue in report["issues"]:
                    body+=f"  {issue['test']} · {issue['line']} · {issue['kind']}\n"
            body+="\n"
        planned=panel.planned if automatic.get() else None
        receipt=j.get("planning") if j else (planned and planned["planning"])
        if receipt:
            body+=tr("План · ","Plan · ")+team_status.client_label(receipt["provider"])+" / "+receipt["model"]+" · "+usage_label([receipt],lang)+"\n"
        if j:
            if "paths" not in j:
                limit.set(j["limit"])
            if goal.get("1.0","end-1c")!=j["goal"]:
                goal.configure(state="normal")
                goal.delete("1.0","end")
                goal.insert("1.0",j["goal"])
                goal.edit_reset()
                goal.configure(state="disabled")
            stage=names[j["state"]]
            if "reserve" in j:
                if j["state"] in ("writer","reviewer","paused"):
                    stage=" · ".join(filter(None,(stage,team_status.client_label(j.get("provider")),team_status.stage_label(j["stage"],tr))))
                remaining=[]
                for provider,windows in j["quotas"].items():
                    parts=[str(k)+" "+str(v[0])+"%" for k,v in windows.items()]
                    remaining.append(team_status.client_label(provider)+" "+(", ".join(parts) or "?"))
                warning=resources.warnings(j,tr)
                summary=[warning or (tr("Перед запросом","Preflight") if remaining else ""),
                         "   ".join(remaining),usage_label(j["history"],lang)]
                hint.configure(fg="#ffce88" if warning else "#ddd9ff",
                               text="   ·   ".join(filter(None,summary)))
            elif j["state"] in ("writer","reviewer") and not j["lease"]:
                stage+=tr(" · ожидание клиента"," · waiting for client")
            if j.get("coverage"):
                parts_done=j["coverage"]
                if parts_done["total"]>1:
                    stage+=tr(" · Страница "," · Page ")+str(parts_done["next"])+"/"+str(parts_done["total"])
            if j.get("checks") and j["checks"][-1]["round"]==j["round"]:
                stage+=" · "+checks_label(j["checks"],lang)
            progress="" if "reserve" in j else f" {j['percent']}%"
            counts=progress_line(j,lang) if "paths" in j else f"{j['calls']} / {j['limit']}"
            status.configure(text=f"{stage}{progress}    ·    {counts}")
            if j.get("forecast"):
                body=resources.describe(j["forecast"],j["resources"],j["reserve"],tr,lang,task_providers(j))+"\n"+body
            details=team_status.resource_lines(j,tr)
            if details:
                body="\n".join(details)+"\n"+body
            if j.get("local"):
                status.configure(text=stage+" · "+tr("Локальная операция","Local operation"))
                hint.configure(text=tr("Без моделей. Проверьте изменения вручную.","No models. Review changes manually."))
            if j["state"]=="paused" and j.get("checkpoint")!=1:
                body+=tr("Новых запросов не будет. Сохраните нужный текст перед остановкой задания.",
                         "No further calls. Copy any text you need before discarding this task.")+"\n"
            for provider,windows in j.get("quotas",{}).items():
                for period,(left,reset) in windows.items():
                    if type(reset) in (float,int) and 0<reset<4102444800:
                        stamp=datetime.fromtimestamp(reset).strftime("%d.%m %H:%M")
                        body+=f"{team_status.client_label(provider)} · {period} · {left}% · "+tr("сброс ","reset ")+stamp+"\n"
            if j.get("checkpoint")==1:
                if j["state"] in ("writer","reviewer","paused"):
                    body=checkpoint_label(j,lang)+" · "+tr("Контрольная точка","Checkpoint")+"\n"+body
                for index,note in enumerate(j["notes"]):
                    body+=tr("Уточнение","Update")+f" {index+1} · "+note+"\n"
            for index,rec in enumerate(j.get("history",[]),1):
                role=tr("Проверка","Review") if rec.get("role")=="reviewer" else rec.get("path","")
                if rec.get("role")=="integrator":
                    role=tr("Интегратор","Integrator")
                    if rec.get("merged"):
                        role+=" · "+", ".join(rec["merged"])
                if rec.get("pages",1)>1:
                    role+=f" · {rec['page']}/{rec['pages']}"
                if rec.get("part"):
                    role+=f" · {rec['part']}/{rec['total']}"
                if rec.get("role")=="architect":
                    role=tr("Архитектор","Architect")
                    body+=j.get("advice","")+"\n"
                body+=f"#{index} "+role+"  "+member_label(rec,display=True)+" · "+usage_label([rec],lang)+"\n"
                if rec.get("revoked"):
                    body+="  "+tr("Запрос отозван","Request revoked")+"\n"
                timing=chat_timing_label(rec,lang) if rec.get("provider")==DESKTOP else ""
                if timing:
                    body+="  "+timing+"\n"
                if rec.get("files"):
                    body+="  "+tr("Доработка","Rework")+" · "+", ".join(rec["files"])+"\n"
            body+=j["feedback"]+"\n\n"
            if j["state"] in ("applying","recovery"):
                if j["state"]=="recovery":
                    cancel.configure(text=tr("Оставить файлы","Keep files"))
                else:
                    cancel.configure(state="disabled")
                save.configure(state="normal",text=tr("Откатить","Roll back"))
                body+=tr("Ниже — резервные копии. Проверьте изменения на диске перед откатом.",
                         "Backups below. Check the files on disk before restoring.")+"\n"
                for name in j.get("conflicts",j["paths"]):
                    body+="\n"+name+"\n"+j["backup"][name]+"\n"
            else:
                try:
                    if "paths" in j:
                        originals=read_set(ws,j["paths"],j["revisions"])
                        drafts={**j["drafts"],**j.get("partial",{})}
                    else:
                        originals={j["path"]:q.source(j)[1]}
                        drafts={j["path"]:j["draft"]} if j["draft"] else {}
                except (OSError,ValueError):
                    body+=tr("Исходник изменился или недоступен. Создайте задание заново.",
                             "Source changed or unavailable. Start a new task.")
                else:
                    for name,original in originals.items():
                        body+="\n"+name+"   "+("" if j.get("local") else j.get("assignments",{}).get(name,""))+"\n"
                        if name in j.get("instructions",{}):
                            body+=j["instructions"][name]+"\n"
                        if name not in drafts:
                            continue
                        if original==drafts[name]:
                            body+=tr("Без изменений","Unchanged")+"\n"
                            continue
                        body+=diff_text(name,original,drafts[name],body.count("\n")+1,changes)
                    if j["state"]=="ready" and set(drafts)==set(originals):
                        try:
                            check_ready(ws,j)
                        except (OSError,ValueError):
                            body+=tr("Тесты изменились или результат устарел. Проверьте заново.",
                                     "Tests changed or the report is stale. Run again.")
                        else:
                            save.configure(state="normal")
        else:
            explain()
            hint.configure(fg=MUTED)
            if not panel.paths:
                status.configure(text=tr("Задача и файлы","Task and files") if automatic.get()
                                 else tr("Первая задача","First task"))
            else:
                status.configure(text=tr("Перед запуском","Before starting"))
            if automatic.get() and panel.paths:
                task=goal.get("1.0","end").strip()
                if task:
                    if team_local.parse(task):
                        body+=tr("Локальная операция · без ИИ","Local operation · no AI")+"\n"
                    else:
                        # This estimate is advisory. Consent and start both re-read every revision.
                        paths=tuple(panel.paths)
                        if paths not in source_cache:
                            source_cache.clear()
                            source_cache[paths]=read_set(ws,panel.paths)
                        selected=source_cache[paths]
                        config=panel.settings()
                        routing=budget.select(selected,task,config,prefs)
                        if prefs["mode"]!="custom":
                            panel.parallel.set(str(routing["parallel"]))
                        forecast=budget.forecast(q,selected,task,routing,config["rounds"])
                        required=task_providers(dict(routing,local=False,stronger=expert if config["rounds"]>1 else None,
                                                     fallback=selected_backup))
                        body+=resources.describe(forecast,prefs,reserve_pct(),tr,lang,required)+"\n"
                        body+=team_status.call_limit(forecast["calls"],selected_backup,tr)
                        body+=" · "+tr("Потоки ","Workers ")+str(min(len(selected),routing["parallel"]))+"\n"
            if planned:
                status.configure(text=tr("Проверьте план и нажмите «Начать»","Review your plan and press Start"))
                options=panel.settings()
                owners=assignments(panel.paths,options["writer"],options["overrides"])
                for name in panel.paths:
                    body+="\n"+name+"   →   "+team_status.client_label(owners[name])+"\n"
                    body+=planned["instructions"].get(name,tr("Общая задача","Overall goal"))+"\n"
        shift=0
        if j and "reserve" in j:
            why=team_status.guidance(j,tr,connected=chat[0],link=chat[1])
            if why:
                body=why+"\n\n"+body
                shift=why.count("\n")+2
        empty=not body
        if empty:
            if panel.paths:
                body=tr("Опишите задачу и нажмите «Начать». Перед передачей файлов проверьте список агентов.",
                        "Describe the task and choose Start. Review the agents before sharing files.")
            elif automatic.get():
                body=tr("1   В «Подключении» проверьте нужных агентов. Роли можно выбрать выше.\n"
                        "2   Опишите задачу. Выберите файлы или нажмите «Составить план…».\n"
                        "3   Нажмите «Начать» и проверьте, кому будут доступны файлы.\n\n"
                        "Здесь появятся предложенные правки. Сохранить их можно кнопкой «Применить».",
                        "1   Check your agents under Clients and choose their roles above.\n"
                        "2   Describe the task and select files or choose Plan.\n"
                        "3   Choose Start and review who will receive your files.\n\n"
                        "Proposed edits will appear here. Choose Apply to save them.")
            else:
                body=tr("Уже установлены Codex, Gemini или Claude Code? Нажмите «Быстрый старт».\n"
                        "Бесплатный Claude Desktop подключается через MCP в разделе «Подключение».\n\n"
                        "Для ручной работы через MCP выберите один файл и опишите задачу.",
                        "Already have Codex, Gemini or Claude Code? Choose Quick start.\n"
                        "Connect Claude Desktop on the Free plan via MCP under Clients.\n\n"
                        "For manual MCP work, select one file and describe the task.")
        if preview.get("1.0","end-1c")==body:
            return
        position=preview.yview()[0] if same_job else 0
        preview.configure(state="normal")
        preview.delete("1.0","end")
        preview.insert("1.0",body)
        if empty:
            preview.tag_add("empty","1.0","end")
        if changes:
            jump_button.pack(side="right",before=status,padx=3)
            preview.mark_set("first_change",f"{changes[0][1]+shift-2}.0")
            for tag,first,last in changes:
                preview.tag_add(tag,f"{first+shift}.0",f"{last+shift}.0")
        else:
            jump_button.pack_forget()
        preview.configure(state="disabled")
        preview.yview_moveto(position)
    def tick():
        try:
            refresh()
            session=schedule.session
            schedule.poll()
            if not schedule.session:
                recovery.poll(view.copy())
            alerts.update(view,enabled=alerts_enabled.get(),session=session)
            monitor.refresh(view)
        except Exception as exc:
            status.configure(text=str(exc),fg="#ffac9e")
            save.configure(state="disabled")
            view.clear()
        win._team_timer=win.after(1200,tick)
    def cancel_timer(event):
        if event.widget is win and getattr(win,"_team_timer",None):
            win.after_cancel(win._team_timer)
            recovery.closed.set()
            if schedule.session:
                schedule.session.pause.set()
            for active in (*running,recovery.current,schedule.session.current if schedule.session else None):
                if active and active.key:
                    try:
                        team_recovery.close(q,active.job,active.key)
                    except (OSError,ValueError):
                        pass
    win.bind("<Destroy>",cancel_timer,add="+")
    panel.on_selection=refresh
    with q.transaction(room=True) as data:
        light=data.get("light_theme") is True
    if light:
        change_theme(remember=False)
    tick()
    if not view:
        goal.focus_set()
    return win
