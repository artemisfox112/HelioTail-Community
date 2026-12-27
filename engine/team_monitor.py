"""Owner-only, live task view. No provider prompts, command lines or logs."""
import time
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from controls import BG, INK, MUTED, PANEL, team_geometry, ui_px, work_area
from team_clients import DESKTOP
import team_load
import team_memory_guard
import team_run_view
from team_status import client_label, role_label, transfers
import team_switch

MINT="#65e3c2"
DASH="—"


def quota(windows,now):
    """The tightest unexpired window. Missing or stale data is not zero."""
    if not windows:
        return DASH
    for left,reset in windows.values():
        if (type(left) not in (int,float) or not 0<=left<=100 or
                type(reset) not in (int,float) or not now<reset<now+32*86400):
            return DASH
    return f"{min(w[0] for w in windows.values()):g}%"


def _tasks(j):
    crew=j.get("crew",{})
    if crew.get("architect"):
        m=crew["architect"]
        yield "architect","",m["provider"],m,bool(j.get("advice"))
    for path in j["paths"]:
        provider=j["assignments"][path]
        m=crew.get("writers",{}).get(path,{})
        done=path not in j["active"] or path in j["partial"]
        yield "writer",path,provider,m,done
    if j.get("integrator"):
        m=j["integrator"]
        yield "integrator","",m["provider"],m,j["integrated"]
    yield "reviewer","",j["reviewer"],crew.get("reviewer",{}),False


def rows(j,samples,tr,now):
    """Stable role and path keys keep selection tied to one unit of work."""
    if not j.get("assignments") or j.get("local"):
        return []
    active=j["state"] in ("writer","reviewer")
    running={(r["role"],r["path"]):r for r in j["history"][j.get("resume_from_call",0):]
             if active and not r.get("finished") and not r.get("decision") and not r.get("revoked")
             and r.get("round")==j["round"] and r.get("version")==j["version"]}
    measured={(r["role"],r["path"],r["provider"]):r for r in samples if active}
    result=[]
    for role,path,target,profile,done in _tasks(j):
        call=running.get((role,path),{})
        provider=call.get("provider",target)
        load=measured.get((role,path,provider),{})
        if call:
            state=tr("В работе","Working")
            if provider==DESKTOP and j.get("stage")=="DESKTOP_WAITING":
                state=tr("Ждёт чат","Needs chat")
        elif done or j["state"]=="ready":
            state=tr("Готово","Done")
        elif not active:
            state=tr("Пауза","Paused") if j["state"]=="paused" else tr("Остановлено","Stopped")
        elif load and role!="reviewer":
            state=tr("Запуск","Starting")
        else:
            state=tr("Ожидает","Waiting")
        label=role_label(role,tr)
        task=path or {"reviewer":tr("Проверить правки","Check edits"),
                      "architect":tr("Составить план","Plan work"),
                      "integrator":tr("Объединить правки","Merge edits")}.get(role,DASH)
        cpu,mib=load.get("cpu"),load.get("mib")
        left=quota(j["quotas"].get(provider),now) if provider!=DESKTOP else DASH
        values=(client_label(provider),label,task,state,left,
                DASH if cpu is None else f"{cpu}%",DASH if mib is None else str(mib))
        details=[profile.get("name"),call.get("model") or profile.get("model"),task]
        if target!=provider:
            details.append(tr("Далее ","Next ")+client_label(target))
        if call.get("started"):
            details.append(str(max(0,int(now-call["started"])))+tr(" с"," s"))
        result.append(dict(key=(role,path),values=values,busy=bool(call),
                           details=" · ".join(filter(None,details))))
    return result


def _text(box,value):
    if box.get("1.0","end-1c")!=value:
        box.configure(state="normal")
        box.delete("1.0","end")
        box.insert("1.0",value)
        box.configure(state="disabled")


