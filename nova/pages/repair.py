"""Onarım araçları: canlı çıktı ve durdurma düğmesiyle."""
import threading

from .. import actions, store, util
from ..theme import I
from ..widgets import Item, confirm
from .base import ListDetailPage

TOOLS = [
    {"id": "restore", "title": "Geri yükleme noktası oluştur", "time": "1 dakikaya kadar", "risk": "safe",
     "desc": "Sistem ayarlarının şu anki halini kaydeder. Bir sorun çıkarsa Sistem Geri Yükleme ile bu ana dönebilirsin."},
    {"id": "sfc", "title": "Sistem dosyalarını onar (SFC)", "time": "5–15 dakika", "risk": "safe",
     "cmd": ["sfc", "/scannow"],
     "desc": "Bozuk ya da değiştirilmiş Windows dosyalarını bulur ve orijinalleriyle değiştirir. Garip hatalar ve "
             "açılmayan Windows bileşenleri için ilk adımdır."},
    {"id": "dism", "title": "Windows görüntüsünü onar (DISM)", "time": "10–30 dakika", "risk": "safe",
     "cmd": ["dism.exe", "/Online", "/Cleanup-Image", "/RestoreHealth"],
     "desc": "SFC'nin kullandığı onarım kaynağını Windows Update'ten indirerek düzeltir. SFC sorunları "
             "onaramadığında önce bunu, sonra tekrar SFC'yi çalıştır. İnternet bağlantısı gerekir."},
    {"id": "chkdsk", "title": "Disk hatalarını tara (CHKDSK)", "time": "1–5 dakika", "risk": "safe",
     "cmd": ["chkdsk", "C:", "/scan"],
     "desc": "C: sürücüsündeki dosya sistemi hatalarını, bilgisayarı kapatmadan çevrim içi tarar."},
    {"id": "iconcache", "title": "Simge önbelleğini yenile", "time": "birkaç saniye", "risk": "safe",
     "desc": "Yanlış ya da boş görünen simgeleri düzeltir. Gezgin kısa süreliğine yeniden başlar."},
    {"id": "explorer", "title": "Gezgin'i yeniden başlat", "time": "birkaç saniye", "risk": "safe",
     "desc": "Görev çubuğu veya masaüstü donduğunda, ya da bir ince ayarın etkinleşmesi için kullanılır."},
    {"id": "time", "title": "Saati eşitle", "time": "birkaç saniye", "risk": "safe",
     "desc": "Bilgisayar saatini internet saat sunucusuyla eşitler. Yanlış saat; sertifika, oturum açma ve oyun "
             "bağlantı hatalarına yol açar."},
    {"id": "wureset", "title": "Windows Update bileşenlerini sıfırla", "time": "1 dakika", "risk": "care",
     "desc": "Takılan veya hata veren güncellemeler için: güncelleme hizmetlerini durdurur, önbellek klasörlerini "
             "yeniden adlandırır ve hizmetleri yeniden başlatır. Güncelleme geçmişi listesi boşalabilir."},
    {"id": "store", "title": "Microsoft Store önbelleğini sıfırla", "time": "birkaç saniye", "risk": "safe",
     "desc": "Store açılmıyor veya indirmeler takılıyorsa önbelleği temizler. İşlem bitince Store kendiliğinden açılır."},
    {"id": "memtest", "title": "Bellek (RAM) testi planla", "time": "yeniden başlatmada 10–20 dakika", "risk": "safe",
     "desc": "Windows Bellek Tanılama aracını açar. Rastgele mavi ekranlar ve donmalar RAM arızasından kaynaklanabilir."},
]
BY_ID = {t["id"]: t for t in TOOLS}


