"""Başlangıç programları: Görev Yöneticisi ile aynı StartupApproved mekanizmasıyla aç/kapa."""
import os
import re
import winreg

import customtkinter as ctk

from .. import store, util
from ..theme import C, I, ui
from ..widgets import Item, confirm
from .base import ListDetailPage
from .diagnostics import SLOW_PS

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN32 = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
ENABLED = bytes([2] + [0] * 11)
DISABLED = bytes([3] + [0] * 11)

SOURCES = [
    # (kimlik, kök, kayıt yolu, onay alt anahtarı, görünen konum)
    ("hkcu", "HKCU", RUN, "Run", "Kullanıcı · Kayıt defteri"),
    ("hklm", "HKLM", RUN, "Run", "Tüm kullanıcılar · Kayıt defteri"),
    ("hklm32", "HKLM", RUN32, "Run32", "Tüm kullanıcılar · Kayıt defteri (32-bit)"),
]


def _folders():
    appdata = os.environ.get("APPDATA", "")
    progdata = os.environ.get("ProgramData", r"C:\ProgramData")
    return [("ufolder", "HKCU", os.path.join(appdata, r"Microsoft\Windows\Start Menu\Programs\Startup"), "Kullanıcı · Başlangıç klasörü"),
            ("cfolder", "HKLM", os.path.join(progdata, r"Microsoft\Windows\Start Menu\Programs\StartUp"), "Tüm kullanıcılar · Başlangıç klasörü")]


def _approved(hive, sub, name):
    ok, val, _ = util.reg_get(hive, APPROVED + "\\" + sub, name)
    if ok and isinstance(val, (bytes, bytearray)) and val:
        return val[0] % 2 == 0  # 2/6 = açık, 3/7 = kapalı
    return True


def _exe_from_cmd(cmd):
    cmd = os.path.expandvars(cmd or "").strip()
    if cmd.startswith('"'):
        end = cmd.find('"', 1)
        return cmd[1:end] if end > 0 else cmd.strip('"')
    low = cmd.lower()
    for ext in (".exe", ".bat", ".cmd", ".lnk"):
        i = low.find(ext)
        if i > 0:
            return cmd[:i + len(ext)]
    return cmd.split(" ")[0]


TASK_PS = r"""
Get-ScheduledTask -EA SilentlyContinue | Where-Object { $_.TaskPath -notlike '\Microsoft\*' } | ForEach-Object {
 $t=$_; $trig=@($t.Triggers | ForEach-Object { $_.CimClass.CimClassName -replace 'MSFT_Task','' -replace 'Trigger','' })
 $act=@($t.Actions | Where-Object { $_.Execute } | ForEach-Object { ($_.Execute + ' ' + $_.Arguments).Trim() })
 [pscustomobject]@{Name=$t.TaskName;Path=$t.TaskPath;State=[string]$t.State;Trig=($trig -join ', ');Act=($act -join ' | ');Author=$t.Author}
}
"""
TRIG_TR = {"Logon": "Oturum açınca", "Boot": "Açılışta", "Daily": "Her gün", "Weekly": "Her hafta", "Time": "Belirli zamanda",
           "Idle": "Boştayken", "Registration": "Kurulunca", "SessionStateChange": "Oturum değişince", "Event": "Olayda"}


def load_tasks():
    items = []
    for t in util.ps_json(TASK_PS, timeout=60):
        trig = ", ".join(TRIG_TR.get(x.strip(), x.strip()) for x in (t.get("Trig") or "").split(",") if x.strip())
        on = t.get("State") != "Disabled"
        full = (t.get("Path") or "\\") + t["Name"]
        items.append(Item("task:" + full, t["Name"], f"Zamanlanmış görev · {trig or 'tetikleyici yok'}", state=on,
                          data={"kind": "task", "name": t["Name"], "path": t.get("Path") or "\\", "cmd": t.get("Act") or "",
                                "exe": _exe_from_cmd(t.get("Act") or ""), "where": "Görev Zamanlayıcı", "trig": trig,
                                "author": t.get("Author") or ""}, search=t.get("Act") or ""))
    return items


WINLOGON = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon"


def winlogon_check():
    """Shell ve Userinit değerleri değiştirilmişse (zararlı yazılım belirtisi) uyarı verir."""
    out = []
    ok, shell, _ = util.reg_get("HKLM", WINLOGON, "Shell")
    if ok and str(shell).strip().lower() != "explorer.exe":
        out.append(("Shell", str(shell), "explorer.exe"))
    ok, uinit, _ = util.reg_get("HKLM", WINLOGON, "Userinit")
    expected = r"c:\windows\system32\userinit.exe,"
    if ok and str(uinit).strip().lower().rstrip(",") + "," != expected:
        out.append(("Userinit", str(uinit), expected))
    ok, shell_u, _ = util.reg_get("HKCU", WINLOGON, "Shell")
    if ok and shell_u:
        out.append(("Shell (kullanıcı)", str(shell_u), "(boş olmalı)"))
    return out


