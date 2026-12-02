"""Format sonrası Windows ayarları ve seçili uygulamaların kurulumu."""
import json
import os
import time
import tkinter as tk
from tkinter import filedialog

import customtkinter as ctk

from .. import office, store, util
from ..theme import C, I, ui
from ..widgets import DetailPane, NestedScrollFrame, confirm, option_menu
from .apps import winget_ok
from .base import Page

from .setup_catalog import CATALOG, PROFILES

ALL_CATEGORIES = "Tüm kategoriler"
CATEGORIES = (ALL_CATEGORIES, *dict.fromkeys(group for group, _, _ in CATALOG))
PACKAGE_IDS = {package_id for _, _, package_id in CATALOG}
MAX_PROFILE_BYTES = 16_384


def matching_packages(query, category):
    words = query.lower().replace("ı", "i").split()
    return [entry for entry in CATALOG
            if (category == ALL_CATEGORIES or category == entry[0])
            and all(word in " ".join(entry).lower().replace("ı", "i") for word in words)]


def read_selection(path):
    with open(path, "rb") as stream:
        content = stream.read(MAX_PROFILE_BYTES + 1)
    if len(content) > MAX_PROFILE_BYTES:
        raise ValueError("Seçim dosyası çok büyük.")
    data = json.loads(content.decode("utf-8-sig"))
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("packages"), list):
        raise ValueError("NOVA seçim dosyası bekleniyor.")
    if any(not isinstance(item, str) for item in data["packages"]):
        raise ValueError("Paket kimlikleri metin olmalı.")
    requested = set(data["packages"])
    return requested & PACKAGE_IDS, requested - PACKAGE_IDS


ALREADY_PRESENT = {0x8A150061, 0x8A15010D, 0x8A15010E}
NO_APPLICABLE_UPGRADE = 0x8A15002B
REBOOT_REQUIRED = 0x8A150109


def install_packages(packages, run, progress, cancelled=None, checkpoint=None, product=office.DEFAULT_PRODUCT):
    office_packages = [(name, key) for name, key in packages if key in office.APPS]
    regular = [(name, key) for name, key in packages if key not in office.APPS]
    if not office_packages:
        return install_winget(regular, run, progress, cancelled, checkpoint)
    results = []
    if not cancelled or not cancelled():
        progress(0, "Microsoft Office")
        rc, output = office.install([key for _, key in office_packages], product, run)
        ok = rc in (0, 3010)
        status = "Kuruldu" if rc == 0 else "Yeniden başlatma gerekiyor" if rc == 3010 else (
            f"Office kurulamadı ({rc}). {output[-260:]}")
        for name, key in office_packages:
            results.append((name, status))
            if checkpoint:
                checkpoint(key, ok, status)
        if rc == 3010:
            return results
    else:
        return [("Kurulum sırası", "Durduruldu.")]
    if regular:
        def advance(fraction, name):
            progress((len(office_packages) + fraction * len(regular)) / len(packages), name)
        results.extend(install_winget(regular, run, advance, cancelled, checkpoint))
    else:
        progress(1, "Office kurulumu sonuçlandı")
    return results


def install_winget(packages, run, progress, cancelled=None, checkpoint=None):
    results = []
    for index, (name, package_id) in enumerate(packages):
        if cancelled and cancelled():
            results.append(("Kurulum sırası", f"Durduruldu. {len(packages) - index} paket başlatılmadı."))
            return results
        progress(index / len(packages), name)
        command = ["winget", "install", "--id", package_id, "--exact", "--source", "winget", "--silent",
                   "--no-upgrade", "--accept-package-agreements", "--accept-source-agreements",
                   "--disable-interactivity"]
        rc, output = run(command, timeout=900)
        code = rc & 0xFFFFFFFF
        if rc == 0:
            status = "Kuruldu"
        elif code in ALREADY_PRESENT:
            status = "Zaten kurulu"
        elif code == NO_APPLICABLE_UPGRADE:
            status = "Atlandı: uygulanabilir güncelleme yok"
        elif code in (3010, REBOOT_REQUIRED):
            status = "Yeniden başlatma gerekiyor"
        elif code == 0x8A15010A:
            status = "Kurulum için önce Windows’u yeniden başlat"
        elif rc == -1:
            status = output or "WinGet çalıştırılamadı"
        else:
            status = f"Başarısız (0x{code:08X})"
            if output:
                status += f" · {output[-260:].strip()}"
        results.append((name, status))
        complete = rc == 0 or code in ALREADY_PRESENT | {NO_APPLICABLE_UPGRADE, 3010, REBOOT_REQUIRED}
        if checkpoint:
            checkpoint(package_id, complete, status)
        if code in (3010, REBOOT_REQUIRED, 0x8A15010A):
            progress((index + 1) / len(packages), "Yeniden başlatma bekleniyor")
            return results
    progress(1.0, "Kurulum tamamlandı")
    return results


