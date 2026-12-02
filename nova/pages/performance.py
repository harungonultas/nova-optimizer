"""İsteğe bağlı performans ölçümü ve karşılaştırma."""
import os
import time
from dataclasses import asdict, dataclass
from collections import defaultdict
from statistics import mean

import psutil

from .. import store, support_report, util
from ..theme import I
from ..widgets import DetailPane
from .base import Page


@dataclass(frozen=True)
class Snapshot:
    cpu: float
    memory: float
    available: int
    disk_total: int
    disk_free: int
    top_cpu: tuple
    top_memory: tuple
    duration: int = 3
    peak_cpu: float = 0.0
    busy_samples: int = 0
    samples: int = 1
    disk_mbps: float | None = None
    cpu_series: tuple = ()
    captured: str = ""


def _process_sample():
    rows = {}
    for proc in psutil.process_iter(["name", "create_time", "cpu_times", "memory_info"]):
        info = proc.info
        if not proc.pid or info["create_time"] is None:
            continue
        cpu = info["cpu_times"]
        memory = info["memory_info"]
        rows[(proc.pid, info["create_time"])] = (
            info["name"] or str(proc.pid),
            cpu.user + cpu.system if cpu else None,
            memory.rss if memory else 0,
        )
    return rows


def _measure_interval(before, after, cpu_groups):
    for identity, (name, cpu_time, _) in after.items():
        previous = before.get(identity)
        if previous and previous[1] is not None and cpu_time is not None:
            cpu_groups[name.casefold()] += max(0, cpu_time - previous[1])


