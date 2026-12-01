"""Riskli bölüm: kullanıcının açıkça istediği, genelde önerilmeyen ayar ve araçlar.

Her biri: neden önerilmediği yazılır, uygulamadan önce onay istenir, mümkün olan her şey geri alınabilir.
"""
import ctypes
import os
import time
import winreg
from ctypes import wintypes

import psutil

from .. import actions, store, util
from ..theme import C
from ..tweaks_data import DW, HKLM, SZ, Tweak
from ..widgets import Item, confirm
from .base import ListDetailPage
from .tweaks import apply_tweak, revert_tweak

MM = r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management"
MMCSS = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile"


# ------------------------------------------------------------------ özel ayarlar
def _wu_off(mode):
    if mode == "describe":
        return ('reg add "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate\\AU" /v NoAutoUpdate /t REG_DWORD /d 1 /f\n'
                "sc config wuauserv start= disabled  &  net stop wuauserv\nsc config UsoSvc start= disabled  &  net stop UsoSvc")
    if mode == "check":
        return actions.service_start_type("wuauserv") == "disabled"
    op = store.reg_backup("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU", "NoAutoUpdate")
    util.reg_set("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU", "NoAutoUpdate", "DWORD", 1)
    prev = {s: actions.START_MAP.get(actions.service_start_type(s) or "manual", "demand") for s in ("wuauserv", "UsoSvc")}
    for s in ("wuauserv", "UsoSvc"):
        util.run(["sc", "config", s, "start=", "disabled"])
        util.run(["net", "stop", s, "/y"], 60)
    ok = actions.service_start_type("wuauserv") == "disabled"
    undo = {"kind": "multi", "parts": [{"kind": "reg", "ops": [op]},
                                       {"kind": "cmd", "cmds": [f"sc config {s} start= {v}" for s, v in prev.items()]
                                        + ["net start wuauserv"]}]}
    return ok, ("Windows Update kapatıldı." if ok else "Windows Update hizmeti kapatılamadı."), undo


def _defender_off(mode):
    if mode == "describe":
        return "Set-MpPreference -DisableRealtimeMonitoring $true"
    if mode == "check":
        d = util.ps_json("Get-MpComputerStatus | Select-Object RealTimeProtectionEnabled", 30)
        return bool(d) and d[0].get("RealTimeProtectionEnabled") is False
    util.ps("Set-MpPreference -DisableRealtimeMonitoring $true", 60)
    time.sleep(2)
    if _defender_off("check"):
        return True, "Defender gerçek zamanlı koruması kapatıldı.", {"kind": "ps", "script": "Set-MpPreference -DisableRealtimeMonitoring $false"}
    return False, ("Kapatılamadı: Kurcalama Koruması açık. Önce Windows Güvenliği > Virüs ve tehdit koruması > Ayarları "
                   "yönet bölümünden Kurcalama Koruması'nı kapat, sonra tekrar dene."), None


def _pagefile_off(mode):
    if mode == "describe":
        return ("Set-CimInstance Win32_ComputerSystem AutomaticManagedPagefile=$false\n"
                "Get-CimInstance Win32_PageFileSetting | Remove-CimInstance")
    if mode == "check":
        d = util.ps_json("[pscustomobject]@{A=(Get-CimInstance Win32_ComputerSystem).AutomaticManagedPagefile;"
                         "N=@(Get-CimInstance Win32_PageFileSetting).Count}", 30)
        return bool(d) and d[0].get("A") is False and not d[0].get("N")
    # Önceki durumu sakla: otomatik yönetim + elle ayarlanmış sayfa dosyaları (ör. D: üzerinde sabit boyut)
    prev = (util.ps_json("[pscustomobject]@{A=(Get-CimInstance Win32_ComputerSystem).AutomaticManagedPagefile;"
                         "F=@(Get-CimInstance Win32_PageFileSetting | Select-Object Name,InitialSize,MaximumSize)}", 30) or [{}])[0]
    rc, out = util.ps("$cs=Get-CimInstance Win32_ComputerSystem; Set-CimInstance -InputObject $cs -Property "
                      "@{AutomaticManagedPagefile=$false}; Get-CimInstance Win32_PageFileSetting | Remove-CimInstance", 60)
    parts = []
    for f in prev.get("F") or []:
        name = str(f.get("Name") or "").replace("'", "''")
        if name:
            parts.append(f"New-CimInstance -ClassName Win32_PageFileSetting -Property @{{Name='{name}';"
                         f"InitialSize=[uint32]{int(f.get('InitialSize') or 0)};MaximumSize=[uint32]{int(f.get('MaximumSize') or 0)}}} | Out-Null")
    auto = "$true" if prev.get("A") is not False else "$false"
    undo = ("Set-CimInstance -InputObject (Get-CimInstance Win32_ComputerSystem) -Property "
            f"@{{AutomaticManagedPagefile={auto}}}" + ("; " + "; ".join(parts) if parts else ""))
    return rc == 0, ("Sayfa dosyası kapatıldı. Yeniden başlatınca geçerli olur." if rc == 0 else out[:200]), \
        {"kind": "ps", "script": undo}


