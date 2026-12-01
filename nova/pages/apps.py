"""Yüklü programlar (masaüstü + Microsoft Store): bilgi, kaldırma (onaylı)."""
import datetime
import re
import subprocess
import winreg

import customtkinter as ctk

from .. import leftovers, store, util
from ..theme import C, I, ui
from ..widgets import Item, confirm
from .base import ListDetailPage

UNINST = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
ROOTS = [(winreg.HKEY_LOCAL_MACHINE, UNINST, winreg.KEY_WOW64_64KEY, "64-bit"),
         (winreg.HKEY_LOCAL_MACHINE, UNINST, winreg.KEY_WOW64_32KEY, "32-bit"),
         (winreg.HKEY_CURRENT_USER, UNINST, 0, "Kullanıcı")]

STORE_PS = ("Get-AppxPackage -PackageTypeFilter Main -EA SilentlyContinue | Where-Object { -not $_.IsFramework -and "
            "-not $_.NonRemovable -and $_.SignatureKind -ne 'System' } | Select-Object Name,PackageFullName,"
            "@{n='Version';e={$_.Version.ToString()}},@{n='Publisher';e={$_.PublisherId}},InstallLocation")


BLOAT = {
    "Microsoft.BingNews": "Haberler", "Microsoft.BingWeather": "Hava Durumu", "Microsoft.GetHelp": "Yardım Al",
    "Microsoft.Getstarted": "İpuçları", "Microsoft.MicrosoftSolitaireCollection": "Solitaire Koleksiyonu",
    "Microsoft.People": "Kişiler", "Microsoft.WindowsFeedbackHub": "Geri Bildirim Merkezi", "Clipchamp.Clipchamp": "Clipchamp",
    "Microsoft.MicrosoftOfficeHub": "Microsoft 365 tanıtım uygulaması", "Microsoft.Todos": "To Do",
    "Microsoft.PowerAutomateDesktop": "Power Automate", "MicrosoftCorporationII.MicrosoftFamily": "Aile Güvenliği",
    "Microsoft.BingSearch": "Bing Arama", "Microsoft.549981C3F5F10": "Cortana", "MicrosoftTeams": "Teams (kişisel)",
    "Microsoft.WindowsMaps": "Haritalar", "Microsoft.MixedReality.Portal": "Karma Gerçeklik Portalı",
    "Microsoft.Microsoft3DViewer": "3D Görüntüleyici", "Microsoft.ZuneVideo": "Filmler ve TV",
    "Microsoft.Windows.DevHome": "Dev Home", "Microsoft.Copilot": "Copilot uygulaması", "Microsoft.BingTranslator": "Çeviri",
    "Microsoft.MicrosoftJournal": "Journal", "king.com.CandyCrushSaga": "Candy Crush", "king.com.CandyCrushSodaSaga": "Candy Crush Soda",
    "Disney.37853FC22B2CE": "Disney+", "Microsoft.YourPhone": "Telefon Bağlantısı",
}
WINGET = ["winget", "upgrade", "--include-unknown", "--accept-source-agreements", "--disable-interactivity"]


def winget_ok():
    rc, _ = util.run(["winget", "--version"], 20)
    return rc == 0


def winget_upgrades():
    """winget upgrade tablosunu sütun konumlarına göre ayrıştırır (dil bağımsız)."""
    rc, out = util.run(WINGET, 180)
    lines = out.splitlines()
    idx = next((i for i, l in enumerate(lines) if set(l.strip()) == {"-"} and len(l.strip()) > 20), None)
    if idx is None or idx == 0:
        return []
    head = lines[idx - 1]
    starts = [m.start() for m in re.finditer(r"(?<!\S)\S", head)]
    if len(starts) < 4:
        return []
    out_rows = []
    for l in lines[idx + 1:]:
        if not l.strip() or len(l) < starts[3] or re.match(r"^\d+ ", l.strip()):
            continue
        cols = [l[starts[i]:(starts[i + 1] if i + 1 < len(starts) else None)].strip() for i in range(len(starts))]
        if len(cols) >= 4 and cols[1] and cols[3]:
            out_rows.append({"name": cols[0], "id": cols[1], "ver": cols[2], "avail": cols[3]})
    return out_rows


