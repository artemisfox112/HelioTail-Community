"""Local client discovery and opt-in compatibility checks for the team window."""
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, ttk

from controls import BG, INK, MUTED, PANEL, team_geometry, ui_px, work_area
from team_clients import CLI_NAMES, DESKTOP, TEAM_PROVIDERS, executable
from team_discovery import client_candidates, client_status
from team_status import client_label

ACCENT = "#6448d7"
BUTTON = "#353050"


def approved(file, provider, project):
    path = Path(file)
    if (not path.is_absolute() or path.drive.startswith("\\")
            or path.resolve(strict=True).is_relative_to(project.resolve(strict=True))):
        raise ValueError("CHECK_CLI_PATH")
    return executable(path, provider)


def _probe(out, stop, q, tr, provider, file):
    """No Tk calls, even if the user closed the window during a slow probe."""
    try:
        binary = approved(file, provider, q.ws.root)
        status = client_status(q, provider, tr, binary=binary, stop=stop, probe=True)
    except InterruptedError:
        return
    except Exception:
        binary = None
        status = dict(state="attention", label=tr("Проверьте файл", "Check file"),
                      hint=tr("Выберите доверенный файл CLI вне проекта.",
                              "Choose a trusted CLI executable outside the project."))
    if not stop.is_set():
        out.put((binary, status))


