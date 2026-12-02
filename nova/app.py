"""Ana pencere: ikon şeridi, sayfa alanı, durum çubuğu, Ctrl+K araması ve sistem tepsisi."""
import ctypes
import os
import queue
import sys
import threading
import time
import tkinter as tk
import traceback

import customtkinter as ctk
import psutil
from PIL import Image

from . import APP_NAME, VERSION, store, util
from .game import GameMode
from .theme import BADGE, C, F, I, disp, icon, init_fonts, mono, set_accent, tui, ui
from .widgets import Toast, Tooltip, confirm, mix, set_icon

from .pages.dashboard import DashboardPage
from .pages.gamepage import GamePage
from .pages.tweaks import TweaksPage
from .pages.clean import CleanPage
from .pages.startup import StartupPage
from .pages.services import ServicesPage
from .pages.tasks import TasksPage
from .pages.network import NetworkPage
from .pages.security import SecurityPage
from .pages.power import PowerPage
from .pages.apps import AppsPage
from .pages.hardware import HardwarePage
from .pages.repair import RepairPage
from .pages.history import HistoryPage, UndoSettingsPage
from .pages.diagnostics import DiagnosticsPage
from .pages.risky import RiskyPage
from .pages.settings import AboutPage, SettingsPage
from .pages.setup import SetupPage
from .pages.performance import PerformancePage
from .pages.maintenance import GROUPS, MaintenancePage
from .pages.format_tools import ChecklistPage, DriverDiagnosisPage, RestartCenterPage
from .pages.simplify import SimplifyPage
from .pages.format_plan import FormatPlanPage

PAGES = [DashboardPage, DiagnosticsPage, GamePage, TweaksPage, CleanPage, StartupPage, ServicesPage, TasksPage,
         NetworkPage, SecurityPage, PowerPage, AppsPage, HardwarePage, RepairPage, RiskyPage, HistoryPage]
BOTTOM_PAGES = [SettingsPage]
ALL_PAGES = PAGES + BOTTOM_PAGES + [SetupPage, PerformancePage, MaintenancePage, AboutPage, SimplifyPage, FormatPlanPage,
                                    UndoSettingsPage, ChecklistPage, DriverDiagnosisPage, RestartCenterPage]


def resource(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "assets", name)


class Job:
    def __init__(self, bar, title, cancellable):
        self.bar = bar
        self.title = title
        self.frac = None
        self.text = ""
        self.stop = threading.Event() if cancellable else None
        self.done = False

    def progress(self, frac=None, text=None):
        """İş parçacığından çağrılabilir. frac: 0..1 ya da None (belirsiz)."""
        if frac is not None:
            frac = max(0.0, min(1.0, frac))
        self.frac = frac
        if text is not None:
            self.text = text
        self.bar.app.post(self.bar.refresh)

    def cancelled(self):
        return bool(self.stop and self.stop.is_set())

    def finish(self):
        self.done = True
        self.bar.app.post(lambda: self.bar.remove(self))


