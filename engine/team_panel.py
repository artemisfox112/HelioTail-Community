"""Controls for the local team. Selection never expands to a directory."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from team_files import assignments, PROVIDERS


class Panel:
    def __init__(self,parent,ws,tr,button,auto,mode):
        self.parent,self.ws,self.tr,self.auto = parent,ws,tr,auto
        self.paths = []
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
        self.note=tk.Label(mode,textvariable=self.cap,bg="#10101e",fg="#64e6c6")
        self.note.pack(side="right")
        self.summary=tk.StringVar()
        self.pick=button(self.line,tr("Файл…","File…"),self.choose)
        self.add=button(self.line,tr("+ Файлы…","+ Files…"),self.add_files)
        self.clear=button(self.line,tr("Очистить","Clear"),lambda:self.set_paths([]))
        tk.Label(self.line,textvariable=self.summary,bg="#10101e",fg="white",
                 anchor="w",justify="left").pack(side="left",fill="x",expand=True,padx=6)
        self.rounds.trace_add("write",self.count)
        self.auto.trace_add("write",self.mode)
        self.mode()

    def mode(self,*_):
        if self.auto.get():
            self.options.pack(before=self.line,fill="x",pady=4)
        else:
            self.options.pack_forget()
        self.add.configure(state="normal" if self.auto.get() else "disabled")
        self.count()

    def count(self,*_):
        n = len(self.paths)
        self.cap.set(self.tr("До {} запросов","Max {} requests").format(
            (n+1)*int(self.rounds.get())) if self.auto.get() and n else "")

    def set_paths(self,paths):
        if len(paths)>6:
            raise ValueError(self.tr("Выберите до шести файлов.","Select at most six files."))
        self.paths=list(paths)
        self.summary.set((" · ".join(paths))[:60])
        self.count()

    def choose(self):
        path=filedialog.askopenfilename(parent=self.parent,initialdir=self.ws.root)
        if path:
            self.set_paths([Path(path).relative_to(self.ws.root).as_posix()])

    def add_files(self):
        more=filedialog.askopenfilenames(parent=self.parent,initialdir=self.ws.root)
        paths=[Path(p).relative_to(self.ws.root).as_posix() for p in more]
        self.set_paths(list(dict.fromkeys(self.paths+paths)))

    def lock(self,j):
        if "paths" in j:
            self.writer.set(self.split if j["writer"]=="Split" else j["writer"])
            self.reviewer.set(j["reviewer"])
            self.rounds.set(str(j["rounds"]))
            self.parallel.set(str(j["parallel"]))
            self.set_paths(j["paths"])
        elif j:
            self.set_paths([j["path"]])
        for control in self.controls:
            control.configure(state="disabled" if j else "readonly")
        for control in (self.pick,self.add,self.clear):
            control.configure(state="disabled" if j else "normal")
        if not self.auto.get():
            self.add.configure(state="disabled")

    def settings(self):
        return dict(rounds=int(self.rounds.get()),parallel=int(self.parallel.get()),
                    writer="Split" if self.writer.get()==self.split else self.writer.get(),
                    reviewer=self.reviewer.get())

    def confirmation(self,paths,options,reserve):
        tr=self.tr
        writers=assignments(paths,options["writer"])
        workers=min(len(paths),options["parallel"])
        lines=[tr("Все выбранные файлы получит каждый участник. Будут потрачены квоты.",
                  "Each participant receives all selected files. Calls use your provider quotas."),"",
               *(f"{name}   →   {provider}" for name,provider in writers.items()),"",
               tr("Общая проверка","Combined review")+" · "+options["reviewer"],
               tr("Одновременно до {} исполнителей","Up to {} concurrent writers").format(workers),
               tr("Запросов до {} · резерв {}%","Max {} requests · reserve {}%").format(
                   (len(paths)+1)*options["rounds"],reserve)]
        if workers>1 and len(set(writers.values()))<workers:
            lines.append(tr("Одновременные запросы могут расходовать один общий лимит.",
                            "Concurrent requests may share a quota window."))
        return "\n".join(lines)
