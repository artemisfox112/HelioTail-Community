"""Local-only consent and proposal review for Agent Teams."""
import difflib
from datetime import datetime
import os
from team_auto import Run
from team_usage import member_label,checkpoint_label
import team_checkpoint as cp
import team_run_view
import team_schedule
from team_files import prepare
import team_budget as budget
import team_budget_view as resources
import team_local
import team_npm
from team_specs import TRUST_RU, TRUST_EN
from team_room_view import Room
from team_room import routes
from team_clients import executable
from team_dependencies import PLUGINS
from team_usage import usage_label, checks_label, duration_label, runner_label
from team_tests import check_ready, groups, load_tests_for_job, typed
import tkinter as tk
from controls import team_geometry,ui_px,dark_frames
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText
from pathlib import Path
from agent_teams import Queue, digest
from team_files import assignments, read_set
from team_panel import Panel
from team_plan_view import PlanWindow
from team_summary import progress_line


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
    win.title("HelioTail · Agent Teams · beta.16")
    team_geometry(win,900,700)
    win.configure(bg="#10101e")
    pad=tk.Frame(win,bg="#10101e")
    pad.pack(fill="both",expand=True,padx=16,pady=12)
    def label(value,color="#ddd9ff"):
        w=tk.Label(pad,text=value,bg="#10101e",fg=color,anchor="w",justify="left",wraplength=ui_px(win,800))
        w.pack(fill="x",pady=4)
        return w
    def button(row,caption,fn,color="#353050"):
        w=tk.Button(row,text=caption,command=lambda:safe(fn),fg="white",bg=color,
                    padx=10,pady=6,relief="flat")
        w.pack(side="left",padx=3)
        return w
    def safe(fn):
        try:
            fn()
        except Exception as exc:
            message={
                "QUEUE_FULL":tr("Очередь заполнена. Освободите одно место.","Queue full. Free a slot first."),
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
    label("Agent Teams   /   "+str(ws.root),"#64e6c6")
    mode=tk.Frame(pad,bg="#10101e")
    mode.pack(fill="x",pady=4)
    automatic=tk.BooleanVar(value=False)
    reserve=tk.IntVar(value=10)
    toggle=tk.Checkbutton(mode,variable=automatic,bg="#10101e",fg="white",selectcolor="#353050",
                          text=tr("Автоматически","Automatic"),
                          activebackground="#211e36",activeforeground="white")
    toggle.pack(side="left")
    tk.Label(mode,text=tr("Резерв квоты, %","Quota reserve, %"),bg="#10101e",fg="#ddd9ff").pack(side="left",padx=6)
    quota_spin=tk.Spinbox(mode,from_=1,to=99,textvariable=reserve,width=4,state="disabled")
    quota_spin.pack(side="left")
    prefs=budget.profile(q)
    hint=label("")
    def explain(*_):
        if automatic.get():
            hint.configure(text=tr("Опишите задачу и нажмите «Составить план…» или выберите до 48 файлов вручную.",
                                   "Describe your task and choose Plan… or pick up to 48 files manually."))
        else:
            hint.configure(text=tr("Ручной режим · подключите два MCP-клиента с ролями writer и reviewer.",
                                   "Manual mode · connect two MCP clients as writer and reviewer."))
        quota_spin.configure(state="normal" if automatic.get() else "disabled")
    automatic.trace_add("write",explain)
    explain()
    binaries={}
    running=[]
    panel=Panel(pad,ws,tr,button,automatic,mode)
    test_hashes={}
    test_row=tk.Frame(pad,bg="#10101e")
    test_choices=tk.Frame(test_row,bg="#10101e")
    test_choices.pack(fill="x")
    test_details=tk.Frame(test_row,bg="#10101e")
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
    pick_tests=button(test_choices,tr("Тесты…","Tests…"),select_tests)
    reset_tests=button(test_choices,tr("Снять","Clear tests"),clear_tests)
    def runner_box(title,values):
        tk.Label(test_choices,text=title,bg="#10101e",fg="#ddd9ff").pack(side="left",padx=(8,4))
        box=ttk.Combobox(test_choices,values=values,state="readonly",width=11 if title=="JavaScript" else 9)
        box.current(0)
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>",lambda _:refresh())
        return box
    python_runner=runner_box("Python",("unittest","pytest"))
    js_runner=runner_box("JavaScript",tuple(js_names.values()))
    npm_flag=tk.BooleanVar(value=False)
    npm_toggle=tk.Checkbutton(test_details,text=tr("Пакеты npm","npm packages"),variable=npm_flag,
                              bg="#10101e",fg="white",selectcolor="#353050",disabledforeground="#908aa8",
                              activebackground="#211e36",activeforeground="white")
    npm_toggle.pack(side="left")
    plugin_boxes={}
    for name in reversed(PLUGINS):
        box=tk.Checkbutton(test_details,text=name,variable=plugin_flags[name],command=lambda:refresh(),
                           bg="#10101e",fg="white",selectcolor="#353050",disabledforeground="#908aa8",
                           activebackground="#211e36",activeforeground="white")
        box.pack(side="right",padx=3)
        plugin_boxes[name]=box
    test_note=tk.Label(test_details,bg="#10101e",fg="#ddd9ff",anchor="w")
    test_note.pack(side="left",padx=3)
    label(tr("Задание · до 2 000 символов","Task · up to 2,000 characters"))
    goal=tk.Text(pad,height=3,wrap="word",bg="#211e36",fg="white",insertbackground="white")
    goal.pack(fill="x")
    actions=tk.Frame(pad,bg="#10101e")
    actions.pack(fill="x",pady=7)
    limit=tk.IntVar(value=4)
    limit_label=tk.Label(actions,text=tr("Лимит этапов","Stage limit"),bg="#10101e",fg="white")
    limit_label.pack(side="left")
    spin=tk.Spinbox(actions,from_=2,to=6,textvariable=limit,width=3)
    spin.pack(side="left",padx=4)
    status=label("","#64e6c6")
    preview=ScrolledText(pad,bg="#1b192e",fg="white",font=("Consolas",10),wrap="word",state="disabled")
    preview.pack(fill="both",expand=True)
    view={}
    source_cache={}
    def binary(provider,owner):
        if provider not in binaries:
            var,exe={"Codex":("HELIOTAIL_CODEX","codex.exe"),"Gemini":("HELIOTAIL_AGY","agy.exe")}[provider]
            file=os.environ.get(var) or filedialog.askopenfilename(
                parent=owner,title=provider,filetypes=[(provider,exe)])
            if not file:
                return None
            if Path(file).resolve().is_relative_to(ws.root):
                raise ValueError("CLI_INSIDE_PROJECT")
            binaries[provider]=executable(file,provider)
        return binaries[provider]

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
        floor=budget.floor(prefs,panel.reviewer.get(),reserve.get())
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
        win.room=Room(win,q,tr,binary,reserve,submit,selection)

    button(mode,tr("Комната","Room"),open_room,"#6349cb")

    def resource_changed(values):
        prefs.update(values)
        resource_button.configure(text=resources.labels(tr)[prefs["mode"]]+"…")
        refresh()
    resource_button=button(mode,resources.labels(tr)[prefs["mode"]]+"…",
                           lambda:resources.settings(win,q,tr,resource_changed),"#304d6c")

    with q.transaction(room=True) as saved:
        expert=saved.get("stronger")

    def expert_changed(target):
        nonlocal expert
        expert=target
        if target and panel.rounds.get()=="1":
            panel.rounds.set("2")
        refresh()

    expert_button=button(panel.options,tr("Усиление…","Expert…"),
                         lambda:team_schedule.configure(win,q,tr,expert_changed),"#304d6c")

    def submit(lineup=None,task="",*,enqueue=None):
        if enqueue is not None:
            if q.snapshot():
                raise ValueError("CLEAR_PREVIOUS_JOB")
            automatic.set(True)
        if lineup:
            if q.snapshot():
                raise ValueError("CLEAR_PREVIOUS_JOB")
            automatic.set(True)
        use_auto=automatic.get()
        percent=reserve.get() if use_auto else None
        paths=panel.paths.copy()
        request=task or goal.get("1.0","end").strip()
        if not paths or not request:
            raise ValueError(tr("Выберите файл и введите задание.","Select a file and enter the task."))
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
                required=set()
                options["rounds"]=1
            options["resources"]=prefs.copy()
            routing=budget.select(originals,request,options,prefs)
            estimate=budget.forecast(q,originals,request,routing,options["rounds"])
            if not local:
                required=set(routing["assignments"].values())|{routing["reviewer"]}
                for role in (routing["integrator"],routing["crew"].get("architect")):
                    if role:
                        required.add(role["provider"])
            if not local and expert and options["rounds"]>1:
                options["stronger"]=expert
                required.add(expert["provider"])
            if enqueue is not None:
                prepared=prepare(q,paths,request,reserve=percent,**options)
                schedule.board.enqueue(prepared,enqueue)
                return
            for provider in sorted(required):
                if not binary(provider,win):
                    return
            if local:
                prompt=tr("Локальная операция без ИИ и ревью. 0 запросов. Проверить правку?",
                          "Run locally without AI or model review? Zero calls. Inspect the diff before applying.")
                prompt+="\n"+request+"\n"+"\n".join(paths)
            else:
                prompt=resources.describe(estimate,prefs,percent,tr,lang)+"\n\n"+panel.confirmation(paths,options,percent,originals,routing)
                if prefs["cap"] and estimate["high"]>prefs["cap"]:
                    prompt=tr("Возможна пауза из-за бюджета.\n","The budget may pause this task.\n")+prompt
            if lineup:
                prompt=request+"\n\n"+prompt+"\n"+tr("Чат не передаётся.","Chat is excluded.")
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
            prompt+="\n"+"\n".join(binaries[name][0] for name in sorted(required))
        else:
            if len(paths)!=1:
                raise ValueError(tr("Для нескольких файлов включите автоматический режим.",
                                    "Enable automatic mode for multiple files."))
            prompt=tr("Передать файл обоим агентам? Они могут использовать облачные модели.",
                      "Share the file with both agents? They may use cloud models.")+"\n"+paths[0]
        owner=win.room.window if lineup else win
        large=use_auto and ("specs" in backends or len(paths)>6 or len(prompt)>1250 or any(len(v)>6000 for v in originals.values()))
        if (team_run_view.confirm_text(owner,prompt,tr("Начать задание?","Start task?"),tr("Начать","Start"),tr)
                if large else messagebox.askyesno("HelioTail",prompt,parent=owner)):
            if use_auto:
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
                ident=q.start(paths[0],request,limit.get())
            if use_auto:
                running[:]=[Run(q,ident,binaries).start()]
                if lineup and task:
                    goal.delete("1.0","end")
                    goal.insert("1.0",task)
            refresh()
    schedule=win.schedule=team_schedule.Schedule(win,q,tr,lang,binary,
                        lambda priority:submit(enqueue=priority),lambda:refresh())
    button(mode,tr("Очередь","Queue"),schedule.open,"#304d6c")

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
        if messagebox.askyesno("HelioTail",tr("Отозвать задание и удалить черновик?","Revoke task and discard draft?"),parent=win):
            q.stop(current)
            if running and running[0].job==current:
                running[0].cancel.set()
            refresh()
    def apply():
        job=view["job"]
        if view["state"] in ("applying","recovery"):
            if messagebox.askyesno("HelioTail",tr("Вернуть исходные файлы? Сторонние правки сохранятся.",
                                                  "Restore original files? External changes will be preserved."),parent=win):
                q.recover(job)
                refresh()
            return
        draft=view["drafts"] if "paths" in view else view["draft"]
        names="\n".join(view["paths"]) if "paths" in view else view["path"]
        if messagebox.askyesno("HelioTail",tr("Применить показанные изменения?","Apply the displayed changes?")
                               +"\n"+names,parent=win):
            q.apply(job,draft)
            refresh()
    planner=button(actions,tr("Составить план…","Plan…"),plan,"#304d6c")
    planner.pack_forget()
    start=button(actions,tr("Начать","Start"),submit,"#6444bf")
    cancel=button(actions,tr("Остановить","Stop"),stop)
    save=button(actions,tr("Применить","Apply"),apply,"#146c60")
    def checkpoint_action():
        snapshot=q.snapshot()
        if snapshot.get("job")!=view.get("job") or snapshot.get("state")!=view.get("state"):
            refresh()
            return
        if snapshot["state"]!="paused":
            cp.pause(q,snapshot["job"])
            if running and running[0].job==snapshot["job"]:
                running[0].cancel.set()
            refresh()
            return
        required=set(snapshot["assignments"].values())|{snapshot["reviewer"]}
        architect=snapshot["crew"].get("architect")
        if snapshot.get("integrator"):
            required.add(snapshot["integrator"]["provider"])
        if architect:
            required.add(architect["provider"])
        if snapshot.get("stronger"):
            required.add(snapshot["stronger"]["provider"])
        if snapshot.get("local"):
            required=set()
        bins={p:binary(p,win) for p in sorted(required)}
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
        if not all(bins.values()) or not team_run_view.confirm(win,shown,bins,lang,tr):
            return
        try:
            run=cp.resume(Run(q,snapshot["job"],bins),snapshot,raised_cap=raised)
        except ValueError as exc:
            raise ValueError(tr("Проверьте исходники, тесты и актуальность задания. ",
                                "Check source files, tests and current job. ")+str(exc)) from exc
        running[:]=[run.start()]
        refresh()
    checkpoint=button(actions,tr("Пауза","Pause"),checkpoint_action,"#304d6c")
    amend=button(actions,tr("Уточнить…","Update…"),
                 lambda:team_run_view.clarify(win,q,view.copy(),tr,refresh),"#6444bf")
    def controls(*_):
        if automatic.get():
            planner.pack(before=start,side="left",padx=3)
            test_row.pack(after=panel.line,fill="x",pady=4)
            limit_label.pack_forget()
            spin.pack_forget()
        else:
            planner.pack_forget()
            test_row.pack_forget()
            limit_label.pack(before=start,side="left")
            spin.pack(before=start,side="left",padx=4)
    automatic.trace_add("write",controls)
    names={"applying":tr("Нужен откат","Recovery pending"),"recovery":tr("Конфликт при откате","Rollback conflict"),
           "writer":tr("Исполнитель","Writer"),"reviewer":tr("Проверка","Reviewer"),
           "ready":tr("Ждёт подтверждения","Awaiting approval"),"expired":tr("Время истекло","Expired"),
           "limit":tr("Лимит исчерпан","Limit reached"), "paused":tr("Пауза","Paused")}
    def refresh():
        q.call("writer",{"action":"status"})
        j=q.snapshot()
        if j==view and view:
            return
        view.clear()
        view.update(j)
        if j or not panel.paths:
            source_cache.clear()
        if j:
            automatic.set("reserve" in j)
            if automatic.get():
                reserve.set(j["reserve"])
        quota_spin.configure(state="normal" if automatic.get() and not j else "disabled")
        panel.lock(j)
        enhanced=j.get("stronger") if j else expert
        expert_button.configure(state="disabled" if j else "normal",
               text=tr("Усиление","Expert")+(" ✓" if enhanced and panel.rounds.get()!="1" else "…"))
        resource_button.configure(state="disabled" if j else "normal",
                                  text=resources.labels(tr)[j.get("resources",prefs)["mode"]]+"…")
        if automatic.get() and j.get("resources",prefs)["mode"]!="custom":
            panel.controls[2].configure(state="disabled")
            if not j:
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
        cancel.configure(state="normal" if j else "disabled",text=tr("Остановить","Stop"))
        save.configure(state="disabled",text=tr("Применить","Apply"))
        for control in (checkpoint,amend):
            control.pack_forget()
        if j.get("checkpoint")==1 and j["state"] in ("writer","reviewer","paused") and j["stage"]!="TESTS_INCOMPLETE":
            paused=j["state"]=="paused"
            checkpoint.configure(text=tr("Продолжить","Resume") if paused else tr("Пауза","Pause"))
            checkpoint.pack(side="left",padx=3)
            if not j.get("local"):
                amend.pack(side="left",padx=3)
        body=""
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
            body+=tr("План · ","Plan · ")+receipt["provider"]+" / "+receipt["model"]+" · "+usage_label([receipt],lang)+"\n"
        if j:
            if "paths" not in j:
                limit.set(j["limit"])
            goal.configure(state="normal")
            goal.delete("1.0","end")
            goal.insert("1.0",j["goal"])
            goal.configure(state="disabled")
            stage=names[j["state"]]
            if "reserve" in j:
                if j["state"] in ("writer","reviewer","paused"):
                    stage+=" · "+j.get("provider","")+" · "+{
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
                        "QUOTA_MISSING":tr("нет данных о квоте","quota unavailable"),
                        "QUOTA_STALE":tr("данные устарели","stale quota")}.get(j["stage"],j["stage"])
                remaining=[]
                for provider,windows in j["quotas"].items():
                    parts=[str(k)+" "+str(v[0])+"%" for k,v in windows.items()]
                    remaining.append(provider+" "+(", ".join(parts) or "?"))
                warning=resources.warnings(j,tr)
                hint.configure(fg="#ffce88" if warning else "#ddd9ff",
                               text=(warning+" · " if warning else tr("Перед запросом · ","Preflight · "))+"   ".join(remaining)+
                               "   ·   "+usage_label(j["history"],lang))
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
            for handoff in j.get("handoffs",[]):
                body+=tr("Передача · раунд ","Handoff · round ")+str(handoff["round"])+" · "+member_label(handoff)+"\n"
                body+=", ".join(handoff["paths"])+"\n"
            if j.get("forecast"):
                body=resources.describe(j["forecast"],j["resources"],j["reserve"],tr,lang)+"\n"+body
            if j.get("local"):
                status.configure(text=stage+" · "+tr("Локальная операция","Local operation"))
                hint.configure(text=tr("Без моделей. Проверьте изменения вручную.","No models. Review changes manually."))
            if j["state"]=="paused":
                body+=tr("Новых запросов не будет. Сохраните нужный текст перед остановкой задания.",
                         "No further calls. Copy any text you need before discarding this task.")+"\n"
            for provider,windows in j.get("quotas",{}).items():
                for period,(left,reset) in windows.items():
                    if type(reset) in (float,int) and 0<reset<4102444800:
                        stamp=datetime.fromtimestamp(reset).strftime("%d.%m %H:%M")
                        body+=f"{provider} · {period} · {left}% · "+tr("сброс ","reset ")+stamp+"\n"
            if j.get("checkpoint")==1:
                if j["state"] in ("writer","reviewer","paused"):
                    body=checkpoint_label(j,lang)+" · "+tr("Контрольная точка","Checkpoint")+"\n"+body
                for index,note in enumerate(j["notes"]):
                    body+=tr("Уточнение","Update")+f" {index+1} · "+note+"\n"
            for rec in j.get("history",[]):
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
                body+=role+"  "+member_label(rec)+" · "+usage_label([rec],lang)+"\n"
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
                        body+="\n".join(difflib.unified_diff([repr(x) for x in original.splitlines(True)],
                                         [repr(x) for x in drafts[name].splitlines(True)],
                                         fromfile=name,tofile="draft",lineterm=""))+"\n"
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
            hint.configure(fg="#ddd9ff")
            status.configure(text=tr("Нет активных заданий","No active task"))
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
                        body+=resources.describe(forecast,prefs,reserve.get(),tr,lang)+"\n"
                        body+=tr("Запросов до ","Max calls ")+str(forecast["calls"])+" · "+tr("Потоки ","Workers ")+str(min(len(selected),routing["parallel"]))+"\n"
            if planned:
                status.configure(text=tr("Проверьте план и нажмите «Начать»","Review your plan and press Start"))
                options=panel.settings()
                owners=assignments(panel.paths,options["writer"],options["overrides"])
                for name in panel.paths:
                    body+="\n"+name+"   →   "+owners[name]+"\n"
                    body+=planned["instructions"].get(name,tr("Общая задача","Overall goal"))+"\n"
        if preview.get("1.0","end-1c")==body:
            return
        preview.configure(state="normal")
        preview.delete("1.0","end")
        preview.insert("1.0",body)
        preview.configure(state="disabled")
    def tick():
        try:
            refresh()
            schedule.poll()
        except Exception as exc:
            status.configure(text=str(exc))
            save.configure(state="disabled")
            view.clear()
        win._team_timer=win.after(1200,tick)
    def cancel_timer(event):
        if event.widget is win and getattr(win,"_team_timer",None):
            win.after_cancel(win._team_timer)
            if schedule.session:
                schedule.session.pause.set()
    win.bind("<Destroy>",cancel_timer,add="+")
    tick()
    return win
