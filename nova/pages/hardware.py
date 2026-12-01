"""Donanım: sistem özeti, sorunlu cihazlar (hata kodu açıklamalı), sürücü listesi, sürücü yedeği."""
import datetime
import os

import re

from .. import displays, store, sysinfo, util
from ..theme import I
from ..widgets import Item, confirm
from .base import ListDetailPage

CM_CODES = {
    1: "Cihaz doğru yapılandırılmamış.", 3: "Sürücü bozuk olabilir ya da sistem belleği yetersiz.",
    10: "Cihaz başlatılamıyor. Sürücüyü güncellemek ya da yeniden yüklemek çoğu zaman çözer.",
    12: "Cihaz için yeterli boş kaynak yok (çakışma).", 14: "Bilgisayar yeniden başlatılana kadar cihaz çalışmaz.",
    18: "Sürücüleri yeniden yükle.", 19: "Kayıt defterindeki yapılandırma bilgisi bozuk.",
    21: "Windows bu cihazı kaldırıyor.", 22: "Cihaz devre dışı bırakılmış.",
    24: "Cihaz yok, düzgün çalışmıyor ya da sürücüleri eksik.", 28: "Sürücü yüklü değil.",
    29: "Cihaz BIOS tarafından devre dışı bırakılmış.", 31: "Windows sürücüyü yükleyemedi.",
    32: "Sürücü hizmeti devre dışı.", 37: "Sürücü başlatılamadı.", 39: "Sürücü bozuk ya da eksik.",
    43: "Cihaz bir sorun bildirdi ve durduruldu (çoğunlukla ekran kartı veya USB).",
    45: "Cihaz şu an bağlı değil.", 48: "Sürücü uyumsuzluk nedeniyle engellendi.",
    52: "Sürücünün dijital imzası doğrulanamadı.",
}
CLASS_TR = {"Display": "Ekran kartı", "Net": "Ağ", "Media": "Ses ve görüntü", "AudioEndpoint": "Ses çıkışı",
            "DiskDrive": "Disk", "USB": "USB", "HIDClass": "Giriş cihazı", "Bluetooth": "Bluetooth", "System": "Sistem",
            "Monitor": "Monitör", "Camera": "Kamera", "Image": "Kamera", "Printer": "Yazıcı",
            "SCSIAdapter": "Depolama denetleyicisi", "HDC": "Depolama denetleyicisi", "Keyboard": "Klavye",
            "Mouse": "Fare", "Processor": "İşlemci", "SoftwareDevice": "Yazılım cihazı"}

PROBLEM_PS = ("Get-PnpDevice -PresentOnly -EA SilentlyContinue | Where-Object { $_.Status -ne 'OK' } | Select-Object "
              "FriendlyName,Class,Status,InstanceId,@{n='Code';e={[int]$_.ConfigManagerErrorCode}}")
DRIVER_PS = ("Get-CimInstance Win32_PnPSignedDriver -EA SilentlyContinue | Where-Object { $_.DeviceName -and $_.DriverProviderName } | "
             "Select-Object DeviceName,DeviceClass,DriverVersion,DriverProviderName,IsSigned,InfName,DeviceID,"
             "@{n='Date';e={if($_.DriverDate){$_.DriverDate.ToString('yyyy-MM-dd')}else{''}}}")
DISK_PS = r"""
Get-PhysicalDisk -EA SilentlyContinue | ForEach-Object { $r = $_ | Get-StorageReliabilityCounter -EA SilentlyContinue
 [pscustomobject]@{Id=$_.DeviceId;Name=$_.FriendlyName;Media=[string]$_.MediaType;Bus=[string]$_.BusType;Size=$_.Size;
  Health=[string]$_.HealthStatus;Op=(@($_.OperationalStatus) -join ', ');Temp=$r.Temperature;TempMax=$r.TemperatureMax;
  Wear=$r.Wear;RErr=$r.ReadErrorsUncorrected;WErr=$r.WriteErrorsUncorrected;Hours=$r.PowerOnHours;Starts=$r.StartStopCycleCount} }
"""
HEALTH_TR = {"Healthy": "İyi", "Warning": "UYARI", "Unhealthy": "SORUNLU"}


def trim_enabled():
    rc, out = util.run(["fsutil", "behavior", "query", "DisableDeleteNotify"])
    m = re.search(r"NTFS DisableDeleteNotify\s*=\s*(\d)", out)
    return None if not m else m.group(1) == "0"


