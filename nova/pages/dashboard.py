"""NOVA Performans Konsolu."""
import math
import time
import tkinter as tk
from collections import defaultdict, deque

import customtkinter as ctk
import psutil

from .. import store, sysinfo, util
from ..game import STEPS
from ..theme import C, F, I, disp, icon, ui
from ..widgets import button, mix, option_menu
from .base import Page
from .performance import _process_sample


class Chart(tk.Canvas):
    def __init__(self, master, height, maximum=100):
        super().__init__(master, bg=C.card, height=height, highlightthickness=0)
        self.maximum = maximum
        self.series = ()
        self.timeline = None
        self.empty = "Ölçüm bekleniyor"
        self.bind("<Configure>", lambda _: self.draw())

    def update_series(self, *series, empty="Ölçüm bekleniyor"):
        self.series = series
        self.empty = empty
        self.draw()

    def draw(self):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 80:
            return
        left, right, top, bottom = 40, width - 10, 8, height - 12
        peak = max((max(values, default=0) for values, _, _, _ in self.series), default=0)
        maximum = self.maximum or max(2, 2 ** math.ceil(math.log2(max(1, peak))))
        for fraction in (1, .5, 0):
            y = bottom - (bottom - top) * fraction
            number = f"{maximum * fraction:g}"
            self.create_text(left - 8, y, text=number + ("%" if self.maximum else ""), fill=C.fg2,
                             anchor="e", font=(F.ui, 8))
            self.create_line(left, y, right, y, fill=C.line2)
        if not any(values for values, _, _, _ in self.series):
            self.create_text((left + right) / 2, (top + bottom) / 2, text=self.empty,
                             fill=C.fg2, font=(F.ui, 10))
        if self.timeline is not None:
            duration, _ = self.timeline
            self.create_text(left, height-5, anchor="w", text=f"−{duration // 60} dk", fill=C.mut, font=(F.ui, 8))
            self.create_text(right, height-5, anchor="e", text="Şimdi", fill=C.mut, font=(F.ui, 8))
        elif len(self.series) == 2:
            middle = (left + right) / 2
            self.create_line(middle, top, middle, bottom, fill=C.acc, dash=(4, 3))
            self.create_text(left + 9, top + 11, text="Önce", fill=C.fg2, anchor="w", font=(F.ui, 9, "bold"))
            self.create_text(middle + 10, top + 11, text="Sonra", fill=C.acc, anchor="w", font=(F.ui, 9, "bold"))
        for seg, (values, color, start, end) in enumerate(self.series):
            if not values:
                continue
            stride = max(1, math.ceil(len(values) / 240))
            indexes = sorted({*range(0, len(values), stride), len(values) - 1})
            xs = self.timeline[1][seg] if self.timeline is not None else None
            points = [
                (left + (right - left) * (xs[index] if xs is not None else start + (end - start) * index / max(1, len(values) - 1)),
                 bottom - (bottom - top) * min(values[index], maximum) / maximum)
                for index in indexes
            ]
            xy = [coordinate for point in points for coordinate in point]
            if len(points) == 1:
                x, y = points[0]
                self.create_oval(x - 2, y - 2, x + 2, y + 2, fill=color, outline="")
            else:
                self.create_polygon(points[0][0], bottom, *xy, points[-1][0], bottom,
                                    fill=mix(C.card, color, .16), outline="")
                self.create_line(*xy, fill=color, width=2)


def process_rows(before, after, seconds, cores, sort_by="CPU"):
    grouped = defaultdict(lambda: [0.0, 0, 0])
    names = {}
    for identity, (name, ticks, rss) in after.items():
        key = name.casefold()
        names[key] = name
        entry = grouped[key]
        entry[1] += rss
        entry[2] += 1
        old_ticks = before.get(identity, (None, None, 0))[1]
        if ticks is not None and old_ticks is not None:
            entry[0] += max(0, ticks - old_ticks) * 100 / (seconds * cores)
    rows = [(names[key], min(cpu, 100.0), rss, count)
            for key, (cpu, rss, count) in grouped.items() if cpu or rss]
    column = 2 if sort_by == "Bellek" else 1
    return sorted(rows, key=lambda row: (-row[column], row[0].casefold()))[:5]


