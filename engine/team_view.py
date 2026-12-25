"""Local-only consent and proposal review for Agent Teams."""
import difflib
from datetime import datetime
import os
from team_auto import Run
from team_clients import executable
from team_usage import usage_label
import tkinter as tk
from tkinter import filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
from pathlib import Path
from agent_teams import Queue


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
    win=tk.Toplevel(parent)
    win.title("HelioTail · Agent Teams · beta.16")
    win.geometry(f"{min(780,win.winfo_screenwidth()-60)}x{min(630,win.winfo_screenheight()-100)}")
    win.configure(bg="#10101e")
    pad=tk.Frame(win,bg="#10101e")
    pad.pack(fill="both",expand=True,padx=16,pady=12)
    def label(value,color="#ddd9ff"):
        w=tk.Label(pad,text=value,bg="#10101e",fg=color,anchor="w",justify="left",wraplength=660)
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
            messagebox.showerror("HelioTail",str(exc),parent=win)
    label("Agent Teams   /   "+str(ws.root),"#64e6c6")
    mode=tk.Frame(pad,bg="#10101e")
    mode.pack(fill="x",pady=4)
    automatic=tk.BooleanVar(value=False)
    reserve=tk.IntVar(value=10)
    toggle=tk.Checkbutton(mode,variable=automatic,bg="#10101e",fg="white",selectcolor="#353050",
                          text=tr("Авто · Codex → Gemini","Auto · Codex → Gemini"),
                          activebackground="#211e36",activeforeground="white")
    toggle.pack(side="left")
    tk.Label(mode,text=tr("Резерв квоты, %","Quota reserve, %"),bg="#10101e",fg="#ddd9ff").pack(side="left",padx=6)
    quota_spin=tk.Spinbox(mode,from_=1,to=99,textvariable=reserve,width=4,state="disabled")
    quota_spin.pack(side="left")
    hint=label("")
    def explain(*_):
        if automatic.get():
            hint.configure(text=tr("Codex готовит правку, Gemini проверяет. При неизвестной квоте работа приостановится.",
                                   "Codex drafts, Gemini reviews. Missing quota data pauses work."))
        else:
            hint.configure(text=tr("Ручной режим · подключите два MCP-клиента с ролями writer и reviewer.",
                                   "Manual mode · connect two MCP clients as writer and reviewer."))
        quota_spin.configure(state="normal" if automatic.get() else "disabled")
    automatic.trace_add("write",explain)
    explain()
    binaries={}
    running=[]
    path=tk.StringVar()
    def choose():
        file=filedialog.askopenfilename(parent=win,initialdir=ws.root)
        if file:
            path.set(Path(file).relative_to(ws.root).as_posix())
    line=tk.Frame(pad,bg="#10101e")
    line.pack(fill="x")
    pick=button(line,tr("Файл…","File…"),choose)
    tk.Label(line,textvariable=path,bg="#10101e",fg="white").pack(side="left")
    label(tr("Задание · до 2 000 символов","Task · up to 2,000 characters"))
    goal=tk.Text(pad,height=3,wrap="word",bg="#211e36",fg="white",insertbackground="white")
    goal.pack(fill="x")
    actions=tk.Frame(pad,bg="#10101e")
    actions.pack(fill="x",pady=7)
    limit=tk.IntVar(value=4)
    tk.Label(actions,text=tr("Лимит этапов","Stage limit"),bg="#10101e",fg="white").pack(side="left")
    spin=tk.Spinbox(actions,from_=2,to=6,textvariable=limit,width=3)
    spin.pack(side="left",padx=4)
    status=label("","#64e6c6")
    preview=ScrolledText(pad,bg="#1b192e",fg="white",font=("Consolas",10),wrap="word",state="disabled")
    preview.pack(fill="both",expand=True)
    view={}
    def submit():
        use_auto=automatic.get()
        cap=limit.get()
        percent=reserve.get() if use_auto else None
        name=path.get()
        request=goal.get("1.0","end").strip()
        if not name or not request:
            raise ValueError(tr("Выберите файл и введите задание.","Select a file and enter the task."))
        if use_auto:
            if cap not in (2,4,6):
                raise ValueError(tr("Для парной работы выберите 2, 4 или 6 этапов.",
                                    "For paired work choose 2, 4 or 6 stages."))
            for provider,var,exe in (("Codex","HELIOTAIL_CODEX","codex.exe"),("Gemini","HELIOTAIL_AGY","agy.exe")):
                if provider not in binaries:
                    file=os.environ.get(var) or filedialog.askopenfilename(
                        parent=win,title=provider,filetypes=[(provider,exe)])
                    if not file:
                        return
                    if Path(file).resolve().is_relative_to(ws.root):
                        raise ValueError("CLI_INSIDE_PROJECT")
                    binaries[provider]=executable(file,provider)
            prompt=tr("Отправить файл и задание в Codex и Gemini? Запросы расходуют квоты аккаунтов.",
                      "Send this file and task to Codex and Gemini? Requests use your account quotas.")
            prompt+="\n"+tr("Этапов до","Max stages")+f" {cap} · "+tr("резерв","reserve")+f" {percent}%"
            prompt+="\n"+"\n".join(item[0] for item in binaries.values())
        else:
            prompt=tr("Передать файл обоим агентам? Они могут использовать облачные модели.",
                      "Share the file with both agents? They may use cloud models.")
        if messagebox.askyesno("HelioTail",prompt+"\n"+name,parent=win):
            ident=q.start(name,request,cap,reserve=percent)
            if use_auto:
                running[:]=[Run(q,ident,binaries).start()]
            refresh()
    def stop():
        current=view["job"]
        if messagebox.askyesno("HelioTail",tr("Отозвать задание и удалить черновик?","Revoke task and discard draft?"),parent=win):
            q.stop(current)
            if running and running[0].job==current:
                running[0].cancel.set()
            refresh()
    def apply():
        job,draft=view["job"],view["draft"]
        if messagebox.askyesno("HelioTail",tr("Применить показанные изменения?","Apply the displayed changes?")
                               +"\n"+view["path"],parent=win):
            q.apply(job,draft)
            refresh()
    start=button(actions,tr("Начать","Start"),submit,"#6444bf")
    cancel=button(actions,tr("Остановить","Stop"),stop)
    save=button(actions,tr("Применить","Apply"),apply,"#146c60")
    names={"writer":tr("Исполнитель","Writer"),"reviewer":tr("Проверка","Reviewer"),
           "ready":tr("Ждёт подтверждения","Awaiting approval"),"expired":tr("Время истекло","Expired"),
           "limit":tr("Лимит исчерпан","Limit reached"), "paused":tr("Пауза","Paused")}
    def refresh():
        q.call("writer",{"action":"status"})
        j=q.snapshot()
        if j==view and view:
            return
        view.clear()
        view.update(j)
        if j:
            automatic.set("reserve" in j)
            if automatic.get():
                reserve.set(j["reserve"])
        quota_spin.configure(state="normal" if automatic.get() and not j else "disabled")
        for w in (pick,start,goal,spin,toggle):
            w.configure(state="disabled" if j else "normal")
        cancel.configure(state="normal" if j else "disabled")
        save.configure(state="disabled")
        body=""
        if j:
            path.set(j["path"])
            limit.set(j["limit"])
            goal.configure(state="normal")
            goal.delete("1.0","end")
            goal.insert("1.0",j["goal"])
            goal.configure(state="disabled")
            stage=names[j["state"]]
            if "reserve" in j:
                if j["state"] in ("writer","reviewer","paused"):
                    stage+=" · "+j.get("provider","")+" · "+{
                        "preflight":tr("подключение","connecting"),
                        "connecting":tr("подключение","connecting"),
                        "starting":tr("запуск","starting"),
                        "asking":tr("ждём ответ","waiting"),
                        "checked":tr("проверено","checked"),
                        "quota":tr("проверка квоты","checking quota"),
                        "RESERVE_REACHED":tr("достигнут резерв","reserve reached"),
                        "RUN_INTERRUPTED":tr("сеанс прерван","run interrupted"),
                        "GEMINI_UNAVAILABLE_HERE":tr("сервис недоступен в регионе","service unavailable in region"),
                        "STALE_REVISION":tr("исходный файл изменился","source changed"),
                        "BAD_RESPONSE":tr("некорректный ответ модели","invalid response"),
                        "QUOTA_MISSING":tr("нет данных о квоте","quota unavailable"),
                        "QUOTA_STALE":tr("данные устарели","stale quota")}.get(j["stage"],j["stage"])
                remaining=[]
                for provider,windows in j["quotas"].items():
                    parts=[str(k)+" "+str(v[0])+"%" for k,v in windows.items()]
                    remaining.append(provider+" "+(", ".join(parts) or "?"))
                hint.configure(text=tr("Перед запросом · ","Preflight · ")+"   ".join(remaining)+
                               "   ·   "+usage_label(j["history"],lang))
            elif j["state"] in ("writer","reviewer") and not j["lease"]:
                stage+=tr(" · ожидание клиента"," · waiting for client")
            progress="" if "reserve" in j else f" {j['percent']}%"
            status.configure(text=f"{stage}{progress}    ·    {j['calls']} / {j['limit']}")
            if j["state"]=="paused":
                body+=tr("Новых запросов не будет. Сохраните нужный текст перед остановкой задания.",
                         "No further calls. Copy any text you need before discarding this task.")+"\n"
            for provider,windows in j.get("quotas",{}).items():
                for period,(left,reset) in windows.items():
                    if type(reset) in (float,int) and 0<reset<4102444800:
                        stamp=datetime.fromtimestamp(reset).strftime("%d.%m %H:%M")
                        body+=f"{provider} · {period} · {left}% · "+tr("сброс ","reset ")+stamp+"\n"
            for rec in j.get("history",[]):
                body+=rec["provider"]+" / "+rec["model"]+" · "+usage_label([rec],lang)+"\n"
            body+=j["feedback"]+"\n\n"
            try:
                _,original=q.source(j)
            except (OSError,ValueError):
                body+=tr("Исходник изменился или недоступен. Создайте задание заново.",
                         "Source changed or unavailable. Start a new task.")
            else:
                if j["draft"]:
                    body+="\n".join(difflib.unified_diff([repr(x) for x in original.splitlines(True)],
                                             [repr(x) for x in j["draft"].splitlines(True)],
                                             fromfile=j["path"],tofile="draft",lineterm=""))
                    if j["state"]=="ready":
                        save.configure(state="normal")
        else:
            explain()
            status.configure(text=tr("Нет активных заданий","No active task"))
        preview.configure(state="normal")
        preview.delete("1.0","end")
        preview.insert("1.0",body)
        preview.configure(state="disabled")
    def tick():
        try:
            refresh()
        except Exception as exc:
            status.configure(text=str(exc))
            save.configure(state="disabled")
            view.clear()
        win._team_timer=win.after(1200,tick)
    def cancel_timer(event):
        if event.widget is win and getattr(win,"_team_timer",None):
            win.after_cancel(win._team_timer)
    win.bind("<Destroy>",cancel_timer,add="+")
    tick()
    return win
