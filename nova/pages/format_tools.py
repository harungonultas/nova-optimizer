"""Format hazırlığı ve format sonrası cihaz denetimleri."""
import customtkinter as ctk

from .. import store, util
from ..theme import C, I, ui
from ..widgets import DetailPane
from .base import Page
from .format_inspection import driver_issues, restart_report
from .hardware import CM_CODES

CHECKLIST = (
    ("desktop", "Masaüstü", "Masaüstündeki önemli dosyaları başka bir diske kopyala ve birkaçını oradan aç."),
    ("documents", "Belgeler", "Belgeler klasörünü yedekle. Bulut kullanıyorsan dosyalarının diğer cihazda açıldığını kontrol et."),
    ("saves", "Oyun kayıtları", "Oynadığın oyunlarda bulut eşitlemesini kontrol et. Yerel kayıtları oyun klasöründen yedekle."),
    ("bookmarks", "Tarayıcı yer imleri", "Her tarayıcı profilinde yer imlerini dışa aktar veya eşitlemenin tamamlandığını doğrula."),
    ("drivers", "Sürücü yedeği", "Bu bilgisayarın sürücülerini harici diske aktar. Yedekte .inf dosyaları bulunduğunu kontrol et."),
)


def checklist_done(value):
    if not isinstance(value, dict):
        return set()
    return {key for key, _, _ in CHECKLIST if value.get(key) is True}


class ChecklistPage(Page):
    key = "format-checklist"
    title = "Format Öncesi Kontrol Listesi"
    glyph = I.check

    def __init__(self, master, app):
        super().__init__(master, app)
        d = DetailPane(self, app)
        d.pack(fill="both", expand=True)
        d.h1(self.title, "Yedeklediğin her öğeyi işaretle. İlerlemen bu bilgisayarda saklanır.")
        self.summary = d.p("")
        self.boxes = {}
        for key, title, hint in CHECKLIST:
            box = ctk.CTkCheckBox(d.frame(12), text=title, command=self._save, font=ui(11, "bold"), fg_color=C.acc)
            box.pack(anchor="w")
            self.boxes[key] = box
            d.p(hint)
        d.buttons([("Sürücü yedeği al", lambda: app.show("hardware", "backup")),
                   ("Program listesi hazırla", lambda: app.show("format-plan"))])
        self._refresh()

    def _refresh(self):
        done = checklist_done(store.config.get("format_checklist"))
        for key, box in self.boxes.items():
            box.select() if key in done else box.deselect()
        self.summary.configure(text=f"{len(done)} / {len(CHECKLIST)} kontrol tamamlandı.")

    def _save(self):
        try:
            store.config.set("format_checklist", {key: bool(box.get()) for key, box in self.boxes.items()})
        except OSError as exc:
            self.app.log(f"Kontrol listesi kaydedilemedi: {exc}", "bad")
        self._refresh()


