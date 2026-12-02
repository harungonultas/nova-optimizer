"""Kişisel kurulum paketi: yazılım seçimi, NOVA tercihleri ve Windows ayarları."""
import json
from tkinter import filedialog

import customtkinter as ctk

from .. import store
from ..theme import ACCENTS, C, I, ui
from ..tweaks_data import BY_ID
from ..widgets import DetailPane, confirm
from .base import Page
from .format_inspection import installed_packages
from .setup_catalog import CATALOG
from .tweaks import RESTART_TEXT, apply_tweak

FORMAT_SCHEMA = "nova-format-1"
MAX_BYTES = 32_768
PACKAGE_NAMES = {package_id: name for _, name, package_id in CATALOG}
SAFE_TWEAK_IDS = ("fileext", "thispc", "adid", "gamedvr", "suggest", "mouseaccel")
PREFERENCES = {
    "accent": "Vurgu rengi",
    "minimize_to_tray": "Tepsiye küçült",
    "close_to_tray": "Kapatınca tepside tut",
    "log_to_file": "Dosyaya günlük yaz",
    "restore_point_auto": "Otomatik geri yükleme noktası",
}


def parse_plan(path):
    with open(path, "rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Paket dosyası çok büyük.")
    contents = json.loads(data.decode("utf-8-sig"))
    if not isinstance(contents, dict) or contents.get("schema") != FORMAT_SCHEMA:
        raise ValueError("Geçerli bir NOVA format paketi seç.")
    packages = contents.get("packages")
    tweaks = contents.get("windows")
    config = contents.get("preferences")
    if not isinstance(packages, list) or not isinstance(tweaks, list) or not isinstance(config, dict):
        raise ValueError("Paket, Windows ayarları veya tercih alanı eksik.")
    if any(not isinstance(item, str) for item in [*packages, *tweaks]):
        raise ValueError("Paket ve ayar kimlikleri metin olmalı.")
    accepted = {}
    skipped = len(set(packages) - PACKAGE_NAMES.keys()) + len(set(tweaks) - set(SAFE_TWEAK_IDS))
    for key, value in config.items():
        valid = (isinstance(value, str) and value in ACCENTS if key == "accent" else type(value) is bool)
        if key in PREFERENCES and valid:
            accepted[key] = value
        else:
            skipped += 1
    return {"schema": FORMAT_SCHEMA, "packages": sorted(set(packages) & PACKAGE_NAMES.keys()),
            "windows": [key for key in SAFE_TWEAK_IDS if key in tweaks], "preferences": accepted}, skipped


def apply_plan_settings(plan):
    rows, undo_parts = [], []

    def collect(_title, _detail, undo, **_):
        if undo:
            undo_parts.append(undo)

    preferences = plan["preferences"]
    original = {key: store.config.get(key) for key in preferences}
    changed = {key: value for key, value in preferences.items() if original[key] != value}
    if changed:
        try:
            store.config.update(changed)
        except OSError as exc:
            rows.append(f"NOVA tercihleri yazılamadı: {exc}")
        else:
            undo_parts.append({"kind": "config", "values": {key: original[key] for key in changed},
                               "expected": changed})
            rows.append("NOVA tercihleri: " + ", ".join(PREFERENCES[key] for key in changed) + ".")
            if "accent" in changed:
                rows.append("Vurgu rengi NOVA yeniden açılınca etkinleşir.")
    elif preferences:
        rows.append("NOVA tercihleri zaten eşleşiyor.")

    for key in plan["windows"]:
        tweak = BY_ID[key]
        try:
            if tweak.is_on():
                rows.append(f"{tweak.title}: zaten uygulanmış.")
                continue
            # The portable format only enables catalogued, per-user registry tweaks.
            ops = tweak.ops()
            if tweak._apply or not ops or any(op[0] != "HKCU" for op in ops):
                rows.append(f"{tweak.title}: bu Windows kurulumunda atlandı.")
                continue
            ok, message = apply_tweak(tweak, record=collect)
            line = f"{tweak.title}: {'uygulandı' if ok else message}."
            if ok and tweak.restart in RESTART_TEXT:
                line += " " + RESTART_TEXT[tweak.restart] + "."
            rows.append(line)
        except (OSError, ValueError) as exc:
            rows.append(f"{tweak.title}: {exc}")

    if rows:
        undo = {"kind": "multi", "parts": undo_parts} if undo_parts else None
        try:
            store.history.add("Format paketi · ayarlar", "\n".join(rows), undo, tag="maintenance:format")
        except OSError:
            restored, _ = store.apply_undo(undo) if undo else (True, "")
            rows.append("Geçmiş yazılamadı. " + ("Değişiklikler geri alındı." if restored else
                                                 "Bazı değişiklikler geri alınamadı."))
    return rows