class RepairPage(ListDetailPage):
    key = "repair"
    title = "Onarım"
    glyph = I.repair
    list_title = "Onarım araçları"
    empty_glyph = I.repair
    empty_text = "Bir araç seç. Uzun süren araçların çıktısı canlı gösterilir ve durdurulabilir."

    @classmethod
    def search_index(cls):
        return [(t["title"], t["id"]) for t in TOOLS]

    def get_actions(self):
        return []

    def load(self):
        return [Item(t["id"], t["title"], t["time"], badge="Dikkat" if t["risk"] == "care" else None,
                     badge_kind="warn", data=t, search=t["desc"]) for t in TOOLS]

    def show_overview(self):
        d = self.dp
        d.clear()
        d.h1("Onarım araçları")
        d.p("Windows garip davranıyorsa sırayla dene: önce SFC, düzelmezse DISM ve ardından tekrar SFC. Disk hataları "
            "için CHKDSK, rastgele mavi ekranlar için bellek testi.")
        d.buttons([("Sistem Geri Yükleme'yi aç", lambda: util.open_target("rstrui.exe"))])

    def show_detail(self, it, d, tok):
        t = it.data
        d.h1(t["title"], f"Süre: {t['time']}")
        d.badges([("Güvenli" if t["risk"] == "safe" else "Dikkat", "info" if t["risk"] == "safe" else "warn")])
        d.p(t["desc"])
        if t.get("cmd"):
            d.code(" ".join(t["cmd"]))
        state = {"box": None, "stop": None}

        def run():
            if t["risk"] == "care" and not confirm(self.app, t["title"], t["desc"] + "\n\nDevam edilsin mi?", "Başlat"):
                return
            if state["stop"] and not state["stop"].is_set():
                return
            if not state["box"]:
                state["box"] = d.output(300)
            box = state["box"]
            box.clear()
            self.app.log(f"{t['title']} başladı. İlerleme alttaki çubukta.")
            job = self.app.jobs.start(t["title"], cancellable=bool(t.get("cmd")))
            state["stop"] = job.stop or threading.Event()
            self.app.bg(lambda: self.execute(t["id"], box.write, state["stop"], job.progress),
                        lambda res: (job.finish(), self.app.log(res[1], "ok" if res[0] else "bad")),
                        lambda e: (job.finish(), self.app.log(f"{t['title']} hatası: {e}", "bad")))

        specs = [("Başlat", run, "primary")]
        if t.get("cmd"):
            specs.append(("Durdur", lambda: state["stop"] and state["stop"].set()))
        if t["id"] == "restore":
            specs.append(("Sistem Geri Yükleme'yi aç", lambda: util.open_target("rstrui.exe")))
        d.buttons(specs)

    def execute(self, tid, w, stop, pct=None):
        t = BY_ID[tid]
        if t.get("cmd"):
            rc = util.stream(t["cmd"], w, stop, on_pct=pct)
            store.history.add(t["title"], f"Çıkış kodu {rc}")
            return rc == 0, f"{t['title']} bitti." if rc == 0 else f"{t['title']} bitti (kod {rc}). Çıktıyı incele."
        if tid == "restore":
            w("Geri yükleme noktası oluşturuluyor…")
            ok, out = actions.create_restore_point("NOVA: elle oluşturuldu")
            w("Oluşturuldu." if ok else out[-600:])
            if not ok:
                w("Not: Windows 24 saatte bir nokta sınırı koyar ve Sistem Koruması kapalıysa nokta oluşturulamaz. "
                  "Sistem Özellikleri > Sistem Koruması'ndan C: için korumayı aç.")
            return ok, "Geri yükleme noktası oluşturuldu." if ok else "Geri yükleme noktası oluşturulamadı."
        if tid == "iconcache":
            util.run(["ie4uinit.exe", "-show"])
            util.run("taskkill /f /im explorer.exe")
            util.run("start explorer.exe", shell=True)
            w("Simge önbelleği yenilendi.")
            return True, "Simge önbelleği yenilendi."
        if tid == "explorer":
            util.run("taskkill /f /im explorer.exe")
            util.run("start explorer.exe", shell=True)
            return True, "Gezgin yeniden başlatıldı."
        if tid == "time":
            util.run(["net", "start", "w32time"])
            rc = util.stream(["w32tm", "/resync", "/force"], w)
            return rc == 0, "Saat eşitlendi." if rc == 0 else "Saat eşitlenemedi."
        if tid == "wureset":
            steps = ["net stop wuauserv /y", "net stop bits /y", "net stop cryptsvc /y",
                     r'cmd /c if exist %SystemRoot%\SoftwareDistribution.old rd /s /q %SystemRoot%\SoftwareDistribution.old',
                     r"cmd /c ren %SystemRoot%\SoftwareDistribution SoftwareDistribution.old",
                     r'cmd /c if exist %SystemRoot%\System32\catroot2.old rd /s /q %SystemRoot%\System32\catroot2.old',
                     r"cmd /c ren %SystemRoot%\System32\catroot2 catroot2.old",
                     "net start cryptsvc", "net start bits", "net start wuauserv"]
            for n, s in enumerate(steps):
                if pct:
                    pct(n / len(steps))
                w("> " + s)
                rc, out = util.run(s)
                if out:
                    w(out)
            store.history.add("Windows Update bileşenleri sıfırlandı")
            return True, "Windows Update sıfırlandı. Güncellemeleri yeniden denetle."
        if tid == "store":
            util.open_target("wsreset.exe")
            return True, "Store önbelleği sıfırlanıyor."
        if tid == "memtest":
            util.open_target("mdsched.exe")
            return True, "Bellek Tanılama açıldı."
        return False, "Bilinmeyen araç."
