"""Program kaldırıldıktan sonra kalan klasör, kayıt defteri, hizmet, görev ve başlangıç kalıntılarını bulur ve güvenle siler.

Güvenlik kuralları:
- Hiçbir şey otomatik silinmez; kullanıcı işaretler.
- Kayıt defteri anahtarları silinmeden önce .reg dosyasına yedeklenir (Geçmiş'ten geri yüklenebilir).
- Klasörler kalıcı silinmez, Geri Dönüşüm Kutusu'na taşınır.
- Başka bir yüklü programa ait konumlar ve genel klasörler (Microsoft, Common Files...) asla önerilmez.
"""
import ctypes
import os
import re
import time
import winreg
from ctypes import wintypes

from . import store, util

GENERIC = {"microsoft", "windows", "common files", "commonfiles", "microsoft shared", "packages", "temp", "programs",
           "intel", "amd", "nvidia", "nvidia corporation", "realtek", "google", "mozilla", "adobe", "oracle", "apple",
           "windowsapps", "installer", "package cache", "system32", "classes", "policies", "wow6432node", "clients",
           "software", "registeredapplications", "microsoft corporation", "inc", "ltd", "llc", "corporation", "the"}
NOISE = re.compile(r"\((?:x64|x86|64-bit|32-bit|[a-z]{2}-[a-z]{2}|.*?bit.*?)\)|\bv?\d+(?:\.\d+)+\b|\b(x64|x86|64-bit|32-bit)\b", re.I)


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower().replace("ı", "i"))


GENERIC_N = {re.sub(r"[^a-z0-9]", "", g) for g in GENERIC} | {
    "python", "java", "opera", "visual", "microsoftvisual", "steam", "nvidia", "intel", "amd", "realtek", "dell", "hp",
    "lenovo", "asus", "msi", "razer", "logitech", "corsair", "adobe", "autodesk", "jetbrains", "mozilla", "google",
    "windows", "update", "driver", "drivers", "tools", "common", "data", "cache", "local", "roaming", "users", "public"}


def candidates(app, installed=()):
    """Program için aranacak ad varyantları. (tam_adlar, ilk_kelime) döndürür; başka yüklü programla paylaşılan adlar çıkarılır."""
    name = NOISE.sub("", app.get("name") or "").strip(" -–_")
    pub = (app.get("publisher") or "").strip()
    pub_n = norm(pub)
    full = set()
    for s in (name, name.replace(pub, "").strip(" -")):
        n = norm(s)
        if len(n) >= 4 and n not in GENERIC_N:
            full.add(n)
    first = None
    words = [w for w in re.split(r"\s+", name) if w]
    if words:
        w = norm(words[0])
        if len(w) >= 5 and w not in GENERIC_N and not (pub_n and pub_n.startswith(w)) and w not in full:
            first = w
    # Hâlâ yüklü başka bir program aynı adı taşıyorsa (Python 3.11 / 3.12 gibi) o ad kullanılamaz.
    me = norm(app.get("name"))
    others = [norm(a.get("name")) for a in installed if norm(a.get("name")) != me]
    full = {c for c in full if not any(c in o for o in others)}
    if first and any(o.startswith(first) for o in others):
        first = None
    return full, first


def _unsafe_dirs():
    env = os.environ
    vals = [env.get(k) for k in ("SystemRoot", "SystemDrive", "USERPROFILE", "ProgramFiles", "ProgramFiles(x86)",
                                 "ProgramW6432", "ProgramData", "APPDATA", "LOCALAPPDATA", "CommonProgramFiles",
                                 "CommonProgramFiles(x86)", "PUBLIC", "TEMP")]
    vals.append(os.path.join(env.get("LOCALAPPDATA", ""), "Programs"))
    vals.append(os.path.dirname(env.get("USERPROFILE", "") or ""))
    return {os.path.normpath(v).rstrip("\\").lower() for v in vals if v}


def safe_location(loc, cands):
    """Kurulum klasörü yalnızca belirli, programa ait bir alt klasörse kullanılabilir."""
    if not loc:
        return None
    loc = os.path.normpath(loc.strip('"')).rstrip("\\")
    low = loc.lower()
    if len(loc) <= 3 or not os.path.isabs(loc):
        return None
    sysroot = os.path.normpath(os.environ.get("SystemRoot", r"C:\Windows")).lower()
    if low == sysroot or low.startswith(sysroot + "\\"):
        return None
    for u in _unsafe_dirs():
        if low == u or u.startswith(low + "\\"):
            return None
    base = norm(os.path.basename(loc))
    full, first = cands
    if not (base in full or (first and base == first) or any(base.startswith(c) for c in full if len(c) >= 6)):
        return None
    return loc


