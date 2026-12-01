"""Güç: planlar, parlaklık (bırakınca uygulanır), ekran/uyku süreleri, pil ve pil sağlık raporu."""
import os
import re

import customtkinter as ctk

from .. import actions, store, sysinfo, util
from ..theme import C, I, ui
from ..widgets import Item
from .base import ListDetailPage

PLAN_DESC = {
    actions.PLAN_BALANCED: "Windows'un önerdiği plan. İşlemci ihtiyaç olunca hızlanır, boşta tasarruf eder.",
    actions.PLAN_HIGH: "İşlemci daha yüksek hızda bekler. Biraz daha fazla güç ve ısı.",
    actions.PLAN_SAVER: "Performansı sınırlayarak pil ömrünü uzatır.",
}
TIMEOUTS = [(5, "5 dk"), (10, "10 dk"), (15, "15 dk"), (30, "30 dk"), (60, "1 saat"), (0, "Asla")]
SUB_VIDEO, VIDEOIDLE = "7516b95f-f776-4464-8c53-06167f40cc99", "3c0bc021-c8a8-4e07-a973-6b14cbcb2b7e"
SUB_SLEEP, STANDBYIDLE = "238c9fa8-0aad-41ed-83f4-97be242c8f20", "29f6c1db-86da-48c5-9fdb-f2b67b1f44da"


def _timeout(sub, setting):
    rc, out = util.run(["powercfg", "/q", "SCHEME_CURRENT", sub, setting])
    vals = re.findall(r":\s*0x([0-9a-fA-F]{8})\s*$", out, re.M)
    if len(vals) >= 2:
        ac, dc = int(vals[-2], 16), int(vals[-1], 16)
        return ac // 60, dc // 60
    return None, None


def _fmt_min(m):
    if m is None:
        return "—"
    return "Asla" if m == 0 else (f"{m} dk" if m < 60 else f"{m // 60} saat")


def _brightness():
    return util.ps_json("Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -EA SilentlyContinue | "
                       "Select-Object CurrentBrightness", timeout=20)