def _q(vals, k):
    v = vals.get(k)
    return v[0] if v else None


def win32_apps():
    seen = {}
    for root, path, access, scope in ROOTS:
        for sub in util.reg_subkeys(root, path, access):
            vals = util.reg_values(root, path + "\\" + sub, access)
            name = _q(vals, "DisplayName")
            if not name or _q(vals, "SystemComponent") == 1 or _q(vals, "ParentKeyName") or _q(vals, "ReleaseType"):
                continue
            uninst = _q(vals, "UninstallString")
            if not uninst:
                continue
            key = (name.lower(), str(_q(vals, "DisplayVersion")))
            if key in seen:
                continue
            date = str(_q(vals, "InstallDate") or "")
            d = None
            if re.fullmatch(r"\d{8}", date):
                try:
                    d = datetime.date(int(date[:4]), int(date[4:6]), int(date[6:]))
                except ValueError:
                    d = None
            size = _q(vals, "EstimatedSize")
            seen[key] = {"name": name, "version": _q(vals, "DisplayVersion") or "", "publisher": _q(vals, "Publisher") or "",
                         "date": d, "size": (int(size) * 1024) if isinstance(size, int) else 0,
                         "location": _q(vals, "InstallLocation") or "", "uninstall": uninst,
                         "quiet": _q(vals, "QuietUninstallString") or "", "scope": scope, "regkey": sub,
                         "root": root, "access": access, "kind": "win32"}
    return list(seen.values())


def _store_name(n):
    n = re.sub(r"^(Microsoft\.|MicrosoftCorporationII\.|Microsoft)", "", n)
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", n)


