"""Project queue and history. Only the owner callbacks may dispatch work."""
from datetime import datetime
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from controls import team_geometry, ui_px
from team_usage import queue_totals
import team_status

BG="#10101e"
CARD="#201e36"
MINT="#64e6c6"
VIOLET="#6349cb"
TERMINAL=("ready","limit","expired")


def show(parent,tr,fetch,action):
    win=tk.Toplevel(parent,bg=BG)
    win.title("HelioTail · "+tr("Очередь и история","Queue and history"))
    team_geometry(win,810,555)
    body=tk.Frame(win,bg=BG)
    body.pack(fill="both",expand=True,padx=14,pady=10)
    body.columnconfigure(0,weight=1)
    body.rowconfigure(4,weight=3)
    body.rowconfigure(5,weight=2)
    priorities=(tr("Низкий","Low"),tr("Обычный","Normal"),tr("Высокий","High"))
    states=dict(waiting=tr("В очереди","Queued"),writer=tr("В работе","Writing"),
                reviewer=tr("Проверка","In review"),paused=tr("Пауза","Paused"),
                ready=tr("Готово","Ready"),limit=tr("Лимит","Limit reached"),
                expired=tr("Срок истёк","Expired"),applying=tr("Запись","Applying"),
                recovery=tr("Восстановление","Recovery"),applied=tr("Применено","Applied"),
                stopped=tr("Остановлено","Stopped"))
    rows={}
    buttons={}
    timer=None
    busy=False
    available=True

    def timestamp(r,fmt):
        return datetime.fromtimestamp(r["created"]).strftime(fmt) if r["created"] else "—"

    def row(index):
        frame=tk.Frame(body,bg=BG)
        frame.grid(row=index,sticky="ew",pady=3)
        return frame

    def button(frame,name,text,color="#353050",side="left"):
        b=tk.Button(frame,text=text,command=lambda:invoke(name),bg=color,fg="white",
                    activebackground=MINT,activeforeground=BG,disabledforeground="#aaa5bb",
                    relief="flat",padx=8,pady=5)
        b.pack(side=side,padx=2)
        buttons[name]=b

    def label(frame,text,fg="#ddd9ff"):
        w=tk.Label(frame,text=text,bg=BG,fg=fg,anchor="w")
        w.pack(side="left",padx=3)
        return w

    header=row(0)
    counts=label(header,"",MINT)
    button(header,"clear_history",tr("Очистить историю","Clear history"),side="right")
    help_text=tr("Задачи выполняются по одной. Правки применяются с вашего подтверждения.",
                 "Tasks run one at a time. Changes require your approval before saving.")
    note=tk.Label(body,bg=BG,fg="#ddd9ff",anchor="w",justify="left",text=help_text)
    note.grid(row=1,sticky="ew",padx=3)
    note.bind("<Configure>",lambda e:note.configure(wraplength=max(1,e.width-4)))
    controls=row(2)
    label(controls,tr("Приоритет","Priority"))
    priority=ttk.Combobox(controls,state="readonly",values=priorities,width=10)
    priority.current(1)
    priority.pack(side="left",padx=4)
    button(controls,"enqueue",tr("В очередь","Add to queue"),VIOLET)
    button(controls,"priority",tr("Изменить","Change"))
    button(controls,"pause",tr("Пауза после задачи","Pause after task"),side="right")
    button(controls,"start",tr("Запустить очередь","Run queue"),"#146c60","right")
    filters=row(3)
    label(filters,tr("Поиск по задаче и файлам","Search task and files"))
    query=tk.StringVar(master=win)
    scope=ttk.Combobox(filters,state="readonly",width=13,
                       values=(tr("Все задачи","All tasks"),tr("Очередь","Queue"),tr("История","History")))
    scope.current(0)
    scope.pack(side="right",padx=2)
    search=win.backlog_search=tk.Entry(filters,textvariable=query,bg=CARD,fg="white",
                                       insertbackground=MINT,relief="flat")
    search.pack(side="left",fill="x",expand=True,padx=5,ipady=4)
    grid=tk.Frame(body,bg=BG)
    grid.grid(row=4,sticky="nsew",pady=5)
    style=ttk.Style(win)
    # Vista draws a white native field beneath empty rows. Use the plain
    # field and header only for this widget, without switching the Tk theme.
    style.layout("Backlog.Treeview",[("Treeview.treearea",{"sticky":"nswe"})])
    style.layout("Backlog.Treeview.Heading",[("Treeheading.padding",{
        "sticky":"nswe","children":[("Treeheading.text",{"sticky":"we"})]})])
    style.configure("Backlog.Treeview.Heading",foreground=MINT,background=CARD,padding=(4,4))
    style.configure("Backlog.Treeview",background=CARD,fieldbackground=CARD,foreground="white",
                    rowheight=ui_px(win,27),font=("Segoe UI",10))
    style.map("Backlog.Treeview",background=[("selected",VIOLET)],foreground=[("selected","white")])
    tree=win.backlog_tree=ttk.Treeview(grid,show="headings",selectmode="browse",height=5,
                                    columns=("task","state","priority","date"),style="Backlog.Treeview")
    for key,text,width in (("task",tr("Задача","Task"),325),("state",tr("Статус","Status"),160),
                           ("priority",tr("Приоритет","Priority"),105),("date",tr("Создано","Created"),132)):
        tree.heading(key,text=text,anchor="w")
        tree.column(key,width=ui_px(win,width),stretch=key=="task",minwidth=ui_px(win,60))
    tree.tag_configure("active",foreground=MINT)
    tree.tag_configure("history",foreground="#bcb8d1")
    scroll=ttk.Scrollbar(grid,command=tree.yview)
    scroll.pack(side="right",fill="y")
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(fill="both",expand=True)
    details=ScrolledText(body,width=20,height=4,state="disabled",wrap="word",relief="flat",
                         font=("Segoe UI",10),bg=CARD,fg="white",padx=9,pady=6)
    details.grid(row=5,sticky="nsew",pady=4)
    footer=row(6)
    button(footer,"inspect",tr("Открыть","Open"),VIOLET)
    button(footer,"park",tr("Отложить","Put back"))
    button(footer,"repeat",tr("Повторить","Repeat"))
    button(footer,"report",tr("Статистика","Statistics"),"#304d6c")
    button(footer,"remove",tr("Удалить","Remove"))
    tk.Button(footer,text=tr("Закрыть","Close"),bg="#353050",fg="white",relief="flat",
              padx=8,pady=5,command=win.destroy).pack(side="right",padx=2)

    def selected():
        ids=tree.selection()
        return rows.get(ids[0]) if ids else None

    def update(*_):
        item=selected()
        active=any(r["active"] for r in rows.values())
        used,pending,archived=queue_totals(rows.values())
        counts.configure(text=tr("Задач {} / 32   ·   Ожидают {}   ·   История {}",
                                 "Tasks {} / 32   ·   Waiting {}   ·   History {}").format(used,pending,archived))
        result=item and item["state"] in TERMINAL and not item["archived"]
        allowed=dict(enqueue=not active and used<32,start=pending and not active,
                     pause=active and pending,clear_history=archived,
                     priority=item and item["state"]=="waiting" and not item["active"],
                     inspect=result and not active,park=result and item["active"] and item.get("parkable",False),
                     repeat=item and not item["active"] and (result or item["archived"]) and used<32,
                     report=item and item["state"]!="waiting",
                     remove=item and not item["active"])
        for key,b in buttons.items():
            b.configure(state="normal" if allowed[key] and available and not busy else "disabled")
        if item:
            stamp=timestamp(item,"%d.%m.%Y %H:%M")
            lines=[stamp+"  ·  "+states.get(item["state"],item["state"])+
                   tr("  ·  Запросов {}  ·  Передач {}","  ·  Calls {}  ·  Handoffs {}").format(
                       item["calls"],item["handoffs"]+len(item.get("failovers",()))),item["goal"]]
            lines[1:1]=team_status.resource_lines(item,tr)
            why=team_status.reason(item,tr)
            if why:
                lines.insert(1,why)
            for name,key in ((tr("Файлы","Files"),"paths"),(tr("Тесты","Tests"),"tests")):
                if item[key]:
                    lines.append(name+"  ·  "+"  ·  ".join(item[key]))
            value="\n".join(lines)
        elif rows:
            value=tr("Нет подходящих задач.","No matching tasks.")
        else:
            value=tr("Выберите файлы и введите задание в Agent Teams. Затем нажмите «В очередь».",
                     "Choose files and enter a task in Agent Teams, then click Add to queue.")
        if details.get("1.0","end-1c")!=value:
            details.configure(state="normal")
            details.delete("1.0","end")
            details.insert("1.0",value)
            details.configure(state="disabled")
            details.yview_moveto(0)

    def render(*_):
        needle=query.get().strip().casefold()
        previous=tree.selection()
        top=tree.yview()[0]
        tree.delete(*tree.get_children())
        for key,r in rows.items():
            if scope.current() and r["archived"]!=(scope.current()==2):
                continue
            if needle and not any(needle in s.casefold() for s in (r["goal"],*r["paths"],*r["tests"])):
                continue
            stamp=timestamp(r,"%d.%m  %H:%M")
            values=(" ".join(r["goal"].split())[:160],states.get(r["state"],r["state"]),
                    priorities[r["priority"]],stamp)
            tag="active" if r["active"] else "history" if r["archived"] else "pending"
            tree.insert("","end",iid=key,values=values,tags=(tag,))
        if tree.get_children():
            keep=previous and tree.exists(previous[0])
            target=previous[0] if keep else tree.get_children()[0]
            tree.selection_set(target)
            tree.focus(target)
            tree.yview_moveto(top if keep else 0)
        update()

    def refresh():
        nonlocal available
        if busy:
            return
        try:
            data=fetch()
        except Exception:
            available=False
            note.configure(text=tr("Не удалось обновить очередь. Повторяем…",
                                   "Unable to refresh the queue. Retrying…"),fg="#ffac9e")
            update()
            return
        available=True
        note.configure(text=help_text,fg="#ddd9ff")
        if list(rows.values())!=data:
            rows.clear()
            rows.update((r["job"],r) for r in data)
            render()
        else:
            update()

    def invoke(name):
        nonlocal busy
        if busy or not available or buttons[name]["state"]=="disabled":
            return
        job=None if name in ("enqueue","start","pause","clear_history") else selected()["job"]
        value=priority.current() if name in ("enqueue","priority","repeat") else None
        busy=True
        update()
        try:
            action(name,job,value)
        finally:
            busy=False
            if win.winfo_exists():
                refresh()

    def tick():
        nonlocal timer
        refresh()
        timer=win.after(1500,tick)

    def cleanup(event):
        if event.widget is win and timer:
            win.after_cancel(timer)

    win.backlog_refresh=refresh
    win.backlog_close=win.destroy
    win.bind("<Destroy>",cleanup,add="+")
    win.bind("<Escape>",lambda event:win.destroy())
    win.bind("<Control-f>",lambda event:search.focus_set())
    query.trace_add("write",render)
    scope.bind("<<ComboboxSelected>>",render)
    tree.bind("<<TreeviewSelect>>",update)
    tree.bind("<Double-1>",lambda event:buttons["inspect"].invoke() if tree.identify_row(event.y) else None)
    tick()
    return win