RISKY = [
    Tweak("spectre", "Spectre/Meltdown korumasını kapat", "Riskli",
          "İşlemci açıklarına karşı yazılım korumalarını kapatır.",
          [(HKLM, MM, "FeatureSettingsOverride", DW, 3), (HKLM, MM, "FeatureSettingsOverrideMask", DW, 3)],
          risk="care", restart="reboot", defaults={"FeatureSettingsOverride": None, "FeatureSettingsOverrideMask": None},
          note="Neden önerilmez: modern işlemcilerde (Intel 10. nesil+, Ryzen 3000+) donanım düzeltmeleri olduğu için "
               "kazanç %0–3'tür; eski işlemcilerde biraz daha fazla olabilir. Karşılığında tarayıcıdaki bir web sayfası "
               "bile şifre ve bellek içeriği okuyabilir hale gelir."),
    Tweak("wuoff", "Windows Update'i tamamen kapat", "Riskli", "Otomatik güncellemeleri ve güncelleme hizmetini kapatır.",
          risk="care", check=lambda: _wu_off("check"), apply=_wu_off,
          note="Neden önerilmez: güvenlik açıkları kapanmaz; birkaç ay içinde bilgisayar bilinen saldırılara açık hale "
               "gelir. Windows 'Update Medic' hizmetiyle bu ayarı zamanla geri alabilir (Tanılama > Geri dönen ayarlar). "
               "Daha iyisi: İnce Ayarlar > Güncelleme denetimi profili."),
    Tweak("defoff", "Defender gerçek zamanlı korumasını kapat", "Riskli",
          "Microsoft Defender'ın dosyaları açılırken taramasını kapatır.",
          risk="care", check=lambda: _defender_off("check"), apply=_defender_off,
          note="Neden önerilmez: indirdiğin her dosya taranmadan çalışır. Windows, korumayı bir süre sonra kendiliğinden "
               "yeniden açar. Kurcalama Koruması açıksa kapatılamaz. Oyun performansına etkisi genelde ölçülemeyecek kadar küçüktür."),
    Tweak("pagefile", "Sayfa dosyasını (pagefile) kapat", "Riskli", "Sanal belleği tamamen kapatır.",
          risk="care", restart="reboot", check=lambda: _pagefile_off("check"), apply=_pagefile_off,
          note="Neden önerilmez: RAM dolduğunda programlar uyarısız çöker; bazı oyunlar, Adobe programları ve sanal "
               "makineler sayfa dosyası olmadan açılmaz. Mavi ekranda döküm dosyası da oluşturulamaz. Bol RAM olsa bile kazanç yoktur."),
    Tweak("booster", "FPS/Ping Booster ayar paketi", "Riskli",
          "İnternette 'FPS artırır, ping düşürür' diye dolaşan kayıt defteri ayarlarının tamamı: ağ kısıtlama endeksi, "
          "MMCSS oyun önceliği, Win32PrioritySeparation, güç kısıtlamasını kapatma.",
          [(HKLM, MMCSS, "NetworkThrottlingIndex", DW, 0xFFFFFFFF), (HKLM, MMCSS, "SystemResponsiveness", DW, 0),
           (HKLM, MMCSS + r"\Tasks\Games", "GPU Priority", DW, 8), (HKLM, MMCSS + r"\Tasks\Games", "Priority", DW, 6),
           (HKLM, MMCSS + r"\Tasks\Games", "Scheduling Category", SZ, "High"),
           (HKLM, MMCSS + r"\Tasks\Games", "SFIO Priority", SZ, "High"),
           (HKLM, r"SYSTEM\CurrentControlSet\Control\PriorityControl", "Win32PrioritySeparation", DW, 0x26),
           (HKLM, r"SYSTEM\CurrentControlSet\Control\Power\PowerThrottling", "PowerThrottlingOff", DW, 1)],
          risk="care", restart="reboot",
          defaults={"NetworkThrottlingIndex": 10, "SystemResponsiveness": 20, "GPU Priority": 8, "Priority": 2,
                    "Scheduling Category": "Medium", "SFIO Priority": "Normal", "Win32PrioritySeparation": 2,
                    "PowerThrottlingOff": None},
          note="Neden önerilmez: bu değerler Vista/XP dönemine ait. Modern oyunlar MMCSS kullanmaz; ölçülebilir FPS veya "
               "ping farkı genelde yoktur. Güç kısıtlamasının kapanması dizüstünde pili ve ısıyı artırır."),
]
TOOLS = [
    ("ramclean", "RAM temizleyici", "Tüm programların çalışma belleğini boşaltır ve bekleme listesini temizler.",
     "Neden önerilmez: Windows boş RAM'i önbellek olarak kullanır; 'boş RAM' boşa harcanmış RAM'dir. Temizlik sonrası "
     "programlar verilerini diskten yeniden okur ve birkaç dakika DAHA YAVAŞ çalışır. Gösterilen 'kazanç' geçicidir."),
    ("regclean", "Kayıt defteri temizleyici", "Var olmayan dosyalara işaret eden kayıt defteri girdilerini bulur ve siler.",
     "Neden önerilmez: birkaç bin geçersiz girdinin ölçülebilir performans etkisi yoktur. Yanlış silinen bir girdi "
     "programları bozabilir. NOVA yalnızca güvenli kategorileri tarar ve sildiklerini .reg dosyasına yedekler."),
    ("drivers", "Sürücü güncelleyici", "Windows Update kataloğundaki eksik/yeni sürücüleri bulur ve kurar.",
     "Neden dikkat: üçüncü taraf 'driver updater' programları yanlış sürücü kurabilir; NOVA yalnızca Microsoft'un "
     "kataloğunu kullanır. Yine de ekran kartı sürücüsünü üreticinin sitesinden kurmak daha iyidir. Önce geri "
     "yükleme noktası oluşturulur."),
]


