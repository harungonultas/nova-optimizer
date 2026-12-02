"""NOVA ayarları: vurgu rengi, tepsi davranışı, geri yükleme noktası, Windows ile başlatma."""
import json
import os
import subprocess
import sys
import time
from tkinter import filedialog

import customtkinter as ctk

from .. import APP_NAME, VERSION, store, util
from ..theme import ACCENTS, C, I, ui
from ..widgets import DetailPane, Item
from .base import ListDetailPage, Page

TASK = "NOVA Optimizer"
CLEAN_TASK = "NOVA Optimizer Temizlik"
EXPORT_KEYS = ["accent", "restore_point_auto", "log_to_file", "minimize_to_tray", "close_to_tray", "game_steps",
               "clean_selected", "update_repo"]


def frozen():
    return getattr(sys, "frozen", False)


def autostart_on():
    rc, _ = util.run(["schtasks", "/query", "/tn", TASK])
    return rc == 0


def clean_task_on():
    rc, _ = util.run(["schtasks", "/query", "/tn", CLEAN_TASK])
    return rc == 0


SWITCHES = [
    ("minimize_to_tray", "Küçültünce tepsiye gönder", "Küçült düğmesi pencereyi saatin yanındaki tepsiye gizler."),
    ("close_to_tray", "Kapatınca tepsiye gönder", "Kapat (X) düğmesi uygulamadan çıkmak yerine tepsiye gizler. Çıkmak "
                                                  "için tepsi menüsündeki 'Çıkış'ı kullan."),
    ("restore_point_auto", "Riskli işlemlerden önce geri yükleme noktası",
     "'Dikkat' etiketli ayarlardan ve profillerden önce oturum başına bir kez geri yükleme noktası oluşturulur."),
    ("log_to_file", "İşlem kaydını dosyaya yaz", "Her işlem %APPDATA%\\NOVA\\nova.log dosyasına yazılır. Sorun "
                                                  "giderirken işe yarar."),
]


