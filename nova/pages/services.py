"""Windows hizmetleri: durum, başlangıç türü, başlat/durdur; güvenle kapatılabilecekler için öneriler."""
import psutil

from .. import actions, store
from ..theme import I
from ..widgets import Item, confirm
from .base import ListDetailPage

SAFE = {
    "DiagTrack": "Telemetri hizmeti (Bağlı Kullanıcı Deneyimleri). Kapatılması güvenlidir.",
    "dmwappushservice": "WAP anında ileti yönlendirme; telemetriyle ilişkili. Elle yapılabilir.",
    "MapsBroker": "Çevrimdışı haritaları yönetir. Harita uygulaması kullanmıyorsan kapatılabilir.",
    "RetailDemo": "Mağaza tanıtım modu. Ev kullanıcısı için gereksiz.",
    "Fax": "Faks hizmeti. Faks kullanmıyorsan kapatılabilir.",
    "WMPNetworkSvc": "Windows Media Player ağ paylaşımı.",
    "RemoteRegistry": "Kayıt defterine ağ üzerinden erişim. Güvenlik için kapalı olmalı.",
    "PhoneSvc": "Telefon bağlantısı hizmeti. Telefonunu bağlamıyorsan elle yapılabilir.",
    "WerSvc": "Hata raporlama. Elle yapılabilir; çökme raporları gönderilmez.",
    "lfsvc": "Konum hizmeti. Konum kullanan uygulama yoksa elle yapılabilir.",
    "XblGameSave": "Xbox oyun kaydı eşitleme. Xbox/Game Pass oyunu oynuyorsan kapatma.",
    "SysMain": "Sık kullanılan programları önceden yükler. SSD'li sistemde kapatmanın etkisi küçüktür.",
}
CRITICAL = {"RpcSs", "RpcEptMapper", "DcomLaunch", "LSM", "Winmgmt", "EventLog", "PlugPlay", "Power", "SamSs",
            "BFE", "mpssvc", "WinDefend", "CryptSvc", "Dhcp", "Dnscache", "nsi", "AudioSrv", "AudioEndpointBuilder",
            "ProfSvc", "Schedule", "SystemEventsBroker", "UserManager", "CoreMessagingRegistrar", "gpsvc",
            "TrustedInstaller", "wuauserv", "BrokerInfrastructure", "StateRepository", "TokenBroker", "Appinfo"}

ST = {"running": "Çalışıyor", "stopped": "Durdurulmuş", "start_pending": "Başlıyor", "stop_pending": "Duruyor",
      "paused": "Duraklatılmış"}
START = {"automatic": "Otomatik", "manual": "Elle", "disabled": "Devre dışı"}


def _badge(status):
    return {"running": ("Çalışıyor", "ok"), "stopped": ("Durdu", "mut")}.get(status, (ST.get(status, status), "warn"))