def signature(path):
    if not path or not os.path.exists(path):
        return "İmza: dosya bulunamadı."
    p = path.replace("'", "''")
    data = util.ps_json(f"Get-AuthenticodeSignature -LiteralPath '{p}' | Select-Object @{{n='S';e={{[string]$_.Status}}}},"
                        "@{n='By';e={$_.SignerCertificate.Subject}}", timeout=30)
    if not data:
        return "İmza okunamadı."
    s, by = data[0].get("S"), data[0].get("By") or ""
    m = re.search(r"CN=([^,]+)", by)
    who = m.group(1).strip('"') if m else by
    return {"Valid": f"İmzalı: {who}", "NotSigned": "İmzasız dosya: yayıncısı doğrulanamıyor.",
            "HashMismatch": "UYARI: imza bozuk, dosya değiştirilmiş olabilir."}.get(s, f"İmza durumu: {s} {who}")


def load_startup_entries():
    items = []
    for sid, hive, path, sub, where in SOURCES:
        vals = util.reg_values(util.HIVES[hive], path, winreg.KEY_WOW64_64KEY)
        for name, (cmd, _t) in vals.items():
            if not name:
                continue
            on = _approved(hive, sub, name)
            exe = _exe_from_cmd(str(cmd))
            items.append(Item(f"{sid}:{name}", name, where, state=on,
                              data={"hive": hive, "path": path, "sub": sub, "name": name, "cmd": str(cmd),
                                    "exe": exe, "where": where, "kind": "reg"}, search=str(cmd)))
    for sid, hive, folder, where in _folders():
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for fn in names:
            if fn.lower() == "desktop.ini":
                continue
            full = os.path.join(folder, fn)
            on = _approved(hive, "StartupFolder", fn)
            items.append(Item(f"{sid}:{fn}", os.path.splitext(fn)[0], where, state=on,
                              data={"hive": hive, "sub": "StartupFolder", "name": fn, "cmd": full, "exe": full,
                                    "where": where, "kind": "file"}))
    items.sort(key=lambda i: (not i.state, i.title.lower()))
    return items


def disable_startup_group(entries):
    changed, failures, ops = [], [], []
    for item in entries:
        data = item.data
        if data["kind"] == "task":
            continue
        hive, sub, name = data["hive"], data["sub"], data["name"]
        path = APPROVED + "\\" + sub
        try:
            backup = store.reg_backup(hive, path, name, strict=True)
            value = util.unjson(backup["value"])
            if isinstance(value, bytes) and value and value[0] % 2:
                failures.append(f"{item.title}: zaten kapalı")
                continue
            util.reg_set(hive, path, name, "BINARY", DISABLED)
            backup["expected"] = util.jsonable(DISABLED)
        except OSError as exc:
            failures.append(f"{item.title}: {exc}")
            continue
        ops.append(backup)
        changed.append(item.title)

    lines = [f"Devre dışı bırakıldı: {name}" for name in changed] + failures
    if ops:
        undo = {"kind": "reg", "ops": ops}
        try:
            store.history.add("Başlangıç programları: toplu değişiklik",
                              "\n".join(["Bir sonraki oturum açılışında etkili olur.", *lines]),
                              undo, tag="startup-batch")
        except OSError as exc:
            remaining = []
            for op in reversed(ops):
                restored, message = store.apply_undo({"kind": "reg", "ops": [op]})
                if not restored:
                    remaining.append(f"{op['name']}: {message}")
            if remaining:
                raise OSError(f"Geçmiş yazılamadı. Geri alınamayan kayıtlar: {'; '.join(remaining)}") from exc
            raise OSError("Geçmiş yazılamadı. Başlangıç değişiklikleri geri alındı.") from exc
    return changed, failures


