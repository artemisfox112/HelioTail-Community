"""Optional local consent and a read-only view of the exact payload format."""
import tkinter as tk
from controls import BG, PANEL, INK, TEAL, MUTED, button, label, dark_frames, scale_for, work_area
import usage_stats as stats
import json

def offer(app):
    try:
        if stats.status()=="ask" and app.r.winfo_viewable() and not app.r.grab_current():
            show(app,app.r)
    except Exception:pass

def show(app,parent):
    t=lambda en,ru:ru if app.lang=="ru" else en
    win=tk.Toplevel(parent,bg=BG)
    win.title(t("HelioTail · Privacy","HelioTail · Конфиденциальность"))
    win.transient(parent)
    dark_frames(win)
    scale=scale_for(win)
    px=lambda n:round(n*scale)
    width=min(px(512),work_area(win)[0]-px(80))
    body=tk.Frame(win,bg=BG,padx=px(20),pady=px(16))
    body.pack(fill="both",expand=True)
    label(body,t("PRIVACY   /   OPTIONAL","КОНФИДЕНЦИАЛЬНОСТЬ   /   ПО ЖЕЛАНИЮ"),9,TEAL).pack(anchor="w")
    label(body,t("Help improve HelioTail","Помогите улучшить HelioTail"),17,wraplength=width).pack(anchor="w",pady=px(5))
    def note(s):
        label(body,s,10,MUTED,wraplength=width).pack(fill="x",pady=px(3))
    note(t("Count first use, active days, weeks and months, returns after 7 and 30 days, features and AI providers used, successful commands and internal errors.",
           "Учитывать первое использование, активные дни, недели и месяцы, возвраты через 7 и 30 дней, функции и сервисы ИИ, число успешных команд и внутренних ошибок."))
    note(t("No files, command text, prompts, account or device IDs. All features work if you decline. Change this in Manage → Privacy.",
           "Без содержимого файлов, команд, запросов и идентификаторов. Отказ не ограничит функции. Настройку можно изменить в разделе «Управление»."))
    if stats.HOST:
        note(t("If you agree, HelioTail sends the UTC date, version, metric and count to Cloudflare. Our database stores totals without IPs. Cloudflare may process and log your IP. Disabling clears pending reports.",
               "С вашего согласия HelioTail отправит в Cloudflare дату UTC, версию, показатель и число. В нашей базе только суммы без IP. Cloudflare может сохранять IP в своих журналах. При отключении очередь очищается."))
    else:
        note(t("Local preview only. Sending requires new consent.",
               "Локальный просмотр. Для отправки потребуется новое согласие."))
    state=label(body,"",10,TEAL,wraplength=width)
    state.pack(anchor="w",pady=px(5))
    details=tk.Frame(body,bg=PANEL)
    text=tk.Text(details,width=1,height=4,font=("Consolas",10),bg=PANEL,fg=INK,wrap="char",bd=0,padx=8,pady=6)
    scroll=tk.Scrollbar(details,command=text.yview)
    text.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right",fill="y")
    text.pack(fill="both",expand=True)
    active=False
    def refresh():
        nonlocal active
        try:
            active=stats.status()=="on"
            rows=stats.preview()
            state.configure(text=(t("Enabled","Включено") if active else t("Off","Отключено"))+"   ·   "+(t("Pending reports","В очереди") if rows else t("Example only","Пример формата")))
            text.configure(state="normal")
            text.delete("1.0","end")
            for row in rows or [dict(version=stats.VERSION,day=stats.today().isoformat(),metric="day",count=1)]:
                text.insert("end",json.dumps(row,separators=(",",":"))+"\n")
            text.configure(state="disabled")
        except Exception:state.configure(text=t("Local settings unavailable","Настройки недоступны"))
    refresh()
    details.pack(fill="x")
    bar=tk.Frame(body,bg=BG)
    bar.pack(fill="x",pady=(px(14),0))
    previous=parent.grab_current()
    def close():
        win.destroy()
        if previous and previous.winfo_exists():previous.grab_set()
    win.protocol("WM_DELETE_WINDOW",close)
    def finish(enabled):
        try:stats.choose(enabled)
        except Exception:
            state.configure(text=t("Could not save your choice","Не удалось сохранить выбор"))
            return
        if enabled:stats.launch()
        close()
    for i,(caption,value) in enumerate([(t("Disable","Отключить") if active else t("No thanks","Нет, спасибо"),False),(t("Allow","Разрешить"),True)]):
        bar.columnconfigure(i,weight=1,uniform="choice")
        button(bar,caption,lambda x=value:finish(x)).grid(row=0,column=i,sticky="ew",padx=3)
    win.bind("<Escape>",lambda event:close())
    win.update_idletasks()
    win.resizable(True,True)
    win.minsize(win.winfo_reqwidth(),win.winfo_reqheight())
    win.grab_set()
    return win
