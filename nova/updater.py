"""Güncelleme denetimi: GitHub Releases'teki son sürümü NOVA sürümüyle karşılaştırır."""
import json
import re
import time
import urllib.request

from . import VERSION, store


def _ver(s):
    return tuple(int(x) for x in re.findall(r"\d+", s or "0")[:3]) or (0,)


def due():
    """Depo ayarlıysa ve son denetimden bu yana bir gün geçtiyse True."""
    return bool(store.config.get("update_repo")) and time.time() - (store.config.get("update_checked") or 0) > 86400


def check():
    repo = (store.config.get("update_repo") or "").strip().strip("/")
    if not repo:
        return None
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "NOVA-Optimizer"})
    with urllib.request.urlopen(req, timeout=10) as r:
        data = json.load(r)
    store.config.set("update_checked", time.time())
    tag = data.get("tag_name") or ""
    asset = next((a.get("browser_download_url") for a in data.get("assets", []) if a.get("name", "").endswith(".exe")), None)
    return {"tag": tag, "newer": _ver(tag) > _ver(VERSION), "url": data.get("html_url"), "asset": asset,
            "notes": (data.get("body") or "")[:600]}
