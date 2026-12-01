"""Görev yöneticisi: bellek/CPU'ya göre süreçler, sonlandırma, öncelik, dosya konumu."""
import os
import time

import psutil

from .. import perapp, util
from ..theme import I
from ..widgets import Item, confirm
from .base import ListDetailPage

PROTECTED = {"system", "system idle process", "registry", "smss.exe", "csrss.exe", "wininit.exe", "services.exe",
             "lsass.exe", "winlogon.exe", "svchost.exe", "dwm.exe", "fontdrvhost.exe", "memory compression",
             "secure system", "lsaiso.exe", "sihost.exe", "ctfmon.exe", "msmpeng.exe"}
PRIOS = [("Düşük", psutil.IDLE_PRIORITY_CLASS), ("Normalin altı", psutil.BELOW_NORMAL_PRIORITY_CLASS),
         ("Normal", psutil.NORMAL_PRIORITY_CLASS), ("Normalin üstü", psutil.ABOVE_NORMAL_PRIORITY_CLASS),
         ("Yüksek", psutil.HIGH_PRIORITY_CLASS)]
PRIO_NAME = {v: k for k, v in PRIOS}
PRIO_NAME[psutil.REALTIME_PRIORITY_CLASS] = "Gerçek zamanlı"


class TasksPage(ListDetailPage):
    key = "tasks"
    title = "Görevler"
    glyph = I.tasks
    list_title = "Çalışan programlar"
    empty_glyph = I.tasks
    empty_text = "Bir program seç. Liste bellek kullanımına göre sıralıdır; aynı adlı süreçler birleştirilir."

    def get_chips(self):
        return [("Uygulamalar", lambda i: not i.data["system"]), ("Tümü", None),
                ("Çok bellek", lambda i: i.data["mem"] > 500 * 1048576)]

    def load(self):
        procs = list(psutil.process_iter(["pid", "name", "memory_info", "username", "exe"]))
        for p in procs:
            try:
                p.cpu_percent(None)
            except Exception:
                pass
        time.sleep(0.6)
        groups = {}
        ncpu = psutil.cpu_count() or 1
        me = os.getpid()
        for p in procs:
            try:
                info = p.info
                name = info["name"] or "?"
                if p.pid in (0, me):
                    continue
                mem = info["memory_info"].rss if info["memory_info"] else 0
                cpu = p.cpu_percent(None) / ncpu
            except Exception:
                continue
            g = groups.setdefault(name.lower(), {"name": name, "pids": [], "mem": 0, "cpu": 0.0, "exe": info.get("exe"),
                                                 "user": info.get("username") or ""})
            g["pids"].append(p.pid)
            g["mem"] += mem
            g["cpu"] += cpu
            if not g["exe"] and info.get("exe"):
                g["exe"] = info["exe"]
        items = []
        for k, g in groups.items():
            system = k in PROTECTED or not g["user"] or g["user"].upper().startswith(("NT AUTHORITY", "NT YETKİLİ"))
            n = len(g["pids"])
            sub = f"{util.fmt_bytes(g['mem'])} · CPU %{g['cpu']:.0f}".replace(".", ",") + (f" · {n} süreç" if n > 1 else "")
            items.append(Item(k, g["name"], sub, badge=util.fmt_bytes(g["mem"]),
                              badge_kind="warn" if g["mem"] > 1 << 30 else "mut",
                              data={**g, "system": system, "protected": k in PROTECTED}))
        items.sort(key=lambda i: -i.data["mem"])
        return items

    def show_overview(self):
        d = self.dp
        d.clear()
        vm = psutil.virtual_memory()
        d.h1("Çalışan programlar", f"Bellek: {util.fmt_bytes(vm.used)} / {util.fmt_bytes(vm.total)} (%{vm.percent:.0f})")
        d.p("Liste otomatik yenilenmez; güncel durum için sağ üstteki yenile simgesine bas. Windows'un çalışması için "
            "gerekli süreçler korunur ve sonlandırılamaz.")

    def show_detail(self, it, d, tok):
        x = it.data
        d.h1(it.title, x["exe"] or "")
        b = [(util.fmt_bytes(x["mem"]), "warn" if x["mem"] > 1 << 30 else "mut"), (f"CPU %{x['cpu']:.0f}", "info")]
        if x["protected"]:
            b.append(("Sistem süreci (korunuyor)", "bad"))
        d.badges(b)
        prio = "—"
        try:
            prio = PRIO_NAME.get(psutil.Process(x["pids"][0]).nice(), "—")
        except Exception:
            pass
        d.kv([("Süreç sayısı", len(x["pids"])), ("Kimlikler", ", ".join(map(str, x["pids"][:12])) + (" …" if len(x["pids"]) > 12 else "")),
              ("Kullanıcı", x["user"] or "Sistem"), ("Öncelik", prio)], key_w=110)
        specs = []
        if not x["protected"]:
            specs.append(("Sonlandır" + (f" ({len(x['pids'])} süreç)" if len(x["pids"]) > 1 else ""), lambda: self.kill(it), "danger"))
        if x["exe"]:
            specs.append(("Dosya konumunu aç", lambda: util.open_in_explorer(x["exe"])))
        d.buttons(specs)
        if not x["protected"]:
            d.h2("Öncelik")
            d.buttons([(name, lambda v=v: self.set_prio(it, v)) for name, v in PRIOS], top=8)
            d.p("Bu değişiklik program kapanana kadar geçerlidir.", size=9)
            d.h2("Kalıcı öncelik")
            cur = next((v for k, v in perapp.priorities().items() if k.lower() == it.key), None)
            d.p(f"Program her açıldığında bu öncelikle başlar. Şu an: {perapp.PRIO.get(cur, 'ayarlanmamış')}", size=9)
            specs = [(label, lambda c=c: self.set_perm(it, c), "primary" if c == cur else "secondary")
                     for c, label in perapp.PRIO.items()]
            if cur:
                specs.append(("Kaldır", lambda: self.set_perm(it, None)))
            d.buttons(specs, top=6)

    def kill(self, it):
        x = it.data
        if not confirm(self.app, "Sonlandır", f"'{it.title}' kapatılsın mı? Kaydedilmemiş veriler kaybolabilir.",
                       "Sonlandır", danger=True):
            return

        def work():
            procs = []
            for pid in x["pids"]:
                try:
                    p = psutil.Process(pid)
                    p.terminate()
                    procs.append(p)
                except Exception:
                    pass
            gone, alive = psutil.wait_procs(procs, timeout=3)
            for p in alive:
                try:
                    p.kill()
                except Exception:
                    pass
            return len(procs)

        def done(n):
            self.app.log(f"{it.title} sonlandırıldı." if n else "Sonlandırılamadı: yetki yok ya da program zaten kapalı.",
                         "ok" if n else "bad")
            self.lp.selected = None
            self.reload(quiet=True)
        self.app.bg(work, done)

    def set_perm(self, it, cls):
        try:
            perapp.set_priority(it.data["name"], cls)
        except OSError as e:
            self.app.log(f"Kaydedilemedi (yönetici izni gerekir): {e}", "bad")
            return
        self.app.log(f"{it.title}: kalıcı öncelik {perapp.PRIO.get(cls, 'kaldırıldı')}.", "ok")
        self.refresh_detail()

    def set_prio(self, it, val):
        n = 0
        for pid in it.data["pids"]:
            try:
                psutil.Process(pid).nice(val)
                n += 1
            except Exception:
                pass
        self.app.log(f"{it.title} önceliği değişti." if n else "Öncelik değiştirilemedi.", "ok" if n else "bad")
        self.refresh_detail()