class SettingsPage(ListDetailPage):
    key = "settings"
    title = "Ayarlar"
    glyph = I.settings
    searchable = False
    list_title = "NOVA ayarları"
    empty_glyph = I.settings

    @classmethod
    def search_index(cls):
        return [("Vurgu rengi", "accent"), ("Windows ile başlat", "autostart")] + [(s[1], s[0]) for s in SWITCHES]

    def get_actions(self):
        return []

    def load(self):
        items = [Item("accent", "Vurgu rengi", store.config.get("accent"), data={"kind": "accent"})]
        items += [Item(k, t, "", state=bool(store.config.get(k)), data={"kind": "switch", "desc": desc})
                  for k, t, desc in SWITCHES]
        items.append(Item("autostart", "Windows ile başlat", "Oturum açınca tepside başlar",
                          state=autostart_on() if frozen() else False, data={"kind": "autostart"}))
        items.append(Item("schedclean", "Zamanlanmış temizlik", "Her pazar 12:00'de seçili temizlik hedefleri",
                          state=clean_task_on() if frozen() else False, data={"kind": "schedclean"}))
        items.append(Item("profile", "Ayar profilini dışa/içe aktar", "Açık ince ayarlar + NOVA ayarları tek dosyada",
                          data={"kind": "profile"}))
        items.append(Item("update", "Güncellemeler", store.config.get("update_repo") or "Yayın deposu ayarlanmadı",
                          data={"kind": "update"}))
        return items

    def show_overview(self):
        d = self.dp
        d.clear()
        d.h1("Ayarlar", f"{APP_NAME} {VERSION}")
        d.p("Değiştirmek istediğin ayarı listeden seç.")

    def show_detail(self, it, d, tok):
        k = it.data["kind"]
        d.h1(it.title)
        if k == "accent":
            d.p("Uygulamanın vurgu rengi. Değişiklik NOVA yeniden başlatılınca uygulanır.")
            fr = d.frame(14)
            for name, col in ACCENTS.items():
                on = name == store.config.get("accent")
                b = ctk.CTkButton(fr, text=name, width=96, height=34, corner_radius=7, fg_color=col,
                                  hover_color=col, text_color=C.on_acc, font=ui(9, "bold"),
                                  border_width=2 if on else 0, border_color=C.fg,
                                  command=lambda n=name: self.set_accent(n))
                b.pack(side="left", padx=(0, 6))
            d.buttons([("NOVA'yı yeniden başlat", self.restart_app, "primary")])
        elif k == "switch":
            d.badges([("Açık" if it.state else "Kapalı", "ok" if it.state else "mut")])
            d.p(it.data["desc"])
            d.buttons([("Kapat" if it.state else "Aç", lambda: self.toggle(it), "secondary" if it.state else "primary")])
        elif k == "autostart":
            d.p("Oturum açtığında NOVA yönetici izniyle ve küçültülmüş olarak tepside başlar. Görev Zamanlayıcı ile "
                "kurulduğu için her açılışta yönetici onayı sormaz.")
            if not frozen():
                d.note("Bu seçenek yalnızca exe sürümünde çalışır.", "warn")
            else:
                d.buttons([("Kapat" if it.state else "Aç", lambda: self.toggle(it), "secondary" if it.state else "primary")])
        elif k == "schedclean":
            d.p("Görev Zamanlayıcı'ya haftalık bir görev eklenir. NOVA arka planda, pencere açmadan Derin Temizlik "
                "sayfasında seçili olan hedefleri temizler ve sonucu Geçmiş'e yazar.")
            if not frozen():
                d.note("Bu seçenek yalnızca exe sürümünde çalışır.", "warn")
            else:
                d.buttons([("Kapat" if it.state else "Aç", lambda: self.toggle(it), "secondary" if it.state else "primary"),
                           ("Şimdi dene", lambda: subprocess.Popen([sys.executable, "--clean"]))])
        elif k == "profile":
            d.p("Açık olan tüm ince ayarları ve NOVA ayarlarını (renk, tepsi, oyun modu adımları, temizlik seçimleri) bir "
                ".json dosyasına kaydeder. Başka bir bilgisayarda ya da Windows'u yeniden kurduktan sonra içe aktararak "
                "aynı düzeni tek seferde kurabilirsin.")
            d.buttons([("Dışa aktar…", self.export_profile, "primary"), ("İçe aktar…", self.import_profile)])
        elif k == "update":
            d.p("NOVA, ayarlanan GitHub deposundaki en son sürümü kontrol eder (günde en fazla bir kez). Yeni sürüm "
                "varsa bildirir; indirme senin onayınla yapılır.")
            ent = ctk.CTkEntry(d, placeholder_text="kullanıcı/depo  (ör. harungonultas/nova-optimizer)", width=420, height=34,
                               fg_color=C.input, border_color=C.line2, text_color=C.fg, font=ui(10))
            if store.config.get("update_repo"):
                ent.insert(0, store.config.get("update_repo"))
            d._pad(ent, 10, fill=None)

            def save_and_check():
                store.config.set("update_repo", ent.get().strip())
                self.check_update()
            d.buttons([("Kaydet ve denetle", save_and_check, "primary")])

    def toggle(self, it):
        k = it.data["kind"]
        if k == "switch":
            store.config.set(it.key, not it.state)
            it.state = not it.state
        elif k == "schedclean" and frozen():
            if it.state:
                rc, out = util.run(["schtasks", "/delete", "/tn", CLEAN_TASK, "/f"])
            else:
                rc, out = util.run(["schtasks", "/create", "/tn", CLEAN_TASK, "/tr", f'"{sys.executable}" --clean',
                                    "/sc", "weekly", "/d", "SUN", "/st", "12:00", "/rl", "highest", "/f"])
            if rc != 0:
                self.app.log(f"Değiştirilemedi: {out[:160]}", "bad")
            it.state = clean_task_on()
        elif k == "autostart" and frozen():
            if it.state:
                rc, out = util.run(["schtasks", "/delete", "/tn", TASK, "/f"])
            else:
                rc, out = util.run(["schtasks", "/create", "/tn", TASK, "/tr", f'"{sys.executable}" --tray',
                                    "/sc", "onlogon", "/rl", "highest", "/f"])
            if rc != 0:
                self.app.log(f"Değiştirilemedi: {out[:160]}", "bad")
            it.state = autostart_on()
        self.lp.update_item(it)
        self.refresh_detail()

    def export_profile(self):
        from ..tweaks_data import TWEAKS
        path = filedialog.asksaveasfilename(parent=self.app, title="Profili kaydet", defaultextension=".json",
                                            initialfile=f"nova-profil-{time.strftime('%Y%m%d')}.json",
                                            filetypes=[("NOVA profili", "*.json")])
        if not path:
            return

        def work():
            on = [t.id for t in TWEAKS if t.is_on()]
            data = {"nova": VERSION, "schema": 1, "tweaks": on,
                    "config": {k: store.config.get(k) for k in EXPORT_KEYS}}
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            return len(on)
        self.app.bg(work, lambda n: self.app.log(f"Profil kaydedildi ({n} ince ayar): {os.path.basename(path)}", "ok"))

    def import_profile(self):
        from ..tweaks_data import BY_ID
        from ..widgets import confirm
        path = filedialog.askopenfilename(parent=self.app, title="Profil seç", filetypes=[("NOVA profili", "*.json")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            ids = [i for i in data.get("tweaks", []) if i in BY_ID]
            cfg = {k: v for k, v in (data.get("config") or {}).items() if k in EXPORT_KEYS}
        except Exception as e:  # noqa: BLE001
            self.app.log(f"Profil okunamadı: {e}", "bad")
            return
        todo = [BY_ID[i] for i in ids if not BY_ID[i].is_on()]
        if not confirm(self.app, "Profili içe aktar", f"{len(todo)} ince ayar uygulanacak ve NOVA ayarları "
                       f"({len(cfg)} değer) değişecek.", "İçe aktar"):
            return
        for k, v in cfg.items():
            store.config.set(k, v)
        self.app.show("tweaks")
        if todo:
            self.app.pages["tweaks"]._bulk(todo, True, "Profil içe aktarma")
        else:
            self.app.log("Profildeki tüm ince ayarlar zaten açık; NOVA ayarları güncellendi.", "ok")

    def check_update(self):
        from .. import updater

        def done(r):
            if not r:
                self.app.log("Yayın deposu ayarlanmadı.", "warn")
            elif r["newer"]:
                self.app.log(f"Yeni sürüm var: {r['tag']}", "ok")
                d = self.dp
                d.note(f"Yeni sürüm: {r['tag']}\n{r['notes']}", "ok")
                d.buttons([("İndirme sayfasını aç", lambda: util.open_target(r["asset"] or r["url"]), "primary")])
            else:
                self.app.log(f"NOVA güncel (son sürüm {r['tag'] or VERSION}).", "ok")
        self.app.bg(updater.check, done, lambda e: self.app.log(f"Güncelleme denetlenemedi: {e}", "bad"))

    def set_accent(self, name):
        store.config.set("accent", name)
        self.app.log(f"Vurgu rengi: {name}. Uygulamak için NOVA'yı yeniden başlat.", "info")
        for i in self.items:
            if i.key == "accent":
                i.sub = name
        self.lp.update_item(None)
        self.refresh_detail()

    def restart_app(self):
        args = [sys.executable] + ([] if frozen() else [sys.argv[0]]) + ["--restart"]
        subprocess.Popen(args)
        self.app.quit_app()


class AboutPage(Page):
    key = "about"
    title = "Hakkında"
    glyph = I.info

    def __init__(self, master, app):
        super().__init__(master, app)
        pane = DetailPane(self, app)
        pane.pack(fill="both", expand=True)
        pane.h1(APP_NAME, "Windows performans ve bakım aracı")
        pane.kv([("Sürüm", VERSION), ("Yönetici yetkisi", "Var" if app.admin else "Yok"),
                 ("Veri klasörü", store.APPDIR), ("Çalışan dosya", sys.executable)], key_w=115)
        self.actions = pane.buttons([("Veri klasörünü aç", lambda: util.open_in_explorer(store.APPDIR)),
                                     ("Güncelleme ayarları", lambda: app.show("settings", "update"))])
