"""Windows sadeleştirme: onaylı kaldırma ve geri alınabilir bileşen değişiklikleri."""
import re
from urllib.parse import quote

from .. import store, util
from ..theme import I
from ..widgets import Item, confirm
from .apps import BLOAT, STORE_PS
from .base import ListDetailPage

FEATURES = {
    "Printing-XPSServices-Features": ("Microsoft XPS Belge Yazıcısı", "XPS dosyasına yazdırma işlevini kapatır."),
    "WorkFolders-Client": ("İş Klasörleri", "Kurumsal İş Klasörleri eşitlemesini kapatır."),
    "FaxServicesClientPackage": ("Windows Faks ve Tarama", "Eski faks ve tarama istemcisini kapatır."),
}
WINDOWS_STATES = {"Enabled": "Açık", "Disabled": "Kapalı", "DisabledWithPayloadRemoved": "Dosyaları kaldırılmış",
                  "EnablePending": "Açılmayı bekliyor", "DisablePending": "Kapanmayı bekliyor"}


def store_target(title):
    return "ms-windows-store://search/?query=" + quote(title, safe="")


def remove_app(package, title):
    if not isinstance(package, str) or not re.fullmatch(r"[A-Za-z0-9._~-]+", package):
        return False, "Geçersiz paket kimliği."
    name = package.split("_", 1)[0]
    if name not in BLOAT:
        return False, "Paket bu ekrandan kaldırılamaz."
    rc, output = util.ps(f"Remove-AppxPackage -Package '{package}'", timeout=180)
    if rc:
        store.history.add("Windows uygulaması kaldırılamadı", f"{title}: {output[:300]}", tag="maintenance:remove")
        return False, output[:300] or f"Çıkış kodu {rc}"
    try:
        store.history.add("Windows uygulaması kaldırıldı", f"{title} bu Windows kullanıcısı için kaldırıldı.",
                          tag="maintenance:remove", reinstall=BLOAT[name])
    except OSError:
        return False, f"{title} kaldırıldı. Sonuç Geçmiş’e yazılamadı."
    return True, f"{title} kaldırıldı."


def feature_script(name, enable):
    if name not in FEATURES:
        raise ValueError("Bilinmeyen Windows bileşeni.")
    verb = "Enable" if enable else "Disable"
    return f"({verb}-WindowsOptionalFeature -Online -FeatureName '{name}' -NoRestart).RestartNeeded"


def toggle_feature(name, expected_state):
    title, _ = FEATURES[name]
    state_query = f"(Get-WindowsOptionalFeature -Online -FeatureName '{name}').State.ToString()"
    rc, current = util.ps(state_query, timeout=45)
    if rc or current.strip() != expected_state or expected_state not in ("Enabled", "Disabled"):
        return False, "Bileşenin durumu değişti veya okunamadı. Listeyi yenile."
    enable = expected_state == "Disabled"
    rc, output = util.ps(feature_script(name, enable), timeout=180)
    if rc:
        store.history.add("Windows bileşeni değiştirilemedi", f"{title}: {output[:300]}", tag="maintenance:feature")
        return False, output[:300] or f"Çıkış kodu {rc}"
    detail = f"{title}: {'Etkinleştirildi' if enable else 'Kapatıldı'}."
    if any(line.strip().casefold() == "true" for line in output.splitlines()):
        detail += " Yeniden başlatma gerekiyor."
    expected_after = "Enabled" if enable else "Disabled"
    undo_script = (f"$state = {state_query}; if ($state -eq '{expected_state}') {{ return }}; "
                   f"if ($state -ne '{expected_after}') {{ throw 'Bileşen durumu değişmiş veya yeniden başlatma bekliyor.' }}; "
                   f"{feature_script(name, not enable)}")
    try:
        store.history.add("Windows bileşeni değiştirildi", detail,
                          {"kind": "ps", "script": undo_script}, tag="maintenance:feature")
    except OSError:
        return False, f"{detail} Geçmiş yazılamadı. Bu ekrandan eski durumu tekrar seçebilirsin."
    return True, detail