class DashboardPage(Page):
    key = "dash"
    title = "Performans Konsolu"
    glyph = I.dash

    def __init__(self, master, app):
        super().__init__(master, app)
        self.running = False
        self.generation = 0
        self.samples = deque(maxlen=900)
        self.previous_tick = None
        self.previous_io = None
        self.previous_processes = {}
        self.process_time = 0
        self.range = "Son 1 dakika"
        sc = ctk.CTkScrollableFrame(self, fg_color=C.bg, corner_radius=0, scrollbar_button_color=C.line2)
        sc.pack(fill="both", expand=True)
        hero = ctk.CTkFrame(sc, fg_color="transparent")
        hero.pack(fill="x", padx=16, pady=(15, 19))
        title_group = ctk.CTkFrame(hero, fg_color="transparent")
        title_group.pack(side="left")
        ctk.CTkLabel(title_group, text=self.title, font=disp(25), text_color=C.fg, anchor="w").pack(fill="x")
        ctk.CTkLabel(title_group, text="Sistem performansını izle, değişikliklerin etkisini ölç.",
                     text_color=C.fg2, font=ui(11), anchor="w", height=20).pack(fill="x")
        intervals = option_menu(hero, values=["Son 1 dakika", "Son 5 dakika", "Son 30 dakika"],
                          width=137, command=self._change_range)
        intervals.pack(side="right", padx=(12, 0))
        intervals.set(self.range)
        self.monitor = ctk.CTkLabel(hero, text="●  Ölçüm bekleniyor", text_color=C.fg2, font=ui(9))
        self.monitor.pack(side="right")

        metrics = ctk.CTkFrame(sc, fg_color="transparent")
        metrics.pack(fill="x", padx=11)
        metrics.grid_columnconfigure((0, 1, 2), weight=1, uniform="metric")
        self.metrics = []
        for index, (title, glyph) in enumerate((("İşlemci", I.chip), ("Bellek", I.tweak), ("Disk", I.folder))):
            card = self._card(metrics)
            card.grid(row=0, column=index, sticky="nsew", padx=5)
            top = self._heading(card, title, glyph)
            value = ctk.CTkLabel(top, text="—", font=disp(23), text_color=C.fg, width=66)
            value.pack(side="right")
            subtitle = ctk.CTkLabel(card, text="", font=ui(9), text_color=C.fg2, anchor="w")
            subtitle.pack(fill="x", padx=13)
            chart = Chart(card, 83, maximum=None if index == 2 else 100)
            chart.pack(fill="x", padx=7, pady=(6, 10))
            self.metrics.append((value, subtitle, chart))
        self.metrics[0][1].configure(text="Tüm mantıksal işlemciler")
        self.metrics[2][1].configure(text="Toplam okuma + yazma · MB/sn")

        middle = ctk.CTkFrame(sc, fg_color="transparent")
        middle.pack(fill="x", padx=11, pady=(10, 0))
        middle.grid_columnconfigure(0, weight=7, uniform="middle")
        middle.grid_columnconfigure(1, weight=3, uniform="middle")
        compare = self._card(middle)
        compare.grid(row=0, column=0, sticky="nsew", padx=5)
        self._heading(compare, "Önce ve sonra", I.dash)
        self.compare_caption = ctk.CTkLabel(compare, text="", font=ui(9), text_color=C.fg2, anchor="w")
        self.compare_caption.pack(fill="x", padx=13)
        self.comparison = Chart(compare, 229)
        self.comparison.pack(fill="both", expand=True, padx=8, pady=(4, 0))
        foot = ctk.CTkFrame(compare, fg_color=C.panel, corner_radius=6)
        foot.pack(fill="x", padx=10, pady=(1, 9))
        self.compare_result = ctk.CTkLabel(foot, text="", font=ui(9), text_color=C.fg, anchor="w")
        self.compare_result.pack(side="left", fill="x", expand=True, padx=8)
        button(foot, "Ölçümü aç", lambda: app.show("performance"), "secondary").pack(side="right", padx=4, pady=4)

        game = self._card(middle)
        game.grid(row=0, column=1, sticky="nsew", padx=5)
        self._heading(game, "Oyun Modu", I.game)
        ctk.CTkLabel(game, text="Oyun sırasında uygulanacak geçici ayarlar.", anchor="w",
                     text_color=C.fg2, font=ui(9)).pack(fill="x", padx=14)
        toggle_row = ctk.CTkFrame(game, fg_color=C.warn_bg, border_color=C.acc, border_width=1, height=42)
        toggle_row.pack(fill="x", padx=12, pady=(6, 9))
        ctk.CTkLabel(toggle_row, text="Oyun Modu", font=ui(11, "bold"), text_color=C.fg).pack(
            side="left", padx=12, pady=8)
        self.game_switch = ctk.CTkSwitch(toggle_row, text="", progress_color=C.acc,
                                         fg_color=C.line2, width=46, switch_width=46,
                                         command=self._toggle_game)
        self.game_switch.pack(side="right", padx=12, pady=8)
        titles = {
            "spooler": "Yazdırma kuyruğunu duraklat",
            "sysmain": "SysMain’i duraklat",
            "wsearch": "Arama dizinlemeyi duraklat",
            "plan": "Performans güç planına geç",
            "dvr": "Arka plan oyun kaydını kapat",
        }
        self.steps = []
        for step in STEPS:
            checkbox = ctk.CTkCheckBox(game, text=titles[step["id"]], font=ui(9), checkbox_width=16,
                                       checkbox_height=16, height=23, fg_color=C.acc,
                                       command=lambda key=step["id"]: self._save_step(key))
            checkbox.pack(anchor="w", padx=12, pady=2)
            self.steps.append((step["id"], checkbox))
        self.game_button = ctk.CTkButton(game, text="▶  Oyun Modunu Başlat", command=self._toggle_game,
                                         height=40, corner_radius=7, fg_color=C.warn_bg, border_width=1,
                                         border_color=C.acc, text_color=C.acc, font=ui(11, "bold"),
                                         hover_color=C.sel)
        self.game_button.pack(fill="x", padx=12, pady=(8, 11))
        app.game.listeners.append(self._refresh_game)
        self._refresh_game()

        table = self._card(sc)
        table.pack(fill="x", padx=16, pady=10)
        header = self._heading(table, "En çok kaynak kullananlar", I.tasks)
        self.order = tk.StringVar(master=self, value="CPU")
        option_menu(header, values=["CPU", "Bellek"], variable=self.order, width=92,
                    command=lambda _: self._render_processes()).pack(side="right")
        ctk.CTkLabel(table, text="Seçilen kaynağı en çok kullanan beş uygulama.", anchor="w",
                     text_color=C.fg2, font=ui(9)).pack(fill="x", padx=15, pady=(0, 7))
        columns = ctk.CTkFrame(table, fg_color=C.sel, corner_radius=5)
        columns.pack(fill="x", padx=10)
        self._table_row(columns, ("Uygulama", "CPU", "Bellek"), heading=True)
        self.process_table = ctk.CTkFrame(table, fg_color="transparent")
        self.process_table.pack(fill="x", padx=10, pady=(0, 9))
        self.process_labels = []
        for index in range(5):
            row = ctk.CTkFrame(self.process_table, fg_color=C.panel if index % 2 else "transparent", corner_radius=0)
            row.pack(fill="x")
            self.process_labels.append(self._table_row(row, ("Ölçüm bekleniyor" if index == 0 else "—", "—", "—")))

        links = ctk.CTkFrame(sc, fg_color="transparent")
        links.pack(fill="x", padx=16, pady=(0, 12))
        button(links, "Sistem ve donanım", lambda: app.show("hardware"), "secondary").pack(side="left", padx=(0, 8))
        button(links, "Ağ ve DNS", lambda: app.show("net"), "secondary").pack(side="left", padx=(0, 8))
        button(links, "Format Sonrası Kurulum", lambda: app.show("setup"), "secondary").pack(side="left")
        self.compact = None
        def resize(event):
            compact = event.width / self._get_widget_scaling() < 840
            if self.compact == compact:
                return
            self.compact = compact
            for i, (value, _, _) in enumerate(self.metrics):
                value.master.master.grid(row=i if compact else 0, column=0 if compact else i, pady=3)
                metrics.grid_columnconfigure(i, weight=1 if i == 0 or not compact else 0,
                                             uniform="" if compact else "metric")
            middle.grid_columnconfigure(1, weight=0 if compact else 3, uniform="" if compact else "middle")
            game.grid(row=1 if compact else 0, column=0 if compact else 1, pady=4)
            for child in (title_group, intervals, self.monitor):
                child.pack_forget()
            title_group.pack(side="top" if compact else "left", anchor="w")
            intervals.pack(side="right", padx=(8, 0))
            self.monitor.pack(side="left" if compact else "right")
            for link in links.winfo_children():
                link.pack_forget()
                link.pack(side="top" if compact else "left", anchor="w", padx=(0, 8), pady=2)
        self.bind("<Configure>", resize, add="+")
        self.suggestions = self._card(sc)
        self.suggestions.pack(fill="x", padx=16, pady=(0, 14))
        self._heading(self.suggestions, "Sistem önerileri", I.info)

    @staticmethod
    def _card(master):
        return ctk.CTkFrame(master, fg_color=C.card, corner_radius=8, border_width=1, border_color=C.line2)

    @staticmethod
    def _heading(card, title, glyph):
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(7, 2))
        ctk.CTkLabel(row, text=glyph, font=icon(15), text_color=C.acc, width=23).pack(side="left", padx=(0, 7))
        ctk.CTkLabel(row, text=title, font=disp(15), text_color=C.fg).pack(side="left")
        return row

    @staticmethod
    def _table_row(master, values, heading=False):
        master.grid_columnconfigure(0, weight=1)
        anchors = ("w", "e", "e", "e", "e")
        labels = []
        for index, (value, anchor) in enumerate(zip(values, anchors)):
            label = ctk.CTkLabel(master, text=value, font=ui(9, "bold" if heading else "normal"),
                                 text_color=C.fg if heading or index == 0 else C.fg2, anchor=anchor,
                                 width=86 if index else 145, height=32)
            label.grid(row=0, column=index, sticky="ew", padx=8)
            labels.append(label)
        return labels

    def _save_step(self, key):
        cfg = dict(store.config.get("game_steps") or {})
        cfg[key] = bool(dict(self.steps)[key].get())
        try:
            store.config.set("game_steps", cfg)
        except OSError as exc:
            self.app.log(f"Oyun ayarı kaydedilemedi: {exc}", "bad")
        self._refresh_game()

    def _toggle_game(self):
        self._refresh_game()
        self.app.game.toggle()

    def _refresh_game(self):
        active = self.app.game.active
        enabled = {step["id"] for step in self.app.game.enabled_steps()}
        (self.game_switch.select if active else self.game_switch.deselect)()
        self.game_button.configure(text="■  Oyun Modunu Kapat" if active else "▶  Oyun Modunu Başlat")
        for key, box in self.steps:
            (box.select if key in enabled else box.deselect)()
            box.configure(state="disabled" if active else "normal")

    def first_show(self):
        self.app.bg(self._collect_suggestions, self._show_suggestions)

    def on_show(self):
        super().on_show()
        self._refresh_game()
        self._refresh_comparison()
        if not self.running:
            self.running = True
            self.generation += 1
            self.previous_tick = self.previous_io = None
            self.previous_processes = {}
            self.process_time = 0
            self._poll(self.generation)

    def on_hide(self):
        self.running = False

    def _poll(self, generation):
        if not self.running or generation != self.generation:
            return

        if self.app.state() in ("iconic", "withdrawn"):
            self.previous_tick = self.previous_io = None
            self.previous_processes = {}
            self.after(2000, lambda: self._poll(generation))
            return

        scan_processes = time.monotonic() - self.process_time >= 6

        def collect():
            cpu = psutil.cpu_times()
            memory = psutil.virtual_memory()
            disk = psutil.disk_io_counters()
            return time.monotonic(), cpu, memory, disk, _process_sample() if scan_processes else None

        def failed(_):
            if self.running and generation == self.generation:
                self.monitor.configure(text="●  Ölçüm geçici olarak alınamadı", text_color=C.warn)
                self.app.set_system_status("Ölçüm kesintisi", C.warn)
                self.after(2000, lambda: self._poll(generation))

        self.app.bg(collect, lambda sample: self._display_sample(generation, sample), failed)

    def _display_sample(self, generation, sample):
        if not self.running or generation != self.generation:
            return
        now, cpu, memory, disk, processes = sample
        self.metrics[1][1].configure(text=f"{util.fmt_bytes(memory.used)} / {util.fmt_bytes(memory.total)} kullanılıyor")
        self.metrics[1][0].configure(text=f"%{memory.percent:.0f}")
        if self.previous_tick:
            last_t, last_cpu = self.previous_tick
            elapsed = max(.1, now - last_t)
            total = sum(cpu) - sum(last_cpu)
            idle = cpu.idle - last_cpu.idle
            cpu_value = min(100, max(0, 100 * (1 - idle / total))) if total > 0 else 0
            disk_value = None
            if disk and self.previous_io:
                disk_value = max(0, disk.read_bytes + disk.write_bytes -
                                 self.previous_io.read_bytes - self.previous_io.write_bytes) / elapsed / 1024**2
            self.samples.append((now, cpu_value, memory.percent, disk_value))
            self.metrics[0][0].configure(text=f"%{cpu_value:.0f}")
            self.metrics[2][0].configure(text=f"{disk_value:.1f}" if disk_value is not None else "—")
            self._draw_live()
            self.monitor.configure(text="●  Gerçek zamanlı izleme aktif", text_color=C.ok)
            self.app.set_system_status("Son ölçüm " + time.strftime("%H:%M"), C.ok)
        self.previous_tick = (now, cpu)
        self.previous_io = disk
        if processes is not None:
            if self.previous_processes:
                self.process_pair = (self.previous_processes, processes, max(.1, now - self.process_time))
                self._render_processes()
            self.previous_processes = processes
            self.process_time = now
        self.after(2000, lambda: self._poll(generation))

    def _render_processes(self):
        pair = getattr(self, "process_pair", None)
        if not pair:
            return
        rows = process_rows(*pair, psutil.cpu_count() or 1, self.order.get())
        for index, labels in enumerate(self.process_labels):
            values = ("—", "—", "—")
            if index < len(rows):
                name, percent, rss, count = rows[index]
                label = f"{name} ({count} işlem)" if count > 1 else name
                values = (label[:50], f"%{percent:.1f}", util.fmt_bytes(rss))
            for label, value in zip(labels, values):
                if label.cget("text") != value:
                    label.configure(text=value)

    def _change_range(self, value):
        self.range = value
        self._draw_live()

    def _draw_live(self):
        minutes = {"Son 1 dakika": 1, "Son 5 dakika": 5, "Son 30 dakika": 30}[self.range]
        cutoff = time.monotonic() - minutes * 60
        for index, (_, _, chart) in enumerate(self.metrics, 1):
            groups = []
            for row in self.samples:
                if row[0] < cutoff or row[index] is None:
                    continue
                if not groups or row[0] - groups[-1][-1][0] > 6:
                    groups.append([])
                groups[-1].append(row)
            duration = minutes * 60
            chart.timeline = (duration, [[(row[0] - cutoff) / duration for row in group] for group in groups])
            chart.update_series(*[(tuple(row[index] for row in group), C.acc, 0, 1) for group in groups])

    def _refresh_comparison(self):
        page = self.app.pages.get("performance")
        now = page.current if page else None
        base = page.baselines.get(now.duration) if now else None
        self.compare_caption.configure(text="İşlemci kullanımı · önceki ve son ölçüm")
        if not now:
            self.compare_result.configure(text="Karşılaştırma için aynı süreyle iki ölçüm yap.")
            self.comparison.update_series(empty="Henüz ölçüm alınmadı")
            return
        if base is now:
            self.compare_result.configure(text=f"Başlangıç  %{base.cpu:.1f}  ·  Tekrar ölç")
            self.comparison.update_series((base.cpu_series, C.fg2, 0, 1))
            return
        self.compare_result.configure(text=f"Önce  %{base.cpu:.1f}   →   Sonra  %{now.cpu:.1f}   ·   {now.cpu-base.cpu:+.1f} puan")
        self.comparison.update_series((base.cpu_series, C.fg2, 0, .48), (now.cpu_series, C.acc, .52, 1))


    def _collect_suggestions(self):
        from .startup import load_startup_entries
        out = []
        for d in sysinfo.disks():
            if d["percent"] >= 90:
                out.append(("bad", f"{d['mount']} sürücüsü %{d['percent']:.0f} dolu.", "Temizliğe git", "clean", None))
            elif d["percent"] >= 80:
                out.append(("warn", f"{d['mount']} sürücüsü %{d['percent']:.0f} dolu.", "Temizliğe git", "clean", None))
        try:
            n = sum(1 for e in load_startup_entries() if e.state)
            if n >= 8:
                out.append(("warn", f"Windows ile birlikte {n} program açılıyor.", "İncele", "startup", None))
        except Exception:
            pass
        fw = util.ps_json("Get-NetFirewallProfile | Select-Object Name,Enabled", timeout=30)
        off = [p.get("Name") for p in fw if not p.get("Enabled")]
        if off:
            out.append(("bad", "Güvenlik duvarı kapalı: " + ", ".join(off), "Güvenliğe git", "security", None))
        vm = psutil.virtual_memory()
        if vm.percent >= 85:
            out.append(("warn", f"Bellek kullanımı yüksek (%{vm.percent:.0f}).", "Görevlere git", "tasks", None))
        secs = time.time() - psutil.boot_time()
        if secs > 7 * 86400:
            out.append(("info", f"Bilgisayar {int(secs // 86400)} gündür yeniden başlatılmadı.", None, None, None))
        b = sysinfo.battery()
        if b and not b.power_plugged and b.percent < 20:
            out.append(("warn", f"Pil %{b.percent:.0f}. Güç tasarrufu planına geçebilirsin.", "Güç", "power", None))
        try:
            from .. import displays
            for n, dsp in enumerate(displays.displays()):
                if dsp["hz"] < dsp["max_hz"]:
                    out.append(("warn", f"Ekran {n + 1} {dsp['hz']} Hz'de çalışıyor ama {dsp['max_hz']} Hz destekliyor.",
                                "Düzelt", "hardware", "display:" + dsp["name"]))
        except Exception:
            pass
        try:
            from .tweaks import drifted
            dr = drifted()
            if dr:
                out.append(("warn", f"Uyguladığın {len(dr)} ayar Windows tarafından geri alınmış.", "İncele", "diag", "drift"))
        except Exception:
            pass
        if not out:
            out.append(("ok", "Göze çarpan bir sorun yok.", None, None, None))
        return out

    def _show_suggestions(self, sugs):
        c = self.suggestions
        colors = {"ok": C.ok, "warn": C.warn, "bad": C.bad, "info": C.info}
        for kind, text, btn, page, item in sugs:
            f = ctk.CTkFrame(c, fg_color="transparent")
            f.pack(fill="x", padx=12, pady=4)
            ctk.CTkLabel(f, text=I.warn if kind in ("warn", "bad") else (I.check if kind == "ok" else I.info),
                         font=icon(12), text_color=colors[kind], width=20).pack(side="left", anchor="n", pady=2)
            ctk.CTkLabel(f, text=text, font=ui(10), text_color=C.fg, anchor="w", justify="left",
                         wraplength=250).pack(side="left", fill="x", expand=True, padx=(6, 6))
            if btn:
                ctk.CTkButton(f, text=btn, font=ui(9), height=26, width=80, corner_radius=6, fg_color=C.sel,
                              hover_color=C.line2, text_color=C.fg2,
                              command=lambda p=page, i=item: self.app.show(p, i)).pack(side="right")
