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


def startup(app):
    try:
        if updates.enabled(BASE/"update-check"):
            background(app.r,lambda:updates.check(VERSION,app.lang),lambda ok,value:notify(app,ok,value))
    except (OSError,ValueError):pass


def notify(app,ok,value):
    if ok and value:
        app.available=value
        app.draw()


class Manager:
    def __init__(self,app,parent):
        self.app=app
        self.t=t=lambda a,b:phrase(app,a,b)
        self.parent=parent
        self.db=connect(data_file())
        self.keys=Vault()
        self.timer=None
        self.problems=tk.BooleanVar(master=parent,value=False)
        self.w=w=tk.Toplevel(parent,bg=BG)
        w.title("HelioTail · "+VERSION)
        w.geometry("730x508")
        w.minsize(630,430)
        w.transient(parent)
        w.protocol("WM_DELETE_WINDOW",self.close)
        w.bind("<Escape>",lambda e:self.close())
        self.tabs=tabs=tk.Frame(w,bg=BG)
        tabs.pack(fill="x",padx=10,pady=(12,5))
        for key,text in [("journal",t("History","Журнал")),("tasks",t("Processes","Процессы")),
                         ("trash",t("Trash","Корзина")),("vault",t("API keys","Ключи API")),
                         ("update",t("Updates","Обновления"))]:
            button(tabs,text,lambda k=key:self.show(k)).pack(side="left",padx=2)
        self.body=tk.Frame(w,bg=BG)
        self.body.pack(expand=True,fill="both",padx=15,pady=12)
        self.show("update" if app.available else "journal")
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
            button(bar,t("Stop selected","Остановить выбранный"),self.action).pack(side="right")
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
        style.configure("LC.Treeview",background=surface,foreground=INK,fieldbackground=surface,rowheight=29,
                        borderwidth=0,font=("Consolas",10) if mode in ("journal","tasks","trash") else ("Segoe UI",10))
        style.configure("LC.Treeview.Heading",background=BG,foreground="#ffa250",font=("Segoe UI",10))
        self.view=v=ttk.Treeview(body,columns=("one","two","three"),show="headings",style="LC.Treeview",selectmode="browse")
        headings={"journal":(t("Time","Время"),t("Action","Действие"),t("Result","Результат")),
                  "tasks":(t("Project","Проект"),t("Session","Сеанс"),t("Operation","Операция")),
                  "trash":(t("Time","Время"),t("Original path","Исходный путь"),t("Items","Объектов")),
                  "vault":(t("Name","Имя"),t("Provider","Сервис"),t("Available","Доступен"))}
        for col,h,size in zip(v["columns"],headings[mode],(170,255,225)):
            v.heading(col,text=h)
            v.column(col,width=size,minwidth=60)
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
            rows=list(self.db.execute("SELECT token,project,token,operation FROM live WHERE stamp>=?",(now-5,)))
            tip=t("Active processes","Активные процессы")+" · "+str(len(rows))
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
            v.delete(*v.get_children())
            for key,*fields in rows:
                if not v.exists(key):v.insert("","end",iid=key,values=fields)
            if current and v.exists(current[0]):v.selection_set(current[0])
            v.yview_moveto(pos)
            self.last=rows
        if self.mode in ("journal","tasks"):self.timer=self.w.after(1300,self.refresh)

    def choose(self):
        directory=filedialog.askdirectory(parent=self.w,mustexist=True)
        if directory:
            try:
                self.workspace=Workspace(directory)
                self.refresh()
            except Exception:self.error()

    def action(self):
        selected=self.view.selection()
        if not selected:return
        key=selected[0]
        if not self.confirm(self.t("Confirm this action?","Подтвердить действие?")+"\n"+str(self.view.item(key,"values"))):return
        try:
            if self.mode=="trash":restore(self.workspace,key)
            elif self.mode=="tasks":
                with self.db:self.db.execute("UPDATE live SET stop=1 WHERE token=?",(key,))
                return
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
                          "MSI без подписи. Перед установкой закрой клиентов и подтверди обновление."),wraplength=570).pack(anchor="w")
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