# ------------------------------------------------------------------ RAM temizleyici
class LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class LUID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Luid", LUID), ("Attributes", wintypes.DWORD)]


class TOKEN_PRIVILEGES(ctypes.Structure):
    _fields_ = [("PrivilegeCount", wintypes.DWORD), ("Privileges", LUID_AND_ATTRIBUTES * 1)]


# 64-bit tanıtıcılar (HANDLE) int'e sığmaz: tüm imzaları açıkça tanımla.
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_adv = ctypes.WinDLL("advapi32", use_last_error=True)
_psapi = ctypes.WinDLL("psapi", use_last_error=True)
_ntdll = ctypes.WinDLL("ntdll")
_k32.GetCurrentProcess.restype = wintypes.HANDLE
_k32.GetCurrentProcess.argtypes = []
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k32.CloseHandle.restype = wintypes.BOOL
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_psapi.EmptyWorkingSet.restype = wintypes.BOOL
_psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
_adv.OpenProcessToken.restype = wintypes.BOOL
_adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
_adv.LookupPrivilegeValueW.restype = wintypes.BOOL
_adv.LookupPrivilegeValueW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p]
_adv.AdjustTokenPrivileges.restype = wintypes.BOOL
_adv.AdjustTokenPrivileges.argtypes = [wintypes.HANDLE, wintypes.BOOL, ctypes.c_void_p, wintypes.DWORD,
                                       ctypes.c_void_p, ctypes.c_void_p]
