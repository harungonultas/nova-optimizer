"""Derin temizlik (önce tara, sonra sil) ve disk analizi (en büyük klasörler)."""
import ctypes
import glob
import os
import stat
import threading
from ctypes import wintypes

import customtkinter as ctk
import psutil

from .. import diskhistory, store, util
from ..theme import C, I, ui
from ..widgets import Item, confirm, mix
from .base import ListDetailPage

LOCAL = os.environ.get("LOCALAPPDATA", "")
WINDIR = os.environ.get("SystemRoot", r"C:\Windows")
SYSDRIVE = os.environ.get("SystemDrive", "C:") + "\\"


def _g(*patterns):
    out = []
    for p in patterns:
        out.extend(glob.glob(os.path.expandvars(p)))
    return out


TARGETS = [
    {"id": "user-temp", "title": "Kullanıcı geçici dosyaları", "paths": lambda: [os.environ.get("TEMP", "")],
     "desc": "Programların geçici olarak bıraktığı dosyalar. Kullanımda olanlar atlanır, silinmesi güvenlidir."},
    {"id": "win-temp", "title": "Windows geçici dosyaları", "paths": lambda: [os.path.join(WINDIR, "Temp")],
     "desc": "Windows ve kurulum programlarının geçici dosyaları."},
    {"id": "wu", "title": "Windows Update indirme önbelleği",
     "paths": lambda: [os.path.join(WINDIR, "SoftwareDistribution", "Download")],
     "desc": "Kurulmuş güncellemelerin indirme dosyaları. Gerekirse Windows yeniden indirir."},
    {"id": "do", "title": "Teslim İyileştirme önbelleği",
     "paths": lambda: [os.path.join(WINDIR, r"ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows\DeliveryOptimization\Cache")],
     "desc": "Güncellemeleri diğer bilgisayarlarla paylaşmak için tutulan önbellek.",
     "ps": "Delete-DeliveryOptimizationCache -Force"},
    {"id": "recycle", "title": "Geri Dönüşüm Kutusu", "paths": lambda: [], "recycle": True,
     "desc": "Geri Dönüşüm Kutusundaki tüm dosyalar kalıcı olarak silinir."},
    {"id": "thumbs", "title": "Küçük resim önbelleği",
     "paths": lambda: _g(LOCAL + r"\Microsoft\Windows\Explorer\thumbcache_*.db", LOCAL + r"\Microsoft\Windows\Explorer\iconcache_*.db"),
     "desc": "Gezgin'in resim önizlemeleri. Gerektikçe yeniden oluşturulur. Gezgin'in kullandıkları atlanır."},
    {"id": "wer", "title": "Windows hata raporları",
     "paths": lambda: [r"C:\ProgramData\Microsoft\Windows\WER\ReportArchive", r"C:\ProgramData\Microsoft\Windows\WER\ReportQueue",
                       LOCAL + r"\Microsoft\Windows\WER\ReportArchive"],
     "desc": "Çöken uygulamalar için oluşturulan ve gönderilmiş/gönderilecek raporlar."},
    {"id": "dumps", "title": "Çökme dökümleri",
     "paths": lambda: [LOCAL + r"\CrashDumps", os.path.join(WINDIR, "Minidump")] + _g(os.path.join(WINDIR, "MEMORY.DMP")),
     "desc": "Mavi ekran ve uygulama çökmesi dökümleri. Bir çökmeyi incelemiyorsan gereksizdir."},
    {"id": "shader", "title": "DirectX gölgelendirici önbelleği",
     "paths": lambda: [LOCAL + r"\D3DSCache", LOCAL + r"\NVIDIA\DXCache", LOCAL + r"\NVIDIA\GLCache",
                       LOCAL + r"\AMD\DxCache", LOCAL + r"\AMD\DxcCache"],
     "desc": "Oyunlar ilk açılışta bu önbelleği yeniden oluşturur. Grafik hatası veya takılma varsa temizlemek faydalı olabilir."},
    {"id": "chrome", "title": "Google Chrome önbelleği", "proc": "chrome.exe",
     "paths": lambda: _g(LOCAL + r"\Google\Chrome\User Data\*\Cache\Cache_Data", LOCAL + r"\Google\Chrome\User Data\*\Code Cache",
                         LOCAL + r"\Google\Chrome\User Data\*\GPUCache"),
     "desc": "Yalnızca önbellek silinir; şifreler, geçmiş ve oturumlar korunur. Chrome açıksa atlanır."},
    {"id": "edge", "title": "Microsoft Edge önbelleği", "proc": "msedge.exe",
     "paths": lambda: _g(LOCAL + r"\Microsoft\Edge\User Data\*\Cache\Cache_Data", LOCAL + r"\Microsoft\Edge\User Data\*\Code Cache",
                         LOCAL + r"\Microsoft\Edge\User Data\*\GPUCache"),
     "desc": "Yalnızca önbellek silinir; şifreler, geçmiş ve oturumlar korunur. Edge açıksa atlanır."},
    {"id": "firefox", "title": "Mozilla Firefox önbelleği", "proc": "firefox.exe",
     "paths": lambda: _g(LOCAL + r"\Mozilla\Firefox\Profiles\*\cache2"),
     "desc": "Yalnızca önbellek silinir. Firefox açıksa atlanır."},
    {"id": "winold", "title": "Önceki Windows kurulumu (Windows.old)", "paths": lambda: _g(SYSDRIVE + "Windows.old"),
     "special": "winold",
     "desc": "Büyük bir güncellemeden sonra kalan eski Windows. Silinirse önceki sürüme geri dönülemez. "
             "Sahiplik izinleri nedeniyle Windows'un Disk Temizleme aracıyla kaldırılır."},
    {"id": "winsxs", "title": "Bileşen deposu temizliği (WinSxS)", "paths": lambda: [], "special": "dism",
     "desc": "Yerini almış eski güncelleme bileşenlerini DISM ile kaldırır. Birkaç dakika sürebilir."},
]
BY_ID = {t["id"]: t for t in TARGETS}
DEFAULT_SEL = ["user-temp", "win-temp", "wu", "do", "recycle", "thumbs", "wer", "dumps", "shader"]