class JobBar:
    """Durum çubuğundaki ilerleme göstergesi: uzun işlemler arka planda sürerken yüzdeyi gösterir."""

    def __init__(self, master, app):
        self.app = app
        self.jobs = []
        self.frame = ctk.CTkFrame(master, fg_color="transparent")
        self.lbl = ctk.CTkLabel(self.frame, text="", font=ui(9), text_color=C.fg2, anchor="e")
        self.lbl.pack(side="left", padx=(0, 8))
        self.pb = ctk.CTkProgressBar(self.frame, width=200, height=8, fg_color=C.track, progress_color=C.acc,
                                     corner_radius=4)
        self.pb.pack(side="left")
        self.pct = ctk.CTkLabel(self.frame, text="", font=ui(9, "bold"), text_color=C.acc, width=44)
        self.pct.pack(side="left", padx=(8, 0))
        self.cancel = ctk.CTkButton(self.frame, text="Durdur", width=64, height=24, corner_radius=6, font=ui(9),
                                    fg_color=C.sel, hover_color=C.line2, text_color=C.fg2, command=self._cancel)
        self.cancel.pack(side="left", padx=(8, 0))
        self.indet = False
        self.visible = True
        self.refresh()

    def start(self, title, cancellable=False):
        job = Job(self, title, cancellable)
        self.jobs.append(job)
        self.app.post(self.refresh)
        return job

    def remove(self, job):
        if job in self.jobs:
            self.jobs.remove(job)
        self.refresh()

    def _cancel(self):
        for j in self.jobs:
            if j.stop:
                j.stop.set()
                j.text = "durduruluyor…"
        self.refresh()

    def refresh(self):
        if getattr(self.app, "jobs", None) is self:
            self.app._sync_status_bar()
        if not self.jobs:
            if self.indet:
                self.pb.stop()
                self.indet = False
            for w in (self.lbl, self.pb, self.pct, self.cancel):
                w.pack_forget()
            self.visible = False
            return
        if not self.visible:
            self.lbl.pack(side="left", padx=(0, 8))
            self.pb.pack(side="left")
            self.pct.pack(side="left", padx=(8, 0))
            self.visible = True
        job = self.jobs[-1]
        extra = f"  (+{len(self.jobs) - 1} iş)" if len(self.jobs) > 1 else ""
        text = job.title + (f": {job.text}" if job.text else "") + extra
        self.lbl.configure(text=text if len(text) < 70 else text[:67] + "…")
        if job.frac is None:
            if not self.indet:
                self.pb.configure(mode="indeterminate")
                self.pb.start()
                self.indet = True
            self.pct.configure(text="")
        else:
            if self.indet:
                self.pb.stop()
                self.pb.configure(mode="determinate")
                self.indet = False
            self.pb.set(job.frac)
            self.pct.configure(text=f"%{job.frac * 100:.0f}")
        if any(j.stop for j in self.jobs):
            self.cancel.pack(side="left", padx=(8, 0))
        else:
            self.cancel.pack_forget()


