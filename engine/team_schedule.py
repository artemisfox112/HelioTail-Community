"""Local owner controls for queued work and optional expert routing."""
import tkinter as tk
from tkinter import messagebox,ttk
import team_backlog as jobs
import team_backlog_view
import team_budget_view
import team_status
import team_handoff
import team_room
import team_run_view
from controls import ui_px
from team_clients import DESKTOP, PROVIDERS
from team_panel import client_key, client_labels, member_name
from team_tests import groups
from team_usage import runner_label


def expert_text(m,tr):
    return tr("Повторную правку получит ","Repair writer ")+member_name(m)


def resume_notice(tr):
    return tr("Автопродолжение на 24 ч. Разрешить повторное подключение выбранных клиентов после освобождения ОЗУ, сброса квоты или перезапуска HelioTail? Правки останутся на проверке.",
              "Auto-resume for 24 hours. Allow the selected clients to reconnect when memory or quota returns or HelioTail restarts? You still approve edits.")


def backup_notice(provider,tr):
    return tr("Автозамена · {}. При нехватке квоты или недоступности CLI стандартная модель агента получит те же файлы и контекст.\n"
              "После явного отказа возможна одна дополнительная попытка на этом этапе. Резерв токенов за отклонённый запрос сохраняется.",
              "Fallback · {}. If quota runs low or a CLI is unavailable, this agent receives the same files and context using its default model.\n"
              "An explicit refusal allows one extra attempt for that step. The declined call still counts toward the token cap.").format(team_status.client_label(provider))


def configure(parent,q,tr,on_change):
    w=tk.Toplevel(parent,bg="#10101e",padx=16,pady=14)
    w.title(tr("Передача сложной задачи","Repair writer"))
    w.transient(parent)
    w.grab_set()
    def label(text,color="#ddd9ff"):
        row=tk.Label(w,text=text,fg=color,bg="#10101e",justify="left",anchor="w",wraplength=ui_px(w,465))
        row.pack(fill="x",pady=4)
        return row
    label(tr("Исполнитель для повторной правки","Writer for a repair round"),"#64e6c6")
    label(tr("Выберите более сильную модель. Если тесты или ревью потребуют правок, она получит выбранные файлы в следующем раунде. Нужны 2–3 раунда.",
             "Choose a stronger model. If tests or review require changes, it receives the selected files in the next round. Choose 2–3 rounds."))
    with q.transaction(room=True) as data:
        current=data.get("stronger")
        presets=[(group,m) for group,team in data.get("groups",{}).items() for m in team
                 if m["role"]=="writer" and m["model"] and m["effort"]]
    enabled=tk.BooleanVar(master=w,value=bool(current))
    choice=tk.Checkbutton(w,text=tr("Включить для проекта","Enable for project"),variable=enabled,
                          bg="#10101e",fg="white",selectcolor="#353050",activeforeground="white",activebackground="#211e36")
    choice.pack(anchor="w",pady=4)
    if presets:
        label(tr("Из сохранённого состава","From a saved team"))
        preset=ttk.Combobox(w,state="readonly",values=[n+" · "+member_name(m) for n,m in presets])
        preset.pack(fill="x")
    fields=tk.Frame(w,bg="#10101e")
    fields.pack(fill="x",pady=6)
    controls=[]
    for i,(name,values,width) in enumerate(((tr("Сервис","Provider"),client_labels(PROVIDERS),13),
                    (tr("Модель","Model"),(),24),(tr("Усилие","Effort"),team_handoff.EFFORTS,9))):
        tk.Label(fields,text=name,bg="#10101e",fg="#ddd9ff").grid(row=0,column=i,sticky="w")
        item=ttk.Combobox(fields,values=values,width=width,state="readonly") if values else ttk.Entry(fields,width=width)
        item.grid(row=1,column=i,sticky="ew",padx=(0,5),pady=3)
        controls.append(item)
    fields.columnconfigure(1,weight=1)
    provider,model,effort=controls
    def load(m):
        provider.set(team_status.client_label(m["provider"]))
        model.delete(0,"end")
        model.insert(0,m["model"])
        effort.set(m["effort"])
    load(current or dict(provider="Codex",model="",effort="high"))
    if presets:
        def pick(_):
            load(presets[preset.current()][1])
            enabled.set(True)
        preset.bind("<<ComboboxSelected>>",pick)
    label(tr("Укажите точный идентификатор модели из комнаты. Лимиты и число раундов сохраняются. Локальные команды выполняются без ИИ.",
             "Use the exact model ID from the room. Budgets and round counts stay in force. Local commands use no AI."))
    error=label("","#ffac9e")
    def save():
        try:
            target=team_handoff.validate(team_room.member("Expert","writer",client_key(provider.get()),"🦉",
                                           model.get().strip(),effort.get())) if enabled.get() else None
        except ValueError:
            error.configure(text=tr("Проверьте модель и уровень усилия.","Check the model and effort."))
            return
        with q.transaction(room=True) as data:
            data.update(stronger=target)
        w.destroy()
        on_change(target)
    for name,fn,color in ((tr("Сохранить","Save"),save,"#146c60"),(tr("Отмена","Cancel"),w.destroy,"#353050")):
        tk.Button(w,text=name,command=fn,bg=color,fg="white",padx=12,pady=6,relief="flat").pack(side="right",padx=3)
    w.bind("<Escape>",lambda event:w.destroy())
    return w