class FormatPlanPage(Page):
    key = "format-plan"
    title = "Kişisel Format Paketi"
    glyph = I.folder

    def __init__(self, master, app):
        super().__init__(master, app)
        self.pane = DetailPane(self, app)
        self.pane.pack(fill="both", expand=True)
        self.loaded_plan = None
        self.busy = False
        self.tweak_choices = {}
        self.staged_packages = set()
        self.detected = set()
        self.scanning = False
        self._render()

    def on_show(self):
        super().on_show()
        self._refresh_packages()

    def _packages(self):
        setup = self.app.pages.get("setup")
        return setup._selected_ids() if setup else self.staged_packages

    def _refresh_packages(self):
        selected = self._packages()
        names = [name for key, name in PACKAGE_NAMES.items() if key in selected]
        self.package_summary.configure(text=f"Seçilen programlar ({len(names)}) · " + (", ".join(names) or "Henüz seçim yok."))

    def _render(self):
        d = self.pane
        d.clear()
        d.h1(self.title, "Program seçimini, NOVA tercihlerini ve seçtiğin Windows ayarlarını tek dosyada taşı.")
        d.buttons([("Paket dosyası aç", self._load, "primary"),
                   ("Program seçimine git", lambda: self.app.show("setup"))])
        self.package_summary = d.p("")
        self._refresh_packages()
        self.scan_button, self.add_button = d.buttons([("Yüklü programları bul", self._scan_installed),
                                                       ("Bulunanları seçime ekle", self._add_installed)])
        self.scan_button.configure(state="disabled" if self.scanning else "normal")
        self.add_button.configure(state="normal" if self.detected else "disabled")
        self.scan_status = d.p(self._detected_summary() if self.detected else "")
        d.h2("Pakete eklenecek Windows ayarları")
        area = d.frame(4)
        for key in SAFE_TWEAK_IDS:
            box = ctk.CTkCheckBox(area, text=BY_ID[key].title, font=ui(10), fg_color=C.acc)
            box.pack(anchor="w", pady=3)
            if self.tweak_choices.get(key):
                box.select()
            self.tweak_choices[key] = box
        d.buttons([("Seçimleri ve NOVA tercihlerini kaydet", self._save)])
        if not self.loaded_plan:
            return
        plan = self.loaded_plan
        d.h2("Açılan paketin önizlemesi")
        d.kv([("Programlar", ", ".join(PACKAGE_NAMES[key] for key in plan["packages"]) or "—"),
              ("Windows ayarları", "\n".join(BY_ID[key].title for key in plan["windows"]) or "—"),
              ("NOVA tercihleri", "\n".join(f"{PREFERENCES[key]}: {self._format(value)}"
                                             for key, value in plan["preferences"].items()) or "—")], key_w=112)
        buttons = []
        if plan["packages"]:
            buttons.append(("Programları kurulum listesine yükle", self._load_packages, "primary"))
        if plan["windows"] or plan["preferences"]:
            buttons.append(("Ayarları uygula", self._apply, "secondary"))
        self.apply_buttons = d.buttons(buttons)
        d.p("Programlar kurulum listesine yüklenir. Kurulumu oradan başlatabilirsin.")
        self.status = d.p("", C.fg2)

    @staticmethod
    def _format(value):
        return ("Açık" if value else "Kapalı") if type(value) is bool else value

    def _detected_summary(self):
        names = [name for key, name in PACKAGE_NAMES.items() if key in self.detected]
        return "Bu bilgisayarda bulunanlar · " + ", ".join(names) if names else "Katalogla eşleşen program bulunamadı."

    def _scan_installed(self):
        if self.scanning:
            return
        self.scanning = True
        self.scan_button.configure(state="disabled")
        self.add_button.configure(state="disabled")
        self.scan_status.configure(text="Yüklü programlar kurulum kataloğuyla karşılaştırılıyor…")

        def finish(found, note):
            self.scanning = False
            self.detected = found
            self.scan_button.configure(state="normal")
            self.add_button.configure(state="normal" if found else "disabled")
            self.scan_status.configure(text="\n".join(filter(None, (self._detected_summary(), note))))

        self.app.bg(installed_packages, lambda result: finish(*result),
                    lambda exc: finish(set(), f"Programlar okunamadı: {exc}"))

    def _add_installed(self):
        setup = self.app.pages.get("setup")
        if setup and setup.busy:
            self.app.log("Mevcut kurulumun tamamlanmasını bekle.", "warn")
            return
        if setup:
            setup._apply_selection(self.detected, replace=False)
        else:
            self.staged_packages.update(self.detected)
        self._refresh_packages()
        self.scan_status.configure(text="Bulunanlar seçime eklendi. Program seçimi ekranında listeyi düzenleyebilirsin.")

    def _save(self):
        path = filedialog.asksaveasfilename(parent=self.app, defaultextension=".json", initialfile="nova-format.json",
                                            filetypes=[("NOVA Format Paketi", "*.json")])
        if not path:
            return
        payload = {"schema": FORMAT_SCHEMA, "packages": sorted(self._packages()),
                   "windows": [key for key, box in self.tweak_choices.items() if box.get()],
                   "preferences": {key: store.config.get(key) for key in PREFERENCES}}
        try:
            with open(path, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2)
        except OSError as exc:
            self.app.log(f"Paket kaydedilemedi: {exc}", "bad")
        else:
            self.app.log("Kişisel format paketi kaydedildi.", "ok")

    def _load(self):
        if self.busy:
            return
        path = filedialog.askopenfilename(parent=self.app, filetypes=[("NOVA Format Paketi", "*.json")])
        if not path:
            return
        try:
            self.loaded_plan, skipped = parse_plan(path)
        except (ValueError, OSError, RecursionError) as exc:
            self.app.log(f"Format paketi açılamadı: {exc}", "bad")
            return
        selected = {key: box.get() for key, box in self.tweak_choices.items()}
        self.tweak_choices = selected
        self._render()
        if skipped:
            self.status.configure(text=f"{skipped} tanınmayan veya geçersiz seçim atlandı.")

    def _load_packages(self):
        if self.busy:
            return
        if self._packages() and not confirm(self.app, "Program listesini değiştir",
                                            "Mevcut kurulum seçimi paketteki programlarla değiştirilecek.",
                                            "Listeyi yükle"):
            return
        self.app.show("setup")
        setup = self.app.pages["setup"]
        if setup.busy:
            self.app.log("Mevcut kurulumun tamamlanmasını bekle.", "warn")
            return
        setup._apply_selection(set(self.loaded_plan["packages"]))
        self.app.log("Program seçimi kişisel format paketinden yüklendi.", "ok")

    def _apply(self):
        if self.busy or not confirm(self.app, "Paket ayarlarını uygula",
                                    "Önizlemedeki Windows ayarları ve NOVA tercihleri uygulanacak.",
                                    "Ayarları uygula"):
            return
        self.busy = True
        plan = self.loaded_plan
        for button in self.apply_buttons:
            button.configure(state="disabled")
        self.status.configure(text="Ayarlar uygulanıyor…")

        def finish(rows):
            self.busy = False
            job.finish()
            for button in self.apply_buttons:
                button.configure(state="normal")
            self.status.configure(text="\n".join(rows) or "Uygulanacak ayar bulunamadı.")

        job = self.app.jobs.start("Format paketi ayarları", False)
        self.app.bg(lambda: apply_plan_settings(plan), finish, lambda error: finish([f"Hata: {error}"]))
