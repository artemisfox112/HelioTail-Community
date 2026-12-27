"""Per-project resource preferences and immutable job estimates."""
import tkinter as tk
from tkinter import ttk
from controls import ui_px
import team_budget as budget
from team_status import client_label
from team_usage import forecast_label


def labels(tr):
    return dict(custom=tr("Свой режим","Custom"),auto=tr("Автоподбор","Auto team"),
                economy=tr("Экономия","Economy"),speed=tr("Макс. скорость","Max speed"))


def settings(parent,q,tr,on_save):
    data=budget.profile(q)
    dlg=tk.Toplevel(parent,bg="#10101e",padx=18,pady=14)
    dlg.title(tr("Режим и лимиты проекта","Project mode and limits"))
    dlg.transient(parent)
    dlg.grab_set()
    def label(text,color="#ddd9ff"):
        w=tk.Label(dlg,text=text,fg=color,bg="#10101e",anchor="w",justify="left",wraplength=ui_px(dlg,500))
        w.pack(fill="x",pady=2)
        return w
    label(tr("Режим работы","Execution mode"),"#64e6c6")
    names=labels(tr)
    modes=ttk.Combobox(dlg,state="readonly",values=list(names.values()))
    modes.pack(fill="x")
    modes.current(budget.MODES.index(data["mode"]))
    note=label("")
    def explain(*args):
        note.configure(text=[
            tr("Вы выбираете роли и число параллельных исполнителей.","Choose roles and the number of concurrent writers."),
            tr("По сложности задачи подберём роли и до трёх исполнителей.","Choose roles and up to three workers based on complexity."),
            tr("Один поток, сокращённый контекст и обязательное ревью.","One worker at a time, shorter context and mandatory review."),
            tr("До трёх потоков. Для связанных модулей добавим интегратора.","Up to three workers. Add an integrator for related modules.")
        ][modes.current()])
    modes.bind("<<ComboboxSelected>>",explain)
    explain()
    label(tr("Назначения файлов и роли из комнаты имеют приоритет.",
             "File assignments and named room roles take priority."))
    grid=tk.Frame(dlg,bg="#1b192e",padx=8,pady=6)
    grid.pack(fill="x",pady=6)
    for i,text in enumerate((tr("Сервис","Provider"),tr("Пауза, %","Pause, %"),tr("Предупредить, %","Warn, %"))):
        grid.columnconfigure(i,weight=1)
        tk.Label(grid,text=text,fg="#64e6c6",bg="#1b192e").grid(row=0,column=i,padx=6)
    fields={}
    for i,p in enumerate(budget.PROVIDERS,1):
        tk.Label(grid,text=client_label(p),fg="white",bg="#1b192e").grid(row=i,column=0,pady=3)
        for k,key in enumerate(("floors","alerts"),1):
            box=ttk.Spinbox(grid,from_=0,to=99,width=6)
            box.set(data[key][p])
            box.grid(row=i,column=k)
            fields[key,p]=box
    label(tr("Остаток квоты. 0 для паузы — общий резерв, для предупреждения — выключено.",
             "Quota remaining. 0 uses the common reserve for pauses or disables warnings."))
    label(tr("Бюджет в токенах · 0 отключает лимит задания","Token budget · 0 disables the task cap"),"#64e6c6")
    cap=ttk.Entry(dlg)
    cap.insert(0,str(data["cap"]))
    cap.pack(fill="x")
    label(tr("Учитываем расход и прогноз новых запросов. Фактический расход может быть выше.",
             "Counts usage and reserves estimates for new calls. Actual usage can be higher."))
    label(tr('Без ИИ · Заменить точно ["было","стало"]',
             'Offline · Replace exactly ["old","new"]'),"#64e6c6")
    error=label("","#ffac9e")
    row=tk.Frame(dlg,bg="#10101e")
    row.pack(fill="x")
    def save():
        try:
            values={"mode":budget.MODES[modes.current()],"cap":int(cap.get())}
            for key in ("floors","alerts"):
                values[key]={p:int(fields[key,p].get()) for p in budget.PROVIDERS}
            budget.store(q,values)
        except (ValueError,tk.TclError):
            error.configure(text=tr("Укажите 0–99% и бюджет от 0 до 100 000 000.","Enter 0–99% and a budget of 0–100,000,000."))
            return
        dlg.destroy()
        on_save(values)
    for text,action,color in [(tr("Сохранить","Save"),save,"#146c60"),(tr("Отмена","Cancel"),dlg.destroy,"#353050")]:
        tk.Button(row,text=text,command=action,bg=color,fg="white",padx=12,pady=6,relief="flat").pack(side="right",padx=3)
    dlg.bind("<Escape>",lambda event:dlg.destroy())
    return dlg


def describe(f,config,reserve,tr,lang,providers=budget.PROVIDERS):
    name=labels(tr)[config["mode"]]
    if not f["calls"]:
        return tr("Локальная операция · 0 запросов · 0 токенов","Local operation · 0 calls · 0 tokens")
    lines=[name+" · "+forecast_label(f,lang)]
    if f["samples"]>=3:
        lines.append(tr("По предыдущим запускам","Calibrated from prior runs")+f' · {f["samples"]}')
    if f["calls"]>f["first"]:
        lines.append(tr("Ещё до ~{} токенов за повторный раунд","Up to ~{} more tokens per retry").format(f["extra"]))
    if f.get("page_credit"):
        lines.append(tr("До {} доп. запросов на проверку больших правок","Up to {} additional calls for large changes").format(f["page_credit"]))
    if config["cap"]:
        lines.append(tr("Бюджет задания","Task budget")+f' · {config["cap"]}')
    lines.append(tr("Пауза при остатке","Pause at")+" · "+" / ".join(
        client_label(p)+" "+str(budget.floor(config,p,reserve))+"%" for p in budget.PROVIDERS if p in providers))
    return "\n".join(lines)


def warnings(j,tr):
    config=j.get("resources")
    if not config:
        return ""
    low=[]
    for p,values in j.get("quotas",{}).items():
        threshold=config["alerts"].get(p,25)
        if threshold and any(type(v[0]) in (int,float) and v[0]<=threshold for v in values.values()):
            low.append(client_label(p))
    return tr("Мало квоты · ","Low quota · ")+", ".join(low) if low else ""
