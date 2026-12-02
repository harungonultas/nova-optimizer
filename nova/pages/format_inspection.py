"""Salt okunur envanter, sürücü ve yeniden başlatma kontrolleri."""
from datetime import datetime
import json
from pathlib import Path
import re
import winreg

import psutil

from .. import store, util
from ..tweaks_data import TWEAKS
from .apps import win32_apps
from .risky import RISKY
from .setup_catalog import CATALOG


def read_rows(query):
    rc, output = util.ps(f"ConvertTo-Json -InputObject @({query}) -Compress -Depth 3", timeout=60)
    if rc:
        raise OSError(output[:350] or "Windows sorgusu tamamlanamadı.")
    rows = json.loads(output)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Windows beklenmeyen biçimde yanıt verdi.")
    return rows


ALIASES = {"VLC media player": "VideoLAN.VLC", "Microsoft Visual Studio Code": "Microsoft.VisualStudioCode",
           "Microsoft PowerToys": "Microsoft.PowerToys", "MSTeams": "Microsoft.Teams",
           "Mozilla Thunderbird": "Mozilla.Thunderbird", "Brave Browser": "Brave.Brave"}


def match_packages(names):
    lookup = {value.casefold(): key for _, name, key in CATALOG for value in (name, key)}
    lookup.update({name.casefold(): key for name, key in ALIASES.items()})
    found = set()
    for name in names:
        if not isinstance(name, str):
            continue
        folded = name.strip().casefold()
        # Only remove version numbers and known architecture/locale markers.
        short = re.sub(r"\s+\((?:x64|x86|64-bit|32-bit|user|x(?:64|86) [a-z]{2}(?:-[a-z]{2})?)\)$", "", folded)
        base = re.sub(r"\s+v?\d+(?:\.\d+)+$", "", short)
        for variant in (folded, short, base):
            if variant in lookup:
                found.add(lookup[variant])
                break
    return found


def installed_packages():
    desktop = win32_apps()
    names = [value for app in desktop for value in (app["name"], app["regkey"])]
    message = ""
    try:
        names.extend(row["Name"] for row in read_rows("Get-AppxPackage -PackageTypeFilter Main | Select-Object Name"))
    except (OSError, ValueError) as exc:
        message = f"Mağaza uygulamaları okunamadı: {exc}"
    found = match_packages(names)
    app_paths = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
    office_apps = {"WINWORD.EXE": "Office.Word", "EXCEL.EXE": "Office.Excel", "POWERPNT.EXE": "Office.PowerPoint"}
    for exe, key in office_apps.items():
        for hive in ("HKCU", "HKLM"):
            exists, path, _ = util.reg_get(hive, app_paths + "\\" + exe, "")
            if exists and isinstance(path, str) and Path(path.strip('"')).is_file():
                found.add(key)
                break
    return found, message


def driver_issues():
    return read_rows(
        "Get-CimInstance Win32_PnPEntity -Filter 'Present = TRUE AND ConfigManagerErrorCode <> 0' | "
        "Select-Object Name,Manufacturer,PNPDeviceID,ConfigManagerErrorCode"
    )


def windows_restart():
    reasons, unknown = [], []
    checks = (
        (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending", None,
         "Windows bileşenlerinin kurulumu tamamlanacak."),
        (r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired", None,
         "Windows Update güncelleştirmeleri tamamlayacak."),
        (r"SYSTEM\CurrentControlSet\Control\Session Manager", "PendingFileRenameOperations",
         "Windows bekleyen dosya taşıma veya silme işlemlerini tamamlayacak."),
    )
    for path, value, reason in checks:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
                if value is None or any(winreg.QueryValueEx(key, value)[0] or []):
                    reasons.append(reason)
        except FileNotFoundError:
            continue
        except OSError:
            unknown.append(path.rsplit("\\", 1)[-1])
    return reasons, unknown


def nova_restart(history, boot):
    reasons = []
    reboot_tags = {f"tweak:{t.id}" for t in (*TWEAKS, *RISKY) if t.restart == "reboot"}
    for entry in history:
        if not isinstance(entry, dict) or entry.get("undone"):
            continue
        try:
            stamp = datetime.strptime(entry["time"], "%Y-%m-%d %H:%M:%S").timestamp()
        except (KeyError, TypeError, ValueError, OSError):
            continue
        if stamp < int(boot):
            continue
        title = entry.get("title") or ""
        detail = entry.get("detail") or ""
        tag = entry.get("tag")
        if tag in reboot_tags or title == "SMBv1 kapatıldı" or detail == "Yeniden başlatma gerekir":
            reasons.append(title)
        elif tag == "maintenance:feature" and detail.endswith("Yeniden başlatma gerekiyor."):
            reasons.append(detail)
        elif tag == "maintenance:setup":
            for line in detail.splitlines():
                if line.endswith((": Yeniden başlatma gerekiyor", ": Kurulum için önce Windows’u yeniden başlat")):
                    reasons.append(line)
    return list(dict.fromkeys(reasons))


def restart_report():
    windows, unknown = windows_restart()
    boot = psutil.boot_time()
    nova = nova_restart(list(store.history.items), boot)
    queue = store.config.get("setup_queue")
    queue = queue if isinstance(queue, dict) else {}
    request = queue.get("restart_request")
    if isinstance(request, dict) and type(request.get("time")) in (int, float) and request["time"] >= boot:
        for _, name, key in CATALOG:
            if request.get("package") == key and request.get("status") in (
                    "Yeniden başlatma gerekiyor", "Kurulum için önce Windows’u yeniden başlat"):
                reason = f"{name}: {request['status']}"
                if reason not in nova:
                    nova.append(reason)
    pending = queue.get("pending")
    names = [name for _, name, key in CATALOG if isinstance(pending, list) and key in pending]
    return windows, unknown, nova, names

