"""Tanılama: açılış süreleri (önce/sonra), çökme geçmişi, güvenilirlik, uyku sorunları, geri dönen ayarlar, sistem raporu."""
import datetime
from collections import Counter
from tkinter import filedialog

import psutil
import re

import customtkinter as ctk

from .. import VERSION, store, support_report, sysinfo, util
from ..theme import C, I, ui
from ..widgets import Item, mix
from .base import ListDetailPage

BOOT_PS = r"""
$ev=Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Diagnostics-Performance/Operational';Id=100} -MaxEvents 30 -EA SilentlyContinue
foreach($e in $ev){ $x=[xml]$e.ToXml(); $d=@{}; foreach($n in $x.Event.EventData.Data){ $d[$n.Name]=$n.'#text' }
 [pscustomobject]@{Time=$e.TimeCreated.ToString('yyyy-MM-dd HH:mm');Boot=[int]$d['BootTime'];Main=[int]$d['MainPathBootTime'];Post=[int]$d['BootPostBootTime']} }
"""
SLOW_PS = r"""
$ev=Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Diagnostics-Performance/Operational';Id=101,102,103} -MaxEvents 60 -EA SilentlyContinue
foreach($e in $ev){ $x=[xml]$e.ToXml(); $d=@{}; foreach($n in $x.Event.EventData.Data){ $d[$n.Name]=$n.'#text' }
 [pscustomobject]@{Id=$e.Id;Name=$d['FriendlyName'];File=$d['Name'];Total=[int]$d['TotalTime'];Deg=[int]$d['DegradationTime']} }
"""
CRASH_PS = r"""
$since=(Get-Date).AddDays(-60)
$s=Get-WinEvent -FilterHashtable @{LogName='System';Id=41,6008,1001;StartTime=$since} -EA SilentlyContinue |
 Where-Object { $_.Id -ne 1001 -or $_.ProviderName -like '*WER-SystemErrorReporting*' -or $_.ProviderName -eq 'BugCheck' }
$a=Get-WinEvent -FilterHashtable @{LogName='Application';Id=1000,1002;StartTime=$since} -EA SilentlyContinue
foreach($e in @($s)+@($a)){ if(-not $e){continue}
 $p0=''; try{$p0=[string]$e.Properties[0].Value}catch{}
 [pscustomobject]@{Time=$e.TimeCreated.ToString('yyyy-MM-dd HH:mm');Id=$e.Id;Log=$e.LogName;Prov=$e.ProviderName;P0=$p0} }
"""
REL_PS = ("Get-CimInstance -ClassName Win32_ReliabilityStabilityMetrics -EA SilentlyContinue | Select-Object -First 1 "
          "@{n='Index';e={[math]::Round($_.SystemStabilityIndex,1)}},@{n='Time';e={$_.TimeGenerated.ToString('yyyy-MM-dd')}}")

