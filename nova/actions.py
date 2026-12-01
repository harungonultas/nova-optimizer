"""Birden fazla sayfanın kullandığı sistem işlemleri: güç planları, servisler, geri yükleme noktası."""
import re

import psutil

from . import store, util

GUID_RE = re.compile(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})")

PLAN_BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"
PLAN_HIGH = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
PLAN_SAVER = "a1841308-3541-4fab-bc81-f71556f20b4a"
PLAN_ULTIMATE_TEMPLATE = "e9a42b02-d5df-448d-aa00-03f14749eb61"


# ---------------------------------------------------------------- güç planları
def power_plans():
    """[{guid, name, active}] — powercfg /list çıktısı dilden bağımsız ayrıştırılır."""
    rc, out = util.run(["powercfg", "/list"])
    plans = []
    for line in out.splitlines():
        m = GUID_RE.search(line)
        if not m:
            continue
        nm = re.search(r"\((.+?)\)", line[m.end():])
        plans.append({"guid": m.group(1).lower(), "name": nm.group(1) if nm else m.group(1),
                      "active": line.rstrip().endswith("*")})
    return plans


def active_plan():
    rc, out = util.run(["powercfg", "/getactivescheme"])
    m = GUID_RE.search(out)
    return m.group(1).lower() if m else None


def set_plan(guid):
    rc, out = util.run(["powercfg", "/setactive", guid])
    return rc == 0 and active_plan() == guid.lower(), out


def find_ultimate(plans=None):
    for p in plans or power_plans():
        n = p["name"].lower()
        if "ultimate" in n or "nihai" in n or p["guid"] == PLAN_ULTIMATE_TEMPLATE:
            return p
    return None


def add_ultimate():
    rc, out = util.run(["powercfg", "-duplicatescheme", PLAN_ULTIMATE_TEMPLATE])
    m = GUID_RE.search(out)
    return m.group(1).lower() if (rc == 0 and m) else None


# ---------------------------------------------------------------- servisler
def service_status(name):
    try:
        return psutil.win_service_get(name).status()
    except Exception:
        return None


def service_start_type(name):
    try:
        return psutil.win_service_get(name).start_type()
    except Exception:
        return None


def stop_service(name):
    rc, out = util.run(["net", "stop", name, "/y"], timeout=60)
    return service_status(name) != "running", out


def start_service(name):
    rc, out = util.run(["net", "start", name], timeout=60)
    return service_status(name) == "running", out


START_MAP = {"automatic": "auto", "manual": "demand", "disabled": "disabled"}


def set_start_type(name, start):
    """start: automatic | manual | disabled"""
    rc, out = util.run(["sc", "config", name, "start=", START_MAP[start]])
    return rc == 0, out


# ---------------------------------------------------------------- geri yükleme noktası
_restore_done = {"session": False}


def create_restore_point(desc="NOVA Optimizer"):
    desc = desc.replace("'", "")[:60]
    script = (
        "$k='HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\SystemRestore';"
        "$old=(Get-ItemProperty $k -Name SystemRestorePointCreationFrequency -EA SilentlyContinue)."
        "SystemRestorePointCreationFrequency;"
        "Set-ItemProperty $k SystemRestorePointCreationFrequency 0 -Type DWord;"
        "try { Enable-ComputerRestore -Drive \"$env:SystemDrive\\\" -EA SilentlyContinue;"
        f"Checkpoint-Computer -Description '{desc}' -RestorePointType MODIFY_SETTINGS; 'OK' }}"
        "finally { if($null -eq $old){Remove-ItemProperty $k SystemRestorePointCreationFrequency -EA SilentlyContinue}"
        " else {Set-ItemProperty $k SystemRestorePointCreationFrequency $old} }"
    )
    rc, out = util.ps(script, timeout=300)
    ok = rc == 0 and "OK" in out
    if ok:
        _restore_done["session"] = True
        store.history.add("Geri yükleme noktası oluşturuldu", desc)
    return ok, out


def ensure_restore_point(app, reason):
    """Ayar açıksa oturumda bir kez geri yükleme noktası oluşturur. Arka plan iş parçacığında çağrılır."""
    if _restore_done["session"] or not store.config.get("restore_point_auto") or not util.is_admin():
        return
    app.log("Geri yükleme noktası oluşturuluyor (bir dakika sürebilir)…")
    job = app.jobs.start("Geri yükleme noktası")
    try:
        ok, out = create_restore_point(f"NOVA: {reason}")
    finally:
        job.finish()
    if ok:
        app.log("Geri yükleme noktası oluşturuldu.", "ok")
    else:
        _restore_done["session"] = True  # her işlemde tekrar denemeyelim
        app.log("Geri yükleme noktası oluşturulamadı (Sistem Koruması kapalı olabilir). İşleme devam ediliyor.", "warn")
