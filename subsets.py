"""Local-only group editor. Client configurations pin the exact selection."""
import hashlib
import json
from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
from clients import read,swap
from controls import BG,PANEL,INK,TEAL,button,label
from credential_vault import BASE
from projects import Projects
import group_presets


def scope(root):
    return BASE/("group-"+hashlib.sha256(str(Path(root)).casefold().encode()).hexdigest())


def store(root,folders):
    base=scope(root)
    if base.resolve()!=base:raise ValueError("GROUP_STORE")
    base.mkdir(parents=True,exist_ok=True)
    names=group_presets.validate([dict(name="set",folders=folders)])[0]["folders"]
    raw=json.dumps(names,ensure_ascii=False).encode()
    digest=hashlib.sha256(raw).hexdigest()
    p=base/(digest+".json")
    if read(p)!=raw:swap(p,read(p),raw)
    return digest


def restrict(projects,selection):
    if not re.fullmatch("[a-f0-9]{64}",selection):raise ValueError("GROUP_STORE")
    raw=read(scope(projects.parent)/(selection+".json"))
    if not raw or hashlib.sha256(raw).hexdigest()!=selection:raise ValueError("GROUP_CHANGED")
    row=dict(name="set",folders=json.loads(raw))
    chosen,missing=group_presets.resolve_preset(row,[v[0] for v in projects.roots.values()])
    if missing:raise ValueError("PROJECT_CHANGED")
    projects.roots={p.name.casefold():projects.roots[p.name.casefold()] for p in chosen}


def choose(app):
    t=lambda en,ru:ru if app.lang=="ru" else en
    projects=Projects(app.folder)
    base=scope(app.folder)
    if base.resolve()!=base:raise ValueError("GROUP_STORE")
    base.mkdir(parents=True,exist_ok=True)
    rows=group_presets.load(base)
    window=tk.Toplevel(app.r,bg=BG)
    window.title(t("Project groups","Группы проектов"))
    window.transient(app.r)
    body=tk.Frame(window,bg=BG)
    body.pack(padx=16,pady=14)
    label(body,t("Select folders","Выбери папки"),16,TEAL).pack(anchor="w")
    presets=ttk.Combobox(body,state="readonly",values=[x["name"] for x in rows])
    presets.pack(fill="x",pady=8)
    frame=tk.Frame(body)
    frame.pack(fill="both")
    view=tk.Listbox(frame,bg=PANEL,fg=INK,width=56,height=13,selectmode="multiple",font=("Segoe UI",11),exportselection=False)
    bar=ttk.Scrollbar(frame,command=view.yview)
    view.configure(yscrollcommand=bar.set)
    bar.pack(side="right",fill="y")
    view.pack(side="left",expand=True,fill="both")
    names=sorted((v[0].name for v in projects.roots.values()),key=str.casefold)
    view.insert("end",*names)
    def mark(chosen):
        view.selection_clear(0,"end")
        for i,k in enumerate(names):
            if k in chosen:view.selection_set(i)
    def apply(dynamic=False):
        folders=[names[i] for i in view.curselection()]
        if not dynamic and not folders:return
        try:app.selection=None if dynamic else store(app.folder,folders)
        except (ValueError,OSError):return app.alert("groupError")
        window.destroy()
        app.draw()
    def load(event):
        selected,missing=group_presets.resolve_preset(rows[presets.current()],[v[0] for v in projects.roots.values()])
        mark([p.name for p in selected])
        if missing:app.alert("groupError")
    def save():
        folders=[names[i] for i in view.curselection()]
        if not folders:return
        name=simpledialog.askstring("LocalCommander",t("New group name","Имя новой группы"),parent=window)
        if not name:return
        try:group_presets.save(base,rows+[dict(name=name,folders=folders)])
        except (ValueError,OSError):return app.alert("groupError")
        rows[:]=group_presets.load(base)
        presets.configure(values=[x["name"] for x in rows])
        presets.current(len(rows)-1)
    def remove():
        i=presets.current()
        if i<0 or not messagebox.askyesno("LocalCommander",t("Remove preset?","Удалить набор?"),parent=window):return
        group_presets.save(base,rows[:i]+rows[i+1:])
        rows.pop(i)
        presets.set("")
        presets.configure(values=[x["name"] for x in rows])
    presets.bind("<<ComboboxSelected>>",load)
    if app.selection:
        try:
            restrict(projects,app.selection)
            mark([p[0].name for p in projects.roots.values()])
        except (ValueError,OSError):app.alert("groupError")
    actions=tk.Frame(body,bg=BG)
    actions.pack(fill="x",pady=10)
    for title,fn in [(t("All + new","Все + новые"),lambda:apply(True)),(t("Save","Сохранить"),save),
                     (t("Delete","Удалить"),remove),(t("Apply","Применить"),apply)]:
        button(actions,title,fn,fn==apply).pack(side="left",padx=2)
    window.grab_set()