def assignments(j,tr):
    lines=[resume_notice(tr)] if j.get("auto_resume") else []
    if j.get("fallback"):
        lines.append(backup_notice(j["fallback"],tr))
    def who(m,provider):
        return member_name(m) if m else team_status.client_label(provider)
    crew=j.get("crew",{})
    for name in j["paths"]:
        lines.append(name+" → "+who(crew.get("writers",{}).get(name),j["assignments"][name]))
        if name in j.get("instructions",{}):
            lines.append(j.get("instructions",{})[name])
    lines.append(tr("Ревью · ","Review · ")+who(crew.get("reviewer"),j["reviewer"]))
    for label,m in ((tr("Интеграция","Integration"),j.get("integrator")),
                    (tr("План","Plan"),crew.get("architect"))):
        if m:
            lines.append(label+" · "+who(m,""))
    if j.get("stronger"):
        lines.append(expert_text(j["stronger"],tr))
    return lines


def desktop_notice(tr):
    return tr("Claude Desktop · MCP-клиент с ролью desktop получит задания и выбранный код. После запуска каждой задачи отправьте запрос в чат Claude. Квота Free неизвестна, резерв на неё не действует.",
              "Claude Desktop · An MCP client with the desktop role can receive assigned tasks and selected code. Send the prompt in Claude chat after starting each task. Free usage is unknown and the quota reserve does not apply to it.")


def consent(jobs_list,bins,tr,lang):
    from team_specs import TRUST_RU, TRUST_EN
    lines=[tr("Задачи выполнятся по очереди. Запись правок требует отдельного подтверждения.",
              "Tasks will run in sequence. Saving edits requires separate approval.")]
    if any(not j["local"] for j in jobs_list):
        lines.append(tr("Модели получат выбранные файлы, задания и краткую диагностику. Расходуются квоты.",
                        "Models receive selected sources, tasks and short diagnostics. Calls use your quotas."))
    if DESKTOP in bins or any(DESKTOP in jobs.providers(j) for j in jobs_list):
        lines.insert(0,desktop_notice(tr))
    for index,j in enumerate(jobs_list,1):
        lines.extend(["",f'{index}. '+j["goal"]])
        if j["local"]:
            lines.extend([tr("Локальная команда","Local operation"),*j["paths"]])
        else:
            lines.append(team_budget_view.describe(j["forecast"],j["resources"],j["reserve"],tr,lang,jobs.providers(j)))
            lines.append(tr("Раунды · {}   ","Rounds · {}   ").format(j["rounds"])+
                         team_status.call_limit(j["limit"],j.get("fallback"),tr))
            lines.extend(assignments(j,tr))
        if j["tests"] or j["typecheck"]:
            backends=groups(j["tests"],j["python_runner"],j["js_runner"],j["plugins"],j["paths"])
            lines.append(runner_label(dict(backends=list(backends),plugins=j["plugins"])))
            lines.extend(j["tests"])
            if "specs" in backends:
                lines.insert(0,tr(TRUST_RU,TRUST_EN)+"\n"+", ".join(backends["specs"]))
            if j["npm"]:
                lines.append(tr("Пакеты npm · ","npm packages · ")+str(j["npm"]["count"]))
    lines.extend(["",*(team_status.client_label(k)+" · "+v[0] for k,v in bins.items())])
    return "\n".join(lines)


