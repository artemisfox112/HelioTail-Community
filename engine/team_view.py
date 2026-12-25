"""Local-only consent and proposal review for Agent Teams."""
import difflib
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
    label(tr("Подключите два MCP-клиента с ролями writer и reviewer. Оба получат текст файла и задания.",
             "Connect two MCP clients as writer and reviewer. Both receive the file and task text."))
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
        if messagebox.askyesno("HelioTail",tr("Передать файл обоим агентам? Они могут использовать облачные модели.",
                                               "Share the file with both agents? They may use cloud models.")
                                 +"\n"+path.get(),parent=win):
            q.start(path.get(),goal.get("1.0","end").strip(),limit.get())
            refresh()
    def stop():
        if messagebox.askyesno("HelioTail",tr("Отозвать задание и удалить черновик?","Revoke task and discard draft?"),parent=win):
            q.stop(view["job"])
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
           "limit":tr("Лимит исчерпан","Limit reached")}
    def refresh():
        q.call("writer",{"action":"status"})
        j=q.snapshot()
        if j==view and view:
            return
        view.clear()
        view.update(j)
        for w in (pick,start,goal,spin):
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
            if j["state"] in ("writer","reviewer") and not j["lease"]:
                stage+=tr(" · ожидание клиента"," · waiting for client")
            status.configure(text=f"{stage}   {j['percent']}%    ·    {j['calls']} / {j['limit']}")
            body=j["feedback"]+"\n\n"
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