class DriverDiagnosisPage(Page):
    key = "driver-diagnosis"
    title = "Eksik Sürücüleri Bul"
    glyph = I.chip

    def __init__(self, master, app):
        super().__init__(master, app)
        self.pane = d = DetailPane(self, app)
        d.pack(fill="both", expand=True)
        d.h1(self.title, "Bağlı aygıtların Windows tarafından bildirilen sürücü durumunu kontrol et.")
        self.scan_button, = d.buttons([("Aygıtları kontrol et", self.scan, "primary")])
        self.status = d.p("")
        d.h2("Sürücüyü nasıl bulabilirim?")
        d.p("Önce Windows Update’te Gelişmiş seçenekler → İsteğe bağlı güncelleştirmeler bölümüne bak. "
            "Bu bilgisayardan alınmış bir sürücü yedeğin varsa onu kullanabilirsin. "
            "Sorun sürerse cihaz modelini veya aşağıdaki aygıt kimliğini üreticinin resmi destek sitesinde ara.")
        d.buttons([("Windows Update’i aç", lambda: util.open_target("ms-settings:windowsupdate")),
                   ("Yedekten sürücü yükle", self.restore)])
        self.results = d.p("")

    def restore(self):
        self.app.show("setup")
        self.app.pages["setup"]._restore_drivers()

    def first_show(self):
        self.scan()

    def scan(self):
        self.scan_button.configure(state="disabled")
        self.status.configure(text="Windows bağlı aygıtları kontrol ediyor…")
        self.results.configure(text="")
        self.app.bg(driver_issues, self._result, self._error)

    def _error(self, exc):
        self.scan_button.configure(state="normal")
        self.status.configure(text=f"Aygıtlar kontrol edilemedi: {exc}")

    def _result(self, rows):
        self.scan_button.configure(state="normal")
        missing = sum(row["ConfigManagerErrorCode"] == 28 for row in rows)
        self.status.configure(text=f"{missing} aygıtta sürücü eksik. Diğer aygıt sorunları: {len(rows) - missing}.")
        lines = []
        for row in sorted(rows, key=lambda item: item["ConfigManagerErrorCode"] != 28):
            code = row["ConfigManagerErrorCode"]
            lines.append(f"{row.get('Name') or 'Bilinmeyen aygıt'} · Kod {code}\n"
                         f"{CM_CODES.get(code, 'Ayrıntılar için Aygıt Yöneticisi’ne bak.')}\n"
                         f"{row.get('Manufacturer') or 'Üretici belirtilmedi'} · {row.get('PNPDeviceID') or 'Kimlik belirtilmedi'}")
        self.results.configure(text="\n\n".join(lines))


class RestartCenterPage(Page):
    key = "restart-center"
    title = "Yeniden Başlatma Merkezi"
    glyph = I.refresh

    def __init__(self, master, app):
        super().__init__(master, app)
        d = DetailPane(self, app)
        d.pack(fill="both", expand=True)
        d.h1(self.title, "Windows’un ve NOVA’da yaptığın işlemlerin neden yeniden başlatma beklediğini gör.")
        self.refresh_button, = d.buttons([("Durumu yenile", self.refresh)])
        d.h2("Windows")
        self.windows = d.p("")
        d.h2("NOVA")
        self.nova = d.p("")
        d.h2("Sonraki adımlar")
        self.next_steps = d.p("")
        d.buttons([("Kurulum sırasını aç", lambda: app.show("setup")),
                   ("Sürücüleri kontrol et", lambda: app.show("driver-diagnosis")),
                   ("Windows Update’i aç", lambda: util.open_target("ms-settings:windowsupdate"))])
        self.busy = False

    def on_show(self):
        super().on_show()
        self.refresh()

    def refresh(self):
        if self.busy:
            return
        self.busy = True
        self.refresh_button.configure(state="disabled")
        self.windows.configure(text="Kontrol ediliyor…")
        self.nova.configure(text="")
        self.next_steps.configure(text="")
        self.app.bg(restart_report, self._result, self._error)

    def _error(self, exc):
        self.busy = False
        self.refresh_button.configure(state="normal")
        self.windows.configure(text=f"Durum okunamadı: {exc}")

    def _result(self, result):
        self.busy = False
        self.refresh_button.configure(state="normal")
        windows, unknown, nova, names = result
        windows_text = list(windows)
        if unknown:
            windows_text.append("Okunamayan Windows kayıtları: " + ", ".join(unknown))
        self.windows.configure(text="\n".join(windows_text) or "Kontrol edilen Windows kayıtlarında bekleyen işlem yok.")
        self.nova.configure(text="\n".join(nova) or "Son açılıştan beri NOVA geçmişinde yeniden başlatma isteği yok.")
        steps = []
        if windows or nova:
            steps.append("Açık dosyalarını kaydet ve Başlat → Güç → Yeniden başlat seçeneğini kullan. "
                         "Tekrar oturum açınca bu sayfayı yenile ve Windows Update’i kontrol et.")
        if names:
            steps.append("Kurulum sırasını açıp “Kalan kurulumu sürdür”ü seç. Bekleyenler: " + ", ".join(names))
        self.next_steps.configure(text="\n".join(steps) or "Durumu tekrar kontrol etmek için “Durumu yenile”yi seç.")