class SimplifyPage(ListDetailPage):
    key = "simplify"
    title = "Windows’u Sadeleştir"
    glyph = I.tweak
    list_title = "Windows öğeleri"

    def get_chips(self):
        return [("Tümü", None), ("Uygulamalar", lambda item: item.data["kind"] == "app"),
                ("Bileşenler", lambda item: item.data["kind"] == "feature")]

    def load(self):
        items = []
        for row in util.ps_json(STORE_PS, timeout=40):
            name, package = row.get("Name"), row.get("PackageFullName")
            if name in BLOAT and package:
                items.append(Item(f"app:{package}", BLOAT[name], "Bu kullanıcı için kurulu",
                                  data={"kind": "app", "package": package}))
        if self.app.admin:
            features = util.ps_json(
                "Get-WindowsOptionalFeature -Online | Select-Object FeatureName,"
                "@{n='State';e={$_.State.ToString()}}", timeout=60)
            for row in features:
                name, state = row.get("FeatureName"), row.get("State")
                if name in FEATURES:
                    title, description = FEATURES[name]
                    items.append(Item(f"feature:{name}", title, WINDOWS_STATES.get(state, state or "Bilinmiyor"),
                                      data={"kind": "feature", "name": name, "state": state, "desc": description}))
        return sorted(items, key=lambda item: (item.data["kind"], item.title.casefold()))

    def show_overview(self):
        d = self.dp
        d.clear()
        d.h1(self.title, "Kurulu Windows uygulamalarını ve isteğe bağlı bileşenleri incele.")
        d.p("Öğeyi seçince etkisini, uygulanacak işlemi ve geri dönüş yolunu görebilirsin.")
        if not self.app.admin:
            d.note("Windows bileşenlerini görmek ve değiştirmek için yönetici izni gerekir.", "warn")
        d.buttons([("Başlangıç programları", lambda: self.app.show("startup")),
                   ("Zamanlanmış görevler", lambda: self.app.show("tasks"))])
        d.buttons([("Windows hizmetleri", lambda: self.app.show("services")),
                   ("Kurulu uygulamalar", lambda: self.app.show("apps")),
                   ("İşlem geçmişi", lambda: self.app.show("history"))])

    def show_detail(self, item, d, tok):
        data = item.data
        d.h1(item.title, item.sub)
        if data["kind"] == "app":
            d.p("Yalnızca oturum açmış Windows kullanıcısından kaldırılır. Uygulama verileri de silinebilir.")
            d.p("Yeniden yüklemek için Microsoft Store’da ara. Mağaza erişimi ve uygulamanın yayında olması gerekir.")
            d.buttons([("Kaldır", lambda: self._run(item, lambda: remove_app(data["package"], item.title),
                                                    "Kaldır", True), "danger"),
                       ("Microsoft Store’da ara", lambda: util.open_target(store_target(item.title)))])
            return
        d.p(data["desc"])
        d.p("Bileşen dosyaları tutulur. Geçmiş üzerinden önceki duruma dönebilirsin.")
        if data["state"] in ("Enabled", "Disabled"):
            action = "Kapat" if data["state"] == "Enabled" else "Etkinleştir"
            d.buttons([(action, lambda: self._run(item, lambda: toggle_feature(data["name"], data["state"]),
                                                  action), "primary")])
        else:
            d.note("Windows bu durumu işlerken değişiklik yapılamaz.", "warn")

    def _run(self, item, operation, action, danger=False):
        if getattr(self, "busy", False):
            return
        if not confirm(self.app, action, f"{item.title} · {action}\n\nSayfada açıklanan değişiklik uygulanacak.",
                       action, danger=danger):
            return
        self.busy = True
        job = self.app.jobs.start(f"{item.title} · {action}", False)

        def finish(result):
            job.finish()
            self.busy = False
            ok, message = result
            self.app.log(message, "ok" if ok else "warn")
            self.reload(quiet=True)

        self.app.bg(operation, finish, lambda exc: finish((False, str(exc))))