class Monitor:
    def __init__(self,parent,q,tr,alerts,enabled):
        self.parent,self.q,self.tr=parent,q,tr
        self.alerts,self.enabled=alerts,enabled
        self.window=None

    def open(self):
        if self.window and self.window.winfo_exists():
            self.window.deiconify()
            self.window.lift()
            return
        tr=self.tr
        w=self.window=tk.Toplevel(self.parent,bg=BG)
        w.title("HelioTail · "+tr("Монитор команды","Team monitor"))
        team_geometry(w,856,552)
        x,y=work_area(w)
        w.minsize(min(ui_px(w,730),x-30),min(ui_px(w,435),y-60))
        w.bind("<Escape>",lambda event:w.destroy())
        body=tk.Frame(w,bg=BG)
        body.pack(fill="both",expand=True,padx=15,pady=12)
        body.columnconfigure(0,weight=1)
        body.rowconfigure(2,weight=3)
        body.rowconfigure(7,weight=2)

        def bar(n):
            line=tk.Frame(body,bg=BG)
            line.grid(row=n,column=0,sticky="ew",pady=3)
            return line

        def label(parent,text,color=INK,size=10,bold=False):
            return tk.Label(parent,bg=BG,fg=color,text=text,anchor="w",
                            font=("Segoe UI",size,"bold" if bold else "normal"))

        header=bar(0)
        label(header,tr("Монитор команды","Team monitor"),size=15,bold=True).pack(side="left")
        tk.Button(header,text=tr("Закрыть","Close"),bg="#353050",fg=INK,relief="flat",
                  command=w.destroy,padx=10,pady=5).pack(side="right")
        self.alert_toggle=tk.Checkbutton(header,text=tr("Уведомления","Notifications"),
                variable=self.enabled,command=self.alerts.clear,fg=INK,bg=BG,
                activebackground=BG,activeforeground=INK,selectcolor=PANEL)
        self.alert_toggle.pack(side="right",padx=10)
        self.summary=label(body,"",MINT,bold=True)
        self.summary.grid(row=1,sticky="ew",pady=(4,9))
        grid=tk.Frame(body,bg=PANEL)
        grid.grid(row=2,sticky="nsew")
        style=ttk.Style(w)
        style.layout("Monitor.Treeview",[("Treeview.treearea",{"sticky":"nswe"})])
        style.layout("Monitor.Treeview.Heading",[("Treeheading.padding",{
            "sticky":"nswe","children":[("Treeheading.text",{"sticky":"we"})]})])
        style.configure("Monitor.Treeview.Heading",foreground=MUTED,background=PANEL,padding=(4,5))
        style.configure("Monitor.Treeview",background=PANEL,fieldbackground=PANEL,foreground=INK,
                        rowheight=ui_px(w,29),font=("Segoe UI",10))
        style.map("Monitor.Treeview",background=[("selected","#523bae")],foreground=[("selected","white")])
        columns=(("agent",tr("Клиент","Client"),132),("role",tr("Роль","Role"),103),
                 ("task",tr("Задача","Task"),158),("state",tr("Статус","Status"),106),
                 ("left",tr("Остаток","Quota left"),87),("cpu",tr("ЦП","CPU"),57),
                 ("ram",tr("МиБ","MiB"),64))
        tree=self.tree=ttk.Treeview(grid,show="headings",selectmode="browse",height=4,
                        columns=[col[0] for col in columns],style="Monitor.Treeview")
        for key,title,width in columns:
            align="e" if key in ("cpu","ram","left") else "w"
            tree.heading(key,text=title,anchor=align)
            tree.column(key,width=ui_px(w,width),stretch=key=="task",anchor=align)
        tree.tag_configure("busy",foreground=MINT)
        scroll=ttk.Scrollbar(grid,command=tree.yview)
        scroll.pack(side="right",fill="y")
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left",fill="both",expand=True,padx=6)
        tree.bind("<<TreeviewSelect>>",lambda _:self.select())
        self.detail=ScrolledText(body,height=2,width=1,wrap="char",fg=INK,bg=PANEL,relief="flat",
                                 font=("Segoe UI",10),padx=8,pady=4,state="disabled")
        self.detail.grid(row=3,sticky="ew",pady=3)
        actions=bar(4)
        self.switch=tk.Button(actions,text=tr("Передать…","Reassign…"),command=self.assign,
                bg="#6244d6",fg=INK,disabledforeground=MUTED,padx=12,pady=6,relief="flat")
        self.switch.pack(side="right")
        self.target=ttk.Combobox(actions,state="disabled",width=15)
        self.target.pack(side="right",padx=8)
        self.help=label(actions,"",MUTED,9)
        self.help.pack(side="left",fill="x",expand=True)
        self.info=label(body,"",MINT,9)
        self.info.grid(row=5,sticky="ew")
        label(body,tr("История передач","Handoff history"),bold=True).grid(row=6,sticky="ew",pady=(7,3))
        self.log=ScrolledText(body,width=1,height=3,font=("Segoe UI",10),wrap="word",relief="flat",
                              bg=PANEL,fg=INK,padx=9,pady=6,state="disabled")
        self.log.grid(row=7,sticky="nsew")
        label(body,tr("Остаток квоты по последней проверке · ЦП и память процессов CLI · Прочерк означает, что данных нет",
                      "Last reported quota · CLI process CPU and memory · A dash means no data"),MUTED,9).grid(
                          row=8,sticky="ew",pady=(7,0))
        self.job={}
        self.result={}
        self.selection=None
        self.refresh(self.q.snapshot())

    def refresh(self,j):
        if not self.window or not self.window.winfo_exists():
            return
        tr=self.tr
        data=rows(j,team_load.snapshot(j) if j.get("runner") else [],tr,time.time())
        free=team_memory_guard.available_mib()
        cpu=team_load.system_cpu()
        stats=[tr("ЦП компьютера ","System CPU ")+(DASH if cpu is None else f"{cpu}%"),
               tr("Свободно ","Free ")+(DASH if free is None else str(free)+tr(" МиБ"," MiB"))]
        if j.get("assignments"):
            stats.append(tr("Раунд ","Round ")+str(j["round"])+"/"+str(j["rounds"]))
            if j.get("cpu_guard",{}).get("active") or j.get("memory",{}).get("limited"):
                stats.append(tr("Экономный режим","Economy mode"))
        else:
            stats.append(tr("Ожидание задания","Waiting for task"))
        self.summary.configure(text="    ·    ".join(stats))
        tree=self.tree
        if self.job.get("job")!=j.get("job"):
            tree.delete(*tree.get_children())
            self.info.configure(text="")
            self.selection=None
        # The parent mutates its view in place, including during confirmation.
        self.job=dict(j)
        self.offers={(r,p):(src,targets) for r,p,src,targets in team_switch.choices(j)}
        self.result={}
        for i,row in enumerate(data):
            iid=str(i)
            self.result[iid]=row
            options=dict(values=row["values"],tags=("busy",) if row["busy"] else ())
            if tree.exists(iid):
                tree.item(iid,**options)
            else:
                tree.insert("","end",iid=iid,**options)
        for iid in tree.get_children()[len(data):]:
            tree.delete(iid)
        if data and not tree.selection():
            tree.selection_set(next((i for i,r in self.result.items() if r["busy"]),"0"))
        self.select()
        _text(self.log,"\n".join(transfers(j,tr)) or tr("Передач пока нет","No handoffs yet"))

    def select(self):
        tr=self.tr
        item=self.result.get(next(iter(self.tree.selection()),""))
        key=item["key"] if item else None
        _text(self.detail,item["details"] if item else tr("Здесь появятся этапы автоматического задания.",
                                                         "Automatic task steps will appear here."))
        offer=self.offers.get(key)
        if (key,offer)!=self.selection:
            self.selection=(key,offer)
            self.target.set("")
            self.target.configure(values=tuple(map(client_label,offer[1])) if offer else (),
                                  state="readonly" if offer else "disabled")
            if offer:
                self.target.current(0)
            self.switch.configure(state="normal" if offer else "disabled")
            self.help.configure(text=tr("Выберите клиента для следующего запроса","Choose a client for the next request")
                                if offer else tr("Для этого этапа замена недоступна","No reassignment available for this step"))

    def assign(self):
        key,offer=self.selection
        index=self.target.current()
        if not offer or index<0:
            return
        tr=self.tr
        role,path=key
        source,targets=offer
        target=targets[index]
        expected=self.job
        question="\n".join(filter(None,(role_label(role,tr),path,client_label(source)+" → "+client_label(target),"",
            tr("Новый клиент получит выбранные файлы и контекст задачи. Он выберет модель по умолчанию. "
               "Текущий запрос завершит прежний агент.",
               "The new client will receive selected files and task context and use its default model. "
               "The original agent finishes any request already sent."),
            tr("Автопродолжение отключится.","Auto-resume will turn off.") if expected.get("auto_resume") else "",
            tr("Задание останется на паузе.","The job stays paused.") if expected["state"]=="paused" else "")))
        if not team_run_view.confirm_text(self.window,question,tr("Передать этап?","Reassign step?"),
                                          tr("Передать","Reassign"),tr):
            return
        try:
            team_switch.request(self.q,expected,role,path,target)
        except (ValueError,InterruptedError):
            self.info.configure(fg="#ffce88",text=tr("Этап изменился. Проверьте выбор ещё раз.",
                                                      "Step changed. Check the selection again."))
        else:
            self.info.configure(fg=MINT,text=tr("Назначение изменено.","Assignment updated."))
        self.refresh(self.q.snapshot())
