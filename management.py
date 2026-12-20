"""Local-only monitor, restore, credentials and opt-in updates."""
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk,messagebox,filedialog,simpledialog
from controls import BG,PANEL,INK,TEAL,MUTED,button,label
from credential_vault import Vault,PROVIDERS,BASE
from execution import connect,data_file
from project_recycle import TRASH,restore,ordinary_dir
from workspace import Workspace
from community import VERSION
import updates
from controls import scale_for,work_area

KINDS={
    "preview":("Local preview","Предпросмотр"),"batch":("Command batch","Серия команд"),
    "blender":("Blender","Blender"),"media":("Media processing","Обработка медиа"),
    "test":("Tests","Тесты"),"build":("Project build","Сборка проекта"),
    "python":("Python script","Сценарий Python"),"powershell":("PowerShell","PowerShell"),
    "cmd":("Windows command","Команда Windows")
}


def duration(value):
    if value is None:return "—"
    return f"{value//3600}:{value//60%60:02}:{value%60:02}"


def request_stops(db,keys):
    # The confirmation covers session tokens captured before the dialog opened.
    with db:
        return db.executemany("UPDATE live SET stop=1 WHERE token=? AND stamp>=? AND stop=0",
                              [(key,int(time.time())-5) for key in keys]).rowcount



def phrase(app,en,ru):
    return ru if app.lang=="ru" else en


def background(window,work,done):
    channel=queue.Queue()
    def run():
        try:channel.put((True,work()))
        except Exception:channel.put((False,None))
    def poll():
        if channel.empty():window.after(100,poll)
        else:done(*channel.get())
    threading.Thread(target=run,daemon=True).start()
    window.after(100,poll)


def watch_processes(app):
    import sqlite3
    path=BASE/"history.sqlite"
    try:
        count=0
        if path.is_file() and data_file()==path:
            db=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=.05)
            try:
                count=db.execute("SELECT COUNT(*) FROM live WHERE stamp>=?",(int(time.time())-5,)).fetchone()[0]
            finally:db.close()
        if count!=getattr(app,"process_count",0):
            app.process_count=count
            app.draw()
    except (OSError,ValueError,sqlite3.Error):
        pass
    app.r.after(1800,watch_processes,app)


def startup(app):
    app.r.after(300,watch_processes,app)
    try:
        if updates.enabled(BASE/"update-check"):
            background(app.r,lambda:updates.check(VERSION,app.lang),lambda ok,value:notify(app,ok,value))
    except (OSError,ValueError):pass


def notify(app,ok,value):
    if ok and value:
        app.available=value
        app.draw()