class App(ctk.CTk):
    def __init__(self):
        set_accent(store.config.get("accent"))
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=C.bg)
        init_fonts(self)
        self.title(f"{APP_NAME}")
        self.ico_path = resource("nova.ico") if os.path.exists(resource("nova.ico")) else None
        try:
            if self.ico_path:
                self.iconbitmap(default=self.ico_path)
        except Exception:
            pass
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(1536, int(sw * .93)), min(978, int(sh * .90))
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+{max((sh - h) // 2 - 20, 0)}")
        self.minsize(980, 520)

        self.q = queue.Queue()
        self.session_log = []
        self.admin = util.is_admin()
        self.toast = Toast(self)
        self.game = GameMode(self)
        self.pages = {}
        self.page_classes = {p.key: p for p in ALL_PAGES}
        self.current = None
        self.back_stack = []
        self.rail_btns = {}
        self.tray = None
        self._quitting = False
        self._in_tray = False

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_rail()
        content = ctk.CTkFrame(self, fg_color=C.bg, corner_radius=0)
        content.grid(row=0, column=1, sticky="nsew")
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(1, weight=1)
        self.navigation = ctk.CTkFrame(content, fg_color=C.rail, corner_radius=0)
        self.navigation.grid(row=0, column=0, sticky="ew")
        self.back_button = ctk.CTkButton(self.navigation, text="‹  Geri", width=82, height=30, font=ui(10, "bold"),
                                         fg_color=C.sel, hover_color=C.line2, anchor="w",
                                         command=self.go_back)
        self.back_button.pack(side="left", padx=(14, 10), pady=7)
        Tooltip(self.back_button, "Önceki ekran (Alt + Sol Ok)")
        self.nav_caption = ctk.CTkLabel(self.navigation, anchor="w", font=ui(10), text_color=C.fg2)
        self.nav_caption.pack(side="left", fill="x", expand=True, padx=(0, 12))
        self.host = ctk.CTkFrame(content, fg_color=C.bg, corner_radius=0)
        self.host.grid(row=1, column=0, sticky="nsew")
        self.host.grid_columnconfigure(0, weight=1)
        self.host.grid_rowconfigure(0, weight=1)
        self._build_status()

        self.bind("<Alt-Left>", self._back_key)
        self.bind_all("<Control-k>", lambda e: self.open_palette())
        self.bind_all("<Control-K>", lambda e: self.open_palette())
        self.bind_all("<Control-f>", lambda e: self.pages[self.current].focus_search() if self.current else None)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.bind("<Unmap>", self._on_unmap)
        self.report_callback_exception = self._tk_error

        self.after_idle(self._style_titlebar)
        self.after(30, self._pump)
        self.show("dash")
        self.log(f"{APP_NAME} {VERSION} başladı." + ("" if self.admin else " Yönetici izni yok: bazı işlemler çalışmaz."),
                 "info" if self.admin else "warn")
        self.after(300, self._start_tray)
        self.after(800, self._check_leftover_game)
        self.after(5000, self._auto_update_check)
        self.after(2500, self._prefetch)

    # ------------------------------------------------------------------ altyapı
    def _prefetch(self):
        """Yavaş sayfaların verisini arka planda hazırlar; sekme açılınca beklemeden gelir."""
        jobs = [j for cls in ALL_PAGES if cls.key not in self.pages for j in cls.prefetch()]
        if not jobs:
            return
        from concurrent.futures import ThreadPoolExecutor
        ex = ThreadPoolExecutor(max_workers=3, thread_name_prefix="nova-warm")
        for key, fn in jobs:
            ex.submit(util.warm, key, fn)
        ex.shutdown(wait=False)

    def post(self, fn):
        """Arka plan iş parçacığından arayüze iş gönderir."""
        self.q.put(fn)

    def _pump(self):
        try:
            for _ in range(200):
                fn = self.q.get_nowait()
                try:
                    fn()
                except tk.TclError:
                    pass
                except Exception:
                    self._tk_error(*sys.exc_info())
        except queue.Empty:
            pass
        if not self._quitting:
            self.after(30, self._pump)

    def bg(self, fn, done=None, err=None):
        def work():
            try:
                res = fn()
            except Exception as e:  # noqa: BLE001
                store.write_log("HATA " + traceback.format_exc())
                if err:
                    self.post(lambda e=e: err(e))
                else:
                    self.post(lambda e=e: self.log(f"Hata: {e}", "bad"))
                return
            if done:
                self.post(lambda: done(res))
        return util.spawn(work)

    def job(self, title, fn, done=None, cancellable=False):
        """fn(job) arka planda çalışır; alttaki çubukta ilerleme gösterilir."""
        job = self.jobs.start(title, cancellable)

        def finish(res):
            job.finish()
            if done:
                done(res)

        def fail(e):
            job.finish()
            self.log(f"{title} başarısız: {e}", "bad")
        self.bg(lambda: fn(job), finish, fail)
        return job

    def _tk_error(self, exc, val, tb):
        store.write_log("ARAYÜZ HATASI " + "".join(traceback.format_exception(exc, val, tb)))
        self.log(f"Beklenmeyen hata: {val}", "bad")

    def log(self, msg, level="info"):
        stamp = time.strftime("%H:%M:%S")
        self.session_log.append((stamp, level, msg))
        store.write_log(f"[{level}] {msg}")

        def do():
            fg = {"ok": C.ok, "warn": C.warn, "bad": C.bad}.get(level, C.fg2)
            self.status_dot.configure(text_color=fg)
            self.status_lbl.configure(text=f"{stamp}  {msg}", text_color=fg if level != "info" else C.fg2)
            if level in ("ok", "warn", "bad") and self.winfo_viewable():
                self.toast.show(msg, level)
        if threading.current_thread() is threading.main_thread():
            do()
        else:
            self.post(do)

    # ------------------------------------------------------------------ düzen
    def _style_titlebar(self):
        # Keep Windows caption controls, keyboard shortcuts and snap behavior.
        try:
            parent = ctypes.windll.user32.GetParent
            parent.argtypes = [ctypes.c_void_p]
            parent.restype = ctypes.c_void_p
            frame = parent(self.winfo_id())
            attributes = ctypes.windll.dwmapi.DwmSetWindowAttribute
            attributes.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
            for attribute, value in ((20, 1), (35, 0x191715), (36, 0xF1F1F1)):
                color = ctypes.c_int(value)
                attributes(frame, attribute, ctypes.byref(color), ctypes.sizeof(color))
        except (OSError, AttributeError):
            pass

    def _build_rail(self):
        rail = ctk.CTkFrame(self, fg_color=C.rail, corner_radius=0, width=246)
        rail.grid(row=0, column=0, rowspan=2, sticky="ns")
        rail.grid_propagate(False)
        rail.grid_columnconfigure(0, weight=1)
        rail.grid_rowconfigure(1, weight=1)
        brand = ctk.CTkFrame(rail, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=17, pady=(23, 26))
        logo_path = resource("nova.png")
        if os.path.isfile(logo_path):
            with Image.open(logo_path) as image:
                logo = ctk.CTkImage(image.copy(), size=(45, 45))
            ctk.CTkLabel(brand, text="", image=logo).pack(side="left", padx=(0, 10))
        words = ctk.CTkFrame(brand, fg_color="transparent")
        words.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(words, text=APP_NAME, font=disp(15), text_color=C.fg, anchor="w").pack(fill="x")
        ctk.CTkLabel(words, text="Windows performans ve bakım aracı", font=ui(7), text_color=C.fg2,
                     anchor="w", height=15).pack(fill="x")
        menu = ctk.CTkScrollableFrame(rail, fg_color=C.rail, corner_radius=0,
                                      scrollbar_fg_color=C.rail, scrollbar_button_color=C.line2,
                                      scrollbar_button_hover_color=C.track)
        self.rail_menu = menu
        menu.grid(row=1, column=0, sticky="nsew")
        ctk.CTkFrame(menu, fg_color=C.line2, height=1).pack(fill="x", padx=16, pady=(0, 9))

        entries = (
            ("dash", "Performans Konsolu"), ("setup", "Program kur"), ("maintenance", "Tüm araçlar"),
            ("performance", "Performansı ölç"), ("clean", "Disk temizliği"), ("game", "Oyun Modu"),
            ("tweaks", "Windows ayarları"), ("settings", "NOVA ayarları"), ("about", "Hakkında"),
        )
        for key, label in entries:
            self._rail_button(menu, label, self.page_classes[key].glyph, lambda k=key: self.show(k), key)

        footer = ctk.CTkFrame(rail, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=16, pady=(8, 16))
        ctk.CTkFrame(footer, fg_color=C.line2, height=1).pack(fill="x", pady=(0, 13))
        status = ctk.CTkFrame(footer, fg_color="transparent")
        status.pack(fill="x")
        self.system_icon = tk.Canvas(status, width=47, height=47, bg=C.rail, highlightthickness=0)
        self.system_icon.pack(side="left", padx=(0, 10))
        ctk.CTkLabel(status, text="Sistem Durumu", font=ui(11, "bold"), anchor="w",
                     text_color=C.fg, height=23).pack(fill="x")
        self.system_caption = ctk.CTkLabel(status, font=ui(10, "bold"), anchor="w", height=21)
        self.system_caption.pack(fill="x")
        self.status_target = "dash"
        for item in status.winfo_children():
            item.configure(cursor="hand2")
            item.bind("<Button-1>", lambda _: self.show(self.status_target))
        self.set_system_status("Ölçüm bekleniyor", C.fg2)

    def set_system_status(self, message, color):
        pending = (store.config.get("setup_queue") or {}).get("pending")
        self.status_target = "setup" if pending else "dash"
        if pending:
            message, color = f"Kurulum · {len(pending)} kaldı", C.warn
        self.system_caption.configure(text=message, text_color=color)
        self.system_icon.delete("all")
        self.system_icon.create_oval(4, 4, 42, 42, outline=color, width=3)
        if color == C.ok:
            self.system_icon.create_line(13, 23, 21, 31, 34, 16, fill=color, width=3)
        else:
            self.system_icon.create_text(23, 23, text="•", fill=color, font=(F.ui, 15, "bold"))

    def _rail_button(self, master, label, glyph, command, key=None):
        wrapper = ctk.CTkFrame(master, fg_color="transparent", height=48)
        wrapper.pack(fill="x", padx=8, pady=2)
        wrapper.pack_propagate(False)
        item = ctk.CTkButton(wrapper, text=f"         {label}", font=ui(11 if key == "setup" else 12), height=48, corner_radius=6,
                             fg_color="transparent", hover_color=C.sel, text_color=C.fg,
                             anchor="w", border_spacing=8, command=command)
        item.pack(fill="both", expand=True)
        marker = ctk.CTkLabel(wrapper, text=glyph, font=icon(15), text_color=C.fg2,
                              width=24, height=24, bg_color=C.rail)
        marker.place(x=11, rely=.5, anchor="w")
        stripe = tk.Frame(wrapper, width=5, height=40, bg=C.acc, bd=0, highlightthickness=0)
        marker.bind("<Button-1>", lambda _: command())
        if key:
            self.rail_btns[key] = (item, marker, stripe)

    def _build_status(self):
        bar = ctk.CTkFrame(self, fg_color=C.rail, corner_radius=0, height=34)
        self.status_bar = bar
        bar.grid(row=1, column=1, sticky="ew")
        bar.pack_propagate(False)
        self.jobs = JobBar(bar, self)
        self.status_dot = ctk.CTkLabel(bar, text="●", font=ui(8), text_color=C.mut, width=10)
        self.status_dot.pack(side="left", padx=(16, 6))
        self.status_lbl = ctk.CTkLabel(bar, text="", font=ui(9), text_color=C.fg2, anchor="w", cursor="hand2")
        self.status_lbl.pack(side="left", fill="x", expand=True)
        self.status_lbl.bind("<Button-1>", lambda e: self.open_log())
        Tooltip(self.status_lbl, "Oturum kaydını aç")
        right = "Yönetici" if self.admin else "Sınırlı mod (yönetici değil)"
        ctk.CTkLabel(bar, text=f"{right}  ·  v{VERSION}", font=ui(9),
                     text_color=C.mut if self.admin else C.warn).pack(side="right", padx=16)
        self.jobs.frame.pack(side="right", padx=(0, 8))

    def _sync_status_bar(self):
        if self.current == "dash" and not self.jobs.jobs:
            self.status_bar.grid_remove()
        else:
            self.status_bar.grid()

    def _update_navigation(self):
        self.back_button.configure(state="normal" if self.back_stack else "disabled")
        title = self.page_classes[self.current].title
        if self.current not in self.rail_btns:
            title = "Tüm araçlar  ›  " + title
        self.nav_caption.configure(text=title)
        if self.current == "dash" and not self.back_stack:
            self.navigation.grid_remove()
        else:
            self.navigation.grid()

    def _remember_position(self, position):
        if not self.back_stack or self.back_stack[-1] != position:
            self.back_stack.append(position)
            del self.back_stack[:-80]

    def remember_selection(self, page_key, previous):
        if self.current == page_key:
            self._remember_position((page_key, previous))
            self._update_navigation()

    def _back_key(self, _event):
        self.go_back()
        return "break"

    def go_back(self):
        if not self.back_stack:
            return
        key, item = self.back_stack.pop()
        self.show(key, item, back=True)

    def show(self, key, item=None, *, back=False):
        if self.current and not back:
            previous = self.pages[self.current].navigation_item()
            if self.current != key or (item is not None and item != previous):
                self._remember_position((self.current, previous))
        if key not in self.pages:
            page = self.page_classes[key](self.host, self)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = page
        if self.current and self.current != key:
            self.pages[self.current].on_hide()
        page = self.pages[key]
        page.tkraise()
        for k, (button_widget, marker, stripe) in self.rail_btns.items():
            selected = k == (key if key in self.rail_btns else "maintenance")
            highlight = C.warn_bg if selected else C.rail
            button_widget.configure(fg_color=highlight if selected else "transparent",
                                    text_color=C.fg)
            marker.configure(bg_color=highlight, text_color=C.acc if selected else C.fg2)
            if selected:
                stripe.place(x=0, rely=.5, anchor="w")
                stripe.lift()
            else:
                stripe.place_forget()
        self.current = key
        self._sync_status_bar()
        self._update_navigation()
        page.on_show()
        if item is not None:
            page.focus_item(item)
        elif back:
            page.return_to_overview()

    # ------------------------------------------------------------------ Ctrl+K
    def open_palette(self):
        if getattr(self, "_palette", None) and self._palette.winfo_exists():
            self._palette.focus_force()
            return
        index = [(title, group, key, item) for group, entries in GROUPS.items()
                 for key, item, title, _ in entries]
        for cls in ALL_PAGES:
            index.append((cls.title, "Sayfa", cls.key, None))
            for title, key in cls.search_index():
                index.append((title, cls.title, cls.key, key))
        win = ctk.CTkToplevel(self)
        self._palette = win
        win.overrideredirect(True)
        win.configure(fg_color=C.panel)
        w, h = 560, 420
        x = self.winfo_rootx() + (self.winfo_width() - w) // 2
        y = self.winfo_rooty() + 90
        win.geometry(f"{w}x{h}+{x}+{y}")
        outer = ctk.CTkFrame(win, fg_color=C.panel, border_width=1, border_color=C.line2, corner_radius=0)
        outer.pack(fill="both", expand=True)
        var = tk.StringVar()
        ent = ctk.CTkEntry(outer, textvariable=var, placeholder_text="Sayfa, ayar veya araç ara…", height=40,
                           fg_color=C.input, border_color=C.acc, border_width=1, font=ui(11), text_color=C.fg)
        ent.pack(fill="x", padx=12, pady=12)
        box = tk.Frame(outer, bg=C.panel)
        box.pack(fill="both", expand=True, padx=6, pady=(0, 8))
        state = {"sel": 0, "res": []}

        def norm(s):
            return s.lower().replace("ı", "i").replace("İ", "i").replace("ş", "s").replace("ğ", "g") \
                .replace("ü", "u").replace("ö", "o").replace("ç", "c")

        def draw():
            for c in box.winfo_children():
                c.destroy()
            q = norm(var.get().strip())
            res = [r for r in index if not q or all(t in norm(r[0] + " " + r[1]) for t in q.split())][:11]
            state["res"] = res
            state["sel"] = min(state["sel"], max(len(res) - 1, 0))
            for i, (title, group, _k, _it) in enumerate(res):
                on = i == state["sel"]
                bgc = C.sel if on else C.panel
                row = tk.Frame(box, bg=bgc, cursor="hand2")
                row.pack(fill="x")
                tk.Label(row, text=title, bg=bgc, fg=C.fg, font=tui(10), anchor="w").pack(side="left", padx=12, pady=6)
                tk.Label(row, text=group, bg=bgc, fg=C.acc if on else C.mut, font=tui(9)).pack(side="right", padx=12)
                for wdg in [row] + row.winfo_children():
                    wdg.bind("<Button-1>", lambda e, i=i: pick(i))
            if not res:
                tk.Label(box, text="Sonuç yok.", bg=C.panel, fg=C.mut, font=tui(10)).pack(anchor="w", padx=12, pady=8)

        def pick(i=None):
            if i is None:
                i = state["sel"]
            if not state["res"]:
                return
            _t, _g, key, item = state["res"][i]
            close()
            self.show(key, item)

        def move(d):
            if state["res"]:
                state["sel"] = (state["sel"] + d) % len(state["res"])
                draw()

        def close(_e=None):
            if win.winfo_exists():
                win.destroy()

        var.trace_add("write", lambda *_: (state.update(sel=0), draw()))
        ent.bind("<Return>", lambda e: pick())
        ent.bind("<Down>", lambda e: move(1))
        ent.bind("<Up>", lambda e: move(-1))
        ent.bind("<Escape>", close)
        win.bind("<FocusOut>", lambda e: win.after(150, lambda: close() if win.winfo_exists()
                                                    and win.focus_get() is None else None))
        draw()
        win.after(50, lambda: (win.lift(), ent.focus_force()))

    def open_log(self):
        win = ctk.CTkToplevel(self)
        win.title("Oturum kaydı")
        win.geometry("760x420")
        win.configure(fg_color=C.panel)
        win.transient(self)
        box = ctk.CTkTextbox(win, fg_color=C.input, text_color=C.fg2, font=mono(9), wrap="word")
        box.pack(fill="both", expand=True, padx=12, pady=12)
        for stamp, lvl, msg in self.session_log:
            box.insert("end", f"[{stamp}] {msg}\n")
        box.insert("end", f"\nKalıcı kayıt dosyası: {store.LOG_PATH}\n")
        box.configure(state="disabled")
        box.see("end")
        set_icon(self, win)
        win.after(60, win.lift)

    # ------------------------------------------------------------------ tepsi
    def _start_tray(self):
        try:
            import pystray
            from PIL import Image
        except Exception:
            return
        try:
            img = Image.open(resource("nova.ico"))
        except Exception:
            img = Image.new("RGB", (64, 64), C.acc)

        def act(fn):
            return lambda icon_, item: self.post(fn)

        menu = pystray.Menu(
            pystray.MenuItem("NOVA'yı göster", act(self.show_from_tray), default=True),
            pystray.MenuItem("Oyun Modu", act(self.game.toggle), checked=lambda item: self.game.active),
            pystray.MenuItem("Hızlı temizlik (geçici dosyalar)", act(self.quick_clean)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Çıkış", act(self.quit_app)),
        )
        self.tray = pystray.Icon("NOVA", img, APP_NAME, menu)
        self.tray.run_detached()
        self.after(2000, self._tray_tick)

    def _tray_tick(self):
        if self.tray and not self._quitting:
            try:
                cpu = psutil.cpu_percent(None)
                ram = psutil.virtual_memory().percent
                g = "  ·  Oyun Modu açık" if self.game.active else ""
                self.tray.title = f"{APP_NAME}\nİşlemci {cpu:.0f}%  ·  Bellek {ram:.0f}%{g}"
            except Exception:
                pass
            self.after(4000, self._tray_tick)

    def to_tray(self):
        if not self.tray:
            self.iconify()
            return
        self._in_tray = True
        self.withdraw()
        if not store.config.get("tray_hint_shown"):
            store.config.set("tray_hint_shown", True)
            try:
                self.tray.notify("NOVA arka planda çalışmaya devam ediyor. Açmak için tepsideki simgeye "
                                 "çift tıkla.", APP_NAME)
            except Exception:
                pass

    def show_from_tray(self):
        self._in_tray = False
        self.deiconify()
        self.state("normal")
        self.lift()
        self.attributes("-topmost", True)
        self.after(200, lambda: self.attributes("-topmost", False))
        self.focus_force()

    def _on_unmap(self, e):
        if e.widget is self and not self._in_tray and store.config.get("minimize_to_tray"):
            self.after(10, lambda: self.to_tray() if self.state() == "iconic" else None)

    def quick_clean(self):
        from .pages.clean import quick_temp_clean

        def done(freed):
            msg = f"Hızlı temizlik bitti: {util.fmt_bytes(freed)} boşaltıldı."
            self.log(msg, "ok")
            if self.tray and self._in_tray:
                try:
                    self.tray.notify(msg, APP_NAME)
                except Exception:
                    pass
        self.log("Hızlı temizlik başladı…")
        self.bg(quick_temp_clean, done)

    # ------------------------------------------------------------------ kapanış
    def _auto_update_check(self):
        from . import updater
        if not updater.due():
            return

        def done(r):
            if r and r.get("newer"):
                self.log(f"NOVA'nın yeni sürümü var: {r['tag']}. Ayarlar > Güncellemeler'den indirebilirsin.", "info")
                self.toast.show(f"Yeni sürüm: {r['tag']}", "info")
        self.bg(updater.check, done, lambda e: None)

    def _check_leftover_game(self):
        st = store.load_state().get("game")
        if st and self.game.active:
            if confirm(self, "Oyun Modu açık kalmış",
                       "Önceki oturumda Oyun Modu kapatılmadan uygulama kapanmış. Duraklatılan servisler ve "
                       "güç planı şimdi eski haline getirilsin mi?", "Eski haline getir"):
                self.game.deactivate()
        self.game.start_monitor()

    def on_close(self):
        if store.config.get("close_to_tray") and self.tray:
            self.to_tray()
            return
        self.quit_app()

    def quit_app(self):
        if any(getattr(self.pages.get(key), "busy", False) for key in ("setup", "simplify", "format-plan", "undo-settings")):
            self.log("İşlem sürüyor. NOVA’yı kapatmadan önce tamamlanmasını bekle.", "warn")
            return
        if self._quitting:
            return
        page = self.pages.get("game")
        if getattr(page, "record_stop", None) is not None:
            page.record_stop.set()
            self.after(250, self.quit_app)
            return
        self.game.shutdown()
        self._quitting = True
        try:
            if self.tray:
                self.tray.stop()
        except Exception:
            pass
        self.destroy()
