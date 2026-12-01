"""Hızlı, wmic gerektirmeyen sistem bilgisi (kayıt defteri + psutil)."""
import platform
import re
import time
import winreg

import psutil

from . import util

HKLM = winreg.HKEY_LOCAL_MACHINE


def _v(path, name, default=""):
    ok, val, _ = util.reg_get("HKLM", path, name)
    return str(val).strip() if ok and val is not None else default


def os_name():
    cv = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    name = _v(cv, "ProductName", platform.system())
    build = _v(cv, "CurrentBuildNumber", platform.version())
    ubr = _v(cv, "UBR")
    disp = _v(cv, "DisplayVersion")
    try:
        if int(build) >= 22000:
            name = name.replace("Windows 10", "Windows 11")
    except ValueError:
        pass
    b = f"{build}.{ubr}" if ubr else build
    return f"{name} {disp}".strip() + f" (derleme {b})"


def cpu_name():
    return _v(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString", platform.processor())


def board():
    p = r"HARDWARE\DESCRIPTION\System\BIOS"
    man = _v(p, "BaseBoardManufacturer")
    prod = _v(p, "BaseBoardProduct")
    s = f"{man} {prod}".strip()
    return s or "Okunamadı"


def bios():
    p = r"HARDWARE\DESCRIPTION\System\BIOS"
    ven = _v(p, "BIOSVendor")
    ver = _v(p, "BIOSVersion")
    date = _v(p, "BIOSReleaseDate")
    return " ".join(x for x in (ven, ver, f"({date})" if date else "") if x) or "Okunamadı"


def system_model():
    p = r"HARDWARE\DESCRIPTION\System\BIOS"
    return f"{_v(p, 'SystemManufacturer')} {_v(p, 'SystemProductName')}".strip()


def gpus():
    base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    out = []
    for sub in util.reg_subkeys(HKLM, base):
        if not re.fullmatch(r"\d{4}", sub):
            continue
        name = _v(base + "\\" + sub, "DriverDesc")
        if name and "Basic Display" not in name and "Remote" not in name and name not in out:
            ver = _v(base + "\\" + sub, "DriverVersion")
            out.append(name + (f"  ·  sürücü {ver}" if ver else ""))
    return out


def uptime_text():
    secs = int(time.time() - psutil.boot_time())
    d, rem = divmod(secs, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    parts = []
    if d:
        parts.append(f"{d} gün")
    if h:
        parts.append(f"{h} sa")
    parts.append(f"{m} dk")
    return " ".join(parts)


def disks():
    out = []
    for p in psutil.disk_partitions(all=False):
        if "cdrom" in p.opts or not p.fstype:
            continue
        try:
            u = psutil.disk_usage(p.mountpoint)
        except Exception:
            continue
        out.append({"mount": p.mountpoint, "fs": p.fstype, "total": u.total, "free": u.free, "percent": u.percent})
    return out


def battery():
    try:
        return psutil.sensors_battery()
    except Exception:
        return None
