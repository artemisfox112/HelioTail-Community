"""Controls for the local team. Selection never expands to a directory."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from controls import PANEL, MUTED, INK, ui_px
from team_clients import DESKTOP, PROVIDERS, SPLIT_PROVIDERS, TEAM_PROVIDERS
from team_files import assignments
from team_parts import MAX_FILES,counts,integration
from team_status import call_limit, client_label


def client_labels(keys):
    return tuple(client_label(key) for key in keys)


_CLIENT_KEYS = {client_label(key): key for key in TEAM_PROVIDERS}


def client_key(label):
    # Non-provider values (e.g. "Codex + Gemini" or Skip) are local to the picker.
    return _CLIENT_KEYS.get(label, label)


class ProviderVar(tk.StringVar):
    """Tk sees display names. Traces, settings and restored jobs use provider keys."""
    def get(self):
        return client_key(super().get())

    def set(self, value):
        super().set(client_label(value))

    initialize = set


def member_name(member):
    from team_room import identity
    return identity(dict(member, provider=client_label(member["provider"])))


def settings_area(parent,available):
    """Keep the editor, action buttons and preview visible on short displays."""
    host=tk.Frame(parent,bg=PANEL)
    host.pack(fill="x")
    canvas=tk.Canvas(host,bg=PANEL,highlightthickness=0,bd=0,width=1,height=1)
    bar=ttk.Scrollbar(host,orient="vertical",command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    canvas.pack(side="left",fill="x",expand=True)
    card=tk.Frame(canvas,bg=PANEL,padx=10,pady=6)
    section=canvas.create_window(0,0,anchor="nw",window=card)

    def fit(event):
        width=canvas.winfo_width()
        height=card.winfo_reqheight()
        visible=min(height,max(ui_px(parent,68),available()))
        if height>visible:
            if not bar.winfo_manager():
                bar.pack(side="right",fill="y",before=canvas)
        else:
            bar.pack_forget()
            canvas.yview_moveto(0)
        canvas.itemconfigure(section,width=width)
        canvas.configure(height=visible,scrollregion=(0,0,width,height))

    def reveal(event):
        if not isinstance(event.widget,tk.Misc) or not str(event.widget).startswith(str(card)+".") or not bar.winfo_manager():
            return
        top=event.widget.winfo_rooty()-canvas.winfo_rooty()
        bottom=top+event.widget.winfo_height()-canvas.winfo_height()
        if top<0 or bottom>0:
            canvas.yview_moveto((canvas.canvasy(0)+(top if top<0 else bottom))/card.winfo_height())

    def wheel(event):
        if bar.winfo_manager() and str(event.widget).startswith(str(card)) and not isinstance(event.widget,(ttk.Combobox,tk.Spinbox)):
            canvas.yview_scroll(-1 if event.delta>0 else 1,"units")
            return "break"

    for w in (parent,canvas,card):
        w.bind("<Configure>",fit,add="+")
    win=parent.winfo_toplevel()
    win.bind("<FocusIn>",reveal,add="+")
    win.bind("<MouseWheel>",wheel,add="+")
    return card


class Panel:
    def __init__(self,parent,ws,tr,button,auto,mode):
        self.parent,self.ws,self.tr,self.auto = parent,ws,tr,auto
        self.paths = []
        self.overrides = {}
        self.dialog = None
        self.locked = False
        self.planned = None
        self.on_selection = lambda:None
        self.line = tk.Frame(parent,bg=PANEL)
        self.line.pack(fill="x",pady=3)
        self.options = tk.Frame(parent,bg=PANEL)
        # A saved Split task only permits its original pair of writers.
        self.split = " + ".join(SPLIT_PROVIDERS)
        self.writers = (*SPLIT_PROVIDERS,self.split,*(p for p in PROVIDERS if p not in SPLIT_PROVIDERS))
        self.writer = ProviderVar(parent,value="Codex")
        self.reviewer = ProviderVar(parent,value="Gemini")
        self.parallel = tk.StringVar(value="2")
        self.rounds = tk.StringVar(value="1")
        self.cap = tk.StringVar()
        self.controls = []
        for label,var,options,width in (
            (tr("Правки","Writers"),self.writer,client_labels((*self.writers,DESKTOP)),14),
            (tr("Проверка","Review"),self.reviewer,client_labels(TEAM_PROVIDERS),14),
            (tr("Потоки","Workers"),self.parallel,("1","2","3"),2),
            (tr("Раунды","Rounds"),self.rounds,("1","2","3"),2)):
            tk.Label(self.options,text=label,fg=MUTED,bg=PANEL).pack(side="left",padx=(0,4))
            box=ttk.Combobox(self.options,textvariable=var,values=options,width=width,state="readonly")
            box.pack(side="left",padx=(0,8))
            self.controls.append(box)
        self.controls[0].bind("<<ComboboxSelected>>",self.change_policy)
        self.writer.trace_add("write",self.sync_roles)
        self.reviewer.trace_add("write",self.sync_roles)
        self.saved_parallel=None
        self.note=tk.Label(mode,textvariable=self.cap,bg=PANEL,fg="#65e3c2")
        self.note.pack(side="right",padx=6)
        self.summary=tk.StringVar()
        self.pick=button(self.line,tr("Файл…","File…"),self.choose)
        self.add=button(self.line,tr("+ Файлы…","+ Files…"),self.add_files)
        self.route=button(self.line,tr("Назначить…","Assign…"),self.assign)
        self.clear=button(self.line,tr("Очистить","Clear"),lambda:self.select([]))
        # A read-only field allows copying a long path and scrolling to either end.
        self.selected=tk.Entry(self.line,textvariable=self.summary,readonlybackground=PANEL,
                               fg=INK,state="readonly",relief="flat",width=1)
        self.selected.pack(side="left",fill="x",expand=True,padx=6)
        self.rounds.trace_add("write",self.count)
        self.auto.trace_add("write",self.mode)
        self.mode()

    def sync_roles(self,*_):
        # One chat can own one side. The other side always runs through a CLI.
        writes=self.writer.get()==DESKTOP
        reviews=self.reviewer.get()==DESKTOP
        self.controls[0].configure(values=client_labels(self.writers if reviews else (*self.writers,DESKTOP)))
        self.controls[1].configure(values=client_labels(PROVIDERS if writes else TEAM_PROVIDERS))
        if not self.locked:
            if writes and self.saved_parallel is None:
                self.saved_parallel=self.parallel.get()
                self.parallel.set("1")
                self.controls[2].configure(state="disabled")
            elif not writes and self.saved_parallel is not None:
                self.parallel.set(self.saved_parallel)
                self.saved_parallel=None
                self.controls[2].configure(state="readonly")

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
        summary=prefix+names if names else self.tr("Файлы не выбраны","No files selected")
        if self.summary.get()!=summary:
            self.summary.set(summary)
            self.selected.configure(fg=INK if names else MUTED)
            self.selected.xview_moveto(1 if len(self.paths)==1 and not count else 0)

    def select(self,paths):
        self.set_paths(paths)
        self.on_selection()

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
            default=tr("Авто","Auto")+" · "+client_label(provider)
            choices_for_writer=TEAM_PROVIDERS if self.writer.get()==DESKTOP else PROVIDERS
            choice=ttk.Combobox(dlg,values=(default,*client_labels(choices_for_writer)),width=22,state="readonly")
            choice.set(client_label(self.overrides.get(path,default)))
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
                self.overrides={p:client_key(c.get()) for p,c in choices.items() if c.current()>0}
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
            self.select([Path(path).relative_to(self.ws.root).as_posix()])

    def add_files(self):
        more=filedialog.askopenfilenames(parent=self.parent,initialdir=self.ws.root)
        paths=[Path(p).relative_to(self.ws.root).as_posix() for p in more]
        if paths:
            self.select(list(dict.fromkeys(self.paths+paths)))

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
        if self.writer.get()==DESKTOP:
            self.controls[2].configure(state="disabled")
        for control in (self.pick,self.add,self.clear):
            control.configure(state="disabled" if j else "normal")
        if not self.auto.get():
            self.add.configure(state="disabled")

    def settings(self):
        return dict(rounds=int(self.rounds.get()),parallel=1 if self.writer.get()==DESKTOP else int(self.parallel.get()),
                    writer="Split" if self.writer.get()==self.split else self.writer.get(),
                    reviewer=self.reviewer.get(),overrides=self.overrides.copy())

    def confirmation(self,paths,options,reserve,originals,routing=None):
        tr=self.tr
        writers=routing["assignments"] if routing else assignments(paths,options["writer"],options["overrides"])
        from team_room import routes
        crew=routes(options["lineup"],paths) if options.get("lineup") else {}
        if routing:
            crew=routing["crew"]
        architect=crew.get("architect")
        reviewer=member_name(crew["reviewer"]) if crew else client_label(options["reviewer"])
        parts=counts(originals)
        integrator=routing["integrator"] if routing else integration(crew,parts,options["reviewer"])
        workers=min(len(paths),(routing or options)["parallel"])
        lines=[tr("Агенты получат доступ к выбранным файлам. Большой контекст сокращается. Расходуются квоты.",
                  "Agents receive selected files. Large context may be excerpted. Calls use your provider quotas."),"",
               *(f"{name}   →   "+(member_name(crew["writers"][name]) if crew else client_label(provider))
                 for name,provider in writers.items()),"",
               tr("Общая проверка","Combined review")+" · "+reviewer,
               tr("Одновременно до {} исполнителей","Up to {} concurrent writers").format(workers),
               call_limit((sum(parts.values())+1+int(bool(integrator)))*options["rounds"]+int(bool(architect)),
                          options.get("fallback"),tr)]
        if integrator:
            lines.insert(2,tr("Интегратор","Integrator")+" · "+member_name(integrator))
        if sum(parts.values())>len(paths):
            lines.insert(2,tr("Частей с учётом целых файлов","Parts including whole files")+f" · {sum(parts.values())}/128")
        if architect:
            lines.insert(2,tr("Архитектор","Architect")+" · "+member_name(architect))
        if workers>1 and len(set(writers.values()))<len(paths):
            lines.append(tr("Одновременные запросы могут расходовать один общий лимит.",
                            "Concurrent requests may share a quota window."))
        return "\n".join(lines)