class AppsPage(ListDetailPage):
    key = "apps"
    title = "Uygulamalar"
    glyph = I.apps
    list_title = "Yüklü uygulamalar"
    empty_glyph = I.apps
    empty_text = "Bir uygulama seç. Kaldırma, uygulamanın kendi kaldırıcısıyla yapılır."

    def get_chips(self):
        recent = datetime.date.today() - datetime.timedelta(days=30)
        return [("Tümü", None), ("Güncellemeler", lambda i: i.data["kind"] == "upd"),
                ("Önerilen kaldırma", lambda i: bool(i.data.get("bloat"))), ("Masaüstü", lambda i: i.data["kind"] == "win32"),
                ("Mağaza", lambda i: i.data["kind"] == "store"),
                ("Büyük", lambda i: i.data.get("size", 0) >= 500 * 1048576),
                ("Son 30 gün", lambda i: bool(i.data.get("date") and i.data["date"] >= recent))]

    @classmethod
    def prefetch(cls):
        return [("apps.store", lambda: util.ps_json(STORE_PS, timeout=60)),
                ("apps.winget", lambda: winget_upgrades() if winget_ok() else None)]

    def load(self):
        q = dict(self.prefetch())
        w32, store, ups = util.par(win32_apps, lambda: util.take("apps.store", q["apps.store"]),
                                   lambda: util.take("apps.winget", q["apps.winget"]))
        items = []
        for a in w32 or []:
            sub = " · ".join(x for x in (a["publisher"], a["version"]) if x)
            items.append(Item("w:" + a["regkey"] + a["scope"], a["name"], sub,
                              badge=util.fmt_bytes(a["size"]) if a["size"] else None, data=a, search=a["publisher"]))
        for s in store or []:
            nm = BLOAT.get(s.get("Name")) or _store_name(s.get("Name") or "")
            bl = BLOAT.get(s.get("Name"))
            items.append(Item("s:" + (s.get("PackageFullName") or nm), nm, "Microsoft Store · " + (s.get("Version") or ""),
                              badge="Önerilen kaldırma" if bl else "Mağaza", badge_kind="warn" if bl else "mut",
                              data={"kind": "store", "bloat": bl, **s}, search=s.get("Name") or ""))
        items.sort(key=lambda i: i.title.lower())
        self.has_winget = ups is not None
        if self.has_winget:
            items = [Item("u:" + u["id"], u["name"], f"{u['ver']} → {u['avail']}", badge="Güncelle", badge_kind="info",
                          data={"kind": "upd", **u}, search=u["id"]) for u in ups] + items
        return items

    def show_overview(self):
        d = self.dp
        d.clear()
        w = sum(1 for i in self.items if i.data.get("kind") == "win32")
        s = len(self.items) - w
        d.h1("Yüklü uygulamalar", f"{w} masaüstü programı, {s} Mağaza uygulaması." if self.items else None)
        d.p("Masaüstü programları kendi kaldırıcısıyla kaldırılır; açılan pencerede adımları takip et. Mağaza "
            "uygulamaları doğrudan kaldırılır ve gerekirse Microsoft Store'dan yeniden yüklenebilir.")
        ups = [i for i in self.items if i.data.get("kind") == "upd"]
        bloat = [i for i in self.items if i.data.get("bloat")]
        specs = []
        if ups:
            d.h2("Güncellemeler")
            d.p(f"{len(ups)} programın yeni sürümü var (winget). Eski programlar güvenlik açığı taşıyabilir.")
            specs.append((f"Tümünü güncelle ({len(ups)})", self.upgrade_all, "primary"))
        elif self.items and not getattr(self, "has_winget", True):
            d.note("winget bulunamadı. Microsoft Store'dan 'Uygulama Yükleyici'yi güncellersen programları buradan toplu "
                   "güncelleyebilirsin.", "warn")
        if bloat:
            d.h2("Önerilen kaldırma")
            d.p(f"Windows ile gelen ve çoğu kişinin kullanmadığı {len(bloat)} uygulama var: "
                + ", ".join(i.title for i in bloat[:8]) + ("…" if len(bloat) > 8 else ""))
            specs.append((f"Önerilenleri seç ve kaldır", self.remove_bloat, "secondary"))
        if specs:
            d.buttons(specs)

    def show_detail(self, it, d, tok):
        a = it.data
        if a["kind"] == "upd":
            d.h1(it.title, a["id"])
            d.kv([("Kurulu sürüm", a["ver"]), ("Yeni sürüm", a["avail"])], key_w=120)
            d.p("Güncelleme winget ile sessizce yapılır. Program açıksa önce kapat.")
            d.buttons([("Güncelle", lambda: self.upgrade([a]), "primary")])
            return
        if a["kind"] == "win32":
            d.h1(it.title, a["publisher"])
            d.kv([("Sürüm", a["version"] or "—"), ("Boyut", util.fmt_bytes(a["size"]) if a["size"] else "Bilinmiyor"),
                  ("Kurulum tarihi", a["date"].strftime("%d.%m.%Y") if a["date"] else "—"), ("Kapsam", a["scope"]),
                  ("Konum", a["location"] or "—")], key_w=120)
            d.note("Kaldırma bitince NOVA geride kalan klasör ve kayıt defteri kalıntılarını arar; silmek istediklerini sen seçersin.")
            d.h2("Kaldırma komutu")
            d.code(a["uninstall"])
            specs = [("Kaldır", lambda: self.uninstall(it), "danger")]
            if a["location"]:
                specs.append(("Kurulum klasörünü aç", lambda: util.open_in_explorer(a["location"])))
            d.buttons(specs)
        else:
            d.h1(it.title, a.get("Name"))
            d.kv([("Sürüm", a.get("Version") or "—"), ("Paket", a.get("PackageFullName") or "—"),
                  ("Konum", a.get("InstallLocation") or "—")], key_w=90)
            d.buttons([("Kaldır", lambda: self.uninstall(it), "danger")])

    # ------------------------------------------------------------------ winget ve toplu kaldırma
    def upgrade_all(self):
        ups = [i.data for i in self.items if i.data.get("kind") == "upd"]
        if confirm(self.app, "Tümünü güncelle", f"{len(ups)} program güncellenecek. Açık olanları kapatman önerilir.", "Güncelle"):
            self.upgrade(ups)

    def upgrade(self, pkgs):
        def work(job):
            ok, fail = [], []
            for n, p in enumerate(pkgs):
                if job.cancelled():
                    break
                job.progress(n / len(pkgs), p["name"])
                rc = util.stream(["winget", "upgrade", "--id", p["id"], "--exact", "--silent", "--accept-package-agreements",
                                  "--accept-source-agreements", "--disable-interactivity"], lambda l: None, job.stop)
                (ok if rc == 0 else fail).append(p["name"])
            if ok:
                store.history.add(f"winget: {len(ok)} program güncellendi", ", ".join(ok))
            return ok, fail

        def done(r):
            ok, fail = r
            self.app.log(f"{len(ok)} program güncellendi." + (f" Başarısız: {', '.join(fail[:3])}" if fail else ""),
                         "ok" if not fail else "warn")
            self.reload(quiet=True)
        self.app.job("Program güncelleme", work, done, cancellable=True)

    def remove_bloat(self):
        bloat = [i for i in self.items if i.data.get("bloat")]
        d = self.dp
        d.clear()
        d.h1("Önerilen kaldırma", "Kaldırmak istediklerini işaretle. Hepsi Microsoft Store'dan yeniden yüklenebilir.")
        vars_ = []
        box = d.frame(10)
        for i in bloat:
            v = ctk.BooleanVar(value=i.data["Name"] not in ("Microsoft.YourPhone", "Microsoft.Todos"))
            ctk.CTkCheckBox(box, text=f"{i.title}   ({i.data['Name']})", variable=v, font=ui(10), text_color=C.fg,
                            fg_color=C.acc, hover_color=C.acc, border_color=C.line2).pack(anchor="w", pady=3)
            vars_.append((v, i))

        def go():
            chosen = [i for v, i in vars_ if v.get()]
            if not chosen or not confirm(self.app, "Kaldır", f"{len(chosen)} uygulama kaldırılacak.", "Kaldır", danger=True):
                return

            def work(job):
                ok = []
                for n, i in enumerate(chosen):
                    job.progress(n / len(chosen), i.title)
                    rc, _ = util.ps(f"Remove-AppxPackage -Package '{i.data['PackageFullName']}'", 300)
                    if rc == 0:
                        ok.append(i.title)
                store.history.add(f"{len(ok)} hazır uygulama kaldırıldı", ", ".join(ok))
                return ok
            self.app.job("Hazır uygulamaları kaldırma", work,
                         lambda ok: (self.app.log(f"{len(ok)} uygulama kaldırıldı.", "ok"), self.reload(quiet=True)))
        d.buttons([("Seçilenleri kaldır", go, "danger")])

    # ------------------------------------------------------------------ kalıntılar
    def scan_leftovers(self, a):
        installed = [i.data for i in self.items if i.data.get("kind") == "win32"]
        installed += [{"name": i.title, "publisher": "", "location": i.data.get("InstallLocation") or ""}
                      for i in self.items if i.data.get("kind") == "store"]

        def work(job):
            return leftovers.scan(a, installed)

        def done(found):
            self.show_leftovers(a, found)
        self.app.job(f"Kalıntı taraması: {a['name']}", work, done)

    def show_leftovers(self, a, found):
        if self.app.current != self.key:
            self.app.show(self.key)
        d = self.dp
        d.clear()
        d.h1("Kalıntılar", a["name"])
        if not found:
            d.note("Kalıntı bulunamadı. Program temiz kaldırılmış.", "ok")
            return
        total = sum(f["size"] for f in found)
        d.p(f"{len(found)} kalıntı bulundu" + (f", klasörler toplam {util.fmt_bytes(total)}." if total else ".") +
            " Silmek istediklerini işaretle. Kayıt defteri anahtarları önce yedeklenir, klasörler Geri Dönüşüm "
            "Kutusu'na gider.")
        d.note("Emin olmadığın öğeleri işaretleme. Özellikle 'Yayıncı' etiketli öğeler aynı firmanın başka "
               "programlarına ait olabilir.", "warn")
        box = d.frame(12)
        vars_ = []
        groups = [("dir", "Klasörler"), ("reg", "Kayıt defteri"), ("run", "Başlangıç kayıtları"),
                  ("svc", "Hizmetler"), ("task", "Zamanlanmış görevler")]
        for kind, label in groups:
            items = [f for f in found if f["kind"] == kind]
            if not items:
                continue
            ctk.CTkLabel(box, text=label.upper(), font=ui(9, "bold"), text_color=C.mut, anchor="w").pack(fill="x", pady=(12, 4))
            for f in items:
                v = ctk.BooleanVar(value=bool(f.get("tick", False)))
                row = ctk.CTkFrame(box, fg_color=C.card, corner_radius=6)
                row.pack(fill="x", pady=2)
                ctk.CTkCheckBox(row, text="", variable=v, width=24, checkbox_width=18, checkbox_height=18,
                                fg_color=C.acc, hover_color=C.acc, border_color=C.line2).pack(side="left", padx=(10, 4), pady=8)
                txt = ctk.CTkFrame(row, fg_color="transparent")
                txt.pack(side="left", fill="x", expand=True, pady=6)
                lb = ctk.CTkLabel(txt, text=f["path"], font=ui(10), text_color=C.fg, anchor="w", justify="left", wraplength=620)
                lb.pack(fill="x")
                sub_t = f["label"] + (f"  ·  {util.fmt_bytes(f['size'])}" if f["size"] else "")
                ctk.CTkLabel(txt, text=sub_t, font=ui(9), text_color=C.mut, anchor="w").pack(fill="x")
                vars_.append((v, f))

        def delete():
            chosen = [f for v, f in vars_ if v.get()]
            if not chosen:
                self.app.log("Hiçbir öğe seçilmedi.", "warn")
                return
            if not confirm(self.app, "Kalıntıları sil", f"{len(chosen)} öğe silinecek. Kayıt defteri anahtarları "
                           "yedeklenecek, klasörler Geri Dönüşüm Kutusu'na taşınacak.", "Sil", danger=True):
                return
            self.app.job("Kalıntı temizliği", lambda job: leftovers.remove(chosen, job.progress),
                         lambda r: (self.app.log(f"{r[0]} kalıntı silindi." + (f" {len(r[1])} öğe silinemedi." if r[1] else ""),
                                                 "ok" if not r[1] else "warn"),
                                    self.scan_leftovers(a)))
        d.buttons([("Seçilenleri sil", delete, "danger"),
                   ("Tümünü seç", lambda: [v.set(True) for v, _f in vars_])])

    def uninstall(self, it):
        a = it.data
        if not confirm(self.app, "Kaldır", f"'{it.title}' kaldırılsın mı?", "Kaldır", danger=True):
            return
        if a["kind"] == "store":
            full = a.get("PackageFullName")

            def work():
                return util.ps(f"Remove-AppxPackage -Package '{full}'", timeout=300)

            def done(r):
                ok = r[0] == 0
                if ok:
                    store.history.add(f"Mağaza uygulaması kaldırıldı: {it.title}", full)
                self.app.log(f"{it.title} kaldırıldı." if ok else f"Kaldırılamadı: {r[1][:200]}", "ok" if ok else "bad")
                self.lp.selected = None
                self.reload(quiet=True)
            self.app.bg(work, done)
            return
        cmd = a["uninstall"]
        m = re.match(r"(?i)\s*msiexec(\.exe)?\s+/I\s*(\{[^}]+\})", cmd)
        if m:
            cmd = f"MsiExec.exe /X{m.group(2)}"
        self.app.log(f"{it.title} kaldırıcısı açılıyor. Açılan penceredeki adımları takip et.")

        def work():
            try:
                p = subprocess.Popen(cmd, shell=True)
                p.wait()
            except Exception as e:  # noqa: BLE001
                return False, str(e)
            gone = not util.reg_values(a["root"], UNINST + "\\" + a["regkey"], a["access"])
            return gone, ""

        def done(r):
            gone, err = r
            if err:
                self.app.log(f"Kaldırıcı başlatılamadı: {err}", "bad")
            elif gone:
                store.history.add(f"Program kaldırıldı: {it.title}", a["version"])
                self.app.log(f"{it.title} kaldırıldı. Kalıntılar aranıyor…", "ok")
                self.lp.selected = None
                self.reload(quiet=True)
                self.scan_leftovers(a)
                return
            else:
                self.app.log(f"{it.title} kaldırıcısı kapandı. Program hâlâ kayıtlı görünüyor; iptal edilmiş olabilir.", "warn")
            self.reload(quiet=True)
        self.app.bg(work, done)
