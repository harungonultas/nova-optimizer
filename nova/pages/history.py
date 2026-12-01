"""Geçmiş: NOVA'nın yaptığı her değişiklik ve tek tıkla geri alma."""
from .. import store, util
from ..theme import I
from ..widgets import Item, confirm
from .base import ListDetailPage
from .simplify import store_target


class HistoryPage(ListDetailPage):
    key = "history"
    title = "Geçmiş"
    glyph = I.history
    list_title = "Değişiklik geçmişi"
    empty_glyph = I.history
    empty_text = "Bir kayda tıkla. Geri alınabilir kayıtlar eski haline tek tıkla döndürülebilir."

    def __init__(self, master, app):
        super().__init__(master, app)
        store.history.listeners.append(lambda: self.app.post(lambda: self.reload(quiet=True)) if self.loaded else None)

    def get_chips(self):
        return [("Tümü", None), ("Geri alınabilir", lambda i: i.data.get("undo") and not i.data.get("undone")),
                ("Geri alınanlar", lambda i: i.data.get("undone")),
                ("Bakım ve kurulum", lambda i: (i.data.get("tag") or "").startswith(("maintenance:", "startup-batch")))]

    def load(self):
        items = []
        for e in reversed(store.history.items):
            if e.get("undone"):
                badge, kind = "Geri alındı", "mut"
            elif e.get("undo"):
                badge, kind = "Geri alınabilir", "info"
            else:
                badge, kind = None, "mut"
            items.append(Item(e["id"], e["title"], e["time"], badge=badge, badge_kind=kind, data=e,
                              search=e.get("detail") or ""))
        return items

    def show_overview(self):
        d = self.dp
        d.clear()
        n = sum(1 for e in store.history.items if e.get("undo") and not e.get("undone"))
        d.h1("Değişiklik geçmişi", f"{len(store.history.items)} kayıt, {n} tanesi geri alınabilir.")
        d.p("NOVA'nın yaptığı her değişiklik burada tutulur. Kayıt defteri değişikliklerinde eski değer saklanır ve geri "
            "alınca tam olarak önceki haline döner.")
        d.kv([("Geçmiş dosyası", store.HISTORY_PATH), ("Kayıt dosyası", store.LOG_PATH)], key_w=110)
        d.buttons([("Veri klasörünü aç", lambda: util.open_in_explorer(store.APPDIR)),
                   ("Geçmişi temizle", self.clear_all, "danger")])

    def show_detail(self, it, d, tok):
        e = it.data
        d.h1(e["title"], e["time"])
        if e.get("undone"):
            d.badges([("Geri alındı", "mut")])
        elif e.get("undo"):
            d.badges([("Geri alınabilir", "info")])
        if e.get("detail"):
            d.p(e["detail"])
        if e.get("reinstall"):
            d.buttons([("Yeniden kurmak için Store’da ara",
                        lambda: util.open_target(store_target(e["reinstall"])))])
        u = e.get("undo")
        if u:
            d.h2("Geri alınınca yapılacaklar")
            d.code(self._describe(u))
            if not e.get("undone"):
                d.buttons([("Geri al", lambda: self.undo(it), "primary")])

    def _describe(self, u):
        k = u.get("kind")
        if k == "reg":
            lines = []
            for op in u["ops"]:
                where = f"{op['hive']}\\{op['path']}\\{op['name'] or '(Varsayılan)'}"
                lines.append(f"{where} = {util.unjson(op['value'])!r}" if op["existed"] else f"{where} silinir")
            return "\n".join(lines)
        if k == "cmd":
            return "\n".join(u["cmds"])
        if k == "ps":
            return u["script"]
        if k == "config":
            return "Önceki NOVA tercihleri geri yüklenir."
        if k == "multi":
            return "\n".join(self._describe(p) for p in u["parts"])
        return str(u)

    def undo(self, it):
        if not confirm(self.app, "Geri al", f"'{it.title}' geri alınsın mı?", "Geri al"):
            return
        self.app.bg(lambda: store.history.undo(it.data),
                    lambda r: self.app.log(r[1] if r[0] else f"Geri alınamadı: {r[1]}", "ok" if r[0] else "bad"))

    def clear_all(self):
        if not confirm(self.app, "Geçmişi temizle", "Tüm kayıtlar silinecek ve bu değişiklikler artık buradan geri "
                       "alınamayacak. Devam edilsin mi?", "Temizle", danger=True):
            return
        store.history.items = []
        store.history._commit()
