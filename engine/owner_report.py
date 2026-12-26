"""Read-only, live owner reports. Fetch and render on the Tk thread."""
import tkinter as tk
from tkinter import ttk

from controls import BG, INK, PANEL, TEAL, button, label, team_geometry, ui_px


def show(parent,title,lang,sections,clear=None):
    """sections returns (heading, lines) pairs with already filtered display text."""
    w=tk.Toplevel(parent,bg=BG)
    w.title("HelioTail · "+title)
    w.transient(parent)
    team_geometry(w,696,488)
    label(w,title,15,INK).pack(fill="x",padx=18,pady=(14,6))
    bottom=tk.Frame(w,bg=BG)
    bottom.pack(side="bottom",fill="x",padx=16,pady=12)
    body=tk.Frame(w,bg=PANEL)
    body.pack(fill="both",expand=True,padx=16)
    scroll=ttk.Scrollbar(body)
    scroll.pack(side="right",fill="y")
    text=w.report=tk.Text(body,yscrollcommand=scroll.set,bg=PANEL,fg=INK,selectbackground="#6349cb",relief="flat",
            font=("Segoe UI",10),padx=14,pady=6,width=30,height=6,wrap="word",state="disabled",
            spacing1=2,spacing3=2)
    scroll.configure(command=text.yview)
    text.pack(fill="both",expand=True)
    text.tag_configure("heading",foreground="#64e6c6",font=("Segoe UI",11,"bold"),
                       spacing1=ui_px(w,10),spacing3=ui_px(w,4))
    text.tag_configure("item",foreground=TEAL)
    timer=last=None

    def refresh():
        nonlocal last
        try:
            rows=sections()
        except Exception:
            rows=[("",["Не удалось обновить данные." if lang=="ru" else "Unable to update data."])]
        if last==rows:
            return
        last=rows
        first=text.yview()[0]
        text.configure(state="normal")
        text.delete("1.0","end")
        for heading,lines in rows:
            if heading:
                text.insert("end",heading+"\n","heading")
            for line in lines:
                text.insert("end",line+"\n","item" if line.startswith("#") else ())
        text.configure(state="disabled")
        text.yview_moveto(first)

    def poll():
        nonlocal timer
        refresh()
        timer=w.after(1600,poll)

    def release(event):
        if event.widget is w and timer:
            w.after_cancel(timer)
            if clear and parent.winfo_exists() and parent.winfo_viewable():
                parent.grab_set()

    if clear:
        def reset():
            if clear():
                refresh()
        button(bottom,"Очистить журнал" if lang=="ru" else "Clear history",reset).pack(side="left")
        w.grab_set()
    button(bottom,"Закрыть" if lang=="ru" else "Close",w.destroy,True).pack(side="right")
    w.bind("<Destroy>",release,add="+")
    w.bind("<Escape>",lambda event:w.destroy())
    w.refresh=refresh
    poll()
    return w