class ServicesPage(ListDetailPage):
    key = "services"
    title = "Hizmetler"
    glyph = I.services
    empty_glyph = I.services
    empty_text = "Bir hizmet seç. 'Önerilen' etiketi, kapatılması genelde güvenli olanları gösterir."

    @classmethod
    def search_index(cls):
        return [(f"Hizmet: {k}", k) for k in SAFE]

    def get_chips(self):
        return [("Tümü", None), ("Çalışan", lambda i: i.data["status"] == "running"),
                ("Önerilen", lambda i: i.data["name"] in SAFE), ("Devre dışı", lambda i: i.data["start"] == "disabled")]

    def load(self):
        items = []
        for s in psutil.win_service_iter():
            try:
                d = s.as_dict()
            except Exception:
                continue
            status, start = d.get("status"), d.get("start_type")
            b = _badge(status)
            items.append(Item(d["name"], d.get("display_name") or d["name"], f"{d['name']} · {START.get(start, start)}",
                              badge=b[0], badge_kind=b[1],
                              data={"name": d["name"], "status": status, "start": start, "desc": d.get("description") or "",
                                    "bin": d.get("binpath") or "", "user": d.get("username") or "", "pid": d.get("pid")},
                              search=d.get("description") or ""))
        items.sort(key=lambda i: i.title.lower())
        return items

    def show_overview(self):
        d = self.dp
        d.clear()
        run = sum(1 for i in self.items if i.data.get("status") == "running")
        d.h1("Hizmetler", f"{len(self.items)} hizmet, {run} tanesi çalışıyor." if self.items else None)
        d.p("Hizmetler, Windows'un arka planda çalışan parçalarıdır. Çoğunu değiştirmeye gerek yoktur. "
            "'Önerilen' etiketi, ev kullanıcısının genelde ihtiyaç duymadığı hizmetleri gösterir.")
        d.note("Başlangıç türünü değiştirdiğinde eski hali Geçmiş'e kaydedilir ve tek tıkla geri alınabilir.")

    def show_detail(self, it, d, tok):
        x = it.data
        d.h1(it.title, x["name"])
        b = [(ST.get(x["status"], x["status"]), "ok" if x["status"] == "running" else "mut"),
             (START.get(x["start"], x["start"]), "info")]
        if x["name"] in SAFE:
            b.append(("Kapatılabilir", "ok"))
        if x["name"] in CRITICAL:
            b.append(("Sistem için gerekli", "bad"))
        d.badges(b)
        if x["name"] in SAFE:
            d.note(SAFE[x["name"]], "info")
        if x["desc"]:
            d.p(x["desc"])
        d.kv([("Çalışan dosya", x["bin"]), ("Hesap", x["user"] or "—"), ("İşlem kimliği", x["pid"] or "—")], key_w=110)
        d.h2("Başlangıç türü")
        d.buttons([(label + " yap", lambda k=k: self.set_start(it, k)) for k, label in START.items() if k != x["start"]], top=8)
        d.h2("Şimdi")
        if x["status"] == "running":
            d.buttons([("Durdur", lambda: self.stop(it), "danger"), ("Yeniden başlat", lambda: self.restart(it))], top=8)
        else:
            d.buttons([("Başlat", lambda: self.start(it), "primary")], top=8)

    def _guard(self, it):
        if it.data["name"] in CRITICAL:
            return confirm(self.app, "Kritik hizmet", f"'{it.title}' Windows'un düzgün çalışması için gerekli. "
                           "Değiştirmek sistemi kararsız yapabilir. Yine de devam edilsin mi?", "Devam et", danger=True)
        return True

    def _after(self, it, ok, msg):
        self.app.log(msg, "ok" if ok else "bad")
        try:
            s = psutil.win_service_get(it.data["name"]).as_dict()
            it.data.update(status=s["status"], start=s["start_type"], pid=s.get("pid"))
            it.badge, it.badge_kind = _badge(s["status"])
            it.sub = f"{it.data['name']} · {START.get(s['start_type'], s['start_type'])}"
        except Exception:
            pass
        self.lp.update_item(it)
        if self.lp.selected == it.key:
            self.refresh_detail()

    def set_start(self, it, start):
        if not self._guard(it):
            return
        name, prev = it.data["name"], it.data["start"]

        def work():
            ok, out = actions.set_start_type(name, start)
            if ok:
                store.history.add(f"Hizmet {it.title}: {START.get(prev)} → {START[start]}", name,
                                  {"kind": "cmd", "cmds": [f"sc config {name} start= {actions.START_MAP.get(prev, 'demand')}"]})
            return ok, (f"{it.title}: başlangıç türü {START[start]}." if ok else f"Değiştirilemedi: {out[:160]}")
        self.app.bg(work, lambda r: self._after(it, *r))

    def stop(self, it):
        if not self._guard(it):
            return
        self.app.bg(lambda: actions.stop_service(it.data["name"]),
                    lambda r: self._after(it, r[0], f"{it.title} durduruldu." if r[0] else f"Durdurulamadı: {r[1][:160]}"))

    def start(self, it):
        self.app.bg(lambda: actions.start_service(it.data["name"]),
                    lambda r: self._after(it, r[0], f"{it.title} başlatıldı." if r[0] else f"Başlatılamadı: {r[1][:160]}"))

    def restart(self, it):
        def work():
            actions.stop_service(it.data["name"])
            return actions.start_service(it.data["name"])
        self.app.bg(work, lambda r: self._after(it, r[0], f"{it.title} yeniden başlatıldı." if r[0] else "Yeniden başlatılamadı."))
