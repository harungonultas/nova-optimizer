"""İnce ayarlar: aç/kapa anahtarı, durum okuma, yedek ve geri alma, profiller."""
from .. import actions, store, util
from ..theme import C, I
from ..tweaks_data import BY_ID, PROFILES, SZ, TWEAKS
from ..widgets import Item, confirm
from .base import ListDetailPage

CATS = ["Gizlilik", "Yapay zekâ", "Oyun", "Ağ", "Arayüz", "Sistem", "Güncelleme", "Edge"]
RESTART_TEXT = {"explorer": "Gezgin yeniden başlatılınca etkinleşir", "signout": "Oturumu kapatıp açınca etkinleşir",
                "reboot": "Yeniden başlatınca etkinleşir"}


def drifted():
    """NOVA'nın uyguladığı ama sonradan (genelde Windows güncellemesiyle) geri dönmüş ayarlar."""
    out = []
    for t in TWEAKS:
        if store.history.last_for_tag(f"tweak:{t.id}"):
            try:
                if not t.is_on():
                    out.append(t)
            except Exception:
                pass
    return out


def restart_explorer():
    util.run("taskkill /f /im explorer.exe")
    util.run("start explorer.exe", shell=True)


def apply_tweak(t, record=None):
    """(başarılı, mesaj) döndürür; geçmişe geri alma kaydı ekler."""
    grouped = record is not None
    if record is None:
        record = store.history.add
    if t._apply:
        ok, msg, undo = t._apply("apply")
        if ok:
            record(f"İnce ayar: {t.title}", msg, undo, tag=f"tweak:{t.id}")
        return ok, msg
    ops = t.ops()
    if not ops:
        return False, "Bu bilgisayarda uygulanacak bir hedef bulunamadı."
    backups = []
    try:
        for op in ops:
            hive, path, name, typ, val = op[:5]
            backup = store.reg_backup(hive, path, name, cleanup_key=op[5] if len(op) > 5 else None, strict=grouped)
            util.reg_set(hive, path, name, typ, val)
            if grouped:
                backup["expected"] = util.jsonable(val)
            backups.append(backup)
    except PermissionError:
        if backups:
            store.apply_undo({"kind": "reg", "ops": backups})
        return False, "Erişim reddedildi. NOVA'yı yönetici olarak çalıştır."
    except OSError as e:
        if backups:
            store.apply_undo({"kind": "reg", "ops": backups})
        return False, f"Kayıt defterine yazılamadı: {e}"
    record(f"İnce ayar: {t.title}", f"{len(ops)} kayıt defteri değeri değişti.",
                      {"kind": "reg", "ops": backups}, tag=f"tweak:{t.id}")
    return True, f"{t.title}: uygulandı."


def revert_tweak(t):
    entry = store.history.last_for_tag(f"tweak:{t.id}")
    if entry:
        ok, msg = store.history.undo(entry)
        return ok, (f"{t.title}: eski haline döndü." if ok else msg)
    # Geçmiş yok: Windows varsayılanına dön
    if t.id == "ultimate":
        ok, _ = actions.set_plan(actions.PLAN_BALANCED)
        return ok, "Dengeli güç planına dönüldü." if ok else "Güç planı değiştirilemedi."
    if t.id == "hibernate":
        rc, out = util.run(["powercfg", "-h", "on"])
        return rc == 0, "Hazırda bekletme açıldı." if rc == 0 else out
    backups = []
    try:
        for op in t.ops():
            hive, path, name, typ, _val = op[:5]
            backups.append(store.reg_backup(hive, path, name))
            default = t.defaults.get(name)
            if default is None:
                util.reg_del(hive, path, name)
                if len(op) > 5:
                    util.reg_del_tree(hive, op[5])
            else:
                util.reg_set(hive, path, name, typ, str(default) if typ == SZ else int(default))
    except OSError as e:
        return False, f"Geri alınamadı: {e}"
    store.history.add(f"İnce ayar varsayılana döndü: {t.title}", "", {"kind": "reg", "ops": backups})
    return True, f"{t.title}: Windows varsayılanına döndü."