def _protected_paths(installed, app):
    """Hâlâ yüklü olan diğer programların konumları."""
    me = norm(app.get("name"))
    out = []
    for a in installed:
        if norm(a.get("name")) == me:
            continue
        loc = (a.get("location") or "").strip('"').rstrip("\\").lower()
        if loc and len(loc) > 3:
            out.append(os.path.normpath(loc))
    return out


def _is_protected(path, protected):
    p = os.path.normpath(path).rstrip("\\").lower()
    for loc in protected:
        if p == loc or loc.startswith(p + "\\") or p.startswith(loc + "\\"):
            return True
    return False


def _dir_size(p):
    total = 0
    for root, _d, files in os.walk(p):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def scan(app, installed):
    """Bulunan kalıntıları [{kind, path, label, size, tick}] olarak döndürür.

    tick=True yalnızca tam ad eşleşmelerinde; ön ek eşleşmeleri, hizmetler ve yayıncı düzeyindeki öğeler işaretsiz gelir.
    """
    cands = candidates(app, installed)
    full, first = cands
    pub_n = norm(app.get("publisher"))
    pub_shared = any(norm(a.get("publisher")) == pub_n and norm(a.get("name")) != norm(app.get("name")) for a in installed)
    protected = _protected_paths(installed, app)
    found, seen = [], set()
    if not full and not first:
        return found

    def add(kind, path, label, size=0, tick=True):
        key = (kind, path.lower())
        if key not in seen:
            seen.add(key)
            found.append({"kind": kind, "path": path, "label": label, "size": size, "tick": tick})

    def match(n):
        """'exact' | 'prefix' | None"""
        if not n or n in GENERIC_N:
            return None
        if n in full or (first and n == first):
            return "exact"
        if any(n.startswith(c) and len(c) >= 6 for c in full):
            return "prefix"
        return None

    # --- kurulum klasörü
    env = os.environ
    loc = safe_location(app.get("location"), cands)
    if loc and os.path.isdir(loc) and not _is_protected(loc, protected):
        add("dir", loc, "Kurulum klasörü", _dir_size(loc))
    loc_prefix = (loc.lower() + "\\") if loc else None

    # --- klasörler
    roots = [env.get("ProgramFiles"), env.get("ProgramFiles(x86)"), env.get("ProgramData"), env.get("APPDATA"),
             env.get("LOCALAPPDATA"), os.path.join(env.get("LOCALAPPDATA", ""), "Programs"),
             os.path.join(env.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
             os.path.join(env.get("ProgramData", ""), r"Microsoft\Windows\Start Menu\Programs")]
    for root in filter(None, roots):
        try:
            entries = list(os.scandir(root))
        except OSError:
            continue
        for e in entries:
            if not e.is_dir(follow_symlinks=False):
                continue
            n = norm(e.name)
            m = match(n)
            if m and not _is_protected(e.path, protected):
                add("dir", e.path, "Klasör" if m == "exact" else "Klasör (ad benzerliği, kontrol et)", _dir_size(e.path),
                    tick=m == "exact")
            elif pub_n and n == pub_n and len(pub_n) >= 4 and n not in GENERIC_N:
                try:
                    for sub in os.scandir(e.path):
                        sm = match(norm(sub.name)) if sub.is_dir() else None
                        if sm and not _is_protected(sub.path, protected):
                            add("dir", sub.path, "Klasör", _dir_size(sub.path), tick=sm == "exact")
                    if not pub_shared and not _is_protected(e.path, protected):
                        add("dir", e.path, "Yayıncı klasörü (başka programı yok)", _dir_size(e.path), tick=False)
                except OSError:
                    pass

    # --- kayıt defteri
    reg_roots = [("HKCU", winreg.HKEY_CURRENT_USER, r"Software"), ("HKLM", winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE"),
                 ("HKLM", winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node")]
    for hive, root, base in reg_roots:
        for sub in util.reg_subkeys(root, base, winreg.KEY_WOW64_64KEY):
            n = norm(sub)
            m = match(n)
            if m:
                add("reg", f"{hive}\\{base}\\{sub}", "Kayıt defteri anahtarı", tick=m == "exact")
            elif pub_n and n == pub_n and n not in GENERIC_N:
                for s2 in util.reg_subkeys(root, base + "\\" + sub, winreg.KEY_WOW64_64KEY):
                    sm = match(norm(s2))
                    if sm:
                        add("reg", f"{hive}\\{base}\\{sub}\\{s2}", "Kayıt defteri anahtarı", tick=sm == "exact")
                if not pub_shared:
                    add("reg", f"{hive}\\{base}\\{sub}", "Yayıncı anahtarı (başka programı yok)", tick=False)
    if app.get("regkey"):
        for hive, base in (("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                           ("HKLM", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                           ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Uninstall")):
            if util.reg_key_exists(hive, base + "\\" + app["regkey"]):
                add("reg", f"{hive}\\{base}\\{app['regkey']}", "Artık kaldırma kaydı")

    # --- başlangıç kayıtları
    for hive, path in (("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Run"),
                       ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"),
                       ("HKLM", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run")):
        for name, (cmd, _t) in util.reg_values(util.HIVES[hive], path, winreg.KEY_WOW64_64KEY).items():
            c = str(cmd).lower().strip('"')
            by_loc = bool(loc_prefix and loc_prefix in str(cmd).lower())
            m = match(norm(name))
            if m or by_loc:
                add("run", f"{hive}\\{path}\\{name}", f"Başlangıç kaydı: {cmd}", tick=by_loc or m == "exact")

    # --- hizmetler (hiçbiri varsayılan olarak işaretli gelmez; hizmet silmenin geri dönüşü yoktur)
    try:
        import psutil
        for s in psutil.win_service_iter():
            try:
                d = s.as_dict()
            except Exception:
                continue
            binp = (d.get("binpath") or "").lower()
            if "\\windows\\" in binp and not (loc_prefix and loc_prefix in binp):
                continue
            by_loc = bool(loc_prefix and loc_prefix in binp)
            if by_loc or match(norm(d["name"])) == "exact" or match(norm(d.get("display_name"))) == "exact":
                add("svc", d["name"], f"Hizmet: {d.get('display_name')} (silinirse geri alınamaz)", tick=False)
    except Exception:
        pass
    for t in util.ps_json("Get-ScheduledTask -EA SilentlyContinue | Where-Object { $_.TaskPath -notlike '\\Microsoft\\*' } | "
                          "Select-Object TaskName,TaskPath", timeout=40):
        m = match(norm(t.get("TaskName")))
        if m:
            add("task", (t.get("TaskPath") or "\\") + t["TaskName"], "Zamanlanmış görev", tick=m == "exact")
    return found


# ------------------------------------------------------------------ silme
class SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]


def recycle(path):
    """Geri Dönüşüm Kutusu'na taşır. Kutuya sığmayacaksa Windows kalıcı silmeden önce sorar (FOF_WANTNUKEWARNING)."""
    op = SHFILEOPSTRUCTW()
    op.wFunc = 3  # FO_DELETE
    op.pFrom = path + "\0\0"
    op.fFlags = 0x40 | 0x10 | 0x4000  # ALLOWUNDO | NOCONFIRMATION | WANTNUKEWARNING
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not os.path.exists(path)


def _ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def remove(items, tick=None):
    """Seçilen kalıntıları siler. (silinen, başarısız_listesi) döndürür."""
    bdir = os.path.join(store.APPDIR, "yedek", time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(bdir, exist_ok=True)
    ok_n, fails, undo = 0, [], []
    for n, it in enumerate(items):
        if tick:
            tick(n / max(len(items), 1), it["path"])
        k, p = it["kind"], it["path"]
        try:
            if k == "dir":
                good = recycle(p)
            elif k == "reg":
                f = os.path.join(bdir, f"{n:03d}.reg")
                rc, out = util.run(["reg", "export", p, f, "/y"])
                if rc != 0:
                    fails.append(f"{p}: yedeklenemedi, silinmedi")
                    continue
                undo.append(f'reg import "{f}"')  # kısmi silmede de geri yüklenebilsin
                hive, rest = p.split("\\", 1)
                util.reg_del_tree(hive, rest)
                good = not util.reg_key_exists(hive, rest)
            elif k == "run":
                hive, rest = p.split("\\", 1)
                path, name = rest.rsplit("\\", 1)
                op = store.reg_backup(hive, path, name)
                util.reg_del(hive, path, name)
                good = not util.reg_get(hive, path, name)[0]
                if good:
                    store.history.add(f"Kalıntı başlangıç kaydı silindi: {name}", p, {"kind": "reg", "ops": [op]})
            elif k == "svc":
                util.run(["sc", "stop", p])
                rc, out = util.run(["sc", "delete", p])
                good = rc == 0
            elif k == "task":
                path, name = p.rsplit("\\", 1)
                rc, out = util.ps(f"Unregister-ScheduledTask -TaskName {_ps_quote(name)} -TaskPath {_ps_quote(path + chr(92))} "
                                  "-Confirm:$false")
                good = rc == 0
            else:
                good = False
        except Exception as e:  # noqa: BLE001
            good = False
            fails.append(f"{p}: {e}")
            continue
        if good:
            ok_n += 1
        else:
            fails.append(f"{p}: silinemedi (kullanımda ya da izin yok)")
    if undo:
        store.history.add(f"Kalıntı temizliği: {len(undo)} kayıt defteri anahtarı", bdir, {"kind": "cmd", "cmds": undo})
    store.history.add(f"Kalıntı temizliği: {ok_n} öğe silindi", "Klasörler Geri Dönüşüm Kutusu'na taşındı.\n" + "\n".join(fails))
    return ok_n, fails
