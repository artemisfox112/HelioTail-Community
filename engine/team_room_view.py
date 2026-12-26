"""Non-modal room. Tk stays on the main thread, including all confirmations."""
import queue
import threading
import time
import tkinter as tk
from controls import team_geometry,ui_px
from tkinter import ttk,messagebox,filedialog
from tkinter.font import Font
import team_avatar
from team_run_view import clarify
from tkinter.scrolledtext import ScrolledText

import team_room as room
import team_status
from team_clients import PROVIDERS,check_claude,check_codex,connect,ProviderError

BG="#10101e"
CARD="#201e36"
MINT="#64e6c6"
VIOLET="#6349cb"


class Room:
    def __init__(self,parent,q,tr,binary,reserve,launch,selection):
        self.q,self.tr,self.binary,self.reserve,self.launch=q,tr,binary,reserve,launch
        self.selection=selection
        self.roles=(tr("Архитектор","Architect"),tr("Исполнитель","Writer"),tr("Ревьюер","Reviewer"),tr("Интегратор","Integrator"))
        self.team=[room.member("Fox","writer","Codex","🦊"),room.member("Owl","reviewer","Gemini","🦉")]
        data=room.history(q)
        self.team=data.get("groups",{}).get(data.get("selected"),self.team)
        w=self.window=tk.Toplevel(parent,bg=BG)
        w.title("HelioTail · "+tr("Комната агентов","Agent room")+" · "+q.ws.root.name)
        team_geometry(w,980,610)
        self.done=queue.Queue()
        self.stop=threading.Event()
        self.busy=False
        self.previous=None
        self.status=tk.StringVar()
        w.bind("<Destroy>",self.close,add="+")
        left=tk.Frame(w,bg=BG)
        left.pack(side="left",fill="y",padx=12,pady=12)
        self.label(left,tr("Состав проекта","Project lineup")).pack(anchor="w")
        self.groups=ttk.Combobox(left,width=27,values=list(data.get("groups",{})))
        self.groups.set(data.get("selected",""))
        self.groups.pack(fill="x",pady=6)
        row=self.row(left)
        for label,action in ((tr("Открыть","Load"),"load"),(tr("Сохранить","Save"),"save"),(tr("Удалить","Delete"),"delete")):
            self.button(row,label,lambda a=action:self.group(a))
        self.start=self.button(left,tr("Запустить составом","Run with lineup"),self.run,VIOLET,side="bottom")
        self.info=self.label(left,"")
        self.info.configure(wraplength=ui_px(w,265))
        self.info.pack(side="bottom",pady=6)
        row=self.row(left,"bottom")
        self.button(row,"＋",lambda:self.edit(True))
        self.button(row,tr("Изменить","Edit"),lambda:self.edit(False))
        self.button(row,"−",self.remove)
        style=ttk.Style(w)
        style.layout("Room.Treeview",[("Treeview.treearea",{"sticky":"nswe"})])
        style.configure("Room.Treeview",rowheight=ui_px(w,44),background=CARD,fieldbackground=CARD,
                        foreground="white",font=("Segoe UI",10))
        style.map("Room.Treeview",background=[("selected",VIOLET)],foreground=[("selected","white")])
        self.list=ttk.Treeview(left,show="tree",columns=("client",),selectmode="browse",height=6,style="Room.Treeview")
        self.list.column("#0",width=ui_px(w,230))
        self.list.column("client",width=ui_px(w,68),stretch=False,anchor="center")
        self.lineup_font=Font(root=w,font=("Segoe UI",10))
        self.list.pack(fill="both",expand=True,pady=9)
        self.chat_photos={}
        self.list.bind("<Double-1>",lambda e:self.safe(lambda:self.edit(False)))
        right=tk.Frame(w,bg=BG)
        right.pack(fill="both",expand=True,padx=(0,12),pady=12)
        row=self.row(right)
        self.label(row,tr("Общий чат","Shared chat")).pack(side="left")
        self.button(row,tr("Очистить чат","Clear chat"),self.clear,side="right")
        self.amend=self.button(row,tr("Уточнить…","Update…"),
                               lambda:clarify(w,q,self.current_job,tr,lambda:None,self.entry.get("1.0","end").strip()),
                               VIOLET,side="right")
        self.amend.pack_forget()
        goal=self.row(right)
        self.label(goal,tr("Цель","Goal")).pack(side="left",padx=(0,8))
        self.unpin_button=self.button(goal,tr("Снять","Unpin"),self.unpin,side="right")
        self.pin_button=self.button(goal,tr("Закрепить","Pin"),self.pin,"#304d6c",side="right")
        # A Windows scrollbar can be taller than two text lines. Keep the
        # requested text height so no fragment of a third line peeks through.
        self.goal_scroll=tk.Scrollbar(goal)
        self.goal_scroll.pack(side="right",fill="y",padx=(0,4))
        self.goal_view=tk.Text(goal,bg=CARD,wrap="word",height=2,width=15,padx=8,pady=4,
                               font=("Segoe UI",10),relief="flat",state="disabled",
                               yscrollcommand=self.goal_scroll.set)
        self.goal_scroll.configure(command=self.goal_view.yview)
        self.goal_view.pack(side="left",fill="x",expand=True)
        self.show_goal(data.get("pinned_goal",""))
        self.label(right,"",self.status).pack(side="bottom",anchor="w")
        row=self.row(right,"bottom")
        self.to=ttk.Combobox(row,width=17,state="readonly")
        self.to.pack(side="left")
        self.send_button=self.button(row,tr("Отправить","Send"),self.send,VIOLET)
        self.button(row,tr("Стоп","Stop"),self.stop.set,allow=True)
        self.button(row,tr("В конец ↓","Latest ↓"),lambda:self.chat.see("end"),side="right",allow=True)
        self.entry=tk.Text(right,height=3,bg=CARD,fg="white",insertbackground=MINT,wrap="word",relief="flat",padx=9,pady=6)
        self.entry.pack(side="bottom",fill="x",pady=6)
        self.entry.bind("<Control-Return>",lambda e:self.safe(self.send) or "break")
        self.label(right,tr("Сообщение или задача · Ctrl+Enter отправляет в чат",
                            "Message or task · Ctrl+Enter sends to chat")).pack(side="bottom",anchor="w")
        self.chat=ScrolledText(right,bg=CARD,fg="white",wrap="word",width=25,height=8,padx=12,pady=10,
                               font=("Segoe UI",10),relief="flat",state="disabled")
        self.chat.pack(fill="both",expand=True,pady=8)
        self.chat.tag_config("who",foreground=MINT,font=("Segoe UI",10,"bold"))
        self.chat.tag_config("mine",foreground="#c8b7ff",font=("Segoe UI",10,"bold"))
        self.chat.tag_config("meta",foreground="#bcb8d1",font=("Segoe UI",9))
        self.populate()
        self.poll()

    def close(self,e):
        if e.widget is self.window:
            self.stop.set()
            if hasattr(self,"timer"):
                self.window.after_cancel(self.timer)

    def label(self,parent,text,var=None):
        return tk.Label(parent,bg=BG,fg=MINT,text=text,textvariable=var,justify="left",anchor="w")

    def row(self,parent,side="top"):
        r=tk.Frame(parent,bg=BG)
        r.pack(side=side,fill="x",pady=3)
        return r

    def button(self,parent,text,fn,color="#353050",side="left",allow=False):
        b=tk.Button(parent,bg=color,fg="white",activebackground=MINT,text=text,relief="flat",padx=8,pady=5,
                    command=lambda:self.safe(fn,allow))
        b.pack(side=side,padx=2,fill="x")
        return b

    def safe(self,fn,allow=False):
        if self.busy and not allow:
            self.status.set(self.tr("Дождитесь ответа или нажмите «Стоп».","Wait or press Stop."))
            return
        try:
            fn()
        except Exception as exc:
            msg=team_status.stage_label(str(exc),self.tr) if isinstance(exc,ProviderError) else str(exc)
            if msg=="ROOM_ROLES":
                msg=self.tr("Нужны исполнитель и один ревьюер. Можно добавить по одному архитектору и интегратору.",
                            "Choose writers, one reviewer and at most one architect and one integrator.")
            if msg=="INVALID_GOAL":
                msg=self.tr("Цель вместе с заданием должна занимать не больше 2 000 знаков.",
                            "Keep the goal and task within 2,000 characters in total.")
            messagebox.showerror("HelioTail",msg,parent=self.window)

    def show_goal(self,text):
        self.pinned=text
        self.pin_button.configure(text=self.tr("Заменить","Replace") if text else self.tr("Закрепить","Pin"))
        self.unpin_button.configure(state="normal" if text else "disabled")
        self.goal_view.configure(state="normal",fg="white" if text else "#bcb8d1")
        self.goal_view.delete("1.0","end")
        self.goal_view.insert("1.0",text or self.tr("Введите цель внизу и закрепите здесь.",
                                                    "Type a goal below and pin it here."))
        self.goal_view.configure(state="disabled")
        self.show_selection()

    def show_selection(self):
        info=self.selection()
        if self.pinned:
            info=info.split("\n",1)[0]+"\n"+self.tr("Пустое поле — запуск с закреплённой целью.",
                                                    "Leave blank to run the pinned goal.")
        self.info.configure(text=info)

    def pin(self):
        text=self.entry.get("1.0","end").strip()
        if not text:
            self.status.set(self.tr("Напишите цель в поле сообщения.","Enter a goal in the message field."))
            self.entry.focus_set()
            return
        if self.pinned and not messagebox.askyesno("HelioTail",
                self.tr("Заменить цель текстом из поля сообщения?","Replace the goal with the message text?"),
                parent=self.window,default="no"):
            return
        room.pin_goal(self.q,text)
        self.show_goal(text)
        self.entry.delete("1.0","end")
        self.status.set(self.tr("Цель сохранена для чата и новых запусков.","Goal saved for chat and new runs."))

    def unpin(self):
        room.unpin_goal(self.q)
        self.show_goal("")
        self.status.set(self.tr("Цель снята.","Goal unpinned."))

    def populate(self,index=0):
        self.list.delete(*self.list.get_children())
        self.photos={}
        for i,m in enumerate(self.team):
            role=self.roles[room.ROLES.index(m["role"])]
            avatar=m["avatar"]
            options={}
            if avatar.startswith(team_avatar.PREFIX):
                self.photos[i]=team_avatar.photo(self.list,avatar,ui_px(self.window,34))
                options["image"]=self.photos[i]
                avatar=""
            # Keep the role and client visible even with a long display name.
            width=self.list.column("#0","width")-ui_px(self.window,28+(34 if options else 0))
            name=m["name"]
            suffix=" · "+role
            prefix=avatar+" "
            while len(name)>1 and self.lineup_font.measure(prefix+name+suffix)>width:
                name=name[:-2].rstrip()+"…"
            self.list.insert("","end",iid=str(i),text=prefix+name+suffix,values=(m["provider"],),**options)
        self.list.selection_set(str(index))
        self.list.focus(str(index))
        self.list.see(str(index))
        self.to.configure(values=[self.tr("Всем","Everyone")]+[m["name"] for m in self.team])
        self.to.current(0)

    def group(self,action):
        name=room.title(self.groups.get())
        data=room.history(self.q).get("groups",{})
        if action=="save":
            if name in data and not messagebox.askyesno("HelioTail",self.tr("Заменить состав?","Replace lineup?"),parent=self.window):
                return
            room.save(self.q,name,self.team)
        else:
            if action=="delete" and not messagebox.askyesno("HelioTail",self.tr("Удалить состав?","Delete lineup?"),parent=self.window):
                return
            team=room.select(self.q,name,action=="delete")
            if action=="load":
                self.team=team
                self.populate()
            else:
                name=""
        self.groups.set(name)
        self.groups.configure(values=list(room.history(self.q).get("groups",{})))
        self.status.set(self.tr("Готово","Done"))

    def remove(self):
        rows=self.team.copy()
        del rows[int(self.list.selection()[0])]
        self.team=room.validate(rows,False)
        self.populate()

    def work(self,fn,callback,failed=None):
        self.busy=True
        self.stop.clear()
        self.status.set(self.tr("Ожидаю ответ…","Waiting for reply…"))
        def worker():
            try:
                self.done.put((callback,fn(),None))
            except Exception as exc:
                self.done.put((failed,None,str(exc) if isinstance(exc,ProviderError) else type(exc).__name__))
        threading.Thread(target=worker,daemon=True).start()

    def poll(self):
        try:
            if not self.done.empty():
                callback,value,error=self.done.get_nowait()
                self.busy=False
                self.status.set(team_status.stage_label(error,self.tr) if error else self.tr("Готово","Done"))
                if callback:
                    callback(self.status.get() if error else value)
            j=self.q.snapshot()
            self.current_job=j
            if not j.get("local") and j.get("checkpoint")==1 and j["state"] in ("writer","reviewer","paused") and j["stage"]!="TESTS_INCOMPLETE":
                self.amend.pack(side="right",padx=3)
            else:
                self.amend.pack_forget()
            data=room.history(self.q)
            if self.pinned!=data.get("pinned_goal",""):
                self.show_goal(data.get("pinned_goal",""))
            else:
                self.show_selection()
            self.start.configure(state="disabled" if j or self.busy else "normal")
            self.send_button.configure(state="disabled" if self.busy else "normal")
            rows=data.get("messages",[])
            events=[]
            if j.get("checkpoint"):
                for i,note in enumerate(j["notes"]):
                    label=self.tr("В очереди","Pending") if i>=j["version"] else self.tr("Уточнение","Update")
                    events.append(dict(name=self.tr("Вы","You"),avatar="",model=label,body=note))
            if j.get("crew"):
                for h in j["history"]:
                    body=h["path"] or (j.get("advice","") if h["role"]=="architect" else "")
                    if h.get("part"):
                        body+=f" · {h['part']}/{h['total']}"
                    if h["role"]=="integrator":
                        body=self.tr("Интеграция","Integration")+" · "+", ".join(h.get("merged",[]))
                    events.append(dict(name=h["name"],avatar=h["avatar"],model=h["model"],
                                       body=h.get("decision","…")+"  "+body))
                why=team_status.guidance(j,self.tr)
                events.append(dict(name="HelioTail",avatar="",model=j["state"],
                                   body="\n".join(filter(None,[why,j["feedback"]]))))
            if (rows,events)!=self.previous:
                follow=self.previous is None or self.chat.yview()[1]>=.998
                first=self.chat.index("@0,0")
                self.previous=rows,events
                self.chat.configure(state="normal")
                self.chat.delete("1.0","end")
                if not rows and not events:
                    self.chat.insert("end",self.tr("Обсудите задачу с командой. Для запуска выберите файлы в Agent Teams.",
                                                  "Discuss the task here. Select files in Agent Teams to run it."))
                photos={}
                for item in rows+events:
                    avatar=item["avatar"]
                    if avatar.startswith(team_avatar.PREFIX):
                        if avatar not in photos:
                            photos[avatar]=self.chat_photos.get(avatar) or team_avatar.photo(self.chat,avatar,ui_px(self.window,26))
                        self.chat.image_create("end",image=photos[avatar],align="center",padx=2)
                        avatar=""
                    mine=item["name"]=="You"
                    name=self.tr("Вы","You") if mine else item["name"]
                    model=self.tr("Всем","Everyone") if mine and item["model"]=="All" else item["model"]
                    stamp=time.strftime("   ·   %H:%M",time.localtime(item["time"])) if item.get("time") else ""
                    self.chat.insert("end",avatar+" "+name,"mine" if mine else "who")
                    self.chat.insert("end","   ·   "+model+stamp+"\n","meta")
                    self.chat.insert("end",item["body"]+"\n\n")
                self.chat_photos=photos
                self.chat.configure(state="disabled")
                if follow:
                    self.chat.see("end")
                else:
                    self.chat.yview(first)
        except Exception as exc:
            self.status.set(type(exc).__name__)
        self.timer=self.window.after(650,self.poll)

    def clear(self):
        if messagebox.askyesno("HelioTail",self.tr("Очистить чат проекта?","Clear project chat?"),parent=self.window):
            room.clear(self.q)

    def run(self):
        self.launch(room.validate(self.team),room.launch_goal(self.pinned,self.entry.get("1.0","end")))

    def send(self):
        text=self.entry.get("1.0","end").strip()
        if not text:
            return
        team=room.validate(self.team,False)
        target=self.to.get() if self.to.current()>0 else ""
        chosen=[m for m in team if not target or m["name"]==target]
        reserve=self.reserve.get()
        if len(text)>2000 or not 1<=reserve<=99:
            raise ValueError("INVALID_REQUEST")
        bins={p:self.binary(p,self.window) for p in sorted({m["provider"] for m in chosen})}
        if not all(bins.values()):
            return
        prompt=self.tr("Передать до 10 последних сообщений общего чата и роли облачным моделям? Ответы видны всей комнате. Файлы не отправляются.",
                       "Share up to 10 recent chat messages and roles with cloud models? All replies are shared. No files are sent.")
        pinned=self.pinned
        if pinned:
            prompt+="\n"+self.tr("Модели также получат закреплённую цель.","Models also receive the pinned goal.")
        import team_budget as budget
        config=budget.profile(self.q)
        floors=" · ".join(f"{p} {budget.floor(config,p,reserve)}%" for p in sorted(bins))
        if messagebox.askyesno("HelioTail",prompt+"\n"+"\n".join(map(room.identity,chosen))+"\n"+self.tr("Резерв ","Reserve ")+floors,parent=self.window):
            self.entry.delete("1.0","end")
            self.work(lambda:room.discuss(self.q,team,target,text,bins,reserve,self.stop,pinned=pinned),lambda _:None)

    def edit(self,add):
        if add and len(self.team)>=6:
            raise ValueError("ROOM_SIZE")
        index=len(self.team) if add else int(self.list.selection()[0])
        m=room.member("","writer","Codex",room.AVATARS[index]) if add else self.team[index]
        tr=self.tr
        dlg=tk.Toplevel(self.window,bg=BG)
        dlg.title(tr("Профиль агента","Agent profile"))
        dlg.transient(self.window)
        dlg.grab_set()
        pad=tk.Frame(dlg,bg=BG)
        pad.pack(padx=18,pady=14)
        def field(caption,value,items=None):
            row=self.row(pad)
            self.label(row,caption).pack(side="left",padx=4)
            box=ttk.Entry(row,width=30) if items is None else ttk.Combobox(row,width=28,state="readonly",values=items)
            if items is None:
                box.insert(0,value)
            else:
                box.set(value)
            box.pack(side="right")
            return box
        name=field(tr("Имя","Name"),m["name"])
        avatar=m["avatar"]
        built_in=avatar if avatar in room.AVATARS else room.AVATARS[index]
        icons=self.row(pad)
        preview=tk.Label(icons,bg=BG,fg=MINT,font=("Segoe UI Emoji",22),width=2)
        preview.pack(side="left",padx=(0,8))
        picker=ttk.Combobox(icons,width=4,values=room.AVATARS,state="readonly")
        picker.pack(side="left",padx=3)
        def preview_icon(value):
            nonlocal avatar
            if value in room.AVATARS:
                picker.set(value)
                preview.configure(image="",text=value,width=2,height=1)
                preview.photo=None
            else:
                img=team_avatar.photo(preview,value,ui_px(dlg,48))
                picker.set("")
                preview.configure(image=img,text="",width=img.width(),height=img.height())
                preview.photo=img
            avatar=value
        def upload():
            path=filedialog.askopenfilename(parent=dlg,title=tr("Аватар агента","Agent avatar"),
                                            filetypes=[(tr("Изображения","Images"),"*.png *.jpg *.jpeg *.webp")])
            if not path:
                return
            try:
                preview_icon(team_avatar.load(path))
            except ValueError:
                messagebox.showerror("HelioTail",tr("Выберите статичное изображение PNG, JPEG или WebP до 16 МБ и 20 Мп.",
                                                    "Choose a still PNG, JPEG or WebP up to 16 MB and 20 MP."),parent=dlg)
        picker.bind("<<ComboboxSelected>>",lambda e:preview_icon(picker.get()))
        self.button(icons,tr("Загрузить…","Upload…"),upload,VIOLET)
        self.button(icons,tr("Сбросить","Reset"),lambda:preview_icon(built_in))
        preview_icon(avatar)
        role=field(tr("Роль","Role"),self.roles[room.ROLES.index(m["role"])],self.roles)
        provider=field(tr("Клиент","Client"),m["provider"],PROVIDERS)
        probe_clients=("Codex","Claude")
        default=tr("По умолчанию","Default")
        choices={m["model"]:[m["effort"]]} if m["model"] else {}
        model=field(tr("Модель","Model"),m["model"] or default,[default,*choices])
        effort=field(tr("Усилие","Effort"),m["effort"] or default,[m["effort"] or default])
        def levels(*_):
            opts=[v or default for v in choices.get(model.get(),[default])]
            effort.configure(values=opts)
            effort.set(effort.get() if effort.get() in opts else opts[0])
        def reset(*_):
            check.configure(state="normal" if provider.get() in probe_clients else "disabled")
            notice.configure(text="")
            choices.clear()
            model.configure(values=[default])
            model.set(default)
            levels()
        provider.bind("<<ComboboxSelected>>",reset)
        model.bind("<<ComboboxSelected>>",levels)
        def fetch(probe=False):
            p=provider.get()
            if probe and p not in probe_clients:
                return
            try:
                b=self.binary(p,dlg)
            except (OSError,ValueError,ProviderError) as exc:
                code="CHECK_CLI_PATH" if isinstance(exc,OSError) else str(exc)
                notice.configure(text=team_status.stage_label(code,tr),fg="#ffb5ad")
                return
            if not b:
                return
            if probe:
                if p=="Claude":
                    prompt=tr("Запустить этот файл для проверки версии Claude Code и состояния входа? Запрос к модели не отправляется.",
                              "Run this executable to check the Claude Code version and sign-in status? No model call will be made.")
                else:
                    prompt=tr("Запустить этот файл для проверки параметров Codex CLI? Модель не вызывается.",
                              "Run this executable to check Codex CLI options? No model call will be made.")
                if not messagebox.askyesno("HelioTail",prompt+"\n\n"+b[0],parent=dlg,default="no"):
                    return
            provider.configure(state="disabled")
            check.configure(state="disabled")
            models.configure(state="disabled")
            notice.configure(text=tr("Проверяю CLI…","Checking CLI…") if probe else tr("Запрашиваю модели…","Fetching models…"),fg=MINT)
            def load():
                if probe:
                    return check_claude(b,self.stop) if p=="Claude" else check_codex(b,self.stop)
                with connect(p,b,self.stop) as client:
                    return {k:v for k,v in client.catalog().items() if v}
            def loaded(data,error=""):
                if not dlg.winfo_exists():
                    return
                provider.configure(state="readonly")
                check.configure(state="normal" if p in probe_clients else "disabled")
                models.configure(state="normal")
                if error:
                    notice.configure(text=error,fg="#ffb5ad")
                elif probe:
                    version=data["version"] or tr("версия неизвестна","unknown version")
                    if p=="Claude":
                        signed_in=data["authenticated"]
                        result=(tr("Вход подтверждён","Signed in") if signed_in else
                                tr("Вход · claude auth login\nFree · Claude Desktop в ручном режиме",
                                   "Sign in · claude auth login\nFree · Claude Desktop in manual mode"))
                        notice.configure(text=f"Claude Code {version}\n{result}",fg=MINT if signed_in else "#ffb5ad")
                    else:
                        mode="--log-dir" if data["native_log"] else "log_dir"
                        result=tr("Параметры подходят","Compatible options")
                        notice.configure(text=f"Codex {version}\n{result} · stdio · {mode}")
                else:
                    notice.configure(text="")
                    choices.clear()
                    choices.update(data)
                    model.configure(values=[default,*choices])
                    if model.get() not in choices:
                        model.set(default)
                    levels()
                    model.focus_set()
                    model.event_generate("<Down>")
            self.work(load,loaded,lambda error:loaded(None,error))
        clients=self.row(pad)
        models=self.button(clients,tr("Получить модели клиента","Fetch client models"),fetch)
        check=self.button(clients,tr("Проверить CLI","Check CLI"),lambda:fetch(True),side="right")
        if provider.get() not in probe_clients:
            check.configure(state="disabled")
        notice=self.label(pad,"")
        notice.configure(width=1,height=3,wraplength=ui_px(dlg,305))
        notice.pack(fill="x")
        self.label(pad,tr("Указания для роли · до 500 знаков","Role instructions · up to 500 characters")).pack(anchor="w")
        notes=tk.Text(pad,width=45,height=4,wrap="word")
        notes.insert("1.0",m["notes"])
        notes.pack(fill="x",pady=6)
        def accept():
            rows=self.team.copy()
            rows[index:index+1]=[room.member(name.get(),room.ROLES[role.current()],provider.get(),avatar,
                                           "" if model.get()==default else model.get(),
                                           "" if effort.get()==default else effort.get(),
                                           notes.get("1.0","end").strip())]
            self.team=room.validate(rows,False)
            self.populate(index)
            dlg.destroy()
        self.button(self.row(pad),tr("Применить","Apply"),accept,VIOLET)
        name.focus_set()