class SetupPage(Page):
    key = "setup"
    title = "Format Sonrası Kurulum"
    glyph = I.info

    def __init__(self, master, app):
        super().__init__(master, app)
        d = DetailPane(self, app)
        d.pack(fill="both", expand=True)
        self.busy = False
        self.available = False
        d.h1(self.title, f"{len(CATALOG)} uygulama ve bileşen arasından seçim yapıp tek sıra halinde kur.")
        d.buttons([("Kişisel Format Paketi", lambda: app.show("format-plan")),
                   ("Windows’u Sadeleştir", lambda: app.show("simplify"))], top=8)
        toolbar = d.frame()
        toolbar.grid_columnconfigure(0, weight=1)
        self.query = tk.StringVar(master=self)
        self.category = tk.StringVar(master=self, value=ALL_CATEGORIES)
        search = ctk.CTkEntry(toolbar, textvariable=self.query, placeholder_text="Program veya paket kimliği ara")
        search.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        option_menu(toolbar, variable=self.category, values=list(CATEGORIES), width=178).grid(row=0, column=1)
        d.buttons([(name, lambda name=name: self._apply_selection(PROFILES[name], replace=False))
                   for name in PROFILES] + [("Seçimi temizle", lambda: self._apply_selection(set()))], top=8)
        d.buttons([("Görünenleri seç", self._select_visible), ("Seçimi kaydet", self._save_selection),
                   ("Seçim dosyasını aç", self._load_selection)], top=8)
        self.office_row = d.frame(6)
        self.office_product = tk.StringVar(master=self, value=next(iter(office.PRODUCTS)))
        ctk.CTkLabel(self.office_row, text="Office lisansın", text_color=C.fg2).pack(side="left", padx=6)
        option_menu(self.office_row, variable=self.office_product, values=list(office.PRODUCTS), width=220).pack(side="left")
        self.count = d.p("", C.mut, 9)

        self.detail = d
        catalog = self.catalog = NestedScrollFrame(d.frame(6), d, height=260, fg_color=C.card, corner_radius=8)
        catalog.pack(fill="x")
        catalog.grid_columnconfigure(0, weight=1)
        self.sections = {}
        self.selection = {}
        for group in CATEGORIES[1:]:
            section = ctk.CTkFrame(catalog, fg_color="transparent")
            section.grid_columnconfigure((0, 1), weight=1, uniform="package")
            heading = ctk.CTkLabel(section, text=group, font=ui(10, "bold"), text_color=C.acc, anchor="w")
            heading.grid(row=0, column=0, columnspan=2, sticky="ew", padx=10, pady=(2, 5))
            divider = ctk.CTkFrame(section, height=1, fg_color=C.line)
            divider.grid(row=1, column=0, columnspan=2, sticky="ew", padx=10, pady=(0, 4))
            self.sections[group] = section
        for group, name, package_id in CATALOG:
            self.selection[package_id] = ctk.CTkCheckBox(
                self.sections[group], text=name, font=ui(10), fg_color=C.acc, command=self._update_count
            )
        self.empty = ctk.CTkLabel(catalog, text="Aramana uyan program bulunamadı.", text_color=C.mut, font=ui(10))
        self.query.trace_add("write", self._filter)
        self.category.trace_add("write", self._filter)

        self.install_button, _ = d.buttons([
            ("Seçilenleri kur", self._install, "primary"),
            ("Uygulama Yükleyici", lambda: self._open("ms-windows-store://pdp/?ProductId=9NBLGGH4NNS1")),
        ], top=10)
        self.resume_button, = d.buttons([("Kalan kurulumu sürdür", self._resume)], top=6)
        self.queue_summary = d.p("", C.fg2, 9)
        self._queue_info()
        self.status = d.p("WinGet denetleniyor…", C.mut, 9)
        self.results = d.output(150)
        d.h2("Windows ve sürücüler")
        d.buttons([("Windows Update", lambda: self._open("ms-settings:windowsupdate")),
                   ("Etkinleştirme", lambda: self._open("ms-settings:activation"))])
        d.buttons([("Güvenlik denetimi", lambda: app.show("security")),
                   ("Geri yükleme noktası", lambda: app.show("repair", "restore"))], top=8)
        d.buttons([("Sürücü yedeği al", lambda: app.show("hardware", "backup")),
                   ("Yedekten sürücü yükle", self._restore_drivers)], top=8)
        d.buttons([("Eksik sürücüleri bul", lambda: app.show("driver-diagnosis")),
                   ("Yeniden başlatma durumu", lambda: app.show("restart-center"))], top=8)
        self._filter()
        plan = app.pages.get("format-plan")
        if plan and plan.staged_packages:
            self._apply_selection(plan.staged_packages, replace=False)
            plan.staged_packages.clear()

    def _filter(self, *_):
        self.visible = matching_packages(self.query.get(), self.category.get())
        for box in self.selection.values():
            box.grid_remove()
        self.empty.grid_remove()
        matches = {}
        for group, _, package_id in self.visible:
            matches.setdefault(group, []).append(package_id)
        if not matches:
            self.empty.grid(row=0, column=0, pady=18)
        for row, (group, section) in enumerate(self.sections.items()):
            package_ids = matches.get(group)
            if not package_ids:
                section.grid_remove()
                continue
            section.grid(row=row, column=0, sticky="ew", padx=6, pady=(6, 10))
            for index, package_id in enumerate(package_ids):
                self.selection[package_id].grid(row=2 + index // 2, column=index % 2, sticky="w", padx=10, pady=5)
        self._update_count()

    def _selected_ids(self):
        return {package_id for package_id, box in self.selection.items() if box.get()}

    def _update_count(self):
        selected = self._selected_ids()
        count = len(selected)
        if selected & office.APPS.keys():
            if not self.office_row.winfo_manager():
                self.office_row.pack(before=self.count, fill="x", padx=28, pady=4)
        else:
            self.office_row.pack_forget()
        self.count.configure(text=f"{len(self.visible)} gösteriliyor · {count} seçili")
        self.install_button.configure(state="normal" if count and (self.available or selected <= office.APPS.keys()) and not self.busy else "disabled")

    def _apply_selection(self, package_ids, replace=True):
        for package_id, box in self.selection.items():
            if package_id in package_ids:
                box.select()
            elif replace:
                box.deselect()
        self._update_count()

    def _select_visible(self):
        if len(self.visible) == len(CATALOG):
            self.status.configure(text="Toplu seçim için önce kategori seç veya arama yap.")
            return
        self._apply_selection({package_id for _, _, package_id in self.visible}, replace=False)

    def _save_selection(self):
        selected = self._selected_ids()
        if not selected:
            self.status.configure(text="Kaydetmek için en az bir uygulama seç.")
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".json",
                                            initialfile="nova-secimler.json", filetypes=[("NOVA seçimi", "*.json")])
        if path:
            try:
                with open(path, "w", encoding="utf-8") as stream:
                    json.dump({"version": 1, "packages": sorted(selected)}, stream, indent=2)
                self.status.configure(text=f"{len(selected)} seçim kaydedildi.")
            except OSError as exc:
                self.status.configure(text=f"Seçim kaydedilemedi: {exc}")

    def _load_selection(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("NOVA seçimi", "*.json")])
        if path:
            try:
                known, unknown = read_selection(path)
                if not known:
                    self.status.configure(text="Dosyada katalogla eşleşen uygulama yok. Seçimin korundu.")
                    return
                self._apply_selection(known)
                suffix = f" Katalog dışındaki {len(unknown)} paket atlandı." if unknown else ""
                self.status.configure(text=f"{len(known)} seçim yüklendi.{suffix}")
            except (OSError, ValueError) as exc:
                self.status.configure(text=f"Seçim dosyası açılamadı: {exc}")

    def on_show(self):
        super().on_show()
        if not self.busy:
            self._check_winget()

    def _check_winget(self):
        self.available = False
        self._update_count()
        self.app.bg(winget_ok, self._winget_status)

    def _winget_status(self, available):
        if self.busy:
            return
        self.status.configure(text="WinGet hazır. Kurulacak uygulamaları seç." if available else
                              "WinGet bulunamadı. Uygulama Yükleyici’yi Microsoft Store’dan yükle veya güncelle.")
        self.available = available
        self._queue_info()
        self._update_count()

    def _open(self, target):
        try:
            os.startfile(target)
        except OSError as exc:
            self.app.log(f"Windows bağlantısı açılamadı: {exc}", "warn")

    def _queue_info(self):
        queue = store.config.get("setup_queue") or {}
        pending = [key for key in queue.get("pending", []) if key in PACKAGE_IDS]
        finished = len(queue.get("done", []))
        self.resume_button.configure(state="normal" if pending and (self.available or set(pending) <= office.APPS.keys()) and not self.busy else "disabled")
        description = f"Son kurulum · {finished} tamamlandı · {len(pending)} kaldı" if queue else ""
        if pending:
            names = [name for _, name, key in CATALOG if key in pending]
            description += "\nBekleyenler · " + ", ".join(names[:4])
            if len(names) > 4:
                description += f" ve {len(names)-4} program daha"
        self.queue_summary.configure(text=description)
        return pending

    def _resume(self):
        self._install(set(self._queue_info()))

    def _install(self, resume=None):
        selected = self._selected_ids() if resume is None else resume
        packages = [(name, package_id) for _, name, package_id in CATALOG if package_id in selected]
        if self.busy or not packages:
            if not self.busy:
                self.status.configure(text="En az bir uygulama seç.")
            return
        names = ", ".join(name for name, _ in packages[:10])
        if len(packages) > 10:
            names += f" ve {len(packages) - 10} uygulama daha"
        old_pending = self._queue_info()
        if resume is None and old_pending:
            names += "\nYeni seçim, önceki yarım kalan sıranın yerini alacak."
        product = office.PRODUCTS[self.office_product.get()]
        if resume is not None:
            product = (store.config.get("setup_queue") or {}).get("office_product", product)
        terms = "Başlatarak seçilen paketlerin lisans koşullarını kabul edersin."
        if selected & office.APPS.keys():
            edition = next((label for label, value in office.PRODUCTS.items() if value == product), "")
            terms = f"Office sürümü · {edition}. Microsoft yükleyicisi açılır. Etkinleştirme için eşleşen lisans gerekir. " + terms
        if not confirm(self.app, "Uygulama kurulumu",
                       f"{len(packages)} paket: {names}\n\n{terms}",
                       "Kurulumu başlat"):
            return
        queue = dict(store.config.get("setup_queue") or {}) if resume is not None else {
            "pending": [key for _, key in packages], "done": [], "office_product": product}
        try:
            store.config.set("setup_queue", queue)
        except OSError as exc:
            self.status.configure(text=f"Kurulum sırası kaydedilemedi: {exc}")
            return

        def checkpoint(key, complete, status):
            if complete:
                queue["pending"] = [item for item in queue["pending"] if item != key]
                queue["done"] = [*queue["done"], key]
            if status in ("Yeniden başlatma gerekiyor", "Kurulum için önce Windows’u yeniden başlat"):
                queue["restart_request"] = {"package": key, "time": time.time(), "status": status}
            store.config.set("setup_queue", dict(queue))
            self.app.post(self._queue_info)

        self._start("Uygulama kurulumu",
                    lambda job: install_packages(packages, util.run, job.progress, job.cancelled, checkpoint, product),
                    cancellable=True)

    def _restore_drivers(self):
        if self.busy:
            return
        if not self.app.admin:
            self.app.log("Sürücü yüklemek için NOVA’yı yönetici olarak aç.", "warn")
            return
        folder = filedialog.askdirectory(parent=self, title="Bu bilgisayardan alınan sürücü yedeğini seç")
        if not folder or not confirm(self.app, "Sürücü yedeğini yükle",
                                    f"Yalnızca bu bilgisayara ait ve güvendiğin bir yedek seç. Windows eşleşen sürücüleri değerlendirir.\n\n{folder}",
                                    "Sürücüleri yükle"):
            return

        def restore(job):
            system_root = os.environ.get("SystemRoot", r"C:\Windows")
            tool = os.path.join(system_root, "System32", "pnputil.exe")
            job.progress(0, "Sürücü yedeği")
            rc, output = util.run([tool, "/add-driver", os.path.join(folder, "*.inf"), "/subdirs", "/install"], timeout=600)
            if rc == 3010:
                status = "Yeniden başlatma gerekiyor"
            else:
                status = "Tamamlandı" if rc == 0 else f"Çıkış kodu {rc}. Bazı sürücüler eklenmiş olabilir."
            return [("Sürücü yedeği", f"{status}\n{output[-1800:]}")]

        self._start("Sürücü yedeğini yükleme", restore)

    def _start(self, title, work, cancellable=False):
        self.busy = True
        self._queue_info()
        self.app.set_system_status("İşlem sürüyor", C.warn)
        self.results.clear()
        self.install_button.configure(state="disabled")
        hint = ("Durdurursan sıradaki paketler başlatılmaz."
                if cancellable else "NOVA’yı açık tut.")
        self.status.configure(text=f"{title} sürüyor. {hint}")
        job = self.app.jobs.start(title, cancellable)

        def finish(rows):
            job.finish()
            self.busy = False
            for name, result in rows:
                self.results.write(f"{name} · {result}")
            self.app.set_system_status("Son işlem kaydedildi", C.fg2)
            self._check_winget()

        def execute():
            rows = work(job)
            try:
                store.history.add(title, "\n".join(f"{name}: {result}" for name, result in rows),
                                  tag="maintenance:setup")
            except OSError as exc:
                rows.append(("Geçmiş", f"Sonuçlar geçmişe yazılamadı: {exc}"))
            return rows

        self.app.bg(execute, finish, lambda exc: finish([(title, f"Hata: {exc}")]))
