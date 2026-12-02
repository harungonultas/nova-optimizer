"""Yerel disk analizlerinin sınırlı klasör geçmişi."""
import os
import threading
from datetime import datetime

from . import store

MAX_SCANS = 32
MAX_FOLDERS = 256
_lock = threading.Lock()


def location(path):
    return os.path.normcase(os.path.abspath(path))


def record(path, entries, cancelled, errors):
    folders = [(name, size) for name, size, isdir in entries if isdir]
    scan = {"root": location(path), "time": datetime.now().isoformat(timespec="seconds"),
            "cancelled": cancelled, "errors": errors, "limited": len(folders) > MAX_FOLDERS,
            "folders": folders[:MAX_FOLDERS]}
    with _lock:
        previous = store.config.get("folder_scans") or []
        store.config.set("folder_scans", (previous + [scan])[-MAX_SCANS:])
    return scan


def scans_for(path):
    root = location(path)
    return [row for row in (store.config.get("folder_scans") or []) if row["root"] == root]


def status(scan):
    if scan["cancelled"]:
        return "Durduruldu"
    if scan["errors"]:
        return f"Eksik · {scan['errors']} okuma hatası"
    if scan["limited"]:
        return f"En büyük {MAX_FOLDERS} klasör"
    return "Tam"


def changes(before, after):
    """Eksik ölçümlerde kesin fark üretme. Kırpılmış listelerde yalnızca ortak adları kullan."""
    if before["root"] != after["root"] or any(s["cancelled"] or s["errors"] for s in (before, after)):
        raise ValueError("Karşılaştırma için aynı konumdan iki hatasız tarama seç.")
    a, b = ({name: size for name, size in scan["folders"]} for scan in (before, after))
    names = a.keys() & b.keys() if before["limited"] or after["limited"] else a.keys() | b.keys()
    rows = [(name, b.get(name, 0) - a.get(name, 0)) for name in names if b.get(name) != a.get(name)]
    return sorted(rows, key=lambda row: (-row[1], row[0]))