def measure_performance(duration=3, job=None):
    step = 3
    cpu_groups = defaultdict(float)
    names = {}
    readings = []
    before = _process_sample()
    disk_start = psutil.disk_io_counters()
    start = time.monotonic()
    for index in range(duration // step):
        if job and job.cancelled():
            return None
        readings.append(psutil.cpu_percent(interval=step))
        if job and job.cancelled():
            return None
        after = _process_sample()
        _measure_interval(before, after, cpu_groups)
        names.update((name.casefold(), name) for name, _, _ in after.values())
        before = after
        if job:
            job.progress((index + 1) * step / duration, "Performans ölçülüyor")
    elapsed = max(time.monotonic() - start, 0.1)
    disk_end = psutil.disk_io_counters()
    disk_rate = None
    if disk_start and disk_end:
        transferred = disk_end.read_bytes - disk_start.read_bytes + disk_end.write_bytes - disk_start.write_bytes
        disk_rate = max(0, transferred) / elapsed / 1024**2

    capacity = elapsed * (psutil.cpu_count() or 1)
    ranked_cpu = [(names[key], min(100.0, seconds * 100 / capacity))
                  for key, seconds in cpu_groups.items() if seconds * 100 / capacity >= 0.1]
    memory_groups = defaultdict(int)
    for name, _, rss in before.values():
        memory_groups[name.casefold()] += rss
    ranked_memory = [(names[key], rss) for key, rss in memory_groups.items() if rss]
    top_cpu = tuple(sorted(ranked_cpu, key=lambda row: row[1], reverse=True)[:5])
    top_memory = tuple(sorted(ranked_memory, key=lambda row: row[1], reverse=True)[:5])
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
    return Snapshot(mean(readings), memory.percent, memory.available, disk.total, disk.free, top_cpu, top_memory,
                    duration, max(readings), sum(value >= 80 for value in readings), len(readings), disk_rate, tuple(readings),
                    time.strftime("%d.%m.%Y %H:%M"))


class PerformancePage(Page):
    key = "performance"
    title = "Performans Kontrolü"
    glyph = I.dash

    def __init__(self, master, app):
        super().__init__(master, app)
        self.detail = DetailPane(self, app)
        self.detail.pack(fill="both", expand=True)
        self.baselines = {}
        for duration in (3, 30):
            raw = store.config.get(f"baseline_{duration}")
            if isinstance(raw, dict):
                try:
                    snapshot = Snapshot(**raw)
                    if snapshot.duration == duration and isinstance(snapshot.cpu, (int, float)):
                        self.baselines[duration] = snapshot
                except TypeError:
                    pass
        self.current = None
        self.busy = False
        self.error = ""
        self._render()

    def _measure(self, duration=3):
        if self.busy:
            return
        self.busy = True
        self.error = ""
        self._render()
        job = self.app.jobs.start("Performans ölçümü", True)
        self.app.bg(lambda: measure_performance(duration, job),
                    lambda result: (job.finish(), self._measured(result)),
                    lambda exc: (job.finish(), self._failed(exc)))

    def _measured(self, result):
        self.busy = False
        if result is not None:
            self.current = result
            try:
                store.config.set("latest_performance", support_report.measurement_summary(result))
            except OSError as exc:
                self.error = f"Son ölçüm diske yazılamadı: {exc}"
            if result.duration not in self.baselines:
                self._save_baseline(result)
        self._render()

    def _failed(self, exc):
        self.busy = False
        self.error = f"Ölçüm alınamadı: {exc}"
        self._render()

    def _reset_baseline(self):
        self._save_baseline(self.current)
        self._render()

    def _save_baseline(self, result):
        self.baselines[result.duration] = result
        try:
            store.config.set(f"baseline_{result.duration}", asdict(result))
        except OSError as exc:
            self.error = f"Başlangıç ölçümü diske yazılamadı: {exc}"

    def _render(self):
        d = self.detail
        d.clear()
        d.h1(self.title, "Yavaşlık yaşarken ölç. Bir adım uyguladıktan sonra aynı uygulamalar açıkken tekrar ölç.")
        base = self.baselines.get(self.current.duration) if self.current else None
        controls = d.buttons([("Hızlı ölçüm · 3 sn", self._measure, "primary"),
                              ("Ayrıntılı ölçüm · 30 sn", lambda: self._measure(30))])
        if self.current and base is not self.current:
            controls += d.buttons([("Son ölçümü başlangıç yap", self._reset_baseline)], top=8)
        if self.busy:
            for control in controls:
                control.configure(state="disabled")
            d.p("İşlemci, bellek ve disk alanı ölçülüyor…")
        if self.error:
            d.note(self.error, "warn")
        if not self.current:
            for duration, snapshot in self.baselines.items():
                d.p(f"Kayıtlı başlangıç · {duration} sn · {snapshot.captured}")
            d.buttons([("Bilgisayar geç açılıyor", lambda: self.app.show("diag", "boot"))])
            return

        now = self.current
        d.kv([("İşlemci ortalaması", f"%{now.cpu:.1f} · {now.duration} sn"),
              ("Bellek kullanımı", f"%{now.memory:.1f} · {util.fmt_bytes(now.available)} kullanılabilir"),
              ("Sistem diskinde boş alan", f"{util.fmt_bytes(now.disk_free)} / {util.fmt_bytes(now.disk_total)}")])
        if now.samples > 1:
            d.kv([("En yüksek CPU örneği", f"%{now.peak_cpu:.1f}"),
                  ("CPU %80 ve üzeri", f"{now.busy_samples} / {now.samples} örnek")])
        if now.disk_mbps is not None:
            d.kv([("Disk etkinliği", f"{now.disk_mbps:.1f} MB/sn okuma + yazma")])
        if base is not now:
            disk_diff = now.disk_free - base.disk_free
            d.h2(f"Başlangıç ölçümüne göre · {base.captured}")
            d.kv([("İşlemci değişimi", f"{now.cpu - base.cpu:+.1f} yüzde puan"),
                  ("Bellek değişimi", f"{now.memory - base.memory:+.1f} yüzde puan"),
                  ("Boş disk alanı değişimi", f"{'−' if disk_diff < 0 else '+'}{util.fmt_bytes(abs(disk_diff))}")])
        d.h2("Önerilen adımlar")
        findings = []
        if now.cpu >= 80 or (now.samples > 1 and now.busy_samples >= now.samples / 2):
            name = now.top_cpu[0][0] if now.top_cpu else "Görev Yöneticisi"
            findings.append(f"İşlemci yükü yüksek. İlk kontrol: {name}.")
        elif now.samples > 1 and now.busy_samples:
            findings.append("İşlemci yükü kısa aralıklarla yükseldi. Yavaşlık sırasında tekrar ölç.")
        if now.memory >= 85:
            name = now.top_memory[0][0] if now.top_memory else "Görev Yöneticisi"
            findings.append(f"Bellek kullanımı yüksek. İlk kontrol: {name}.")
        if now.disk_free < 10 * 1024**3 or now.disk_free < now.disk_total * 0.1:
            findings.append(f"Sistem diskinde {util.fmt_bytes(now.disk_free)} boş. Temizlik taraması yap veya kullanmadığın bir programı kaldır.")
            d.buttons([("Temizliği aç", lambda: self.app.show("clean")),
                       ("Kurulu uygulamalar", lambda: self.app.show("apps"))], top=8)
        if findings:
            for finding in findings:
                d.note(finding, "warn")
        else:
            d.p("Bu ölçümde belirgin işlemci, bellek veya disk alanı baskısı görülmedi.")
        if now.duration == 3:
            d.p("Yavaşlık aralıklıysa 30 saniyelik ayrıntılı ölçümü kullan.")
        d.buttons([("Başlangıç programları", lambda: self.app.show("startup")),
                   ("Windows’u Sadeleştir", lambda: self.app.show("simplify"))], top=8)
        d.buttons([("Görev Yöneticisi", lambda: util.open_target("taskmgr.exe")),
                   ("Açılış süreleri", lambda: self.app.show("diag", "boot"))], top=8)
        d.buttons([("Oyun Modu ayarları", lambda: self.app.show("game"))], top=8)
        d.h2("En çok işlemci kullanan uygulamalar")
        if now.top_cpu:
            d.kv([(name, f"%{value:.1f}") for name, value in now.top_cpu], key_w=200)
        else:
            d.p("Ölçümde listelenecek işlemci etkinliği görülmedi.")
        if now.top_memory:
            d.p("Aynı adlı işlemler birlikte gösterilir. Bellek değerleri ölçüm sonundaki değerlerdir.")
            d.h2("En çok bellek kullanan uygulamalar")
            d.kv([(name, util.fmt_bytes(value)) for name, value in now.top_memory], key_w=200)