HW_PS = r"""
$m=@(Get-CimInstance Win32_PhysicalMemory -EA SilentlyContinue | Select-Object Manufacturer,PartNumber,Capacity,ConfiguredClockSpeed,Speed,DeviceLocator)
$d=@(Get-PhysicalDisk -EA SilentlyContinue | Select-Object FriendlyName,@{n='Media';e={[string]$_.MediaType}},@{n='Bus';e={[string]$_.BusType}},Size,@{n='Health';e={[string]$_.HealthStatus}})
[pscustomobject]@{Mem=$m;Disk=$d}
"""


def _old_cut():
    return (datetime.date.today() - datetime.timedelta(days=3 * 365)).isoformat()


class HardwarePage(ListDetailPage):
    key = "hardware"
    title = "Donanım"
    glyph = I.chip
    list_title = "Donanım ve sürücüler"
    empty_glyph = I.chip

    @classmethod
    def search_index(cls):
        return [("Sistem özeti (RAM, disk, anakart)", "summary"), ("Sürücü yedeği al", "backup")]

    def get_chips(self):
        return [("Tümü", None), ("Ekran ve disk", lambda i: i.data.get("kind") in ("display", "disk")),
                ("Sorunlu", lambda i: i.data.get("kind") == "problem"),
                ("Sürücüler", lambda i: i.data.get("kind") == "driver"),
                ("Eski (3+ yıl)", lambda i: i.data.get("kind") == "driver" and (i.data.get("Date") or "9") < _old_cut()),
                ("İmzasız", lambda i: i.data.get("kind") == "driver" and not i.data.get("IsSigned"))]

    @classmethod
    def prefetch(cls):
        return [("hw.disk", lambda: util.ps_json(DISK_PS, timeout=60)),
                ("hw.prob", lambda: util.ps_json(PROBLEM_PS, timeout=60)),
                ("hw.drv", lambda: util.ps_json(DRIVER_PS, timeout=120))]

    def load(self):
        q = dict(self.prefetch())
        disks, probs, drvs, trim, dsps = util.par(lambda: util.take("hw.disk", q["hw.disk"]),
                                                  lambda: util.take("hw.prob", q["hw.prob"]),
                                                  lambda: util.take("hw.drv", q["hw.drv"]), trim_enabled, displays.displays)
        items = [Item("summary", "Sistem özeti", "İşlemci, bellek modülleri, diskler, anakart", badge="Özet",
                      badge_kind="info", data={"kind": "summary"}),
                 Item("backup", "Sürücü yedeği al", "Üçüncü taraf sürücüleri bir klasöre kopyalar", data={"kind": "backup"})]
        for n, dsp in enumerate(dsps or []):
            low = dsp["hz"] < dsp["max_hz"]
            items.append(Item("display:" + dsp["name"], f"Ekran {n + 1}: {dsp['width']}×{dsp['height']}",
                              f"{dsp['adapter']}" + (" · ana ekran" if dsp["primary"] else ""),
                              badge=f"{dsp['hz']} Hz" + (f" / {dsp['max_hz']}" if low else ""), badge_kind="warn" if low else "ok",
                              data={"kind": "display", **dsp}))
        for dk in disks or []:
            h = dk.get("Health") or ""
            items.append(Item("disk:" + str(dk.get("Id")), dk.get("Name") or "Disk",
                              f"{dk.get('Media')} · {dk.get('Bus')} · {util.fmt_bytes(dk.get('Size') or 0)}",
                              badge=HEALTH_TR.get(h, h or "?"), badge_kind="ok" if h == "Healthy" else "bad",
                              data={"kind": "disk", **dk, "trim": trim}))
        for p in probs or []:
            code = p.get("Code") or 0
            if code == 45 or (code == 0 and p.get("Status") == "Unknown"):
                continue  # takılı olmayan eski cihaz kayıtları
            cls = CLASS_TR.get(p.get("Class") or "", p.get("Class") or "Cihaz")
            items.append(Item("pnp:" + (p.get("InstanceId") or ""), p.get("FriendlyName") or "Adsız cihaz",
                              f"{cls} · Kod {code}", badge="Sorunlu", badge_kind="warn" if code == 22 else "bad",
                              data={"kind": "problem", **p, "code": code}))
        for dv in drvs or []:
            cls = dv.get("DeviceClass") or ""
            items.append(Item("drv:" + (dv.get("DeviceID") or dv.get("DeviceName")), dv["DeviceName"],
                              f"{dv.get('DriverProviderName')} · {dv.get('DriverVersion')} · {dv.get('Date') or '?'}",
                              data={"kind": "driver", **dv, "cls": CLASS_TR.get(cls.title(), cls)},
                              search=cls + " " + (dv.get("InfName") or "")))
        return items

    def show_overview(self):
        d = self.dp
        d.clear()
        probs = [i for i in self.items if i.data.get("kind") == "problem"]
        drivers = sum(1 for i in self.items if i.data.get("kind") == "driver")
        d.h1("Donanım ve sürücüler", f"{drivers} sürücü, {len(probs)} sorunlu cihaz." if self.items else None)
        if probs:
            d.note(f"{len(probs)} cihaz düzgün çalışmıyor. 'Sorunlu' etiketine tıkla.", "warn")
        elif self.items:
            d.note("Tüm cihazlar düzgün çalışıyor.", "ok")
        d.p("Sürücüleri üreticinin sitesinden (NVIDIA, AMD, Intel, anakart üreticisi) ya da Windows Update'in "
            "'İsteğe bağlı güncellemeler' bölümünden almak en güvenlisidir.")
        d.buttons([("Aygıt Yöneticisi", lambda: util.open_target("devmgmt.msc")),
                   ("İsteğe bağlı güncellemeler", lambda: util.open_target("ms-settings:windowsupdate-optionalupdates"))])

    def show_detail(self, it, d, tok):
        k = it.data["kind"]
        if k == "display":
            x = it.data
            d.h1(it.title, x["adapter"])
            low = x["hz"] < x["max_hz"]
            d.badges([(f"Şu an {x['hz']} Hz", "warn" if low else "ok"), (f"En yüksek {x['max_hz']} Hz", "info")])
            if low:
                d.note(f"Bu ekran {x['max_hz']} Hz destekliyor ama {x['hz']} Hz'de çalışıyor. Yüksek yenileme hızı "
                       "oyunlarda ve günlük kullanımda gözle görülür akıcılık sağlar. Sık rastlanan bir ayar hatasıdır.", "warn")
            else:
                d.note("Ekran desteklediği en yüksek yenileme hızında çalışıyor.", "ok")
            d.p("Desteklenen hızlar (bu çözünürlükte): " + ", ".join(f"{r} Hz" for r in x["rates"]), size=9)
            d.buttons([(f"{r} Hz", lambda r=r: self.set_rate(it, r), "primary" if r == x["max_hz"] and low else "secondary")
                       for r in x["rates"][-5:] if r != x["hz"]] or [("Ekran ayarları", lambda: util.open_target("ms-settings:display"))])
            d.p("Kablo ve bağlantı noktası da sınır koyar: yüksek hız için DisplayPort ya da HDMI 2.0+ kablo kullan ve "
                "kabloyu ekran kartına (anakarta değil) tak.", size=9)
            return
        if k == "disk":
            x = it.data
            d.h1(it.title, it.sub)
            h = x.get("Health") or ""
            d.badges([(f"Sağlık: {HEALTH_TR.get(h, h or '?')}", "ok" if h == "Healthy" else "bad"), (x.get("Op") or "", "mut")])
            rows = []
            if x.get("Temp"):
                rows.append(("Sıcaklık", f"{x['Temp']} °C" + (f" (en fazla {x['TempMax']} °C)" if x.get("TempMax") else "")))
            if x.get("Wear") is not None:
                rows.append(("Aşınma", f"%{x['Wear']}  (SSD'nin kullanılmış ömrü)"))
            if x.get("Hours") is not None:
                rows.append(("Çalışma süresi", f"{x['Hours']:,} saat".replace(",", ".")))
            if x.get("RErr") is not None:
                rows.append(("Düzeltilemeyen okuma hatası", x["RErr"]))
            if x.get("WErr") is not None:
                rows.append(("Düzeltilemeyen yazma hatası", x["WErr"]))
            if x.get("Media") == "SSD":
                rows.append(("TRIM", {True: "Açık", False: "KAPALI", None: "Okunamadı"}[x.get("trim")]))
            d.kv(rows or [("Bilgi", "Bu disk sağlık sayaçlarını paylaşmıyor ya da yönetici izni gerekiyor.")], key_w=200)
            if (x.get("Wear") or 0) >= 80:
                d.note("SSD ömrünün büyük kısmını kullanmış. Önemli dosyalarını yedekle ve değiştirmeyi planla.", "bad")
            if (x.get("RErr") or 0) or (x.get("WErr") or 0):
                d.note("Düzeltilemeyen hata kaydı var. Disk arızalanıyor olabilir; hemen yedek al.", "bad")
            if x.get("Temp") and x["Temp"] >= 70:
                d.note("Disk sıcak çalışıyor. Hava akışını ve (NVMe ise) soğutucuyu kontrol et.", "warn")
            specs = []
            if x.get("Media") == "SSD" and x.get("trim") is False:
                specs.append(("TRIM'i aç", self.enable_trim, "primary"))
            if x.get("Media") == "SSD":
                specs.append(("Şimdi TRIM çalıştır (C:)", self.retrim))
            if specs:
                d.buttons(specs)
            return
        if k == "summary":
            d.h1("Sistem özeti")
            d.p("Bilgiler toplanıyor…", size=9)

            def done(hw):
                if not self.alive(tok):
                    return
                d.clear()
                d.h1("Sistem özeti", sysinfo.os_name())
                d.kv([("İşlemci", sysinfo.cpu_name()), ("Ekran kartı", "\n".join(sysinfo.gpus()) or "—"),
                      ("Anakart", sysinfo.board()), ("BIOS", sysinfo.bios()), ("Model", sysinfo.system_model() or "—")], key_w=110)
                mem = hw.get("Mem") or []
                if mem:
                    d.h2(f"Bellek modülleri ({len(mem)})")
                    d.kv([(m.get("DeviceLocator") or f"Modül {n + 1}",
                           f"{util.fmt_bytes(m.get('Capacity') or 0)} · {m.get('ConfiguredClockSpeed') or m.get('Speed') or '?'} MT/s · "
                           f"{(m.get('Manufacturer') or '').strip()} {(m.get('PartNumber') or '').strip()}")
                          for n, m in enumerate(mem)], key_w=110)
                    sp = [m.get("ConfiguredClockSpeed") for m in mem if m.get("ConfiguredClockSpeed")]
                    rated = [m.get("Speed") for m in mem if m.get("Speed")]
                    if sp and rated and max(rated) - min(sp) >= 400:
                        d.note(f"Bellekler {min(sp)} MT/s'de çalışıyor ama {max(rated)} MT/s destekliyor. BIOS'ta XMP/EXPO "
                               "profilini açarak performans kazanabilirsin.", "warn")
                disks = hw.get("Disk") or []
                if disks:
                    d.h2("Diskler")
                    health = {"Healthy": "İyi", "Warning": "UYARI", "Unhealthy": "SORUNLU"}
                    d.kv([(x.get("FriendlyName") or "Disk",
                           f"{util.fmt_bytes(x.get('Size') or 0)} · {x.get('Media')} · {x.get('Bus')} · Sağlık: "
                           + health.get(x.get("Health"), x.get("Health") or "?")) for x in disks], key_w=180)
            self.app.bg(lambda: (util.ps_json(HW_PS, timeout=60) or [{}])[0], done)
        elif k == "backup":
            d.h1("Sürücü yedeği al")
            d.p("Windows ile gelmeyen (üçüncü taraf) tüm sürücüleri bir klasöre kopyalar. Windows'u yeniden kurduktan "
                "sonra Aygıt Yöneticisi'nden bu klasörü göstererek sürücüleri geri yükleyebilirsin.")
            dest = os.path.join(os.path.expanduser("~"), "Documents", "NOVA Sürücü Yedeği")
            d.kv([("Hedef klasör", dest)], key_w=110)
            holder = {}

            def run():
                os.makedirs(dest, exist_ok=True)
                box = holder.get("box") or d.output(240)
                holder["box"] = box
                self.app.log("Sürücü yedeği alınıyor…")
                self.app.job("Sürücü yedeği",
                             lambda job: util.stream(["dism.exe", "/Online", "/Export-Driver", f"/Destination:{dest}"],
                                                     box.write, job.stop, on_pct=job.progress),
                             lambda rc: (self.app.log("Sürücü yedeği alındı." if rc == 0 else f"DISM hata kodu {rc}.",
                                                      "ok" if rc == 0 else "bad"),
                                         rc == 0 and store.history.add("Sürücü yedeği alındı", dest)), cancellable=True)
            d.buttons([("Yedeği başlat", run, "primary"),
                       ("Klasörü aç", lambda: util.open_in_explorer(dest) if os.path.isdir(dest) else None)])
        elif k == "problem":
            x = it.data
            code = x["code"]
            d.h1(it.title, CLASS_TR.get(x.get("Class") or "", x.get("Class") or ""))
            d.badges([(f"Hata kodu {code}", "bad"), (x.get("Status") or "", "mut")])
            d.p(CM_CODES.get(code, "Windows bu cihazla ilgili bir sorun bildiriyor."))
            d.kv([("Cihaz kimliği", x.get("InstanceId") or "—")], key_w=110)
            specs = [("Cihazı etkinleştir", lambda: self.enable(it), "primary")] if code == 22 else []
            specs += [("Cihazları yeniden tara", self.rescan), ("Aygıt Yöneticisi", lambda: util.open_target("devmgmt.msc"))]
            d.buttons(specs)
        elif k == "driver":
            x = it.data
            d.h1(it.title, x.get("cls"))
            old = (x.get("Date") or "9") < _old_cut()
            b = [("İmzalı" if x.get("IsSigned") else "İmzasız", "ok" if x.get("IsSigned") else "warn")]
            if old:
                b.append(("3 yıldan eski", "warn"))
            d.badges(b)
            d.kv([("Sağlayıcı", x.get("DriverProviderName")), ("Sürüm", x.get("DriverVersion")), ("Tarih", x.get("Date") or "—"),
                  ("INF dosyası", x.get("InfName") or "—"), ("Cihaz kimliği", x.get("DeviceID") or "—")], key_w=110)
            if old:
                d.p("Eski tarih her zaman sorun değildir; Microsoft'un genel sürücüleri yıllarca güncellenmez. Ekran kartı "
                    "ve ağ sürücüleri için üreticinin güncel sürümünü kullanmak iyi olur.")
            d.buttons([("İsteğe bağlı güncellemeler", lambda: util.open_target("ms-settings:windowsupdate-optionalupdates")),
                       ("Aygıt Yöneticisi", lambda: util.open_target("devmgmt.msc"))])

    def set_rate(self, it, hz):
        x = it.data
        prev = x["hz"]
        if displays.set_rate(x["name"], hz):
            store.history.add(f"Ekran yenileme hızı: {prev} → {hz} Hz", x["adapter"],
                              {"kind": "display", "device": x["name"], "hz": prev})
            self.app.log(f"Ekran {hz} Hz'e ayarlandı.", "ok")
        else:
            self.app.log("Yenileme hızı değiştirilemedi.", "bad")
        self.reload(quiet=True)

    def enable_trim(self):
        rc, out = util.run(["fsutil", "behavior", "set", "DisableDeleteNotify", "0"])
        if rc == 0:
            store.history.add("SSD TRIM açıldı", "", {"kind": "cmd", "cmds": ["fsutil behavior set DisableDeleteNotify 1"]})
        self.app.log("TRIM açıldı." if rc == 0 else f"TRIM açılamadı: {out[:120]}", "ok" if rc == 0 else "bad")
        self.reload(quiet=True)

    def retrim(self):
        self.app.job("SSD TRIM", lambda job: util.ps("Optimize-Volume -DriveLetter C -ReTrim", timeout=900),
                     lambda r: self.app.log("TRIM tamamlandı." if r[0] == 0 else f"TRIM başarısız: {r[1][:120]}",
                                            "ok" if r[0] == 0 else "bad"))

    def enable(self, it):
        iid = it.data.get("InstanceId")
        if not confirm(self.app, "Cihazı etkinleştir", f"'{it.title}' etkinleştirilsin mi?", "Etkinleştir"):
            return
        self.app.bg(lambda: util.ps(f"Enable-PnpDevice -InstanceId '{iid}' -Confirm:$false"),
                    lambda r: (self.app.log("Cihaz etkinleştirildi." if r[0] == 0 else f"Etkinleştirilemedi: {r[1][:160]}",
                                            "ok" if r[0] == 0 else "bad"), self.reload(quiet=True)))

    def rescan(self):
        self.app.log("Cihazlar yeniden taranıyor…")
        self.app.bg(lambda: util.run(["pnputil", "/scan-devices"], timeout=120),
                    lambda r: (self.app.log("Tarama bitti." if r[0] == 0 else "Tarama başarısız.", "ok" if r[0] == 0 else "bad"),
                               self.reload(quiet=True)))
