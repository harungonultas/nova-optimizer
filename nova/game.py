"""Oyun Modu: geçici olarak servisleri duraklatır, güç planını değiştirir; kapatınca her şeyi geri alır."""
import os
import threading

import psutil

from . import actions, store, util

STEPS = [
    {"id": "spooler", "title": "Yazdırma kuyruğunu duraklat", "service": "Spooler",
     "desc": "Yazıcı kullanmıyorsan arka planda gereksiz çalışır. Oyun Modu kapanınca yeniden başlatılır."},
    {"id": "sysmain", "title": "SysMain (Superfetch) duraklat", "service": "SysMain",
     "desc": "Sık kullanılan programları belleğe önceden yükler. HDD'li sistemlerde oyun sırasında disk "
             "kullanımını artırabilir. SSD'de etkisi küçüktür."},
    {"id": "wsearch", "title": "Windows Arama dizinlemesini duraklat", "service": "WSearch",
     "desc": "Dosya dizinleme oyun sırasında diski ve işlemciyi meşgul edebilir. Duraklatıldığında Başlat "
             "aramasında yeni dosyalar geç görünür."},
    {"id": "plan", "title": "Yüksek/Nihai Performans planına geç",
     "desc": "İşlemcinin düşük güç durumlarına inmesini azaltır. Varsa Nihai Performans, yoksa Yüksek "
             "Performans planı etkinleşir. Kapanınca önceki plana dönülür."},
    {"id": "dvr", "title": "Arka plan oyun kaydını (Game DVR) kapat",
     "desc": "Xbox Game Bar'ın arka planda sürekli kayıt tutmasını durdurur. Kapanınca önceki ayar geri gelir."},
]

DVR = ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled")


def selected_games():
    paths = store.config.get("auto_game_paths") or []
    return {os.path.normcase(os.path.normpath(p)): os.path.normpath(p) for p in paths
            if isinstance(p, str) and os.path.isabs(p) and p.lower().endswith(".exe")}


def game_running(paths):
    if not paths:
        return False
    for proc in psutil.process_iter(["exe"], ad_value=None):
        exe = proc.info["exe"]
        if exe and os.path.normcase(os.path.normpath(exe)) in paths:
            return True
    return False


class GameMode:
    def __init__(self, app):
        self.app = app
        self.lock = threading.Lock()
        self.active = bool(store.load_state().get("game"))
        self.automatic = False
        self.suppressed = False
        self.stopping = threading.Event()
        self.monitor = None
        self.listeners = []

    def start_monitor(self):
        if self.monitor is None:
            self.monitor = util.spawn(self._monitor)

    def _monitor(self):
        while not self.stopping.is_set():
            try:
                paths = selected_games()
                running = game_running(paths)
                with self.lock:
                    if paths == selected_games() and not self.stopping.is_set():
                        self._update_running(running)
            except (OSError, psutil.Error) as exc:
                self.app.log(f"Otomatik Oyun Modu denetlenemedi: {exc}", "warn")
            self.stopping.wait(3)

    def _update_running(self, running):
        if not running:
            self.suppressed = False
            if self.automatic:
                self._restore()
        elif not self.active and not self.suppressed:
            self._activate(True)

    def shutdown(self):
        self.stopping.set()
        with self.lock:
            if self.active:
                self._restore()

    def enabled_steps(self):
        cfg = store.config.get("game_steps") or {}
        return [s for s in STEPS if cfg.get(s["id"], True)]

    def _notify(self):
        for fn in list(self.listeners):
            self.app.post(fn)

    def toggle(self):
        if self.active:
            self.deactivate()
        else:
            self.activate()

    def activate(self):
        def work():
            with self.lock:
                if self.stopping.is_set():
                    return
                if self.active:
                    self.automatic = False
                else:
                    self._activate(False)
        util.spawn(work)

    def _activate(self, automatic):
        saved = {}

        def remember(key, info):
            store.save_state({**store.load_state(), "game": {**saved, key: info}})
            saved[key] = info
            self.active = True

        steps = self.enabled_steps()
        job = self.app.jobs.start("Oyun Modu açılıyor")
        try:
            self.app.log("Oyun algılandı, Oyun Modu açılıyor…" if automatic else "Oyun Modu açılıyor…")
            for n, step in enumerate(steps):
                job.progress(n / len(steps), step["title"])
                key = step["id"]
                try:
                    if "service" in step:
                        name = step["service"]
                        if actions.service_status(name) == "running":
                            remember(key, {"service": name, "was_running": True})
                            ok, _ = actions.stop_service(name)
                            self.app.log(f"{name} duraklatıldı." if ok else f"{name} durdurulamadı.",
                                         "ok" if ok else "warn")
                    elif key == "plan":
                        prev = actions.active_plan()
                        target = actions.find_ultimate(actions.power_plans())
                        guid = target["guid"] if target else actions.PLAN_HIGH
                        if prev and prev != guid:
                            remember(key, {"prev": prev})
                            ok, _ = actions.set_plan(guid)
                            self.app.log("Performans güç planı etkin." if ok else "Güç planı değiştirilemedi.",
                                         "ok" if ok else "warn")
                    elif key == "dvr":
                        existed, val, typ = util.reg_get(*DVR, strict=True)
                        if not existed or val != 0:
                            remember(key, {"existed": existed, "value": util.jsonable(val), "type": typ})
                            util.reg_set(*DVR, "DWORD", 0)
                except Exception as exc:
                    self.app.log(f"Oyun Modu adımı başarısız: {step['title']} ({exc})", "warn")
            if not self.active:
                remember("empty", True)
            self.automatic = automatic
            self.app.log("Oyun Modu açık.", "ok")
            store.history.add("Oyun Modu otomatik açıldı" if automatic else "Oyun Modu açıldı",
                              ", ".join(s["title"] for s in steps))
        finally:
            job.finish()
            self._notify()

    def deactivate(self, blocking=False):
        def work():
            with self.lock:
                try:
                    self.suppressed = game_running(selected_games())
                except (OSError, psutil.Error):
                    self.suppressed = True
                if self.active:
                    self._restore()
        if blocking:
            work()
        else:
            util.spawn(work)

    def _restore(self):
        st = store.load_state()
        pending = dict(st.get("game") or {})
        self.app.log("Oyun Modu kapatılıyor, ayarlar geri yükleniyor…")
        for key, info in list(pending.items()):
            try:
                if key == "plan":
                    if actions.active_plan() != info["prev"] and not actions.set_plan(info["prev"])[0]:
                        raise OSError("Güç planı değiştirilemedi")
                elif key == "dvr":
                    if info["existed"]:
                        util.reg_set(*DVR, info.get("type", "DWORD"), util.unjson(info["value"]))
                    else:
                        util.reg_del(*DVR, strict=True)
                elif isinstance(info, dict) and info.get("was_running"):
                    name = info["service"]
                    if actions.service_status(name) != "running" and not actions.start_service(name)[0]:
                        raise OSError(f"{name} başlatılamadı")
                pending.pop(key)
            except Exception as exc:
                self.app.log(f"Geri yükleme adımı başarısız: {key} ({exc})", "warn")
        if pending:
            st["game"] = pending
        else:
            st.pop("game", None)
        store.save_state(st)
        self.active = bool(pending)
        self.automatic = False
        self.app.log("Bazı ayarlar geri yüklenemedi. Yeniden kapatmayı dene." if pending else "Oyun Modu kapalı.",
                     "warn" if pending else "ok")
        self._notify()
