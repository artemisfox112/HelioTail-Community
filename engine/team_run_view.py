"""Owner prompts for amendments and explicit checkpoint recovery."""
import tkinter as tk
from tkinter import messagebox

from controls import ui_px
from team_clients import DESKTOP
import team_checkpoint as cp
from team_usage import checkpoint_label, runner_label


def clarify(parent,q,j,tr,refresh,initial=""):
    w=tk.Toplevel(parent,bg="#10101e",padx=16,pady=14)
    w.title(tr("Уточнить задачу","Update task"))
    w.transient(parent)
    w.grab_set()
    cost=cp.per_pass(j)+int(bool(j["crew"].get("architect")))
    extra=tr(" Автозамена допускает ещё одну попытку на каждом этапе с явным отказом.",
             " Fallback allows one extra attempt per explicitly declined step.") if j.get("fallback") else ""
    tk.Label(w,bg="#10101e",fg="#ddd9ff",wraplength=ui_px(w,465),justify="left",
             text=tr("Команда получит уточнение на следующем этапе. Работающие агенты завершат текущий запрос. "
                     "Повторная проверка может потребовать до {} дополнительных запросов.",
                     "The team will use the update at the next step. Current calls can finish. "
                     "Rechecking may use up to {} extra requests.").format(cost)+extra).pack(anchor="w")
    box=tk.Text(w,height=5,width=52,bg="#211e36",fg="white",insertbackground="white",wrap="word")
    box.insert("1.0",initial)
    box.pack(pady=12,fill="x")
    box.focus_set()
    left=min(1000,3000-sum(map(len,j["notes"])))
    count=tk.Label(w,bg="#10101e",fg="#64e6c6")
    count.pack(side="left")
    def update(*_):
        n=len(box.get("1.0","end").strip())
        count.configure(text=f"{n} / {left}")
        send.configure(state="normal" if 0<n<=left and len(j["notes"])<10 else "disabled")
    def submit():
        try:
            cp.steer(q,j["job"],box.get("1.0","end"))
        except ValueError:
            messagebox.showwarning("HelioTail",tr("Задание завершено или достигнут лимит уточнений.",
                                                   "Job finished or update limit reached."),parent=w)
            return
        w.destroy()
        refresh()
    send=tk.Button(w,text=tr("Передать команде","Send to team"),bg="#6349cb",fg="white",
                   relief="flat",command=submit,padx=10,pady=6)
    send.pack(side="right")
    box.bind("<KeyRelease>",update)
    box.bind("<<Modified>>",lambda e:(update(),box.edit_modified(False)))
    w.bind("<Escape>",lambda e:w.destroy())
    update()
    return w


def confirm(parent,j,bins,lang,tr):
    allowance=(tr("Осталось запросов по плану · {} · резерв {}%","Planned calls left · {} · reserve {}%")
               if j.get("fallback") else tr("До {} запросов · резерв {}%","Up to {} calls · reserve {}%"))
    lines=[j["goal"],*j["notes"],"",checkpoint_label(j,lang),
           allowance.format(cp.allowance(j),j["reserve"]),
           tr("Запрос без ответа мог быть оплачен. Повторить незавершённые этапы? "
              "Все выбранные файлы снова будут доступны моделям.",
              "Unanswered calls may have been billed. Retry unfinished steps? "
              "All selected files will be available to the models again."),""]
    if j.get("local"):
        lines=[j["goal"],tr("Повторить локальную проверку без ИИ?","Retry local validation without AI?"),*j["paths"]]
    else:
        if j.get("assignments") and j.get("reviewer"):
            from team_schedule import assignments
            lines.extend(assignments(j,tr))
        else:
            lines.extend(j["paths"])
        if j.get("resources"):
            from team_budget_view import describe
            lines.append(describe(j["forecast"],j["resources"],j["reserve"],tr,lang,bins))
    if j["tests"]:
        from team_tests import groups
        backends=groups(j["tests"],j["python_runner"],j["js_runner"],j["plugins"],j["paths"])
        lines.extend([tr("Повторить проверки?","Rerun checks?"),
                      runner_label(dict(backends=list(backends),plugins=j["plugins"])),*j["tests"]])
        if set(backends)-{"playwright","typescript","specs"}:
            lines.insert(0,tr("Тесты Python и JS выполняются в AppContainer.",
                              "Python and JS tests run in AppContainer."))
    if any(t.endswith(".pw.json") for t in j["tests"]):
        lines.insert(0,tr("Повторить сценарий Playwright в отдельном профиле Edge без сети?",
                          "Run the Playwright scenario in a separate offline Edge profile again?"))
    if j.get("npm"):
        lines.insert(0,tr("Установленные пакеты npm","Installed npm packages")+f" · {j['npm']['count']}")
    if j.get("js_runner")=="playwright" and j["tests"] and "specs" in backends:
        from team_specs import TRUST_RU, TRUST_EN
        lines.insert(0,tr(TRUST_RU,TRUST_EN)+"\n"+", ".join(backends["specs"]))
    if j.get("typecheck"):
        lines.insert(0,"TypeScript · AppContainer")
    if j.get("extra_pages"):
        lines.insert(0,tr("Запросы на дополнительные страницы","Additional page requests")+f" · {j['extra_pages']}")
    if DESKTOP in bins:
        from team_schedule import desktop_notice
        lines.insert(0,desktop_notice(tr))
    lines.extend(p+" · "+v[0] for p,v in bins.items())
    return confirm_text(parent,"\n".join(lines),tr("Продолжить с контрольной точки?","Resume checkpoint?"),
                        tr("Продолжить","Resume"),tr)


def confirm_text(parent,prompt,title,action,tr,*,notice=None):
    w=tk.Toplevel(parent,bg="#10101e",padx=14,pady=14)
    w.title(title)
    w.transient(parent)
    w.grab_set()
    if notice:
        # A fixed, short question with the cost visible above the action.
        w.resizable(False,False)
        for line,color in ((prompt,"#f7f9ff"),(notice,"#ffce88")):
            tk.Label(w,text=line,fg=color,bg="#10101e",justify="left",
                     font=("Segoe UI",10),wraplength=ui_px(w,416)).pack(anchor="w",pady=(0,12))
    else:
        # Long prompts and file lists must remain scrollable even on a small monitor.
        from tkinter.scrolledtext import ScrolledText
        text=ScrolledText(w,width=62,height=16,wrap="word",bg="#211e36",fg="white",padx=10,pady=8)
        text.insert("1.0",prompt)
        text.configure(state="disabled")
        text.pack(fill="both",expand=True,pady=6)
    accepted=False
    def accept():
        nonlocal accepted
        accepted=True
        w.destroy()
    for title,fn,color in ((action,accept,"#146c60"),(tr("Отмена","Cancel"),w.destroy,"#353050")):
        tk.Button(w,text=title,bg=color,fg="white",command=fn,relief="flat",padx=10,pady=6).pack(side="right",padx=4)
    w.bind("<Escape>",lambda e:w.destroy())
    w.wait_window()
    return accepted