BUGCHECK = {
    0x0A: ("IRQL_NOT_LESS_OR_EQUAL", "Genelde hatalı bir sürücü. Son kurduğun sürücü veya programı düşün."),
    0x1A: ("MEMORY_MANAGEMENT", "Bellek (RAM) hatası olabilir. Onarım sayfasından bellek testi yap; XMP/EXPO açıksa kapatıp dene."),
    0x19: ("BAD_POOL_HEADER", "Bir sürücü belleği bozmuş. Antivirüs ve donanım sürücülerini güncelle."),
    0x3B: ("SYSTEM_SERVICE_EXCEPTION", "Çoğunlukla ekran kartı veya antivirüs sürücüsü."),
    0x50: ("PAGE_FAULT_IN_NONPAGED_AREA", "Bozuk sürücü, RAM veya disk. Bellek testi ve CHKDSK önerilir."),
    0x7E: ("SYSTEM_THREAD_EXCEPTION_NOT_HANDLED", "Bir sürücü beklenmedik hata verdi."),
    0x9F: ("DRIVER_POWER_STATE_FAILURE", "Uyku/uyanma sırasında bir sürücü yanıt vermedi. Yonga seti ve ağ sürücülerini güncelle."),
    0xD1: ("DRIVER_IRQL_NOT_LESS_OR_EQUAL", "Çoğunlukla ağ veya USB sürücüsü."),
    0xEF: ("CRITICAL_PROCESS_DIED", "Kritik bir Windows işlemi çöktü. SFC ve DISM onarımlarını çalıştır."),
    0x116: ("VIDEO_TDR_FAILURE", "Ekran kartı sürücüsü yanıt vermedi. Sürücüyü temiz kur; hız aşırtma varsa kaldır."),
    0x124: ("WHEA_UNCORRECTABLE_ERROR", "Donanım hatası: işlemci, RAM veya güç kaynağı. Hız aşırtma/undervolt varsa kaldır."),
    0x133: ("DPC_WATCHDOG_VIOLATION", "Bir sürücü işlemciyi fazla meşgul etti; çoğunlukla SSD/depolama sürücüsü veya yazılımı."),
    0x139: ("KERNEL_SECURITY_CHECK_FAILURE", "Uyumsuz sürücü veya bozuk sistem dosyası. SFC çalıştır."),
    0x1E: ("KMODE_EXCEPTION_NOT_HANDLED", "Bir çekirdek sürücüsü hata verdi."),
    0xC2: ("BAD_POOL_CALLER", "Bir sürücü belleği hatalı kullandı."),
    0x7F: ("UNEXPECTED_KERNEL_MODE_TRAP", "Çoğunlukla donanım (RAM, aşırı ısınma)."),
}
CRASH_KIND = {41: "Beklenmedik kapanma (güç kesildi / donma)", 6008: "Düzgün kapanmadı", 1001: "Mavi ekran",
              1000: "Uygulama çöktü", 1002: "Uygulama yanıt vermedi"}


def bugcheck_info(p0):
    m = re.match(r"\s*0x([0-9a-fA-F]+)", p0 or "")
    if not m:
        return None, p0
    code = int(m.group(1), 16)
    name, tip = BUGCHECK.get(code, (f"0x{code:X}", "Kodu internette aratarak nedenini bulabilirsin."))
    return f"0x{code:X} {name}", tip