class TweaksPage(ListDetailPage):
    key = "tweaks"
    title = "İnce Ayarlar"
    glyph = I.tweak
    placeholder = "Ara: gecikme, oyun, gizlilik…"
    empty_glyph = I.tweak
    empty_text = "Bir ayar seç: ne yaptığını, riskini ve çalıştıracağı komutu burada görürsün."

    @classmethod
    def search_index(cls):
        return [(t.title, t.id) for t in TWEAKS] + [(p[0], k) for k, p in PROFILES.items()]

    def get_chips(self):
        chips = [("Tümü", None), ("Profiller", lambda i: i.data.get("profile"))]
        chips += [(c, (lambda i, c=c: i.data.get("cat") == c)) for c in CATS]
        chips.append(("Açık", lambda i: i.state is True))
        chips.append(("Geri dönenler", lambda i: i.data.get("drift")))
        return chips

    def load(self):
        items = []
        states = {}
        for t in TWEAKS:
            try:
                states[t.id] = bool(t.is_on())
            except Exception:
                states[t.id] = False
        for key, (title, desc, ids) in PROFILES.items():
            n = sum(1 for i in ids if states.get(i))
            items.append(Item(key, title, desc, badge=f"{n}/{len(ids)} açık",
                              badge_kind="ok" if n == len(ids) else "mut",
                              data={"profile": True, "ids": ids, "desc": desc}))
        for t in TWEAKS:
            drift = (not states[t.id]) and bool(store.history.last_for_tag(f"tweak:{t.id}"))
            sub = t.cat + (" · dikkat" if t.risk == "care" else "") + (" · Windows geri almış" if drift else "")
            items.append(Item(t.id, t.title, sub, state=states[t.id], data={"cat": t.cat, "t": t, "drift": drift},
                              search=t.desc))
        return items

    def show_overview(self):
        d = self.dp
        d.clear()
        on = sum(1 for i in self.items if i.state)
        total = sum(1 for i in self.items if i.state is not None)
        d.h1("İnce Ayarlar", f"{total} ayardan {on} tanesi açık." if total else None)
        d.p("Her ayarın şu anki durumu bilgisayarından okunur. Açtığın her ayarın eski değeri saklanır; anahtarı "
            "kapatınca tam olarak önceki haline döner. Tüm değişiklikler Geçmiş sayfasında listelenir.")
        d.note("'Dikkat' etiketli ayarlardan ve profillerden önce, Ayarlar'da açıksa otomatik geri yükleme noktası "
               "oluşturulur.")
        dr = [i.data["t"] for i in self.items if i.data.get("drift")]
        if dr:
            d.note(f"{len(dr)} ayar uygulanmıştı ama sonradan geri dönmüş (genelde bir Windows güncellemesi yüzünden): "
                   + ", ".join(t.title for t in dr[:5]), "warn")
            d.buttons([("Geri dönenleri yeniden uygula", lambda: self._bulk(dr, True, "Geri dönen ayarlar"), "primary")])
        d.h2("Profiller")
        d.p("Profiller bir grup ayarı tek seferde uygular. Soldaki listeden 'Profiller' etiketine tıkla.")

    # ------------------------------------------------------------------ detay
    def show_detail(self, it, d, tok):
        if it.data.get("profile"):
            return self._profile_detail(it, d)
        t = it.data["t"]
        d.h1(t.title, t.cat)
        badges = [("Açık" if it.state else "Kapalı", "ok" if it.state else "mut"),
                  ("Güvenli" if t.risk == "safe" else "Dikkat", "info" if t.risk == "safe" else "warn"),
                  ("Geri alınabilir", "info")]
        if t.restart:
            badges.append((RESTART_TEXT[t.restart], "warn"))
        d.badges(badges)
        d.p(t.desc)
        d.h2("Çalıştırılacak komut")
        d.code(t.command_text())
        last = store.history.last_for_tag(f"tweak:{t.id}")
        if last:
            d.p(f"Son uygulama: {last['time']}. Eski değerler yedekte.", C.mut, 9)
        specs = [("Kapat ve eski haline döndür" if it.state else "Uygula", lambda: self.toggle(it),
                  "secondary" if it.state else "primary")]
        if t.restart == "explorer":
            specs.append(("Gezgini yeniden başlat", lambda: self.app.bg(restart_explorer,
                                                                       lambda _: self.app.log("Gezgin yeniden başlatıldı.", "ok"))))
        d.buttons(specs)

    def _profile_detail(self, it, d):
        d.h1(it.title, it.data["desc"])
        ids = it.data["ids"]
        on = [i for i in ids if self._state(i)]
        d.badges([(f"{len(on)}/{len(ids)} açık", "ok" if len(on) == len(ids) else "mut"), ("Geri alınabilir", "info")])
        d.h2("İçerdiği ayarlar")
        d.kv([(("Açık" if self._state(i) else "Kapalı"), BY_ID[i].title) for i in ids], key_w=70)
        missing = [i for i in ids if not self._state(i)]
        d.buttons([(f"Profili uygula ({len(missing)} ayar)" if missing else "Tümü zaten açık",
                    lambda: self.apply_profile(it), "primary"),
                   ("Profildeki ayarları kapat", lambda: self.revert_profile(it), "secondary")])

    def _state(self, tid):
        it = next((i for i in self.items if i.key == tid), None)
        return bool(it and it.state)

    # ------------------------------------------------------------------ işlemler
    def toggle(self, it):
        if it.data.get("profile") or it.busy:
            return
        t = it.data["t"]
        turning_on = not it.state
        if turning_on and t.risk == "care":
            if not confirm(self.app, t.title, t.desc + "\n\nUygulansın mı?", "Uygula"):
                return
        it.busy = True
        self.lp.update_item(it)

        def work():
            if turning_on and t.risk == "care":
                actions.ensure_restore_point(self.app, t.title)
            ok, msg = apply_tweak(t) if turning_on else revert_tweak(t)
            return ok, msg, bool(t.is_on())

        def done(res):
            ok, msg, state = res
            it.busy = False
            it.state = state
            self.app.log(msg, "ok" if ok else "bad")
            self.lp.update_item(it)
            if self.lp.selected == it.key:
                self.refresh_detail()
            self._refresh_profiles()
        self.app.bg(work, done)

    def _refresh_profiles(self):
        for i in self.items:
            if i.data.get("profile"):
                n = sum(1 for x in i.data["ids"] if self._state(x))
                i.badge = f"{n}/{len(i.data['ids'])} açık"
                i.badge_kind = "ok" if n == len(i.data["ids"]) else "mut"
        self.lp.update_item(None)

    def apply_profile(self, it):
        missing = [BY_ID[i] for i in it.data["ids"] if not self._state(i)]
        if not missing:
            return
        names = "\n".join("• " + t.title for t in missing)
        if not confirm(self.app, it.title, f"Şu ayarlar uygulanacak:\n{names}", "Profili uygula"):
            return
        self._bulk(missing, True, it.title)

    def revert_profile(self, it):
        on = [BY_ID[i] for i in it.data["ids"] if self._state(i)]
        if not on:
            return
        if not confirm(self.app, it.title, f"{len(on)} ayar eski haline döndürülecek.", "Geri al"):
            return
        self._bulk(on, False, it.title)

    def _bulk(self, tweaks, turn_on, label):
        self.app.log(f"{label}: {len(tweaks)} ayar işleniyor…")

        def work(job):
            if turn_on:
                job.progress(None, "geri yükleme noktası")
                actions.ensure_restore_point(self.app, label)
            fails = []
            for n, t in enumerate(tweaks):
                job.progress(n / len(tweaks), t.title)
                ok, msg = apply_tweak(t) if turn_on else revert_tweak(t)
                if not ok:
                    fails.append(f"{t.title}: {msg}")
            return fails

        def done(fails):
            if fails:
                self.app.log(f"{label}: {len(fails)} ayar başarısız. " + fails[0], "warn")
            else:
                self.app.log(f"{label}: tamamlandı.", "ok")
            self.reload(quiet=True)
        self.app.job(label, work, done)