_ntdll.NtSetSystemInformation.restype = ctypes.c_long
_ntdll.NtSetSystemInformation.argtypes = [ctypes.c_int, ctypes.c_void_p, wintypes.ULONG]


def _enable_privilege(name):
    k32, adv = _k32, _adv
    tok = wintypes.HANDLE()
    if not adv.OpenProcessToken(k32.GetCurrentProcess(), 0x28, ctypes.byref(tok)):
        return False
    luid = LUID()
    if not adv.LookupPrivilegeValueW(None, name, ctypes.byref(luid)):
        return False
    tp = TOKEN_PRIVILEGES(1, (LUID_AND_ATTRIBUTES * 1)(LUID_AND_ATTRIBUTES(luid, 2)))
    ctypes.set_last_error(0)
    adv.AdjustTokenPrivileges(tok, False, ctypes.byref(tp), 0, None, None)
    ok = ctypes.get_last_error() == 0  # 1300 = ERROR_NOT_ALL_ASSIGNED
    k32.CloseHandle(tok)
    return ok


def ram_clean(job=None):
    before = psutil.virtual_memory().available
    k32, psapi = _k32, _psapi
    pids = psutil.pids()
    trimmed = 0
    for n, pid in enumerate(pids):
        if job and n % 20 == 0:
            job.progress(n / len(pids) * 0.8, "çalışma kümeleri")
        h = k32.OpenProcess(0x0100 | 0x0400, False, pid)
        if h:
            if psapi.EmptyWorkingSet(h):
                trimmed += 1
            k32.CloseHandle(h)
    standby = False
    if _enable_privilege("SeProfileSingleProcessPrivilege"):
        cmd = ctypes.c_int(4)  # MemoryPurgeStandbyList
        standby = _ntdll.NtSetSystemInformation(80, ctypes.byref(cmd), ctypes.sizeof(cmd)) == 0
    time.sleep(1)
    after = psutil.virtual_memory().available
    return trimmed, standby, before, after


# ------------------------------------------------------------------ kayıt defteri temizleyici
def _exists(path):
    path = os.path.expandvars((path or "").strip().strip('"'))
    if not path:
        return True
    low = path.lower()
    if low.startswith(("msiexec", "rundll32", "%")) or "\\" not in path:
        return True
    for ext in (".exe", ".dll", ".sys", ".cpl", ".ocx", ".bat", ".cmd"):
        i = low.find(ext)
        if i > 0:
            path = path[:i + len(ext)]
            break
    return os.path.exists(path)


