"""Oyun Modu: geçici olarak servisleri duraklatır, güç planını değiştirir; kapatınca her şeyi geri alır."""
import threading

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


class GameMode:
    def __init__(self, app):
        self.app = app
        self.lock = threading.Lock()
        st = store.load_state().get("game")
        self.active = bool(st)
        self.listeners = []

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
            job = self.app.jobs.start("Oyun Modu açılıyor")
            try:
                self._activate(job)
            finally:
                job.finish()
        util.spawn(work)

    def _activate(self, job):
        if True:
            with self.lock:
                if self.active:
                    return
                saved = {}
                self.app.log("Oyun Modu açılıyor…")
                steps = self.enabled_steps()
                for n, s in enumerate(steps):
                    job.progress(n / max(len(steps), 1), s["title"])
                    try:
                        if "service" in s:
                            name = s["service"]
                            if actions.service_status(name) == "running":
                                ok, _ = actions.stop_service(name)
                                saved[s["id"]] = {"service": name, "was_running": True}
                                self.app.log(f"{name} duraklatıldı." if ok else f"{name} durdurulamadı.",
                                             "ok" if ok else "warn")
                        elif s["id"] == "plan":
                            prev = actions.active_plan()
                            plans = actions.power_plans()
                            target = actions.find_ultimate(plans)
                            guid = target["guid"] if target else actions.PLAN_HIGH
                            if prev and prev != guid:
                                ok, _ = actions.set_plan(guid)
                                if ok:
                                    saved["plan"] = {"prev": prev}
                                    self.app.log("Performans güç planı etkin.", "ok")
                                else:
                                    self.app.log("Güç planı değiştirilemedi.", "warn")
                        elif s["id"] == "dvr":
                            existed, val, typ = util.reg_get(*DVR)
                            if not existed or val != 0:
                                util.reg_set(*DVR, "DWORD", 0)
                                saved["dvr"] = {"existed": existed, "value": val}
                    except Exception as e:  # noqa: BLE001
                        self.app.log(f"Oyun Modu adımı başarısız: {s['title']} ({e})", "warn")
                store.save_state({**store.load_state(), "game": saved or {"empty": True}})
                self.active = True
                self.app.log("Oyun Modu açık.", "ok")
                store.history.add("Oyun Modu açıldı", ", ".join(s["title"] for s in self.enabled_steps()))
            self._notify()

    def deactivate(self, blocking=False):
        def work():
            with self.lock:
                st = store.load_state()
                saved = st.get("game") or {}
                self.app.log("Oyun Modu kapatılıyor, ayarlar geri yükleniyor…")
                for key, info in saved.items():
                    try:
                        if "service" in info and info.get("was_running"):
                            ok, _ = actions.start_service(info["service"])
                            self.app.log(f"{info['service']} yeniden başlatıldı." if ok
                                         else f"{info['service']} başlatılamadı.", "ok" if ok else "warn")
                        elif key == "plan":
                            actions.set_plan(info["prev"])
                        elif key == "dvr":
                            if info["existed"]:
                                util.reg_set(*DVR, "DWORD", int(info["value"] or 0))
                            else:
                                util.reg_del(*DVR)
                    except Exception as e:  # noqa: BLE001
                        self.app.log(f"Geri yükleme adımı başarısız: {key} ({e})", "warn")
                st.pop("game", None)
                store.save_state(st)
                self.active = False
                self.app.log("Oyun Modu kapalı, her şey eski haline döndü.", "ok")
            self._notify()
        if blocking:
            work()
        else:
            util.spawn(work)