class DiagnosticsPage(ListDetailPage):
    key = "diag"
    title = "Tanılama"
    glyph = ""
    empty_glyph = ""
    searchable = False

    @classmethod
    def search_index(cls):
        return [("Açılış süresi (önce/sonra)", "boot"), ("Çökme ve mavi ekran geçmişi", "crash"),
                ("Uykuyu engelleyenler", "sleep"), ("Sistem raporu dışa aktar", "report"),
                ("Geri dönen ayarlar", "drift")]

    def load(self):
        return [
            Item("boot", "Açılış süresi", "Son açılışlar ve NOVA öncesi/sonrası karşılaştırma", data={"kind": "boot"}),
            Item("crash", "Çökme ve mavi ekran geçmişi", "Son 60 gün", data={"kind": "crash"}),
            Item("reliability", "Güvenilirlik puanı", "Windows'un 1–10 kararlılık ölçümü", data={"kind": "rel"}),
            Item("sleep", "Uyku ve uyanma sorunları", "Uykuyu engelleyenler, bilgisayarı uyandıranlar", data={"kind": "sleep"}),
            Item("drift", "Geri dönen ayarlar", "Windows güncellemesinin geri aldığı NOVA ayarları", data={"kind": "drift"}),
            Item("report", "Sistem raporu dışa aktar", "Destek isterken paylaşmak için tek dosya", data={"kind": "report"}),
        ]

    def show_overview(self):
        d = self.dp
        d.clear()
        d.h1("Tanılama", "Bilgisayarın neden yavaş açıldığını, neden çöktüğünü ve NOVA'nın gerçekte ne kazandırdığını ölçer.")
        d.p("İncelemek istediğin konuyu listeden seç. Bazı Windows kayıtlarını okumak için yönetici izni gerekir.")

    def show_detail(self, it, d, tok):
        k = it.data["kind"]
        d.h1(it.title, it.sub)
        wait = d.p("Okunuyor…", C.mut, 9)
        loaders = {"boot": self._boot_data, "crash": lambda: util.ps_json(CRASH_PS, 90), "rel": lambda: util.ps_json(REL_PS, 90),
                   "sleep": self._sleep_data, "drift": self._drift_data, "report": lambda: None}
        render = {"boot": self._boot, "crash": self._crash, "rel": self._rel, "sleep": self._sleep, "drift": self._drift,
                  "report": self._report}

        def done(data):
            if not self.alive(tok):
                return
            wait.destroy()
            render[k](d, data)
        self.app.bg(loaders[k], done)

    # ------------------------------------------------------------------ açılış
    def _boot_data(self):
        return util.ps_json(BOOT_PS, 60), util.ps_json(SLOW_PS, 60)

    def _boot(self, d, data):
        d.buttons([("Başlangıç uygulamalarını yönet", lambda: self.app.show("startup"))])
        boots, slow = data
        if not boots:
            d.note("Açılış kaydı okunamadı. Yönetici izni gerekir ya da Windows bu günlüğü tutmuyor.", "warn")
            return
        first_change = next((e["time"][:16] for e in store.history.items), None)
        before = [b["Boot"] for b in boots if first_change and b["Time"] < first_change]
        after = [b["Boot"] for b in boots if not first_change or b["Time"] >= first_change]
        rows = []
        if before and after and first_change:
            bavg, aavg = sum(before) / len(before) / 1000, sum(after) / len(after) / 1000
            diff = bavg - aavg
            rows = [("NOVA öncesi ortalama", f"{bavg:.1f} sn ({len(before)} açılış)"),
                    ("NOVA sonrası ortalama", f"{aavg:.1f} sn ({len(after)} açılış)"),
                    ("Fark", f"{abs(diff):.1f} sn {'daha hızlı' if diff > 0 else 'daha yavaş'}")]
        last = boots[0]
        rows = [("Son açılış", f"{last['Boot'] / 1000:.1f} sn  ({last['Time']})"),
                ("Masaüstüne kadar", f"{last['Main'] / 1000:.1f} sn"),
                ("Masaüstünden sonra yerleşme", f"{last['Post'] / 1000:.1f} sn")] + rows
        d.kv(rows, key_w=200)
        if not first_change:
            d.p("Henüz NOVA ile değişiklik yapılmadı; ilk değişiklikten sonraki açılışlar karşılaştırmaya girer.", size=9)
        d.h2("Son açılışlar")
        mx = max(b["Boot"] for b in boots) or 1
        box = d.frame(6)
        for b in boots[:15]:
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x", pady=1)
            ctk.CTkLabel(row, text=b["Time"], font=ui(9), text_color=C.mut, width=130, anchor="w").pack(side="left")
            pb = ctk.CTkProgressBar(row, height=8, fg_color=C.track,
                                    progress_color=C.acc if (first_change and b["Time"] >= first_change) else C.info)
            pb.set(b["Boot"] / mx)
            pb.pack(side="left", fill="x", expand=True, padx=8)
            ctk.CTkLabel(row, text=f"{b['Boot'] / 1000:.1f} sn", font=ui(9), text_color=C.fg, width=60).pack(side="left")
        if first_change:
            d.p("Turuncu çubuklar NOVA ile yapılan ilk değişiklikten sonraki açılışlar.", size=9)
        if slow:
            d.h2("Açılışı yavaşlatanlar")
            kinds = {101: "Uygulama", 102: "Sürücü", 103: "Hizmet"}
            seen = {}
            for s in slow:
                key = s.get("Name") or s.get("File")
                if key and key not in seen:
                    seen[key] = s
            d.kv([(kinds.get(s["Id"], ""), f"{name}  ·  +{(s.get('Deg') or 0) / 1000:.1f} sn gecikme")
                  for name, s in list(seen.items())[:10]], key_w=90)

    # ------------------------------------------------------------------ çökmeler
    def _crash(self, d, events):
        if not events:
            d.note("Son 60 günde çökme veya beklenmedik kapanma kaydı yok.", "ok")
            return
        counts = {}
        for e in events:
            counts[e["Id"]] = counts.get(e["Id"], 0) + 1
        d.badges([(f"{CRASH_KIND[k]}: {v}", "bad" if k in (1001, 41) else "warn") for k, v in counts.items() if k in CRASH_KIND])
        bsod = [e for e in events if e["Id"] == 1001]
        if bsod:
            d.h2("Mavi ekranlar")
            codes = {}
            for e in bsod:
                name, tip = bugcheck_info(e["P0"])
                codes.setdefault(name, [tip, 0, e["Time"]])
                codes[name][1] += 1
            for name, (tip, n, t) in codes.items():
                d.note(f"{name}  ({n} kez, son: {t})\n{tip}", "bad")
        apps = {}
        for e in events:
            if e["Id"] in (1000, 1002) and e["P0"]:
                apps.setdefault(e["P0"], [0, e["Id"]])
                apps[e["P0"]][0] += 1
        if apps:
            d.h2("En çok çöken uygulamalar")
            d.kv([(a, f"{n} kez {'çöktü' if i == 1000 else 'yanıt vermedi'}")
                  for a, (n, i) in sorted(apps.items(), key=lambda x: -x[1][0])[:10]], key_w=200)
        d.h2("Zaman çizelgesi")
        d.kv([(e["Time"], CRASH_KIND.get(e["Id"], str(e["Id"])) + (f": {e['P0'][:60]}" if e["Id"] in (1000, 1002) else ""))
              for e in sorted(events, key=lambda e: e["Time"], reverse=True)[:20]], key_w=140)
        d.buttons([("Güvenilirlik İzleyicisi", lambda: util.spawn(util.run, "perfmon /rel")),
                   ("Olay Görüntüleyicisi", lambda: util.open_target("eventvwr.msc"))])

    def _rel(self, d, data):
        if not data:
            d.note("Güvenilirlik verisi yok. Windows bu ölçümü 'RacTask' görevinde tutar; kapalıysa veri olmaz.", "warn")
            return
        idx = data[0].get("Index") or 0
        col = "ok" if idx >= 8 else ("warn" if idx >= 5 else "bad")
        d.badges([(f"{idx} / 10", col), (data[0].get("Time") or "", "mut")])
        d.p("Windows her gün çökmeleri, başarısız güncellemeleri ve donanım hatalarını puanlar. 10 en kararlı durumdur. "
            "Ayrıntılı zaman çizelgesi için Güvenilirlik İzleyicisi'ni aç.")
        d.buttons([("Güvenilirlik İzleyicisi", lambda: util.spawn(util.run, "perfmon /rel"))])

    # ------------------------------------------------------------------ uyku
    def _sleep_data(self):
        out = {}
        for key, cmd in (("req", ["powercfg", "/requests"]), ("wake", ["powercfg", "/lastwake"]),
                         ("timers", ["powercfg", "/waketimers"]), ("devs", ["powercfg", "/devicequery", "wake_armed"])):
            rc, txt = util.run(cmd, 30)
            out[key] = txt
        return out

    def _sleep(self, d, o):
        d.h2("Şu an uykuyu engelleyenler")
        d.code(o["req"] or "—")
        d.h2("Bilgisayarı en son ne uyandırdı?")
        d.code(o["wake"] or "—")
        d.h2("Zamanlanmış uyandırmalar")
        d.code(o["timers"] or "—")
        d.h2("Bilgisayarı uyandırabilen cihazlar")
        d.code(o["devs"] or "—")
        d.p("Gece kendiliğinden uyanan bir bilgisayarda en sık sebep fare/ağ kartının uyandırma izni ve Windows Update "
            "bakım görevleridir. Aygıt Yöneticisi'nde cihazın Güç Yönetimi sekmesinden uyandırma iznini kapatabilirsin.")
        d.buttons([("Aygıt Yöneticisi", lambda: util.open_target("devmgmt.msc"))])

    # ------------------------------------------------------------------ geri dönen ayarlar
    def _drift_data(self):
        from .tweaks import drifted
        return drifted()

    def _drift(self, d, items):
        if not items:
            d.note("NOVA ile uyguladığın tüm ayarlar hâlâ yerinde.", "ok")
            return
        d.note(f"{len(items)} ayar geri dönmüş. Windows büyük güncellemelerde bazı ayarları varsayılana döndürür.", "warn")
        d.kv([(t.cat, t.title) for t in items], key_w=110)
        d.buttons([("İnce Ayarlar'da yeniden uygula", lambda: (self.app.show("tweaks"),
                                                             self.app.pages["tweaks"].lp.set_chip("Geri dönenler")), "primary")])

    # ------------------------------------------------------------------ rapor
    def _report(self, d, _):
        d.p("Donanım, son performans ölçümü ve hata özetini kaydetmeden önce inceleyebilirsin. "
            "Rapor yerel olarak hazırlanır. Dosya yolları, kullanıcı adları, komutlar ve ham günlükler eklenmez.")
        d.buttons([("Raporu önizle", self.make_report, "primary")])

    def make_report(self):
        d = self.dp
        tok = d.clear()
        d.h1("Tanılama raporu")
        d.p("Önizleme hazırlanıyor…")
        levels = Counter(level for _, level, _ in self.app.session_log)

        def work(job):
            from .hardware import PROBLEM_PS
            sections = [("Rapor", [("NOVA sürümü", VERSION),
                                   ("Hazırlanma tarihi", datetime.datetime.now().strftime("%d.%m.%Y %H:%M"))]),
                        ("Donanım ve Windows", [("İşletim sistemi", sysinfo.os_name()), ("İşlemci", sysinfo.cpu_name()),
                                               ("Bellek", util.fmt_bytes(psutil.virtual_memory().total)),
                                               ("Ekran kartı", ", ".join(sysinfo.gpus()) or "Okunamadı"),
                                               ("Anakart", sysinfo.board()), ("BIOS", sysinfo.bios())]),
                        ("Diskler", [(f"Birim {i}", f"{util.fmt_bytes(x['free'])} boş / {util.fmt_bytes(x['total'])}")
                                     for i, x in enumerate(sysinfo.disks(), 1)] or [("Durum", "Okunamadı")]),
                        ("Son performans ölçümü", support_report.measurement_rows(store.config.get("latest_performance"))),
                        ("Bu NOVA oturumu", [("Hata", levels["bad"]), ("Uyarı", levels["warn"])])]
            job.progress(.4, "Hata kayıtları")
            counts = Counter(e.get("Id") for e in util.ps_json(CRASH_PS, 90))
            sections.append(("Windows hataları · son 60 gün", [(name, counts[key]) for key, name in CRASH_KIND.items()
                                                               if counts[key]] or [("Durum", "Okunabilen kayıt yok")]))
            devices = Counter(p["Code"] for p in util.ps_json(PROBLEM_PS, 60) if isinstance(p.get("Code"), int))
            sections.append(("Sorunlu cihazlar", [(f"Hata kodu {code}", f"{n} cihaz") for code, n in sorted(devices.items())]
                             or [("Durum", "Okunabilen sorun kaydı yok")]))
            job.progress(.8, "Açılış süresi")
            boots = util.ps_json(BOOT_PS, 60)
            sections.append(("Son açılış", [("Süre", f"{boots[0]['Boot'] / 1000:.1f} sn")]
                             if boots else [("Durum", "Okunamadı")]))
            return sections

        def preview(sections):
            if not self.alive(tok):
                return
            d.clear()
            d.h1("Tanılama raporu önizlemesi")
            d.p("Aşağıdaki bilgiler seçtiğin konuma bir HTML dosyası olarak kaydedilir.")
            d.buttons([("Dosyaya kaydet…", lambda: self._save_report(sections), "primary")])
            for title, rows in sections:
                d.h2(title)
                d.kv([(k, str(v)) for k, v in rows], key_w=180)

        def failed(exc):
            self.app.log(f"Rapor hazırlanamadı: {exc}", "bad")
            if self.alive(tok):
                d.clear()
                self._report(d, None)
        job = self.app.jobs.start("Tanılama raporu", False)
        self.app.bg(lambda: work(job), lambda result: (job.finish(), preview(result)),
                    lambda exc: (job.finish(), failed(exc)))

    def _save_report(self, sections):
        path = filedialog.asksaveasfilename(parent=self.app, title="Tanılama raporunu kaydet",
                                            initialfile=f"NOVA-tanilama-{datetime.date.today():%Y%m%d}.html",
                                            defaultextension=".html", filetypes=[("HTML raporu", "*.html")])
        if path:
            try:
                support_report.save_html(path, sections)
            except OSError as exc:
                self.app.log(f"Rapor kaydedilemedi: {exc}", "bad")
                return
            self.app.log("Tanılama raporu seçtiğin dosyaya kaydedildi.", "ok")