class Manager:
    def __init__(self,app,parent,mode=None):
        self.app=app
        self.t=t=lambda a,b:phrase(app,a,b)
        self.parent=parent
        self.db=connect(data_file())
        self.keys=Vault()
        self.timer=None
        self.problems=tk.BooleanVar(master=parent,value=False)
        self.w=w=tk.Toplevel(parent,bg=BG)
        w.title("HelioTail · "+VERSION)
        self.scale=scale=scale_for(w)
        width,height=work_area(w)
        width=min(round(830*scale),width-24)
        height=min(round(508*scale),height-56)
        w.geometry(f"{width}x{height}")
        w.minsize(min(width,round(680*scale)),min(height,round(430*scale)))
        w.transient(parent)
        w.protocol("WM_DELETE_WINDOW",self.close)
        w.bind("<Escape>",lambda e:self.close())
        self.tabs=tabs=tk.Frame(w,bg=BG)
        tabs.pack(fill="x",padx=10,pady=(12,5))
        for key,text in [("journal",t("History","Журнал")),("tasks",t("Processes","Процессы")),
                         ("trash",t("Trash","Корзина")),("vault",t("API keys","Ключи API")),
                         ("update",t("Updates","Обновления"))]:
            tab=button(tabs,text,lambda k=key:self.show(k))
            tab.configure(padx=8)
            tab.pack(side="left",padx=2)
        self.body=tk.Frame(w,bg=BG)
        self.body.pack(expand=True,fill="both",padx=15,pady=12)
        self.show(mode or ("update" if app.available else "journal"))
        w.grab_set()

    def close(self):
        if self.timer:self.w.after_cancel(self.timer)
        self.db.close()
        self.w.destroy()
        if self.parent!=self.app.r and self.parent.winfo_exists():self.parent.grab_set()

    def confirm(self,text):
        return messagebox.askyesno("HelioTail",text,parent=self.w)

    def error(self):
        messagebox.showerror("HelioTail",self.t("Action unavailable. Check the selection and permissions.",
            "Действие недоступно. Проверь выбор и права доступа."),parent=self.w)

    def show(self,mode):
        if self.timer:self.w.after_cancel(self.timer)
        self.timer=None
        for child in self.body.winfo_children():child.destroy()
        self.mode=mode
        t=self.t
        body=self.body
        if mode=="update":return self.update()
        bar=tk.Frame(body,bg=BG)
        bar.pack(side="bottom",fill="x",pady=7)
        if mode=="journal":
            tk.Checkbutton(bar,variable=self.problems,bg=BG,fg=INK,selectcolor=PANEL,
                text=t("Problems only","Только проблемы"),command=lambda:self.show("journal")).pack(side="left")
        if mode=="tasks":
            self.stop_selected=button(bar,t("Stop selected","Завершить выбранные"),self.action)
            self.stop_selected.pack(side="left")
            self.stop_all=button(bar,t("Stop all","Завершить все"),lambda:self.stop_tasks(True))
            self.stop_all.configure(fg="#ff91a9")
            self.stop_all.pack(side="left",padx=8)
            self.stop_selected.configure(state="disabled")
        if mode=="trash":
            button(bar,t("Choose project","Выбрать проект"),self.choose).pack(side="left")
            button(bar,t("Restore","Восстановить"),self.action,True).pack(side="right")
        if mode=="vault":
            button(bar,t("Add key","Добавить ключ"),self.add,True).pack(side="left")
            button(bar,t("Remove","Удалить"),self.action).pack(side="right")
        self.tip=label(body,"",11,MUTED)
        self.tip.pack(fill="x",pady=(0,8))
        style=ttk.Style(self.w)
        style.theme_use("clam")
        surface="#060a11" if mode=="journal" else PANEL
        style.map("LC.Treeview",background=[("selected","#482f7e")],foreground=[("selected",INK)])
        style.configure("LC.Treeview",background=surface,foreground=INK,fieldbackground=surface,rowheight=round(29*self.scale),
                        borderwidth=0,font=("Consolas",10) if mode in ("journal","tasks","trash") else ("Segoe UI",10))
        style.configure("LC.Treeview.Heading",background=BG,foreground="#ffa250",font=("Segoe UI",10))
        tasks=mode=="tasks"
        cols=("kind","project","age","quiet","id") if tasks else ("one","two","three")
        self.view=v=ttk.Treeview(body,columns=cols,show="headings",style="LC.Treeview",
                                 selectmode="extended" if tasks else "browse")
        if tasks:
            v.bind("<<TreeviewSelect>>",lambda e:self.task_buttons() if self.view is v else None)
            bar2=ttk.Scrollbar(body,command=v.xview,orient="horizontal")
            bar2.pack(side="bottom",fill="x")
            v.configure(xscrollcommand=bar2.set)
        headings={"journal":(t("Time","Время"),t("Action","Действие"),t("Result","Результат")),
                  "tasks":(t("Process","Процесс"),t("Project","Проект"),t("Runtime","Работает"),t("No output","Без вывода"),t("Session","Сеанс")),
                  "trash":(t("Time","Время"),t("Original path","Исходный путь"),t("Items","Объектов")),
                  "vault":(t("Name","Имя"),t("Provider","Сервис"),t("Available","Доступен"))}
        for col,h,size in zip(v["columns"],headings[mode],(203,193,113,128,107) if tasks else (170,255,225)):
            v.heading(col,text=h)
            v.column(col,width=round(size*self.scale),minwidth=round((size-12 if tasks else 60)*self.scale))
        scroll=ttk.Scrollbar(body,command=v.yview)
        scroll.pack(side="right",fill="y")
        v.configure(yscrollcommand=scroll.set)
        v.pack(fill="both",expand=True)
        self.last=None
        self.refresh()

    def refresh(self):
        self.timer=None
        t=self.t
        now=int(time.time())
        rows=[]
        if self.mode=="journal":
            rows=[(str(i),time.strftime("%m-%d %H:%M:%S",time.localtime(stamp)),name,state)
                  for i,stamp,name,state in self.db.execute("SELECT rowid,* FROM events ORDER BY rowid DESC LIMIT 2000")]
            problems=[r for r in rows if r[3] not in ("OK","completed:0","PLAN_COMPLETED")]
            tip=t("Events","События")+"  "+str(len(rows))+"     "+t("Problems","Проблемы")+"  "+str(len(problems))
            if self.problems.get():rows=problems
        elif self.mode=="tasks":
            for key,project,stop,kind,age,quiet in self.db.execute(
                    "SELECT token,project,stop,kind,age,quiet FROM live LEFT JOIN process_info USING(token) "
                    "WHERE stamp>=? ORDER BY live.rowid",(now-5,)):
                name=t("Stopping…","Завершается…") if stop else t(*KINDS.get(kind,("Process","Процесс")))
                rows.append((key,name,project,duration(age),duration(quiet),key[:8]))
            tip=t("Active processes","Активные процессы")+" · "+str(len(rows))
            tip+=t("    Select multiple with Ctrl or Shift","    Выбор нескольких — Ctrl или Shift")
        elif self.mode=="vault":
            rows=[(x["alias"],x["alias"],x["provider"],t("Yes","Да") if x["available"] else "—") for x in self.keys.metadata()]
            tip=t("Per-user Windows storage. Each agent query requires approval.",
                  "Хранилище Windows. Каждый запрос агента требует подтверждения.")
        else:
            tip=t("Choose one project to see its trash","Выбери один проект, чтобы открыть его корзину")
            if hasattr(self,"workspace"):
                base=self.workspace.root/TRASH
                tip=str(self.workspace.root)
                if base.exists() and ordinary_dir(base):
                    import json,re
                    for slot in base.iterdir():
                        try:
                            if not re.fullmatch("[a-f0-9]{32}",slot.name) or not ordinary_dir(slot):continue
                            f=slot/"restore.json"
                            if f.resolve()!=f or f.stat().st_nlink!=1 or f.stat().st_size>8192:continue
                            item=json.loads(f.read_text("utf8"))
                            rows.append((slot.name,str(item["created"])[:19],str(item["original"]),str(item["entries"])))
                        except (KeyError,ValueError,OSError,TypeError):continue
                    rows.sort(key=lambda x:x[1],reverse=True)
        self.tip.configure(text=tip)
        if rows!=self.last:
            v=self.view
            pos=v.yview()[0]
            current=v.selection()
            keep={row[0] for row in rows}
            for old in v.get_children():
                if old not in keep:v.delete(old)
            for key,*fields in rows:
                if not v.exists(key):v.insert("","end",iid=key,values=fields)
                else:v.item(key,values=fields)
            v.yview_moveto(pos)
            self.last=rows
        if self.mode=="tasks":self.task_buttons()
        if self.mode in ("journal","tasks"):self.timer=self.w.after(1300,self.refresh)

    def choose(self):
        directory=filedialog.askdirectory(parent=self.w,mustexist=True)
        if directory:
            try:
                self.workspace=Workspace(directory)
                self.refresh()
            except Exception:self.error()

    def task_buttons(self):
        if self.mode!="tasks":return
        self.stop_selected.configure(state="normal" if self.view.selection() else "disabled")
        self.stop_all.configure(state="normal" if self.view.get_children() else "disabled")

    def stop_tasks(self,all_rows):
        v=self.view
        keys=tuple(v.get_children() if all_rows else v.selection())
        if not keys:return
        details=[" · ".join(str(v.set(k,c)) for c in ("project","kind","id")) for k in keys[:8]]
        if len(keys)>8:details.append("… +"+str(len(keys)-8))
        msg=self.t("Stop these HelioTail processes?","Завершить эти процессы HelioTail?")
        warning=self.t("Unsaved work may be lost. New sessions will continue.",
                       "Несохранённые данные могут быть потеряны. Новые сеансы продолжат работу.")
        if not messagebox.askyesno("HelioTail",msg+" ("+str(len(keys))+")\n\n"+"\n".join(details)+"\n\n"+warning,
                                   parent=self.w,default="no"):return
        if not self.w.winfo_exists():return
        try:
            request_stops(self.db,keys)
            if self.timer:self.w.after_cancel(self.timer)
            self.refresh()
        except Exception:self.error()

    def action(self):
        if self.mode=="tasks":return self.stop_tasks(False)
        selected=self.view.selection()
        if not selected:return
        key=selected[0]
        if not self.confirm(self.t("Confirm this action?","Подтвердить действие?")+"\n"+str(self.view.item(key,"values"))):return
        try:
            if self.mode=="trash":restore(self.workspace,key)
            elif self.mode=="vault":self.keys.delete(key)
            self.refresh()
        except Exception:self.error()

    def add(self):
        t=self.t
        alias=simpledialog.askstring("HelioTail",t("Key name","Имя ключа"),parent=self.w)
        if not alias:return
        provider=simpledialog.askstring("HelioTail",", ".join(PROVIDERS),parent=self.w)
        if not provider:return
        if provider not in PROVIDERS:return self.error()
        if any(row["alias"].lower()==alias.lower() for row in self.keys.metadata()):
            if not self.confirm(t("Replace this key?","Заменить этот ключ?")):return
        key=simpledialog.askstring("HelioTail",provider+" · API",parent=self.w,show="*")
        if key:
            try:
                self.keys.save(alias,provider,key)
                self.refresh()
            except Exception:self.error()

    def update(self):
        t=self.t
        self.notice=label(self.body,"HelioTail Community  "+VERSION,16,TEAL)
        self.notice.pack(fill="x",pady=18)
        path=BASE/"update-check"
        auto=tk.BooleanVar(master=self.w,value=updates.enabled(path))
        tk.Checkbutton(self.body,variable=auto,bg=BG,fg=INK,selectcolor=PANEL,
            text=t("Check GitHub at startup","Проверять GitHub при запуске"),
            command=lambda:updates.enabled(path,auto.get())).pack(anchor="w",pady=8)
        disk_path=BASE/"disk-buffer"
        disk=tk.BooleanVar(master=self.w,value=updates.enabled(disk_path))
        tk.Checkbutton(self.body,variable=disk,bg=BG,fg=INK,selectcolor=PANEL,
            text=t("Temporary terminal buffer on disk for new sessions","Временный буфер терминала на диске для новых сеансов"),
            command=lambda:updates.enabled(disk_path,disk.get())).pack(anchor="w",pady=8)
        label(self.body,t("Unsigned MSI. Installation needs your confirmation. Close agents first.",
                          "MSI без подписи. Перед установкой закрой клиентов и подтверди обновление."),wraplength=round(570*self.scale)).pack(anchor="w")
        self.check=button(self.body,t("Check for updates","Проверить обновления"),self.search,True)
        self.check.pack(anchor="w",pady=14)
        if self.app.available:self.found(True,self.app.available)

    def search(self):
        self.check.configure(state="disabled")
        background(self.w,lambda:updates.check(VERSION,self.app.lang),self.found)

    def found(self,ok,value):
        if self.mode!="update":return
        self.check.configure(state="normal")
        t=self.t
        if not ok:
            self.notice.configure(text=t("Release channel unavailable","Канал обновлений недоступен"))
        elif not value:
            self.notice.configure(text=t("No newer release found","Новых версий нет"))
        else:
            self.notice.configure(text=value[1])
            self.check.configure(text=t("Download and verify","Скачать и проверить"),command=lambda:self.fetch(value))

    def fetch(self,value):
        self.check.configure(state="disabled")
        background(self.w,lambda:updates.download(value,BASE/"updates"),lambda ok,p:self.ready(ok,p,value))

    def ready(self,ok,path,value):
        if self.mode!="update":return
        self.check.configure(state="normal")
        if not ok:return self.error()
        if self.app.panel or self.db.execute("SELECT 1 FROM live WHERE stamp>=?",(int(time.time())-5,)).fetchone():
            self.notice.configure(text=self.t("Stop the tunnel and processes first","Сначала останови туннель и процессы"))
            return
        if self.confirm(self.t("Install the verified package?","Установить проверенный пакет?")+"\n"+path.name):
            updates.install(path,value)
            self.close()
            self.app.close()
