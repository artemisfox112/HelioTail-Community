"""Controls for the local team. Selection never expands to a directory."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from team_files import assignments, PROVIDERS
from team_parts import MAX_FILES,counts,integration


class Panel:
    def __init__(self,parent,ws,tr,button,auto,mode):
        self.parent,self.ws,self.tr,self.auto = parent,ws,tr,auto
        self.paths = []
        self.overrides = {}
        self.dialog = None
        self.locked = False
        self.planned = None
        self.line = tk.Frame(parent,bg="#10101e")
        self.line.pack(fill="x")
        self.options = tk.Frame(parent,bg="#10101e")
        self.split = tr("Оба","Both")
        self.writer = tk.StringVar(value="Codex")
        self.reviewer = tk.StringVar(value="Gemini")
        self.parallel = tk.StringVar(value="2")
        self.rounds = tk.StringVar(value="1")
        self.cap = tk.StringVar()
        self.controls = []
        for label,var,options,width in (
            (tr("Правки","Writers"),self.writer,(*PROVIDERS,self.split),8),
            (tr("Проверка","Review"),self.reviewer,PROVIDERS,8),
            (tr("Потоки","Workers"),self.parallel,("1","2","3"),2),
            (tr("Раунды","Rounds"),self.rounds,("1","2","3"),2)):
            tk.Label(self.options,text=label,fg="#ddd9ff",bg="#10101e").pack(side="left",padx=(0,4))
            box=ttk.Combobox(self.options,textvariable=var,values=options,width=width,state="readonly")
            box.pack(side="left",padx=(0,8))
            self.controls.append(box)
        self.controls[0].bind("<<ComboboxSelected>>",self.change_policy)
        self.note=tk.Label(mode,textvariable=self.cap,bg="#10101e",fg="#64e6c6")
        self.note.pack(side="right")
        self.summary=tk.StringVar()
        self.pick=button(self.line,tr("Файл…","File…"),self.choose)
        self.add=button(self.line,tr("+ Файлы…","+ Files…"),self.add_files)
        self.route=button(self.line,tr("Назначить…","Assign…"),self.assign)
        self.clear=button(self.line,tr("Очистить","Clear"),lambda:self.set_paths([]))
        tk.Label(self.line,textvariable=self.summary,bg="#10101e",fg="white",
                 anchor="w",justify="left").pack(side="left",fill="x",expand=True,padx=6)
        self.rounds.trace_add("write",self.count)
        self.auto.trace_add("write",self.mode)
        self.mode()

    def change_policy(self,event):
        if not self.locked:
            self.overrides={}
            self.describe()

    def mode(self,*_):
        if self.auto.get():
            self.options.pack(before=self.line,fill="x",pady=4)
        else:
            self.options.pack_forget()
        self.add.configure(state="normal" if self.auto.get() and not self.locked else "disabled")
        self.describe()
        self.count()

    def count(self,*_):
        n = len(self.paths)
        self.cap.set(self.tr("Файлов","Files")+f" · {n}/{MAX_FILES}" if self.auto.get() and n else "")

    def set_paths(self,paths):
        if len(paths)>MAX_FILES:
            raise ValueError(self.tr("Выберите до 48 файлов.","Select at most 48 files."))
        if self.planned and self.paths!=list(paths):
            self.planned=None
            self.overrides={}
        self.paths=list(paths)
        self.overrides={k:v for k,v in self.overrides.items() if k in paths}
        self.describe()
        self.count()

    def describe(self):
        enabled=self.auto.get() and self.paths and not self.locked
        self.route.configure(state="normal" if enabled else "disabled")
        count=len(self.overrides) if self.auto.get() else 0
        prefix=self.tr("Назначено {} · ","Assigned {} · ").format(count) if count else ""
        names=" · ".join(self.paths)
        self.summary.set(prefix+(names if len(names)<=48 else names[:47]+"…"))

    def assign(self):
        if self.dialog and self.dialog.winfo_exists():
            self.dialog.lift()
            return
        tr=self.tr
        dlg=self.dialog=tk.Toplevel(self.parent)
        dlg.title(tr("Исполнители по файлам","Writers by file"))
        dlg.configure(bg="#10101e",padx=16,pady=14)
        dlg.transient(self.parent.winfo_toplevel())
        dlg.columnconfigure(0,weight=1)
        tk.Label(dlg,text=tr("Для каждого файла можно заменить исполнителя.",
                             "Override the default writer for individual files."),
                 bg="#10101e",fg="#64e6c6",anchor="w").grid(row=0,columnspan=2,sticky="ew",pady=(0,8))
        defaults=assignments(self.paths,self.settings()["writer"])
        choices={}
        rows=[]
        for i,(path,provider) in enumerate(defaults.items(),1):
            entry=ttk.Entry(dlg,width=44)
            entry.insert(0,path)
            entry.configure(state="readonly")
            entry.grid(row=i,column=0,pady=4,sticky="ew",padx=(0,10))
            entry.xview_moveto(1)
            default=tr("Авто","Auto")+" · "+provider
            choice=ttk.Combobox(dlg,values=(default,*PROVIDERS),width=17,state="readonly")
            choice.set(self.overrides.get(path,default))
            choice.grid(row=i,column=1,pady=4)
            choices[path]=choice
            rows.append((entry,choice))
        if len(choices)>10:
            pager=tk.Frame(dlg,bg="#10101e")
            pager.grid(row=len(defaults)+2,columnspan=2,sticky="ew",pady=6)
            pages=(len(choices)+9)//10
            page=0
            number=tk.Label(pager,bg="#10101e",fg="white")
            def move(delta):
                nonlocal page
                page=max(0,min(page+delta,pages-1))
                for i in range(len(choices)):
                    for widget in rows[i]:
                        if i//10==page:
                            widget.grid()
                        else:
                            widget.grid_remove()
                number.configure(text=f"{page+1} / {pages}")
            for step in (-1,1):
                tk.Button(pager,text="‹" if step<0 else "›",command=lambda n=step:move(n),
                          bg="#353050",fg="white",relief="flat",width=5).pack(side="left" if step<0 else "right")
            number.pack()
            move(0)
        footer=tk.Frame(dlg,bg="#10101e")
        footer.grid(row=len(defaults)+1,columnspan=2,sticky="e",pady=(10,0))
        def save():
            if not self.locked and list(choices)==self.paths:
                self.overrides={p:c.get() for p,c in choices.items() if c.get() in PROVIDERS}
                self.describe()
            dlg.destroy()
        for caption,command,color in ((tr("Отмена","Cancel"),dlg.destroy,"#353050"),
                                      (tr("Сохранить","Save"),save,"#146c60")):
            tk.Button(footer,text=caption,command=command,fg="white",bg=color,
                      relief="flat",padx=12,pady=6).pack(side="left",padx=3)
        dlg.bind("<Escape>",lambda event:dlg.destroy())
        dlg.grab_set()

    def choose(self):
        path=filedialog.askopenfilename(parent=self.parent,initialdir=self.ws.root)
        if path:
            self.set_paths([Path(path).relative_to(self.ws.root).as_posix()])

    def add_files(self):
        more=filedialog.askopenfilenames(parent=self.parent,initialdir=self.ws.root)
        paths=[Path(p).relative_to(self.ws.root).as_posix() for p in more]
        self.set_paths(list(dict.fromkeys(self.paths+paths)))

    def lock(self,j):
        self.locked=bool(j)
        if j:
            self.planned=None
        if j and self.dialog and self.dialog.winfo_exists():
            self.dialog.destroy()
        if "paths" in j:
            self.overrides=j.get("overrides",{}).copy()
            self.writer.set(self.split if j["writer"]=="Split" else j["writer"])
            self.reviewer.set(j["reviewer"])
            self.rounds.set(str(j["rounds"]))
            self.parallel.set(str(j["parallel"]))
            self.set_paths(j["paths"])
        elif j:
            self.overrides={}
            self.set_paths([j["path"]])
        self.describe()
        for control in self.controls:
            control.configure(state="disabled" if j else "readonly")
        for control in (self.pick,self.add,self.clear):
            control.configure(state="disabled" if j else "normal")
        if not self.auto.get():
            self.add.configure(state="disabled")

    def settings(self):
        return dict(rounds=int(self.rounds.get()),parallel=int(self.parallel.get()),
                    writer="Split" if self.writer.get()==self.split else self.writer.get(),
                    reviewer=self.reviewer.get(),overrides=self.overrides.copy())

    def confirmation(self,paths,options,reserve,originals,routing=None):
        tr=self.tr
        writers=routing["assignments"] if routing else assignments(paths,options["writer"],options["overrides"])
        from team_room import routes,identity
        crew=routes(options["lineup"],paths) if options.get("lineup") else {}
        if routing:
            crew=routing["crew"]
        architect=crew.get("architect")
        reviewer=identity(crew["reviewer"]) if crew else options["reviewer"]
        parts=counts(originals)
        integrator=routing["integrator"] if routing else integration(crew,parts,options["reviewer"])
        workers=min(len(paths),(routing or options)["parallel"])
        lines=[tr("Агенты получат доступ к выбранным файлам. Большой контекст сокращается. Расходуются квоты.",
                  "Agents receive selected files. Large context may be excerpted. Calls use your provider quotas."),"",
               *(f"{name}   →   "+(identity(crew["writers"][name]) if crew else provider)
                 for name,provider in writers.items()),"",
               tr("Общая проверка","Combined review")+" · "+reviewer,
               tr("Одновременно до {} исполнителей","Up to {} concurrent writers").format(workers),
               tr("Запросов до {}","Max {} requests").format(
                   (sum(parts.values())+1+int(bool(integrator)))*options["rounds"]+int(bool(architect)))]
        if integrator:
            lines.insert(2,tr("Интегратор","Integrator")+" · "+identity(integrator))
        if sum(parts.values())>len(paths):
            lines.insert(2,tr("Частей с учётом целых файлов","Parts including whole files")+f" · {sum(parts.values())}/128")
        if architect:
            lines.insert(2,tr("Архитектор","Architect")+" · "+identity(architect))
        if workers>1 and len(set(writers.values()))<len(paths):
            lines.append(tr("Одновременные запросы могут расходовать один общий лимит.",
                            "Concurrent requests may share a quota window."))
        return "\n".join(lines)