# ------------------------------------------------------------------ dosya işlemleri
class SHQUERYRBINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_longlong), ("i64NumItems", ctypes.c_longlong)]


def recycle_size():
    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(info)
    if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) == 0:
        return info.i64Size, info.i64NumItems
    return 0, 0


def empty_recycle():
    size, _ = recycle_size()
    rc = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x1 | 0x2 | 0x4)
    return size if rc in (0, -2147418113) else 0


def _reparse(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _plain_path(path):
    """Reject a reparse point anywhere in the path, including its parents."""
    current = os.path.abspath(path)
    info = os.lstat(current)
    candidate = info
    while True:
        if _reparse(candidate):
            raise OSError(f"Bağlantı veya yeniden ayrıştırma noktası: {current}")
        parent = os.path.dirname(current)
        if parent == current:
            return info
        current = parent
        candidate = os.lstat(current)


def _cancelled(stop):
    return stop is not None and stop.is_set()


def dir_size(path, stop=None, on_error=None):
    total = files = 0
    stack = [path]
    while stack and not _cancelled(stop):
        try:
            folder = stack.pop()
            _plain_path(folder)
            with os.scandir(folder) as entries:
                for entry in entries:
                    if _cancelled(stop):
                        return total, files
                    try:
                        info = entry.stat(follow_symlinks=False)
                        if _reparse(info):
                            continue
                        if stat.S_ISDIR(info.st_mode):
                            stack.append(entry.path)
                        elif stat.S_ISREG(info.st_mode):
                            total += info.st_size
                            files += 1
                    except OSError:
                        if on_error:
                            on_error()
        except OSError:
            if on_error:
                on_error()
    return total, files


def path_size(path):
    try:
        info = _plain_path(path)
    except OSError:
        return 0, 0
    if stat.S_ISREG(info.st_mode):
        return info.st_size, 1
    return dir_size(path)


def wipe(path, tick=None, stop=None):
    """Clean regular files and empty subdirectories without following links."""
    freed = skipped = 0
    target = os.path.abspath(path)
    if os.path.dirname(target) == target:
        return 0, 1
    stack = [(target, False)]
    while stack and not _cancelled(stop):
        current, visited = stack.pop()
        try:
            info = _plain_path(current)
            if stat.S_ISDIR(info.st_mode):
                if visited:
                    if current != target:
                        # A directory with a skipped entry is intentionally kept.
                        try:
                            os.rmdir(current)
                        except OSError:
                            pass
                    continue
                stack.append((current, True))
                with os.scandir(current) as entries:
                    for entry in entries:
                        if _cancelled(stop):
                            break
                        stack.append((entry.path, False))
            elif stat.S_ISREG(info.st_mode):
                if tick:
                    tick()
                if _cancelled(stop):
                    break
                os.unlink(current)
                freed += info.st_size
            else:
                skipped += 1
        except FileNotFoundError:
            continue
        except OSError:
            skipped += 1
    return freed, skipped


def proc_running(name):
    name = name.lower()
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info["name"] or "").lower() == name:
                return True
        except Exception:
            pass
    return False