class StartupPage(ListDetailPage):
    key = "startup"
    title = "Başlangıç"
    glyph = I.startup
    list_title = "Başlangıç programları"
    empty_glyph = I.startup
    empty_text = "Bir program seç. Kapattığın programlar silinmez, yalnızca Windows ile açılmaz."

    def get_chips(self):
        return [("Tümü", None), ("Açık", lambda i: i.state), ("Kapalı", lambda i: not i.state),
                ("Programlar", lambda i: i.data.get("kind") != "task"), ("Görevler", lambda i: i.data.get("kind") == "task")]

    def get_actions(self):
        return [*super().get_actions(), (I.startup, "Toplu düzenle", self._show_batch)]

    def _show_batch(self):
        d = self.dp
        token = d.clear()
        candidates = [item for item in self.items if item.state and item.data["kind"] != "task"]
        d.h1("Başlangıç programlarını seç", "Seçilen programlar bir sonraki Windows oturumunda otomatik açılmaz.")
        d.buttons([("Açılış sürelerini karşılaştır", lambda: self.app.show("diag", "boot"))])
        if not candidates:
            d.p("Devre dışı bırakılabilecek etkin başlangıç programı yok.")
            return
        d.note("Sürücü, antivirüs ve eşitleme araçlarını seçmeden önce ne işe yaradıklarını kontrol et.", "warn")
        result = d.p("Windows açılış kayıtları okunuyor…", C.mut, 9)
        chosen = []

        def run():
            entries = [item for item, box in chosen if box.get()]
            if not entries:
                self.app.log("Önce bir başlangıç programı seç.", "warn")
                return
            names = ", ".join(item.title for item in entries[:8])
            if len(entries) > 8:
                names += f" ve {len(entries) - 8} program daha"
            if not confirm(self.app, "Başlangıç programlarını kapat",
                           f"{names}\n\nDeğişikliği Geçmiş üzerinden tek adımda geri alabilirsin.",
                           "Devre dışı bırak"):
                return
            try:
                changed, failures = disable_startup_group(entries)
            except OSError as exc:
                self.app.log(str(exc), "bad")
            else:
                self.app.log(f"{len(changed)} program devre dışı bırakıldı.", "ok" if changed else "warn")
                for failure in failures:
                    self.app.log(failure, "warn")
            self.lp.selected = None
            self.reload(quiet=True)

        d.buttons([("Seçilenleri devre dışı bırak", run, "primary"),
                   ("Geçmişi aç", lambda: self.app.show("history"))])
        for item in candidates:
            box = ctk.CTkCheckBox(d.frame(4), text=f"{item.title} · {item.sub}", fg_color=C.acc, font=ui(10))
            box.pack(anchor="w")
            chosen.append((item, box))

        def show_slow(events):
            if not self.alive(token):
                return
            files = {os.path.basename(item.data["exe"]).casefold() for item in candidates}
            found = {}
            for event in events:
                filename = os.path.basename(event.get("File") or "").casefold()
                delay = event.get("Deg") or 0
                if event.get("Id") == 101 and filename in files and delay > 0:
                    found.setdefault(filename, delay)
            if found:
                summary = " • ".join(f"{name} +{delay / 1000:.1f} sn" for name, delay in list(found.items())[:5])
                result.configure(text=f"Geçmiş açılış kayıtlarında eşleşen dosyalar: {summary}")
            else:
                result.configure(text="Etkin programlarla eşleşen gecikme kaydı bulunamadı.")

        self.app.bg(lambda: util.ps_json(SLOW_PS, 30), show_slow)

    @classmethod
    def prefetch(cls):
        return [("startup.tasks", load_tasks)]

    def load(self):
        self.winlogon, entries, tasks = util.par(winlogon_check, load_startup_entries,
                                                 lambda: util.take("startup.tasks", load_tasks))
        self.winlogon = self.winlogon or []
        return (entries or []) + (tasks or [])

    def show_overview(self):
        d = self.dp
        d.clear()
        on = sum(1 for i in self.items if i.state)
        d.h1("Başlangıç programları", f"{len(self.items)} programdan {on} tanesi Windows ile açılıyor.")
        d.p("Açılışı en çok yavaşlatan şey, Windows ile birlikte açılan programlardır. Kapattığın bir program "
            "silinmez; Görev Yöneticisi'ndeki 'Devre dışı bırak' ile aynı yöntem kullanılır ve istediğin an geri açılabilir.")
        d.buttons([("Toplu düzenle", self._show_batch, "primary"),
                   ("Açılış sürelerini karşılaştır", lambda: self.app.show("diag", "boot"))])
        d.note("Ses kartı, dokunmatik yüzey, antivirüs ve bulut eşitleme (OneDrive vb.) programlarını kapatmadan önce "
               "ne işe yaradıklarından emin ol.", "warn")
        tasks = sum(1 for i in self.items if i.data.get("kind") == "task")
        d.p(f"Listede ayrıca Microsoft dışındaki {tasks} zamanlanmış görev var. Programlar kendilerini gizlice buraya da "
            "ekler (güncelleyiciler, 'yardımcılar'). 'Görevler' etiketinden bakabilirsin.")
        for name, val, exp in getattr(self, "winlogon", []):
            d.note(f"Winlogon {name} değeri değiştirilmiş: '{val}'. Olması gereken: '{exp}'. Bu, zararlı yazılımların "
                   "kullandığı bir yöntemdir. Antivirüs taraması yapmanı öneririm.", "bad")

    def show_detail(self, it, d, tok):
        x = it.data
        if x["kind"] == "task":
            d.h1(it.title, x["path"])
            d.badges([("Etkin" if it.state else "Devre dışı", "ok" if it.state else "mut")])
            d.kv([("Ne zaman", x["trig"] or "—"), ("Çalıştırdığı", x["cmd"] or "—"), ("Oluşturan", x["author"] or "—")], key_w=110)
            sig = d.p("İmza denetleniyor…", C.mut, 9)
            self.app.bg(lambda: signature(x["exe"]), lambda s: self.alive(tok) and sig.configure(text=s))
            d.buttons([("Devre dışı bırak" if it.state else "Etkinleştir", lambda: self.toggle(it),
                        "secondary" if it.state else "primary"),
                       ("Görev Zamanlayıcı", lambda: util.open_target("taskschd.msc"))])
            return
        d.h1(it.title, x["where"])
        d.badges([("Windows ile açılıyor" if it.state else "Kapalı", "ok" if it.state else "mut")])
        rows = [("Komut", x["cmd"]), ("Dosya", x["exe"])]
        exists = os.path.exists(x["exe"])
        if not exists:
            rows.append(("Durum", "Dosya bulunamadı: program kaldırılmış olabilir"))
        d.kv(rows, key_w=80)
        sig = d.p("İmza denetleniyor…", C.mut, 9)
        self.app.bg(lambda: signature(x["exe"]), lambda s: self.alive(tok) and sig.configure(text=s))
        specs = [("Başlangıçta kapat" if it.state else "Başlangıçta aç", lambda: self.toggle(it),
                  "secondary" if it.state else "primary"),
                 ("Dosya konumunu aç", lambda: util.open_in_explorer(x["exe"]))]
        if not exists:
            specs.append(("Kaydı sil", lambda: self.delete(it), "danger"))
        d.buttons(specs)
        if not exists:
            d.note("Programın dosyası artık yok. Bu başlangıç kaydı boşuna duruyor; silinmesi güvenlidir.", "warn")

    def toggle(self, it):
        x = it.data
        new = not it.state
        if x["kind"] == "task":
            verb, back = ("Enable", "Disable") if new else ("Disable", "Enable")
            p, n = x["path"].replace("'", "''"), x["name"].replace("'", "''")
            rc, out = util.ps(f"{verb}-ScheduledTask -TaskPath '{p}' -TaskName '{n}' | Out-Null")
            if rc != 0:
                self.app.log(f"Değiştirilemedi: {out[:160]}", "bad")
                return
            store.history.add(f"Zamanlanmış görev {it.title} {'etkinleştirildi' if new else 'kapatıldı'}", x["cmd"],
                              {"kind": "ps", "script": f"{back}-ScheduledTask -TaskPath '{p}' -TaskName '{n}' | Out-Null"})
            it.state = new
            self.lp.update_item(it)
            self.app.log(f"{it.title} {'etkinleştirildi' if new else 'devre dışı bırakıldı'}.", "ok")
            if self.lp.selected == it.key:
                self.refresh_detail()
            return
        path = APPROVED + "\\" + x["sub"]
        try:
            backup = store.reg_backup(x["hive"], path, x["name"])
            util.reg_set(x["hive"], path, x["name"], "BINARY", ENABLED if new else DISABLED)
        except OSError as e:
            self.app.log(f"Değiştirilemedi: {e}. Yönetici izni gerekebilir.", "bad")
            return
        store.history.add(f"Başlangıç: {it.title} {'açıldı' if new else 'kapatıldı'}", x["cmd"],
                          {"kind": "reg", "ops": [backup]})
        it.state = new
        self.lp.update_item(it)
        self.app.log(f"{it.title} başlangıçta {'açılacak' if new else 'açılmayacak'}.", "ok")
        if self.lp.selected == it.key:
            self.refresh_detail()

    def delete(self, it):
        x = it.data
        if not confirm(self.app, "Kaydı sil", f"'{it.title}' başlangıç kaydı silinsin mi?", "Sil", danger=True):
            return
        try:
            if x["kind"] == "reg":
                backup = store.reg_backup(x["hive"], x["path"], x["name"])
                util.reg_del(x["hive"], x["path"], x["name"])
                store.history.add(f"Başlangıç kaydı silindi: {it.title}", x["cmd"], {"kind": "reg", "ops": [backup]})
            else:
                os.remove(x["cmd"])
                store.history.add(f"Başlangıç kısayolu silindi: {it.title}", x["cmd"])
        except OSError as e:
            self.app.log(f"Silinemedi: {e}", "bad")
            return
        self.app.log(f"{it.title} kaydı silindi.", "ok")
        self.lp.selected = None
        self.reload(quiet=True)
