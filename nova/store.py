"""Ayarlar, işlem geçmişi (geri alma) ve günlük dosyası."""
import json
import os
import threading
import time
import uuid

from . import util

APPDIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "NOVA")
os.makedirs(APPDIR, exist_ok=True)
CONFIG_PATH = os.path.join(APPDIR, "config.json")
HISTORY_PATH = os.path.join(APPDIR, "history.json")
STATE_PATH = os.path.join(APPDIR, "state.json")
LOG_PATH = os.path.join(APPDIR, "nova.log")

DEFAULTS = {
    "accent": "Amber",
    "update_repo": "harungonultas/nova-optimizer",
    "restore_point_auto": True,
    "log_to_file": True,
    "minimize_to_tray": True,
    "close_to_tray": False,
    "tray_hint_shown": False,
    "game_steps": {"spooler": True, "sysmain": True, "wsearch": False, "plan": True, "dvr": True},
    "clean_selected": None,
}

_lock = threading.RLock()
SESSION_ID = uuid.uuid4().hex


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


class Config:
    def __init__(self):
        self.data = dict(DEFAULTS)
        self.data.update(_load(CONFIG_PATH, {}))

    def get(self, key):
        return self.data.get(key, DEFAULTS.get(key))

    def set(self, key, value):
        self.update({key: value})

    def update(self, values):
        with _lock:
            updated = {**self.data, **values}
            _save(CONFIG_PATH, updated)
            self.data = updated


config = Config()


def load_state():
    return _load(STATE_PATH, {})


def save_state(state):
    with _lock:
        _save(STATE_PATH, state)


def write_log(line):
    if not config.get("log_to_file"):
        return
    try:
        with _lock, open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


class History:
    """Her değişikliği ve nasıl geri alınacağını saklar."""

    def __init__(self):
        self.items = _load(HISTORY_PATH, [])
        self.listeners = []
        self._undo_lock = threading.RLock()

    def _commit(self):
        with _lock:
            _save(HISTORY_PATH, self.items[-500:])
        for fn in list(self.listeners):
            try:
                fn()
            except Exception:
                pass

    def add(self, title, detail="", undo=None, tag=None, *, reinstall=None):
        e = {"id": uuid.uuid4().hex[:10], "time": time.strftime("%Y-%m-%d %H:%M:%S"),
             "session": SESSION_ID, "title": title, "detail": detail, "undo": undo, "undone": False, "tag": tag}
        if reinstall:
            e["reinstall"] = reinstall
        with _lock:
            self.items.append(e)
            try:
                self._commit()
            except OSError:
                self.items.pop()
                raise
        util.warm_clear()
        return e

    def last_for_tag(self, tag):
        for e in reversed(self.items):
            if e.get("tag") == tag and e.get("undo") and not e.get("undone"):
                return e
        return None

    def undo(self, entry):
        """Kaydı geri alır. (başarılı, mesaj) döndürür."""
        with self._undo_lock:
            u = entry.get("undo")
            if not u or entry.get("undone") or entry not in self.items:
                return False, "Bu işlem geri alınamaz ya da zaten geri alındı."
            ok, msg = apply_undo(u)
            if ok:
                entry["undone"] = True
                self._commit()
            return ok, msg

    def undo_selected(self, session, selected):
        """Restore settings newest-first, keeping later unselected edits intact."""
        rows = []
        newer = set()
        with self._undo_lock:
            for entry in reversed(list(self.items)):
                if entry.get("undone"):
                    continue
                targets = setting_targets(entry.get("undo") or {})
                if entry.get("session") == session and entry["id"] in selected and targets:
                    if targets & newer:
                        ok, msg = False, "Aynı ayar daha sonra değişti. Önce sonraki değişikliği geri al."
                    else:
                        ok, msg = self.undo(entry)
                    rows.append((entry["title"], ok, msg))
                    if ok:
                        continue
                newer.update(targets)
        return rows


def setting_targets(undo):
    kind = undo.get("kind")
    if kind == "reg":
        return {("reg", op["hive"].upper(), op["path"].casefold(), (op["name"] or "").casefold())
                for op in undo["ops"]}
    if kind == "config":
        return {("config", key) for key in undo["values"]}
    if kind == "multi":
        parts = [setting_targets(part) for part in undo["parts"]]
        if parts and all(parts):
            return set().union(*parts)
    return set()


def apply_undo(u):
    kind = u.get("kind")
    try:
        if kind == "config":
            with _lock:
                restore = {}
                for key, previous in u["values"].items():
                    current = config.get(key)
                    if current == previous:
                        continue
                    if current != u["expected"][key]:
                        return False, "NOVA tercihleri daha sonra değiştirildi."
                    restore[key] = previous
                if restore:
                    config.update(restore)
            return True, "NOVA tercihleri geri alındı."
        if kind == "reg":
            restore_ops = []
            for op in reversed(u["ops"]):
                if "expected" in op:
                    current = util.reg_get(op["hive"], op["path"], op["name"], strict=True)
                    original = (op["existed"], util.unjson(op["value"]), op["type"])
                    if current == original:
                        continue
                    if not current[0] or current[1] != util.unjson(op["expected"]):
                        return False, f"{op['name']} daha sonra değiştirildi. Önce son değişikliği geri al."
                restore_ops.append(op)
            for op in restore_ops:
                if op["existed"]:
                    util.reg_set(op["hive"], op["path"], op["name"], op["type"], util.unjson(op["value"]))
                else:
                    util.reg_del(op["hive"], op["path"], op["name"], strict=True)
                if op.get("cleanup_key") and not op.get("cleanup_existed", True):
                    util.reg_del_tree(op["hive"], op["cleanup_key"])
            return True, "Kayıt defteri değerleri eski haline döndü."
        if kind == "cmd":
            errors = []
            for c in u["cmds"]:
                rc, out = util.run(c)
                if rc != 0:
                    errors.append(out[:200])
            return (not errors), ("Geri alındı." if not errors else "Bazı adımlar başarısız: " + "; ".join(errors))
        if kind == "ps":
            rc, out = util.ps(u["script"])
            return rc == 0, ("Geri alındı." if rc == 0 else out[:300])
        if kind == "display":
            from . import displays
            ok = displays.set_rate(u["device"], u["hz"])
            return ok, "Yenileme hızı eski haline döndü." if ok else "Yenileme hızı değiştirilemedi."
        if kind == "multi":
            msgs = []
            ok_all = True
            for part in reversed(u["parts"]):
                ok, m = apply_undo(part)
                ok_all = ok_all and ok
                if not ok:
                    msgs.append(m)
            return ok_all, "Geri alındı." if ok_all else "; ".join(msgs)
    except Exception as e:  # noqa: BLE001
        return False, f"Geri alma hatası: {e}"
    return False, "Bilinmeyen geri alma türü."


def reg_backup(hive, path, name, cleanup_key=None, *, strict=False):
    existed, value, typ = util.reg_get(hive, path, name, strict=strict)
    op = {"hive": hive, "path": path, "name": name, "existed": existed,
          "type": typ, "value": util.jsonable(value)}
    if cleanup_key:
        op["cleanup_key"] = cleanup_key
        op["cleanup_existed"] = util.reg_key_exists(hive, cleanup_key)
    return op


history = History()