def measure(t):
    if t.get("recycle"):
        s, n = recycle_size()
        return s, n
    if t.get("special") == "dism":
        return None, None
    total = files = 0
    for p in t["paths"]():
        if p and os.path.exists(p):
            s, f = path_size(p)
            total += s
            files += f
    return total, files


def clean_target(t, log=None, tick=None, stop=None):
    """(boşaltılan, atlanan, not) döndürür."""
    if _cancelled(stop):
        return 0, 0, ""
    if t.get("proc") and proc_running(t["proc"]):
        return 0, 0, f"{t['proc']} açık olduğu için atlandı."
    if t.get("recycle"):
        return empty_recycle(), 0, ""
    if t.get("ps"):
        before, _ = measure(t)
        rc, output = util.ps(t["ps"], timeout=120)
        if rc != 0:
            detail = (output or "").strip()[:250]
            return 0, 1, detail or f"PowerShell çıkış kodu: {rc}"
        after, _ = measure(t)
        return max((before or 0) - (after or 0), 0), 0, ""
    freed = skipped = 0
    for p in t["paths"]():
        if _cancelled(stop):
            break
        if p and os.path.lexists(p):
            if log:
                log(f"Temizleniyor: {p}")
            f, s = wipe(p, tick, stop)
            freed += f
            skipped += s
    return freed, skipped, ""


def quick_temp_clean():
    freed = 0
    for tid in ("user-temp", "win-temp"):
        f, _s, _n = clean_target(BY_ID[tid])
        freed += f
    store.history.add("Hızlı temizlik", f"{util.fmt_bytes(freed)} boşaltıldı")
    return freed