class PowerPage(ListDetailPage):
    key = "power"
    title = "Güç"
    glyph = I.power
    list_title = "Güç ve enerji"
    empty_glyph = I.power

    @classmethod
    def search_index(cls):
        return [("Güç planları", None), ("Ekran parlaklığı", "brightness"), ("Ekran ve uyku süreleri", "timeouts"),
                ("Pil sağlık raporu", "battery")]

    def get_chips(self):
        return [("Tümü", None), ("Planlar", lambda i: i.data.get("kind") == "plan"),
                ("Ekran ve pil", lambda i: i.data.get("kind") != "plan")]

    @classmethod
    def prefetch(cls):
        return [("power.br", _brightness)]

    def load(self):
        items = []
        plans, br = util.par(actions.power_plans, lambda: util.take("power.br", _brightness))
        plans = plans or []
        for p in plans:
            items.append(Item("plan:" + p["guid"], p["name"], "Güç planı", state=p["active"],
                              data={"kind": "plan", **p}))
        if not actions.find_ultimate(plans):
            items.append(Item("add-ultimate", "Nihai Performans planını ekle", "Gizli plan; masaüstü için",
                              badge="Ekle", badge_kind="info", data={"kind": "add"}))
        cur = br[0].get("CurrentBrightness") if br else None
        items.append(Item("brightness", "Ekran parlaklığı", "Dahili ekran" if cur is not None else "Bu ekran desteklemiyor",
                          badge=f"%{cur}" if cur is not None else None, data={"kind": "brightness", "cur": cur}))
        mon = _timeout(SUB_VIDEO, VIDEOIDLE)
        slp = _timeout(SUB_SLEEP, STANDBYIDLE)
        items.append(Item("timeouts", "Ekran ve uyku süreleri", f"Ekran {_fmt_min(mon[0])} · Uyku {_fmt_min(slp[0])} (prizde)",
                          data={"kind": "timeouts", "mon": mon, "slp": slp}))
        b = sysinfo.battery()
        items.append(Item("battery", "Pil", (f"%{b.percent:.0f} · " + ("şarj oluyor" if b.power_plugged else "pilde")) if b else "Pil bulunamadı",
                          badge=f"%{b.percent:.0f}" if b else None, badge_kind="warn" if b and b.percent < 20 else "mut",
                          data={"kind": "battery", "b": b}))
        return items

    def show_overview(self):
        d = self.dp
        d.clear()
        act = next((i for i in self.items if i.data.get("kind") == "plan" and i.state), None)
        d.h1("Güç ve enerji", f"Etkin plan: {act.title}" if act else None)
        d.p("Masaüstünde Yüksek veya Nihai Performans planı tutarlı performans sağlar. Dizüstünde pildeyken Dengeli "
            "plan çoğu zaman en iyi seçimdir; modern işlemciler zaten gerektiğinde tam hıza çıkar.")

    def show_detail(self, it, d, tok):
        k = it.data["kind"]
        if k == "plan":
            d.h1(it.title, it.data["guid"])
            d.badges([("Etkin" if it.state else "Etkin değil", "ok" if it.state else "mut")])
            g = it.data["guid"]
            d.p(PLAN_DESC.get(g) or ("İşlemcinin hiç düşük güç durumuna inmediği plan. Dizüstünde pili hızlı tüketir."
                                     if "nihai" in it.title.lower() or "ultimate" in it.title.lower()
                                     else "Üretici veya kullanıcı tarafından eklenmiş plan."))
            specs = [] if it.state else [("Etkinleştir", lambda: self.toggle(it), "primary")]
            specs.append(("Gelişmiş güç ayarları", lambda: util.open_target("powercfg.cpl")))
            d.buttons(specs)
        elif k == "add":
            d.h1(it.title)
            d.p("Windows'ta gizli gelen 'Nihai Performans' planını listeye ekler. Ekledikten sonra etkinleştirebilirsin.")
            d.buttons([("Planı ekle", self.add_ultimate, "primary")])
        elif k == "brightness":
            d.h1("Ekran parlaklığı")
            cur = it.data["cur"]
            if cur is None:
                d.note("Bu ekranın parlaklığı yazılımla ayarlanamıyor. Masaüstü monitörlerde parlaklık monitörün kendi "
                       "düğmelerinden değiştirilir.", "info")
                return
            val = ctk.CTkLabel(d, text=f"%{cur}", font=ui(22, "bold"), text_color=C.fg)
            d._pad(val, 12)
            job = {"id": None}

            def apply(v):
                util.ps("Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | "
                        f"Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1;Brightness={v}}} | Out-Null", 20)

            def moved(v):
                v = int(v)
                val.configure(text=f"%{v}")
                it.data["cur"] = v
                if job["id"]:
                    self.after_cancel(job["id"])
                job["id"] = self.after(350, lambda: util.spawn(apply, v))
            sl = ctk.CTkSlider(d, from_=0, to=100, number_of_steps=20, command=moved, button_color=C.acc,
                               progress_color=C.acc, fg_color=C.track, button_hover_color=C.acc, width=420)
            sl.set(cur)
            d._pad(sl, 8, fill=None)
            d.p("Kaydırmayı bıraktıktan kısa süre sonra uygulanır.", size=9)
        elif k == "timeouts":
            mon, slp = it.data["mon"], it.data["slp"]
            d.h1("Ekran ve uyku süreleri", "Etkin güç planına uygulanır.")
            d.kv([("Ekranı kapat (prizde)", _fmt_min(mon[0])), ("Ekranı kapat (pilde)", _fmt_min(mon[1])),
                  ("Uyku (prizde)", _fmt_min(slp[0])), ("Uyku (pilde)", _fmt_min(slp[1]))], key_w=170)
            d.h2("Ekranı kapat (prizde)")
            d.buttons([(lbl, lambda m=m: self.set_timeout("monitor-timeout-ac", m, mon[0])) for m, lbl in TIMEOUTS], top=6)
            d.h2("Uyku (prizde)")
            d.buttons([(lbl, lambda m=m: self.set_timeout("standby-timeout-ac", m, slp[0])) for m, lbl in TIMEOUTS], top=6)
        elif k == "battery":
            b = it.data["b"]
            d.h1("Pil")
            if not b:
                d.note("Bu bilgisayarda pil bulunamadı.")
                return
            left = "Şarj oluyor" if b.power_plugged else (
                f"{b.secsleft // 3600} sa {(b.secsleft % 3600) // 60} dk" if b.secsleft and b.secsleft > 0 else "Hesaplanıyor")
            d.kv([("Doluluk", f"%{b.percent:.0f}"), ("Durum", "Prizde" if b.power_plugged else "Pilde"), ("Kalan süre", left)], key_w=120)
            d.h2("Pil sağlığı")
            d.p("Windows'un pil raporu oluşturulur; tasarım kapasitesi ile şu anki tam şarj kapasitesi karşılaştırılır.")
            d.buttons([("Pil sağlık raporu oluştur", lambda: self.battery_report(d), "primary")], top=8)

    # ------------------------------------------------------------------ işlemler
    def toggle(self, it):
        if it.data.get("kind") != "plan" or it.state:
            return
        prev = actions.active_plan()

        def work():
            ok, out = actions.set_plan(it.data["guid"])
            if ok and prev:
                store.history.add(f"Güç planı: {it.title}", "", {"kind": "cmd", "cmds": [f"powercfg /setactive {prev}"]})
            return ok
        self.app.bg(work, lambda ok: (self.app.log(f"{it.title} etkin." if ok else "Plan değiştirilemedi.", "ok" if ok else "bad"),
                                      self.reload(quiet=True)))

    def add_ultimate(self):
        def work():
            g = actions.add_ultimate()
            if g:
                store.history.add("Nihai Performans planı eklendi", g, {"kind": "cmd", "cmds": [f"powercfg -delete {g}"]})
            return g
        self.app.bg(work, lambda g: (self.app.log("Nihai Performans planı eklendi." if g else
                                                  "Eklenemedi (bu Windows sürümü desteklemiyor olabilir).", "ok" if g else "bad"),
                                     self.reload(quiet=True)))

    def set_timeout(self, which, minutes, prev):
        def work():
            rc, out = util.run(["powercfg", "/change", which, str(minutes)])
            if rc == 0 and prev is not None:
                store.history.add(f"Güç süresi: {which} = {_fmt_min(minutes)}", "",
                                  {"kind": "cmd", "cmds": [f"powercfg /change {which} {prev}"]})
            return rc == 0
        self.app.bg(work, lambda ok: (self.app.log("Süre güncellendi." if ok else "Süre değiştirilemedi.", "ok" if ok else "bad"),
                                      self.reload(quiet=True)))

    def battery_report(self, d):
        path = os.path.join(store.APPDIR, "pil-raporu.html")
        self.app.log("Pil raporu oluşturuluyor…")

        def work():
            rc, out = util.run(["powercfg", "/batteryreport", "/output", path], timeout=60)
            if not os.path.exists(path):
                return None
            html = open(path, encoding="utf-8", errors="ignore").read()

            def grab(label):
                m = re.search(label + r"</span></td><td>([\d.,\s]+)mWh", html, re.I)
                return int(re.sub(r"[^\d]", "", m.group(1))) if m else None
            cyc = re.search(r"CYCLE COUNT</span></td><td>\s*([\d.,]+|-)", html, re.I)
            return grab("DESIGN CAPACITY"), grab("FULL CHARGE CAPACITY"), (cyc.group(1) if cyc else "—")

        def done(res):
            if not res:
                self.app.log("Pil raporu oluşturulamadı.", "bad")
                return
            design, full, cycles = res
            rows = [("Tasarım kapasitesi", f"{design:,} mWh".replace(",", ".") if design else "—"),
                    ("Tam şarj kapasitesi", f"{full:,} mWh".replace(",", ".") if full else "—"),
                    ("Şarj döngüsü", cycles)]
            if design and full:
                h = full / design * 100
                rows.insert(0, ("Pil sağlığı", f"%{h:.0f}"))
                self.app.log(f"Pil sağlığı %{h:.0f}.", "ok" if h >= 80 else "warn")
            self.dp.kv(rows, key_w=170)
            self.dp.buttons([("Raporun tamamını aç", lambda: util.open_target(path))], top=10)
        self.app.bg(work, done)
