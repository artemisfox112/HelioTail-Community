"""Local planning first. Only send the displayed list on explicit request."""
from queue import Queue
from threading import Event, Thread
import tkinter as tk
from controls import team_geometry,ui_px
from tkinter import ttk, messagebox

from team_clients import ProviderError
from team_discovery import discover
from team_parts import MAX_FILES
from team_clients import DESKTOP, PROVIDERS, SPLIT_PROVIDERS, TEAM_PROVIDERS
from team_files import MAX_TOTAL, check_tasks, read_set
from team_planner import refine
from team_status import stage_label, client_label
from team_panel import client_key, client_labels
from team_usage import usage_label


def suggest(rows, writer):
    """Use strong local matches and balance by file size within the allowed pool."""
    pool=SPLIT_PROVIDERS if writer=="Split" else (writer,)
    work=dict.fromkeys(pool,0)
    chosen={}
    highest=max((r["score"] for r in rows),default=0)
    minimum=max(1,highest//4 if len(rows)<=6 else (3*highest+4)//5)
    total=0
    for row in rows:
        if len(chosen)==MAX_FILES or row["score"]<minimum or total+row["size"]>MAX_TOTAL:
            continue
        provider=min(pool,key=work.get)
        chosen[row["path"]]=provider
        total+=row["size"]
        work[provider]+=max(1,row["size"])
    return chosen


class PlanWindow:
    def __init__(self,parent,ws,tr,lang,goal,options,reserve,binary,accept,excluded=()):
        self.ws,self.tr,self.lang,self.goal=ws,tr,lang,goal
        self.options,self.reserve,self.binary,self.accept=options,reserve,binary,accept
        self.excluded={p.casefold() for p in excluded}
        self.stop=Event()
        self.rows={}
        self.selected={}
        self.tasks={}
        self.receipt=None
        self.current=None
        self.busy=False
        self.timer=None
        w=self.window=tk.Toplevel(parent)
        w.transient(parent)
        w.title(tr("План работы","Work plan"))
        w.configure(bg="#10101e",padx=14,pady=12)
        team_geometry(w,808,630)
        w.columnconfigure(0,weight=1)
        w.rowconfigure(2,weight=1)
        w.bind("<Destroy>",self.closed,add="+")
        w.bind("<Escape>",lambda event:w.destroy())
        w.grab_set()

        def label(row,text,color="#ddd9ff"):
            item=tk.Label(w,text=text,anchor="w",bg="#10101e",fg=color,justify="left",wraplength=ui_px(w,725))
            item.grid(row=row,sticky="ew",pady=3)
            return item

        self.status=label(0,tr("Подбираю файлы на компьютере…","Finding local files…"),"#64e6c6")
        label(1,tr("Галочка включает файл в работу. Нажмите на неё или используйте пробел.",
                   "Click the check column or press Space to include a file in the job."))
        grid=tk.Frame(w)
        grid.grid(row=2,sticky="nsew",pady=5)
        grid.columnconfigure(0,weight=1)
        grid.rowconfigure(0,weight=1)
        self.tree=t=ttk.Treeview(grid,show="headings",selectmode="browse",
                                columns=("use","path","size","provider"),height=7)
        for key,title,width in (("use","✓",40),("path",tr("Файл","File"),380),
                                ("size",tr("Байт","Bytes"),82),("provider",tr("Исполнитель","Writer"),116)):
            width=ui_px(w,width)
            t.heading(key,text=title)
            t.column(key,width=width,minwidth=width if key!="path" else 140,stretch=key=="path")
        scroll=ttk.Scrollbar(grid,command=t.yview)
        scroll.grid(row=0,column=1,sticky="ns")
        t.configure(yscrollcommand=scroll.set)
        t.grid(row=0,column=0,sticky="nsew")
        t.bind("<<TreeviewSelect>>",self.select)
        t.bind("<Button-1>",self.click)
        t.bind("<space>",lambda event:self.toggle(t.focus()))
        self.reason=label(3,"")
        controls=tk.Frame(w,bg="#10101e")
        controls.grid(row=4,sticky="ew",pady=4)
        self.ignore=tr("Пропустить","Skip")
        self.pool=SPLIT_PROVIDERS if options["writer"]=="Split" else (options["writer"],)
        allowed=TEAM_PROVIDERS if options["writer"]==DESKTOP else PROVIDERS
        self.owner=ttk.Combobox(controls,width=14,state="readonly",values=(self.ignore,*client_labels(allowed)))
        self.owner.pack(side="left")
        self.owner.bind("<<ComboboxSelected>>",self.assign)
        self.count=tk.Label(controls,bg="#10101e",fg="#64e6c6")
        self.count.pack(side="left",padx=10)
        self.remove=ttk.Button(controls,text=tr("Убрать из списка","Remove from list"),command=self.exclude)
        self.remove.pack(side="right")
        label(5,tr("Подзадача для выбранного файла · необязательно, до 400 символов",
                   "Task for this file · optional, up to 400 characters"))
        self.note=tk.Text(w,height=4,wrap="word",bg="#211e36",fg="white",insertbackground="white")
        self.note.grid(row=6,sticky="ew")
        self.info=label(7,tr("Подбор локальный. Чтобы уточнить план у модели, сначала уберите лишние имена из списка.",
                             "Local suggestions. Before asking the model, remove any names you do not want to share."))
        buttons=tk.Frame(w,bg="#10101e")
        buttons.grid(row=8,sticky="ew",pady=(8,0))
        provider=options["reviewer"]
        self.ask=ttk.Button(buttons,text=tr("Уточнить через ","Refine with ")+client_label(provider)+"…",command=self.request)
        self.local_only=DESKTOP in (options["writer"],provider)
        if self.local_only:
            self.info.configure(text=tr("Для Claude Desktop план составляется локально. Проверьте выбранные файлы.",
                                        "Claude Desktop uses a local plan. Check the selected files."))
        else:
            self.ask.pack(side="left")
        self.use=ttk.Button(buttons,text=tr("Использовать план","Use plan"),command=self.finish)
        self.use.pack(side="right")
        ttk.Button(buttons,text=tr("Отмена","Cancel"),command=w.destroy).pack(side="right",padx=8)
        self.background(lambda:discover(ws,goal,self.stop),self.found)

    def closed(self,event):
        if event.widget is self.window:
            self.stop.set()
            if self.timer:
                self.window.after_cancel(self.timer)

    def background(self,fn,done):
        result=Queue()
        def work():
            try:
                result.put((True,fn()))
            except Exception as exc:
                result.put((False,str(exc) if isinstance(exc,ProviderError) else type(exc).__name__))
        def poll():
            self.timer=None
            if self.stop.is_set():
                return
            if result.empty():
                self.timer=self.window.after(80,poll)
                return
            ok,value=result.get()
            self.busy=False
            if ok:
                done(*value)
            else:
                msg=stage_label(value,self.tr)
                self.info.configure(text=self.tr("План не обновлён · ","Plan unchanged · ")+msg)
                if not self.rows:
                    self.status.configure(text=self.tr("Поиск не завершён","Search incomplete"))
            self.update()
        self.busy=True
        self.update()
        Thread(target=work,daemon=True,name="HT-Planning").start()
        poll()

    def found(self,rows,cut):
        rows=[r for r in rows if r["path"].casefold() not in self.excluded]
        self.rows={r["path"]:r for r in rows}
        self.selected=suggest(rows,self.options["writer"])
        self.redraw()
        self.status.configure(text=(self.tr("Показана часть проекта","Partial project scan") if cut else
                                    self.tr("Локальный подбор","Local suggestions"))+
                              f" · {len(rows)}")
        if not rows:
            self.info.configure(text=self.tr("Нет подходящих файлов. Выберите файлы вручную.",
                                             "No eligible files. Select files manually."))
        elif not self.selected:
            self.info.configure(text=self.tr("Точных совпадений нет. Выберите файлы или уточните план.",
                                             "No close matches. Choose files or refine the plan."))

    def redraw(self):
        self.current=None
        children=self.tree.get_children()
        if children:
            self.tree.delete(*children)
        for name in self.rows:
            self.tree.insert("","end",iid=name)
        if self.rows:
            first=next(iter(self.selected or self.rows))
            self.tree.selection_set(first)
            self.tree.focus(first)
            self.tree.see(first)
        self.select()

    def update(self):
        total=sum(self.rows[p]["size"] for p in self.selected)
        for name,row in self.rows.items():
            self.tree.item(name,values=("✓" if name in self.selected else "–",name,row["size"],
                                        client_label(self.selected.get(name,""))))
        self.count.configure(text=f"{len(self.selected)}/{MAX_FILES}  ·  {total} / {MAX_TOTAL}",
                             fg="#ffac94" if len(self.selected)>MAX_FILES or total>MAX_TOTAL else "#64e6c6")
        ready=bool(self.rows) and not self.busy
        self.ask.configure(state="normal" if ready and not self.receipt and not self.local_only else "disabled")
        self.use.configure(state="normal" if ready and 0<len(self.selected)<=MAX_FILES and total<=MAX_TOTAL else "disabled")
        self.remove.configure(state="normal" if ready and self.current else "disabled")
        self.owner.configure(state="readonly" if ready and self.current else "disabled")
        self.note.configure(state="normal" if ready and self.current in self.selected else "disabled")

    def remember(self):
        if self.current in self.selected and not self.busy:
            self.tasks[self.current]=self.note.get("1.0","end-1c").strip()

    def select(self,event=None):
        self.remember()
        self.current=next(iter(self.tree.selection()),None)
        self.owner.set(client_label(self.selected.get(self.current,self.ignore)))
        row=self.rows.get(self.current,{})
        name=self.current or ""
        if len(name)>125:
            name=name[:40]+"…"+name[-80:]
        self.reason.configure(text=" · ".join(filter(None,[name,row.get("reason")])))
        self.note.configure(state="normal")
        self.note.delete("1.0","end")
        self.note.insert("1.0",self.tasks.get(self.current,""))
        self.update()

    def click(self,event):
        if self.tree.identify_column(event.x)=="#1":
            name=self.tree.identify_row(event.y)
            if name:
                return self.toggle(name)

    def toggle(self,name):
        if not self.busy and name in self.rows:
            self.remember()
            if name in self.selected:
                del self.selected[name]
            else:
                self.selected[name]=self.pool[len(self.selected)%len(self.pool)]
            self.tree.focus(name)
            self.tree.selection_set(name)
            self.current=None
            self.select()
        return "break"

    def assign(self,event):
        if self.current and not self.busy:
            self.remember()
            if self.owner.get()==self.ignore:
                self.selected.pop(self.current,None)
            else:
                self.selected[self.current]=client_key(self.owner.get())
            self.update()

    def exclude(self):
        if self.current and not self.busy:
            self.rows.pop(self.current)
            self.selected.pop(self.current,None)
            self.tasks.pop(self.current,None)
            self.redraw()

    def request(self):
        if self.local_only:
            return
        self.remember()
        tr=self.tr
        provider=self.options["reviewer"]
        try:
            binary=self.binary(provider,self.window)
            if not binary:
                return
            text=tr("получит задание и ВСЕ имена из списка, в том числе без галочки. Содержимое файлов останется на компьютере.",
                    "will receive the goal and ALL listed paths, including unchecked ones. File contents stay local.")
            detail=tr("Один запрос заменит текущий подбор и подзадачи. Резерв","One request replaces the suggestions and tasks. Reserve")
            if not messagebox.askyesno("HelioTail",f"{client_label(provider)} {text}\n\n{len(self.rows)} "+tr("файл(ов)","file(s)")+f" · {detail} {self.reserve}%\n{binary[0]}",
                                       parent=self.window,default="no"):
                return
            if self.stop.is_set():
                return
            rows=list(self.rows.values())
            self.info.configure(text=tr("Планирует ","Planning · ")+client_label(provider)+"…")
            self.background(lambda:refine(rows,self.goal,self.options["writer"],provider,binary,
                                          self.reserve,self.stop,self.lang,queue=getattr(self,"queue",None)),self.refined)
        except Exception as exc:
            code="CHECK_CLI_PATH" if isinstance(exc,OSError) else str(exc)
            messagebox.showerror("HelioTail",stage_label(code,tr),parent=self.window)

    def refined(self,items,receipt):
        self.receipt=receipt
        self.selected={r["path"]:r["provider"] for r in items}
        self.tasks={r["path"]:r["task"] for r in items}
        self.info.configure(text=client_label(receipt["provider"])+" · "+usage_label([receipt],self.lang)+
                            self.tr(" · Проверьте подзадачи перед запуском."," · Check the tasks before starting."))
        self.redraw()

    def finish(self):
        self.remember()
        paths=list(self.selected)
        revisions={p:self.rows[p]["revision"] for p in paths}
        try:
            tasks=check_tasks(paths,{p:self.tasks[p] for p in paths if self.tasks.get(p)})
            read_set(self.ws,paths,revisions)
            self.accept(paths,self.selected.copy(),tasks,revisions,self.receipt)
        except (ValueError,OSError) as exc:
            message=self.tr("Введите подзадачу в одну строку до 400 символов.","Use one line of up to 400 characters.") if str(exc)=="BAD_TASK" else self.tr(
                "Файлы изменились или недоступны. Подберите их заново.","Files changed or are unavailable. Plan again.")
            messagebox.showerror("HelioTail",message,parent=self.window)
            return
        self.window.destroy()