# ------------------------------------------------------------------ sayfa
class CleanPage(ListDetailPage):
    key = "clean"
    title = "Derin Temizlik"
    glyph = I.clean
    list_title = "Temizlik ve disk"
    empty_glyph = I.clean

    @classmethod
    def search_index(cls):
        return [(t["title"], t["id"]) for t in TARGETS] + [("Disk analizi: en büyük klasörler", "disk:" + SYSDRIVE),
            ("Klasör büyüme geçmişi", "growth")]

    def __init__(self, master, app):
        super().__init__(master, app)
        self.analysis = {}
        self.stop = None

    def get_chips(self):
        return [("Tümü", None), ("Temizlik", lambda i: i.data.get("kind") == "target"),
                ("Disk analizi", lambda i: i.data.get("kind") in ("disk", "growth"))]

    def get_actions(self):
        return [(I.refresh, "Yeniden tara", self.reload)]

    def selected_ids(self):
        sel = store.config.get("clean_selected")
        return set(DEFAULT_SEL if sel is None else sel)

    def load(self):
        sel = self.selected_ids()
        items = []
        for t in TARGETS:
            size, n = measure(t)
            state = None if t.get("special") else (t["id"] in sel)
            if t.get("special") == "winold" and not size:
                continue
            badge = util.fmt_bytes(size) if size else ("—" if size == 0 else None)
            sub = t["desc"].split(".")[0]
            if state is None:
                items.append(Item(t["id"], t["title"], sub, badge=badge or "Araç",
                                  badge_kind="warn" if size and size > 1 << 30 else "mut",
                                  data={"kind": "target", "t": t, "size": size, "n": n}))
            else:
                items.append(Item(t["id"], t["title"], (util.fmt_bytes(size) + " · " if size else "boş · ") + sub,
                                  state=state, data={"kind": "target", "t": t, "size": size or 0, "n": n or 0}))
        for d in psutil.disk_partitions(all=False):
            if "cdrom" in d.opts or not d.fstype:
                continue
            try:
                u = psutil.disk_usage(d.mountpoint)
            except Exception:
                continue
            items.append(Item("disk:" + d.mountpoint, f"Disk analizi: {d.mountpoint}",
                              f"{util.fmt_bytes(u.free)} boş / {util.fmt_bytes(u.total)}",
                              badge=f"%{u.percent:.0f}", badge_kind="bad" if u.percent >= 90 else "mut",
                              data={"kind": "disk", "root": d.mountpoint}))
        items.append(Item("growth", "Klasör büyüme geçmişi", "İki tarama arasında hangi klasörler büyüdü?",
                          data={"kind": "growth"}))
        return items

    def toggle(self, it):
        sel = self.selected_ids()
        sel.symmetric_difference_update({it.key})
        store.config.set("clean_selected", sorted(sel))
        it.state = it.key in sel
        self.lp.update_item(it)
        if self.lp.selected is None:
            self.show_overview()

    def _selected_items(self):
        return [i for i in self.items if i.state]

    def show_overview(self):
        d = self.dp
        d.clear()
        sel = self._selected_items()
        total = sum(i.data.get("size") or 0 for i in sel)
        d.h1("Derin Temizlik", "Tarama sonuçlarını listeden incele. Yalnızca işaretlediğin alanlar temizlenir.")
        result = store.config.get("last_clean_result")
        if result:
            d.h2("Son temizlik")
            d.kv(result)
        if self.items:
            d.kv([("Seçili hedef", f"{len(sel)}"), ("Boşaltılabilecek alan", util.fmt_bytes(total))])
        d.p("Kullanımda olan dosyalar atlanır, hiçbir kişisel dosyaya dokunulmaz. Prefetch klasörü bilerek listede "
            "yok: silinmesi programların açılışını yavaşlatır.")
        if getattr(self, "_cleaning", False):
            d.note("Temizlik arka planda sürüyor. İlerlemeyi alttaki çubuktan takip edebilir, bu sırada başka "
                   "sayfalara geçebilirsin.")
        else:
            d.buttons([(f"Seçilileri temizle ({util.fmt_bytes(total)})", self.clean_selected, "primary")])

    def clean_selected(self):
        sel = self._selected_items()
        if not sel:
            self.app.log("Temizlenecek hedef seçilmedi.", "warn")
            return
        total = sum(i.data.get("size") or 0 for i in sel)
        names = "\n".join("• " + i.title for i in sel)
        if not confirm(self.app, "Temizlik", f"Şu hedefler temizlenecek (≈ {util.fmt_bytes(total)}):\n{names}",
                       "Temizle"):
            return
        self._run_clean([i.data["t"] for i in sel])

    def _run_clean(self, targets):
        """Arka planda temizler; ilerleme alttaki çubukta görünür, uygulama kullanılmaya devam edilebilir."""
        if getattr(self, "_cleaning", False):
            self.app.log("Temizlik zaten sürüyor.", "warn")
            return
        self._cleaning = True
        sizes = {i.key: i.data.get("size") or 0 for i in self.items}
        estimate = sum(sizes.get(t["id"], 0) for t in targets)
        counts = {i.key: (i.data.get("n") or 0) for i in self.items}
        total = max(sum(max(counts.get(t["id"], 0), 1) for t in targets), 1)
        self.app.log(f"Temizlik başladı ({len(targets)} hedef). Alttaki çubuktan takip edebilirsin.")

        def work(job):
            free_before = psutil.disk_usage(SYSDRIVE).free
            freed = skipped = 0
            done_n = [0]
            report = []
            notes = []

            def tick():
                done_n[0] += 1
                if done_n[0] % 25 == 0:
                    job.progress(done_n[0] / total)
            for t in targets:
                if job.cancelled():
                    break
                job.progress(done_n[0] / total, t["title"])
                before = done_n[0]
                f, s, note = clean_target(t, None, tick, job.stop)
                done_n[0] = max(done_n[0], before + max(counts.get(t["id"], 0), 1))
                freed += f
                skipped += s
                if note:
                    notes.append(f"{t['title']}: {note}")
                report.append(f"{t['title']}: {util.fmt_bytes(f)}" + (f", {s} atlandı" if s else "")
                              + (f" ({note})" if note else ""))
            job.progress(1.0)
            delta = psutil.disk_usage(SYSDRIVE).free - free_before
            store.config.set("last_clean_result", [
                ("Tarama tahmini", util.fmt_bytes(estimate)),
                ("Silinen dosyaların boyutu", util.fmt_bytes(freed)),
                ("Sistem diskinde net değişim", ("+" if delta >= 0 else "−") + util.fmt_bytes(abs(delta))),
                ("Atlanan", str(skipped)), ("Durum", "Durduruldu" if job.cancelled() else "Bitti")])
            store.history.add("Derin temizlik", f"{util.fmt_bytes(freed)} boşaltıldı\n" + "\n".join(report))
            return freed, skipped, job.cancelled(), notes

        def done(res):
            self._cleaning = False
            freed, skipped, cancelled, notes = res
            msg = ("Temizlik durduruldu: " if cancelled else "Temizlik bitti: ") + f"{util.fmt_bytes(freed)} boşaltıldı." + \
                (f" {skipped} öğe veya işlem atlandı." if skipped else "")
            self.app.log(msg, "warn" if cancelled or skipped or notes else "ok")
            for note in notes:
                self.app.log(note, "warn")
            self.reload(quiet=True)

        def fail(e):
            self._cleaning = False
            self.app.log(f"Temizlik hatası: {e}", "bad")
        job = self.app.jobs.start("Temizlik", cancellable=True)
        self.app.bg(lambda: work(job), lambda r: (job.finish(), done(r)), lambda e: (job.finish(), fail(e)))
        if self.lp.selected is None:
            self.show_overview()

    # ------------------------------------------------------------------ detay
    def show_detail(self, it, d, tok):
        if it.data["kind"] == "growth":
            roots = list(dict.fromkeys(s["root"] for s in reversed(store.config.get("folder_scans") or [])))
            d.h1("Klasör büyüme geçmişi")
            if roots:
                d.p("Karşılaştırmak istediğin konumu seç.")
                pick = ctk.CTkOptionMenu(d.frame(4), values=roots)
                pick.pack(anchor="w")
                d.buttons([("Taramaları göster", lambda: self._growth(pick.get(), d), "primary")])
            else:
                d.note("Henüz disk analizi yok. İlk tarama için bir sürücü seç.")
                d.buttons([("Sistem sürücüsünü tara", lambda: self._analyze(SYSDRIVE), "primary")])
            return
        if it.data["kind"] == "disk":
            return self._disk_detail(it.data["root"], d, tok)
        t = it.data["t"]
        d.h1(t["title"])
        size = it.data.get("size")
        b = []
        if size is not None:
            b.append((util.fmt_bytes(size), "warn" if size and size > 1 << 30 else "mut"))
        if it.state is not None:
            b.append(("Toplu temizliğe dahil" if it.state else "Dahil değil", "ok" if it.state else "mut"))
        if t.get("proc") and proc_running(t["proc"]):
            b.append((f"{t['proc']} açık", "warn"))
        d.badges(b)
        d.p(t["desc"])
        paths = [p for p in t["paths"]() if p]
        if paths:
            d.h2("Konum")
            d.code("\n".join(paths[:8]) + ("\n…" if len(paths) > 8 else ""))
        if t.get("special") == "winold":
            d.buttons([("Disk Temizleme'yi aç", lambda: util.open_target("cleanmgr.exe"), "primary"),
                       ("Klasörü aç", lambda: util.open_in_explorer(paths[0]) if paths else None)])
            d.note("Disk Temizleme açılınca 'Sistem dosyalarını temizle'ye bas, ardından 'Önceki Windows yüklemeleri'ni işaretle.")
            return
        if t.get("special") == "dism":
            box_holder = {}

            def run():
                if not confirm(self.app, t["title"], "DISM bileşen temizliği başlatılsın mı? Birkaç dakika sürebilir.", "Başlat"):
                    return
                box = box_holder.get("box") or d.output(260)
                box_holder["box"] = box
                self.app.log("Bileşen deposu temizliği başladı…")
                self.app.job("WinSxS temizliği",
                             lambda job: util.stream(["dism.exe", "/Online", "/Cleanup-Image", "/StartComponentCleanup"],
                                                     box.write, job.stop, on_pct=job.progress),
                             lambda rc: (self.app.log("Bileşen temizliği bitti." if rc == 0 else f"DISM hata kodu: {rc}",
                                                      "ok" if rc == 0 else "bad"),
                                         store.history.add("WinSxS bileşen temizliği", f"Çıkış kodu {rc}")),
                             cancellable=True)
            d.buttons([("Temizliği başlat", run, "primary")])
            return
        d.buttons([("Yalnızca bunu temizle", lambda: self._run_clean([t]) if confirm(
            self.app, t["title"], f"≈ {util.fmt_bytes(size or 0)} silinecek.", "Temizle") else None, "primary"),
                   ("Klasörü aç", lambda: util.open_in_explorer(paths[0]) if paths else None)])

    # ------------------------------------------------------------------ disk analizi
    def _disk_detail(self, path, d, tok):
        d.clear()
        tok = d.token
        d.h1("Disk analizi", path)
        res = self.analysis.get(path)
        bar = d.frame(12)
        parent = os.path.dirname(path.rstrip("\\"))
        if parent and parent != path.rstrip("\\") and len(path) > 3:
            ctk.CTkButton(bar, text="↑ Üst klasör", width=110, height=30, fg_color=C.sel, hover_color=C.line2,
                          text_color=C.fg2, font=ui(9), command=lambda: self._disk_detail(
                              parent if len(parent) > 2 else parent + "\\", self.dp, None)).pack(side="left", padx=(0, 8))
        ctk.CTkButton(bar, text="Gezgin'de aç", width=110, height=30, fg_color=C.sel, hover_color=C.line2,
                      text_color=C.fg2, font=ui(9), command=lambda: util.open_in_explorer(path)).pack(side="left", padx=(0, 8))
        d.buttons([("Yeniden analiz et" if res is not None else "Analiz et", lambda: self._analyze(path), "primary"),
                   ("Klasör büyüme geçmişi", lambda: self._growth(path, d))])
        if res is None:
            d.p("Bu klasördeki alt klasörlerin boyutu hesaplanır ve en büyükleri listelenir.")
            return
        entries, scan = res
        total = sum(size for _, size, _ in entries)
        d.p(f"{diskhistory.status(scan)} · Ölçülen alan {util.fmt_bytes(total)}. Bir klasöre tıklayarak içine gir.", C.mut, 9)
        box = d.frame(8)
        for name, size, isdir in entries[:30]:
            row = ctk.CTkFrame(box, fg_color=C.card, corner_radius=6, cursor="hand2" if isdir else "arrow")
            row.pack(fill="x", pady=2)
            top = ctk.CTkFrame(row, fg_color="transparent")
            top.pack(fill="x", padx=12, pady=(6, 0))
            lbl = ctk.CTkLabel(top, text=name + ("\\" if isdir else ""), font=ui(10),
                               text_color=C.fg if isdir else C.fg2, anchor="w")
            lbl.pack(side="left")
            ctk.CTkLabel(top, text=util.fmt_bytes(size), font=ui(9), text_color=C.fg2).pack(side="right")
            pb = ctk.CTkProgressBar(row, height=4, fg_color=C.track, progress_color=C.acc)
            pb.set(size / max(total, 1))
            pb.pack(fill="x", padx=12, pady=(4, 8))
            if isdir:
                full = os.path.join(path, name)
                for w in (row, top, lbl):
                    w.bind("<Button-1>", lambda e, f=full: self._disk_detail(f, self.dp, None))

    def _growth(self, path, d):
        d.clear()
        d.h1("Klasör büyüme geçmişi", path)
        d.buttons([("Analize dön", lambda: self._disk_detail(path, d, None)),
                   ("Yeni tarama", lambda: self._analyze(path), "primary")])
        scans = diskhistory.scans_for(path)
        d.p(f"Tüm konumlarda son {diskhistory.MAX_SCANS} tarama saklanır. Her taramada en büyük "
            f"{diskhistory.MAX_FOLDERS} alt klasör kaydedilir. Bağlantılar atlanır.")
        if len(scans) < 2:
            if scans:
                d.p(f"{scans[0]['time']} · {diskhistory.status(scans[0])}")
            d.note("Değişimi görmek için bu konumda iki tarama yap.")
            return
        labels = [f"{i + 1}. {s['time'].replace('T', ' ')} · {diskhistory.status(s)}" for i, s in enumerate(scans)]
        picks = []
        for title, index in (("İlk tarama", -2), ("Son tarama", -1)):
            d.h2(title)
            pick = ctk.CTkOptionMenu(d.frame(4), values=labels)
            pick.set(labels[index])
            pick.pack(anchor="w")
            picks.append(pick)
        result = d.frame(8)

        def compare(*_):
            for child in result.winfo_children():
                child.destroy()
            a, b = (labels.index(p.get()) for p in picks)
            if a >= b:
                lines = ["Son tarama ilk taramadan daha yeni olmalı."]
            else:
                try:
                    rows = diskhistory.changes(scans[a], scans[b])
                    lines = [f"{'+' if delta >= 0 else '−'}{util.fmt_bytes(abs(delta))}   {name}" for name, delta in rows]
                    if not lines:
                        lines.append("Karşılaştırılabilir klasörlerde boyut değişimi görülmedi.")
                    if scans[a]["limited"] or scans[b]["limited"]:
                        lines.insert(0, "Kayıt sınırına ulaşıldı. Yalnızca iki taramada da listelenen klasörler karşılaştırıldı.")
                except ValueError as exc:
                    lines = [str(exc)]
            ctk.CTkLabel(result, text="\n".join(lines), justify="left", anchor="w", font=ui(10)).pack(anchor="w")
        for pick in picks:
            pick.configure(command=compare)
        compare()

    def _analyze(self, path):
        d = self.dp
        d.clear()
        d.h1("Analiz ediliyor…", path)
        d.note("Analiz arka planda sürüyor; ilerleme alttaki çubukta. Bu sırada başka sayfalara geçebilirsin.")

        tok = d.token

        def work(job):
            stop = job.stop
            errors = 0

            def unreadable():
                nonlocal errors
                errors += 1

            out = []
            try:
                _plain_path(path)
                with os.scandir(path) as listing:
                    entries = list(listing)
            except OSError as e:
                raise RuntimeError(f"Klasör okunamadı: {e}")
            for n, e in enumerate(entries):
                if stop.is_set():
                    break
                job.progress(n / max(len(entries), 1), e.name)
                try:
                    info = e.stat(follow_symlinks=False)
                    if _reparse(info):
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        size, _ = dir_size(e.path, stop, unreadable)
                        out.append((e.name, size, True))
                    elif stat.S_ISREG(info.st_mode):
                        out.append((e.name, info.st_size, False))
                except OSError:
                    unreadable()
            out.sort(key=lambda x: -x[1])
            return out, diskhistory.record(path, out, stop.is_set(), errors)

        def done(res):
            self.analysis[path] = res
            self.app.log(f"Disk analizi · {diskhistory.status(res[1])}: {path}",
                         "warn" if res[1]["cancelled"] or res[1]["errors"] else "ok")
            if self.app.current == self.key and self.alive(tok):
                self._disk_detail(path, self.dp, None)
        def failed(exc):
            self.app.log(f"Disk analizi başarısız: {exc}", "bad")
            if self.alive(tok):
                self._disk_detail(path, d, None)
                d.note("Tarama kaydedilemedi. Yeniden deneyebilirsin.", "warn")

        job = self.app.jobs.start("Disk analizi", True)
        self.app.bg(lambda: work(job), lambda result: (job.finish(), done(result)),
                    lambda exc: (job.finish(), failed(exc)))

    def focus_item(self, key):
        if key and key.startswith("disk:") and not self._loading and self.loaded:
            self.lp.select(key) if any(i.key == key for i in self.items) else None
            return
        super().focus_item(key)