class Clients:
    def __init__(self, owner, q, tr, binaries, desktop):
        self.q, self.tr, self.binaries, self.desktop = q, tr, binaries, desktop
        self.stop = Event()
        self.out = SimpleQueue()
        self.timer = None
        self.history = {}
        self.paths = {}
        win = self.window = tk.Toplevel(owner, bg=BG)
        win.title("HelioTail · " + tr("Подключение", "Clients"))
        team_geometry(win, 662, 432)
        width, height = work_area(win)
        win.minsize(min(ui_px(win, 610), width-30), min(ui_px(win, 415), height-60))
        win.bind("<Destroy>", self._close, add="+")
        win.bind("<Escape>", lambda e: win.destroy())
        frame = tk.Frame(win, bg=BG)
        frame.pack(fill="both", expand=True, padx=ui_px(win, 20), pady=ui_px(win, 14))
        tk.Label(frame, text=tr("Подключение агентов", "Agent connections"),
                 font=("Segoe UI", 15, "bold"), bg=BG, fg=INK).pack(anchor="w")
        tabs = tk.Frame(frame, bg=BG)
        tabs.pack(fill="x", pady=(10, 12))
        self.tabs = {}
        for i, provider in enumerate(TEAM_PROVIDERS):
            tabs.columnconfigure(i, weight=1, uniform="provider")
            button = self._button(tabs, client_label(provider), lambda p=provider: self.select(p))
            button.grid(row=0, column=i, sticky="ew", padx=(0 if not i else 5, 0))
            self.tabs[provider] = button
        footer = tk.Frame(frame, bg=BG)
        footer.pack(side="bottom", fill="x", pady=(10, 0))
        self._button(footer, tr("Закрыть", "Close"), win.destroy).pack(side="right")
        self.action = self._button(footer, "", self.check)
        self.action.configure(bg=ACCENT)
        self.action.pack(side="left")
        self.rescan = self._button(footer, tr("Обновить", "Rescan"), self.refresh)
        self.rescan.pack(side="left", padx=6)
        card = tk.Frame(frame, bg=PANEL, padx=14, pady=10)
        card.pack(fill="both", expand=True)
        self.label = tk.Label(card, bg=PANEL, font=("Segoe UI", 12, "bold"), fg=INK)
        self.label.pack(anchor="w")
        self.hint = tk.Label(card, bg=PANEL, fg=INK, anchor="w", justify="left", width=1)
        self.hint.pack(fill="x", pady=(3, 6))
        self.notice = tk.Label(card, bg=PANEL, fg=MUTED, anchor="w", justify="left", width=1)
        self.notice.pack(side="bottom", fill="x", pady=(6, 0))
        for w in (self.hint, self.notice):
            w.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(1, e.width-6)))
        self.pick = tk.Frame(card, bg=PANEL)
        self.browse = self._button(self.pick, tr("Обзор…", "Browse…"), self.choose)
        self.path = ttk.Combobox(self.pick, state="readonly", width=1)
        self.path.pack(side="left", fill="x", expand=True)
        self.path.bind("<<ComboboxSelected>>", self.changed)
        # Show the entire path, including any differing version directory.
        self.details = tk.Text(card, bg="#161428", fg=INK, width=1, height=2, wrap="char",
                               padx=6, pady=3, relief="flat", font=("Consolas", 9))
        self.bar = ttk.Scrollbar(card, command=self.details.yview)
        self.details.configure(yscrollcommand=self.bar.set)
        self.select("Codex")

    @staticmethod
    def _button(parent, caption, fn):
        return tk.Button(parent, text=caption, command=fn, relief="flat", bg=BUTTON, fg=INK,
                         padx=8, pady=5, cursor="hand2")

    def _close(self, event):
        if event.widget is self.window:
            self.stop.set()
            if self.timer:
                self.window.after_cancel(self.timer)

    def show(self, info):
        color = {"ok": "#65e3c2", "found": "#c0aaff"}.get(info["state"], "#ffce88")
        self.label.configure(text=info["label"], fg=color)
        self.hint.configure(text=info["hint"])

    def select(self, provider):
        if self.timer:
            return
        self.provider = provider
        for p, button in self.tabs.items():
            button.configure(bg=ACCENT if p == provider else BUTTON)
        self.scan()

    def refresh(self):
        p = self.provider
        self.paths.pop(p, None)
        self.history.pop(p, None)
        self.scan()

    def scan(self):
        tr, p = self.tr, self.provider
        if p == DESKTOP:
            for w in (self.browse, self.pick, self.bar, self.details):
                w.pack_forget()
            self.show(client_status(self.q, p, tr))
            self.notice.configure(text=tr("Для Claude Free используйте приложение Claude Desktop. "
                                          "Связь проверяется только для выбранного проекта.",
                                          "For Claude Free use the Claude Desktop app. "
                                          "The connection is checked for this project only."))
            self.action.configure(text=tr("Настроить MCP…", "Set up MCP…"), state="normal", bg=ACCENT)
            return
        self.browse.pack(side="right", padx=(6, 0))
        self.pick.pack(fill="x", pady=(0, 5))
        self.bar.pack(side="right", fill="y")
        self.details.pack(fill="both", expand=True)
        self.notice.configure(text=tr("«Проверить» запустит выбранный файл без передачи проекта. "
                                      "Совместимый клиент будет выбран до закрытия Agent Teams.",
                                      "Check runs the selected file without sharing the project. "
                                      "A compatible client stays selected until you close Agent Teams."))
        self.action.configure(text=tr("Проверить", "Check"))
        paths = client_candidates(self.q.ws.root, p)
        selected = self.paths.get(p) or (self.binaries.get(p) or ("",))[0]
        self.options = list(dict.fromkeys(([selected] if selected else []) + paths))
        labels = [f"{i}   {Path(file).name}   ·   {Path(file).parent.name[:36]}" for i, file in
                  enumerate(self.options, 1)]
        self.path.configure(values=labels)
        if labels:
            self.path.current(0)
        else:
            self.path.set(tr("Выберите файл…", "Select an executable…"))
        self.changed()

    def choose(self):
        p = self.provider
        file = filedialog.askopenfilename(parent=self.window, title=client_label(p),
                                          filetypes=[(client_label(p), CLI_NAMES[p][1])])
        if file:
            self.paths[p] = str(Path(file))
            self.scan()

    def changed(self, _event=None):
        i = self.path.current()
        p, file, tr = self.provider, self.options[i] if i >= 0 else "", self.tr
        self.paths[p] = file
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", file)
        self.details.configure(state="disabled")
        self.action.configure(state="normal" if file else "disabled", bg=ACCENT if file else BUTTON)
        if not file:
            self.show(client_status(self.q, p, tr))
        elif p in self.history and self.history[p][0] == file:
            self.show(self.history[p][1])
        else:
            self.show(dict(state="found", label=tr("Файл выбран", "File selected"),
                           hint=tr("Проверьте путь. Запускайте только знакомые программы.",
                                   "Check the path. Only run software you trust.")))

    def check(self):
        if self.timer:
            return
        if self.provider == DESKTOP:
            self.desktop(self.window)
            return
        for w in (*self.tabs.values(), self.action, self.rescan, self.browse, self.path):
            w.configure(state="disabled")
        self.show(dict(state="found", label=self.tr("Проверка…", "Checking…"),
                       hint=self.tr("Можно закрыть окно для отмены.", "Close this window to cancel.")))
        self.checking = self.paths[self.provider]
        Thread(target=_probe, args=(self.out, self.stop, self.q, self.tr, self.provider, self.checking),
               daemon=True).start()
        self.poll()

    def poll(self):
        try:
            binary, info = self.out.get_nowait()
        except Empty:
            self.timer = self.window.after(80, self.poll)
            return
        self.timer = None
        if info["state"] == "ok":
            self.binaries[self.provider] = binary
        elif self.binaries.get(self.provider, ("",))[0] == self.checking:
            self.binaries.pop(self.provider, None)
        self.history[self.provider] = (self.checking, info)
        for w in (*self.tabs.values(), self.action, self.rescan, self.browse):
            w.configure(state="normal")
        self.path.configure(state="readonly")
        self.show(info)
