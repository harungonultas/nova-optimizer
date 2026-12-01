"""Oyun Modu sayfası: hangi adımların uygulanacağı seçilir, tek tuşla açılıp kapanır."""
import os
import threading
from tkinter import filedialog

import customtkinter as ctk

from .. import actions, perapp, store, session
from ..game import STEPS
from ..theme import C, I, disp, ui
from ..widgets import Item, button, mix
from .base import ListDetailPage


class GamePage(ListDetailPage):
    key = "game"
    title = "Oyun Modu"
    glyph = I.game
    list_title = "Oyun Modu adımları"
    searchable = False

    def get_actions(self):
        return []

    def get_chips(self):
        return [("Oyun Modu", lambda i: i.data.get("kind", "step") == "step"),
                ("Oyun başına", lambda i: i.data.get("kind") in ("app", "add"))]

    @classmethod
    def search_index(cls):
        return [("Oyun Modunu aç/kapat", None)] + [(s["title"], s["id"]) for s in STEPS]

    def __init__(self, master, app):
        super().__init__(master, app)
        self.record_stop = None
        self.record_hint = ""
        app.game.listeners.append(self._changed)

    def load(self):
        cfg = store.config.get("game_steps") or {}
        items = []
        for s in STEPS:
            sub = f"Servis: {s['service']}" if "service" in s else ("Güç planı" if s["id"] == "plan" else "Kayıt defteri")
            items.append(Item(s["id"], s["title"], sub, state=bool(cfg.get(s["id"], True)), data=s))
        items.append(Item("add-app", "Oyun ekle…", "Bir oyuna ekran kartı ve kalıcı öncelik ata", badge="Ekle",
                          badge_kind="info", data={"kind": "add"}))
        gp, pr = perapp.gpu_prefs(), perapp.priorities()
        names = {os.path.basename(p).lower(): p for p in gp}
        for exe in sorted(set(names) | {k.lower() for k in pr}):
            full = names.get(exe, exe)
            g = gp.get(full)
            p = next((v for k, v in pr.items() if k.lower() == exe), None)
            parts = ([perapp.GPU_TR[g]] if g else []) + ([f"Öncelik: {perapp.PRIO.get(p, p)}"] if p else [])
            items.append(Item("app:" + exe, os.path.basename(full), " · ".join(parts) or "Ayar yok",
                              data={"kind": "app", "exe": full, "gpu": g or 0, "prio": p}))
        return items

    def toggle(self, it):
        if it.data.get("kind", "step") != "step":
            return
        if self.app.game.active:
            self.app.log("Adımları değiştirmek için önce Oyun Modunu kapat.", "warn")
            return
        cfg = dict(store.config.get("game_steps") or {})
        cfg[it.key] = not it.state
        store.config.set("game_steps", cfg)
        it.state = cfg[it.key]
        self.lp.update_item(it)
        self.refresh_detail()

    def _changed(self):
        self.refresh_detail()

    def _panel(self, d):
        on = self.app.game.active
        card = ctk.CTkFrame(d, fg_color=C.card, corner_radius=12, border_width=1,
                            border_color=mix(C.card, C.acc, .5) if on else C.line)
        card.pack(fill="x", padx=(28, 22), pady=(22, 0))
        ctk.CTkLabel(card, text="OYUN MODU", font=ui(9, "bold"), text_color=C.mut).pack(anchor="w", padx=22, pady=(18, 0))
        ctk.CTkLabel(card, text="Açık" if on else "Kapalı", font=disp(34),
                     text_color=C.acc if on else C.fg2).pack(anchor="w", padx=22)
        steps = self.app.game.enabled_steps()
        txt = ("Uygulanan adımlar kapatınca otomatik geri alınır. Uygulama kapanırken de geri alınır."
               if on else f"Açınca {len(steps)} adım uygulanır. Hepsi geçicidir; kapatınca eski haline döner.")
        ctk.CTkLabel(card, text=txt, font=ui(10), text_color=C.fg2, wraplength=520, justify="left").pack(
            anchor="w", padx=22, pady=(4, 0))
        b = button(card, "Oyun Modunu kapat" if on else "Oyun Modunu aç", self.app.game.toggle,
                   "danger" if on else "primary", height=44, width=240, font=ui(11, "bold"))
        b.pack(anchor="w", padx=22, pady=(16, 20))

    def pick_exe(self):
        path = filedialog.askopenfilename(parent=self.app, title="Oyunun .exe dosyasını seç",
                                          filetypes=[("Programlar", "*.exe")])
        if path:
            path = os.path.normpath(path)
            self._app_detail({"kind": "app", "exe": path, "gpu": perapp.gpu_prefs().get(path, 0),
                              "prio": perapp.priorities().get(os.path.basename(path))}, self.dp, clear=True)

    def _app_detail(self, x, d, clear=False):
        if clear:
            d.clear()
        exe = x["exe"]
        name = os.path.basename(exe)
        d.h1(name, exe if os.path.isabs(exe) else None)
        d.h2("Ekran kartı")
        d.p(f"Şu an: {perapp.GPU_TR.get(x['gpu'], '—')}")
        if os.path.isabs(exe):
            d.buttons([(label, lambda g=g: self._set_gpu(x, g), "primary" if g == x["gpu"] else "secondary")
                       for g, label in perapp.GPU_TR.items()], top=6)
        else:
            d.p("Ekran kartı tercihi için oyunu 'Oyun ekle' ile dosyadan seç.", size=9)
        d.h2("Kalıcı işlem önceliği")
        d.p("Oyun her açıldığında bu öncelikle başlar. 'Yüksek' çoğu oyunda küçük bir kararlılık artışı sağlayabilir; "
            "'Gerçek zamanlı' sistemi kilitleyebileceği için sunulmaz.")
        cur = x.get("prio")
        specs = [(label, lambda c=c: self._set_prio(x, c), "primary" if c == cur else "secondary")
                 for c, label in perapp.PRIO.items()]
        if cur:
            specs.append(("Kaldır", lambda: self._set_prio(x, None)))
        d.buttons(specs, top=6)

    def _set_gpu(self, x, g):
        try:
            perapp.set_gpu(x["exe"], g)
        except OSError as e:
            self.app.log(f"Kaydedilemedi: {e}", "bad")
            return
        x["gpu"] = g
        self.app.log(f"{os.path.basename(x['exe'])}: {perapp.GPU_TR[g]}", "ok")
        self.reload(quiet=True)
        self._app_detail(x, self.dp, clear=True)

    def _set_prio(self, x, c):
        try:
            perapp.set_priority(os.path.basename(x["exe"]), c)
        except OSError as e:
            self.app.log(f"Kaydedilemedi (yönetici izni gerekir): {e}", "bad")
            return
        x["prio"] = c
        self.app.log(f"{os.path.basename(x['exe'])}: kalıcı öncelik {perapp.PRIO.get(c, 'kaldırıldı')}", "ok")
        self.reload(quiet=True)
        self._app_detail(x, self.dp, clear=True)

    def show_overview(self):
        d = self.dp
        d.clear()
        self._panel(d)
        d.h2("Ne yapar?")
        d.p("Oyun Modu, oyun sırasında arka planda kaynak tüketen birkaç Windows bileşenini geçici olarak "
            "duraklatır ve performans güç planına geçer. Soldaki anahtarlarla hangi adımların uygulanacağını seç.")
        d.h2("Takılma kaydı")
        d.p("Oyun açıkken sistemin CPU, bellek ve disk kullanımını iki saniyede bir ölç. Kayıt en çok 30 dakika sürer.")
        if self.record_stop is None:
            d.buttons([("Kaydı başlat", self._record, "primary")])
        else:
            d.p(self.record_hint)
            d.buttons([("Anı işaretle", self.record_mark.set), ("Kaydı bitir", self.record_stop.set)])
        report = store.config.get("last_game_session") or {}
        samples = report.get("samples", [])
        if samples:
            d.h2(f"Son oturum · {report['time']}")
            d.p(f"{len(samples)} ölçüm · en yüksek CPU %{max(row[1] for row in samples):.0f} · "
                f"en yüksek bellek %{max(row[2] for row in samples):.0f}")
            for stamp in report.get("marks", []):
                sample = min(samples, key=lambda row: abs(row[0] - stamp))
                disk = "—" if sample[3] is None else f"{sample[3]} MB/sn"
                d.p(f"{int(stamp)//60:02}:{int(stamp)%60:02}  ·  CPU %{sample[1]}  ·  Bellek %{sample[2]}  ·  Disk {disk}")

    def _record(self):
        if self.record_stop is not None:
            return
        stop = self.record_stop = threading.Event()
        mark = self.record_mark = threading.Event()
        self.record_hint = "Kayıt başlatılıyor…"
        self.refresh_detail()

        def ready(available):
            self.record_hint = ("Oyunda Ctrl + Alt + F8 ile takılma anını işaretle." if available else
                                "Kısayol kullanılamıyor. Anı işaretle düğmesini kullan.")
            self.refresh_detail()

        def finish(report):
            self.record_stop = None
            try:
                store.config.set("last_game_session", report)
            except OSError as exc:
                self.app.log(f"Oturum kaydedilemedi: {exc}", "warn")
            self.refresh_detail()

        def failed(exc):
            self.record_stop = None
            self.app.log(f"Oyun kaydı alınamadı: {exc}", "warn")
            self.refresh_detail()

        self.app.bg(lambda: session.record(stop, mark, lambda ok: self.app.post(lambda: ready(ok))), finish, failed)

    def show_detail(self, it, d, tok):
        k = it.data.get("kind")
        if k == "add":
            d.h1("Oyun ekle", "Bir oyunun .exe dosyasını seç.")
            d.p("Seçtiğin oyun için hangi ekran kartının kullanılacağını (dizüstülerde ve iki ekran kartlı sistemlerde "
                "önemli) ve oyun her açıldığında hangi işlemci önceliğiyle başlayacağını ayarlayabilirsin.")
            d.buttons([("Dosya seç…", self.pick_exe, "primary")])
            return
        if k == "app":
            return self._app_detail(it.data, d)
        self._panel(d)
        s = it.data
        d.h2("Seçili adım")
        d.p(s["title"], C.fg, 12)
        d.badges([("Açınca uygulanır" if it.state else "Atlanacak", "ok" if it.state else "mut"), ("Geri alınabilir", "info")])
        d.p(s["desc"])
        if "service" in s:
            st = actions.service_status(s["service"])
            d.kv([("Servis", s["service"]), ("Şu anki durum", {"running": "Çalışıyor", "stopped": "Durdurulmuş"}.get(st, st or "Bulunamadı"))])
