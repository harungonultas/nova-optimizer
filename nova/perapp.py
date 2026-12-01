"""Program başına ayarlar: ekran kartı tercihi (DirectX) ve kalıcı işlem önceliği (IFEO PerfOptions)."""
import os
import winreg

from . import store, util

GPU_KEY = r"Software\Microsoft\DirectX\UserGpuPreferences"
IFEO = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options"
GPU_TR = {0: "Windows karar versin", 1: "Güç tasarrufu (dahili GPU)", 2: "Yüksek performans (harici GPU)"}
PRIO = {1: "Düşük", 5: "Normalin altı", 2: "Normal", 6: "Normalin üstü", 3: "Yüksek"}


def gpu_prefs():
    out = {}
    for name, (val, _t) in util.reg_values(winreg.HKEY_CURRENT_USER, GPU_KEY).items():
        try:
            pref = int(str(val).split("GpuPreference=")[1].split(";")[0])
        except (IndexError, ValueError):
            pref = 0
        out[name] = pref
    return out


def set_gpu(exe, pref):
    op = store.reg_backup("HKCU", GPU_KEY, exe)
    if pref == 0:
        util.reg_del("HKCU", GPU_KEY, exe)
    else:
        util.reg_set("HKCU", GPU_KEY, exe, "SZ", f"GpuPreference={pref};")
    store.history.add(f"GPU tercihi: {os.path.basename(exe)} → {GPU_TR[pref]}", exe, {"kind": "reg", "ops": [op]})


def priorities():
    out = {}
    for sub in util.reg_subkeys(winreg.HKEY_LOCAL_MACHINE, IFEO, winreg.KEY_WOW64_64KEY):
        ok, val, _ = util.reg_get("HKLM", f"{IFEO}\\{sub}\\PerfOptions", "CpuPriorityClass")
        if ok:
            out[sub] = int(val)
    return out


def set_priority(exe_name, cls):
    """cls None ise kalıcı öncelik kaldırılır."""
    path = f"{IFEO}\\{exe_name}\\PerfOptions"
    op = store.reg_backup("HKLM", path, "CpuPriorityClass", cleanup_key=f"{IFEO}\\{exe_name}")
    if cls is None:
        util.reg_del("HKLM", path, "CpuPriorityClass")
        if not util.reg_values(winreg.HKEY_LOCAL_MACHINE, path, winreg.KEY_WOW64_64KEY):
            util.reg_del_tree("HKLM", path)
    else:
        util.reg_set("HKLM", path, "CpuPriorityClass", "DWORD", int(cls))
    store.history.add(f"Kalıcı öncelik: {exe_name} → {PRIO.get(cls, 'varsayılan')}", "", {"kind": "reg", "ops": [op]})