def reg_scan():
    found = []
    HKLM_, HKCU_ = winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER
    for root, hive, base, acc in ((HKLM_, "HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", winreg.KEY_WOW64_64KEY),
                                  (HKLM_, "HKLM", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall", 0),
                                  (HKCU_, "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Uninstall", 0)):
        for sub in util.reg_subkeys(root, base, acc):
            v = util.reg_values(root, base + "\\" + sub, acc)
            us = (v.get("UninstallString") or (None,))[0]
            loc = (v.get("InstallLocation") or (None,))[0]
            if us and not _exists(us) and (not loc or not os.path.exists(str(loc))):
                found.append({"kind": "key", "path": f"{hive}\\{base}\\{sub}",
                              "label": f"Kırık kaldırma kaydı: {(v.get('DisplayName') or (sub,))[0]}"})
    for root, hive in ((HKLM_, "HKLM"), (HKCU_, "HKCU")):
        base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
        for sub in util.reg_subkeys(root, base, winreg.KEY_WOW64_64KEY):
            v = util.reg_values(root, base + "\\" + sub, winreg.KEY_WOW64_64KEY)
            exe = (v.get("") or (None,))[0]
            if exe and not _exists(str(exe)):
                found.append({"kind": "key", "path": f"{hive}\\{base}\\{sub}", "label": f"Kayıp program yolu: {sub}"})
    base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\SharedDLLs"
    for name in util.reg_values(HKLM_, base, winreg.KEY_WOW64_64KEY):
        if name and not os.path.exists(name):
            found.append({"kind": "value", "hive": "HKLM", "key": base, "name": name, "path": f"HKLM\\{base}\\{name}",
                          "label": "Var olmayan paylaşılan DLL kaydı"})
    base = r"Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\MuiCache"
    for name in util.reg_values(HKCU_, base):
        p = name.rsplit(".", 1)[0] if "." in name else name
        if "\\" in p and p[1:3] == ":\\" and not os.path.exists(p):
            found.append({"kind": "value", "hive": "HKCU", "key": base, "name": name, "path": f"HKCU\\{base}\\{name}",
                          "label": "Silinmiş programın ad önbelleği"})
    return found


def reg_fix(items, job=None):
    bdir = os.path.join(store.APPDIR, "yedek", "kayit-" + time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(bdir, exist_ok=True)
    undo_cmds, ops, ok = [], [], 0
    for n, it in enumerate(items):
        if job:
            job.progress(n / max(len(items), 1))
        try:
            if it["kind"] == "key":
                f = os.path.join(bdir, f"{n:04d}.reg")
                rc, _ = util.run(["reg", "export", it["path"], f, "/y"])
                if rc != 0:
                    continue
                hive, rest = it["path"].split("\\", 1)
                util.reg_del_tree(hive, rest)
                if not util.reg_key_exists(hive, rest):
                    undo_cmds.append(f'reg import "{f}"')
                    ok += 1
            else:
                ops.append(store.reg_backup(it["hive"], it["key"], it["name"]))
                util.reg_del(it["hive"], it["key"], it["name"])
                ok += 1
        except OSError:
            pass
    parts = ([{"kind": "cmd", "cmds": undo_cmds}] if undo_cmds else []) + ([{"kind": "reg", "ops": ops}] if ops else [])
    if parts:
        store.history.add(f"Kayıt defteri temizliği: {ok} girdi silindi", bdir, {"kind": "multi", "parts": parts})
    return ok


# ------------------------------------------------------------------ sürücü güncelleyici (Windows Update kataloğu)
DRV_SEARCH = r"""
$s=New-Object -ComObject Microsoft.Update.Session; $r=$s.CreateUpdateSearcher()
$res=$r.Search("IsInstalled=0 and Type='Driver'")
foreach($u in $res.Updates){ [pscustomobject]@{Title=$u.Title;Id=$u.Identity.UpdateID;Size=[int64]$u.MaxDownloadSize;
 Date=$u.LastDeploymentChangeTime.ToString('yyyy-MM-dd');Class=[string]$u.DriverClass;Model=[string]$u.DriverModel} }
"""


def drv_install(ids):
    idlist = ",".join(f"'{i}'" for i in ids)
    script = (r"$ids=@(" + idlist + r"); $s=New-Object -ComObject Microsoft.Update.Session; $r=$s.CreateUpdateSearcher();"
              r"$res=$r.Search(""IsInstalled=0 and Type='Driver'""); $c=New-Object -ComObject Microsoft.Update.UpdateColl;"
              r"foreach($u in $res.Updates){ if($ids -contains $u.Identity.UpdateID){ if(-not $u.EulaAccepted){$u.AcceptEula()}; [void]$c.Add($u) } };"
              r"if($c.Count -eq 0){'NONE'; exit}; $d=$s.CreateUpdateDownloader(); $d.Updates=$c; [void]$d.Download();"
              r"$i=$s.CreateUpdateInstaller(); $i.Updates=$c; $x=$i.Install(); ""RC=$($x.ResultCode) REBOOT=$($x.RebootRequired)""")
    return util.ps(script, timeout=3600)


def _risky_states():
    return [bool(v) for v in util.par(*[t.is_on for t in RISKY])]


# ------------------------------------------------------------------ sayfa
class RiskyPage(ListDetailPage):
    key = "risky"
    title = "Riskli"
    glyph = ""
    list_title = "Riskli ayarlar ve araçlar"
    searchable = False
    empty_glyph = ""

    @classmethod
    def search_index(cls):
        return [(t.title, t.id) for t in RISKY] + [(t[1], t[0]) for t in TOOLS]

    @classmethod
    def prefetch(cls):
        return [("risky.states", _risky_states)]

    def load(self):
        items = []
        for tid, title, desc, _why in TOOLS:
            items.append(Item(tid, title, desc.split(".")[0], badge="Araç", badge_kind="warn", data={"kind": "tool", "id": tid}))
        states = util.take("risky.states", _risky_states)
        for t, on in zip(RISKY, states):
            items.append(Item(t.id, t.title, "Riskli ayar" + (" · yeniden başlatma" if t.restart == "reboot" else ""),
                              state=on, data={"kind": "tweak", "t": t}))
        return items

    def show_overview(self):
        d = self.dp
        d.clear()
        d.h1("Riskli ayarlar ve araçlar")
        d.note("Bu bölümdekiler internette çok önerilir ama gerçekte ya etkisizdir ya da güvenliği ve kararlılığı "
               "bozar. Her birinin detayında nedenini okuyabilirsin. Hepsi onay ister; ayarlar Geçmiş'ten geri "
               "alınabilir ve uygulanmadan önce geri yükleme noktası oluşturulur.", "bad")

    def show_detail(self, it, d, tok):
        if it.data["kind"] == "tweak":
            t = it.data["t"]
            d.h1(t.title)
            d.badges([("Açık" if it.state else "Kapalı", "bad" if it.state else "mut"), ("Riskli", "bad"), ("Geri alınabilir", "info")]
                     + ([("Yeniden başlatma gerekir", "warn")] if t.restart == "reboot" else []))
            d.p(t.desc)
            d.note(t.note, "bad")
            d.h2("Çalıştırılacak komut")
            d.code(t.command_text())
            d.buttons([("Kapat ve eski haline döndür" if it.state else "Yine de uygula", lambda: self.toggle(it),
                        "secondary" if it.state else "danger")])
            if t.id == "defoff":
                d.buttons([("Kurcalama Koruması ayarı", lambda: util.open_target("windowsdefender://threatsettings"))], top=8)
            return
        tid = it.data["id"]
        _, title, desc, why = next(x for x in TOOLS if x[0] == tid)
        d.h1(title)
        d.p(desc)
        d.note(why, "bad" if tid != "drivers" else "warn")
        if tid == "ramclean":
            vm = psutil.virtual_memory()
            d.kv([("Kullanılabilir bellek", f"{util.fmt_bytes(vm.available)} / {util.fmt_bytes(vm.total)}")], key_w=170)
            d.buttons([("RAM'i temizle", self.run_ram, "danger")])
        elif tid == "regclean":
            d.buttons([("Taramayı başlat", lambda: self.app.job("Kayıt defteri taraması", lambda job: reg_scan(),
                                                               lambda f: self.show_reg(f)), "primary")])
        elif tid == "drivers":
            d.buttons([("Sürücü güncellemelerini ara", lambda: self.app.job(
                "Sürücü araması", lambda job: util.ps_json(DRV_SEARCH, 600), self.show_drivers), "primary")])

    def toggle(self, it):
        if it.data.get("kind") != "tweak" or it.busy:
            return
        t = it.data["t"]
        on = not it.state
        if on and not confirm(self.app, t.title, t.note + "\n\nYine de uygulansın mı?", "Uygula", danger=True):
            return
        it.busy = True
        self.lp.update_item(it)

        def work(job):
            if on:
                job.progress(None, "geri yükleme noktası")
                actions.ensure_restore_point(self.app, t.title)
            job.progress(None, t.title)
            ok, msg = apply_tweak(t) if on else revert_tweak(t)
            return ok, msg, bool(t.is_on())

        def done(r):
            ok, msg, state = r
            it.busy, it.state = False, state
            self.app.log(msg, "ok" if ok else "bad")
            self.lp.update_item(it)
            self.refresh_detail()
        self.app.job(t.title, work, done)

    def run_ram(self):
        if not confirm(self.app, "RAM temizleyici", TOOLS[0][3] + "\n\nYine de çalıştırılsın mı?", "Temizle", danger=True):
            return

        def done(r):
            trimmed, standby, before, after = r
            gain = after - before
            self.app.log(f"{trimmed} programın belleği boşaltıldı" + (", bekleme listesi temizlendi" if standby else "")
                         + f". Kullanılabilir bellek {util.fmt_bytes(before)} → {util.fmt_bytes(after)} "
                         f"({'+' if gain >= 0 else ''}{util.fmt_bytes(gain)}).", "ok")
            store.history.add("RAM temizleyici çalıştırıldı", f"{util.fmt_bytes(before)} → {util.fmt_bytes(after)}")
            self.refresh_detail()
        self.app.job("RAM temizleyici", ram_clean, done)

    def show_reg(self, found):
        import customtkinter as ctk
        from ..theme import ui
        d = self.dp
        d.clear()
        d.h1("Kayıt defteri temizleyici", f"{len(found)} geçersiz girdi bulundu.")
        if not found:
            d.note("Temizlenecek geçersiz girdi yok.", "ok")
            return
        d.note("Silinen anahtarlar .reg dosyasına yedeklenir ve Geçmiş'ten geri yüklenebilir.", "info")
        vars_ = []
        box = d.frame(10)
        for f in found[:300]:
            v = ctk.BooleanVar(value=True)
            ctk.CTkCheckBox(box, text=f"{f['label']}\n{f['path']}", variable=v, font=ui(9), text_color=C.fg,
                            fg_color=C.acc, hover_color=C.acc, border_color=C.line2).pack(anchor="w", pady=3)
            vars_.append((v, f))

        def go():
            chosen = [f for v, f in vars_ if v.get()]
            if chosen and confirm(self.app, "Kayıt defteri temizliği", f"{len(chosen)} girdi silinecek (yedeklenerek).",
                                  "Sil", danger=True):
                self.app.job("Kayıt defteri temizliği", lambda job: reg_fix(chosen, job),
                             lambda n: (self.app.log(f"{n} kayıt defteri girdisi silindi.", "ok"), self.show_overview()))
        d.buttons([("Seçilenleri sil", go, "danger")])

    def show_drivers(self, ups):
        import customtkinter as ctk
        from ..theme import ui
        d = self.dp
        d.clear()
        d.h1("Sürücü güncellemeleri", "Kaynak: Windows Update kataloğu")
        if not ups:
            d.note("Windows Update'te kurulmamış sürücü güncellemesi yok.", "ok")
            return
        vars_ = []
        box = d.frame(10)
        for u in ups:
            v = ctk.BooleanVar(value=True)
            ctk.CTkCheckBox(box, text=f"{u['Title']}\n{u.get('Date')} · {util.fmt_bytes(u.get('Size') or 0)}", variable=v,
                            font=ui(9), text_color=C.fg, fg_color=C.acc, hover_color=C.acc, border_color=C.line2).pack(anchor="w", pady=3)
            vars_.append((v, u))

        def go():
            chosen = [u for v, u in vars_ if v.get()]
            if not chosen or not confirm(self.app, "Sürücüleri kur", f"{len(chosen)} sürücü kurulacak. Önce geri yükleme "
                                         "noktası oluşturulur.", "Kur", danger=True):
                return

            def work(job):
                job.progress(None, "geri yükleme noktası")
                actions.ensure_restore_point(self.app, "Sürücü güncellemesi")
                job.progress(None, "indiriliyor ve kuruluyor")
                return drv_install([u["Id"] for u in chosen])

            def done(r):
                rc, out = r
                ok = rc == 0 and "RC=2" in out
                store.history.add(f"Sürücü güncellemesi ({len(chosen)})", out[-200:])
                self.app.log(("Sürücüler kuruldu." if ok else f"Kurulum sonucu: {out[-160:]}")
                             + (" Yeniden başlatma gerekiyor." if "REBOOT=True" in out else ""), "ok" if ok else "warn")
            self.app.job("Sürücü kurulumu", work, done)
        d.buttons([("Seçilenleri kur", go, "danger")])