class Schedule:
    def __init__(self,parent,q,tr,lang,binary,enqueue,refresh):
        self.parent,self.tr,self.lang,self.binary=parent,tr,lang,binary
        self.enqueue,self.refresh=enqueue,refresh
        self.board=jobs.Board(q)
        self.session=None
        self.window=None

    def open(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
        else:
            self.window=team_backlog_view.show(self.parent,self.tr,self.board.rows,self.action)
        return self.window

    def action(self,name,ident,value):
        tr=self.tr
        try:
            self.perform(name,ident,value)
            self.refresh()
        except Exception as exc:
            text={
                "QUEUE_FULL":tr("В очереди уже 32 задания.","The queue already has 32 tasks."),
                "CLEAR_PREVIOUS_JOB":tr("Сначала завершите текущее задание.","Finish the active task first."),
                "QUEUE_CHANGED":tr("Очередь изменилась. Проверьте выбор.","The queue changed. Check your selection."),
                "BAD_FALLBACK":team_status.stage_label("BAD_FALLBACK",tr),
                "NPM_UNAVAILABLE":tr("Проверьте установленные пакеты npm.","Check installed npm packages."),
                "TESTS_CHANGED":tr("Тесты изменились. Выберите их заново.","Tests changed. Select them again."),
                "STALE_REVISION":tr("Исходники изменились. Обновите задание.","Source changed. Refresh the task."),
            }.get(str(exc),str(exc))
            messagebox.showerror("HelioTail",text,parent=self.window)

    def perform(self,name,ident,value):
        b,tr,w=self.board,self.tr,self.window
        if name=="enqueue":
            self.enqueue(value)
        elif name=="start":
            if self.session and self.session.thread.is_alive():
                raise ValueError("CLEAR_PREVIOUS_JOB")
            pending=b.waiting()
            if not pending:
                return
            providers={p for j in pending for p in jobs.providers(j)}
            bins={p:self.binary(p,w) for p in sorted(providers)}
            if not all(bins.values()):
                return
            if team_run_view.confirm_text(w,consent(pending,bins,tr,self.lang),
                   tr("Запустить очередь?","Run queue?"),tr("Запустить","Run"),tr):
                self.session=jobs.Session(b,pending,bins).start()
        elif name=="pause":
            if self.session and self.session.thread.is_alive():
                self.session.pause.set()
                messagebox.showinfo("HelioTail",tr("После текущей задачи очередь остановится.",
                                                     "Queue will pause after the current task."),parent=w)
            else:
                messagebox.showinfo("HelioTail",tr("В этом окне очередь не запущена.","This window has no running queue."),parent=w)
        elif name=="priority":
            b.set_priority(ident,value)
        elif name=="report":
            team_status.report(w,b,ident,tr)
        elif name=="inspect":
            b.inspect(ident)
            w.destroy()
            self.parent.lift()
        elif name=="park":
            b.park(ident)
        elif name=="repeat":
            prepared=b.repeat(ident)
            if team_run_view.confirm_text(w,consent([prepared],{},tr,self.lang),
                    tr("Повторить с текущими файлами?","Repeat with current files?"),tr("В очередь","Add to queue"),tr):
                b.enqueue(prepared,value)
        elif name in ("remove","clear_history"):
            prompt=(tr("Удалить выбранную запись и её черновик?","Remove this record and its draft?")
                    if name=="remove" else tr("Очистить историю этого проекта?","Clear this project's history?"))
            if messagebox.askyesno("HelioTail",prompt,parent=w,default="no"):
                b.remove(ident) if name=="remove" else b.clear_history()

    def poll(self):
        if self.session and not self.session.thread.is_alive():
            s,self.session=self.session,None
            if s.error:
                messagebox.showerror("HelioTail",self.tr("Очередь остановилась. Проверьте состояние заданий.",
                                      "Queue stopped. Check task status.")+" "+s.error,parent=self.parent)
            elif not self.board.q.snapshot():
                self.open().backlog_refresh()
