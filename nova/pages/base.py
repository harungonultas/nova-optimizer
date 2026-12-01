"""Sayfa temel sınıfları. ListDetailPage: orta sütunda aranabilir liste, sağda detay."""
import customtkinter as ctk

from ..theme import C, I
from ..widgets import DetailPane, ListPane


class Page(ctk.CTkFrame):
    key = ""
    title = ""
    glyph = I.info

    def __init__(self, master, app):
        super().__init__(master, fg_color=C.bg, corner_radius=0)
        self.app = app
        self.loaded = False

    def on_show(self):
        if not self.loaded:
            self.loaded = True
            self.first_show()

    def first_show(self):
        pass

    def on_hide(self):
        pass

    @classmethod
    def prefetch(cls):
        """Uygulama açılınca arka planda önceden çalıştırılacak yavaş sorgular: [(anahtar, fn)]."""
        return []

    @classmethod
    def search_index(cls):
        """Ctrl+K araması için sabit girdiler: [(başlık, öğe_anahtarı)]."""
        return []

    def focus_item(self, key):
        pass

    def focus_search(self):
        pass

    def navigation_item(self):
        return None

    def return_to_overview(self):
        pass


class ListDetailPage(Page):
    list_title = None
    placeholder = "Ara…"
    searchable = True
    list_width = 340
    empty_glyph = I.info
    empty_title = ""
    empty_text = "Soldaki listeden bir öğe seçin."

    def __init__(self, master, app):
        super().__init__(master, app)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.lp = ListPane(self, self.list_title or self.title, self._select, self._toggle,
                           chips=self.get_chips(), actions=self.get_actions(), searchable=self.searchable,
                           placeholder=self.placeholder, width=self.list_width)
        self.lp.on_user_select = lambda previous: self.app.remember_selection(self.key, previous)
        self.lp.grid(row=0, column=0, sticky="ns")
        ctk.CTkFrame(self, fg_color=C.line, width=1, corner_radius=0).grid(row=0, column=0, sticky="nse")
        self.dp = DetailPane(self, app)
        self.dp.grid(row=0, column=1, sticky="nsew")
        self.items = []
        self._pending_focus = None
        self._loading = False

    def get_chips(self):
        return []

    def get_actions(self):
        return [(I.refresh, "Listeyi yenile", self.reload)]

    def first_show(self):
        self.reload()

    def load(self):
        return []

    def reload(self, quiet=False):
        if self._loading:
            return
        self._loading = True
        if not quiet:
            self.lp.set_message("Yükleniyor…")
            if self.lp.selected is None:
                self.show_overview()
        self.app.bg(self.load, self._loaded, self._load_failed)

    def _loaded(self, items):
        self._loading = False
        self.items = items or []
        self.lp.set_items(self.items)
        if self._pending_focus:
            key, self._pending_focus = self._pending_focus, None
            self.focus_item(key)
            return
        cur = self.lp.current()
        if cur:
            self._select(cur)
        else:
            self.show_overview()

    def _load_failed(self, exc):
        self._loading = False
        self.lp.set_message(f"Liste alınamadı: {exc}")

    def show_overview(self):
        d = self.dp
        d.clear()
        d.empty(self.empty_glyph, self.empty_title or self.title, self.empty_text)

    def _select(self, it):
        d = self.dp
        tok = d.clear()
        self.show_detail(it, d, tok)

    def alive(self, tok):
        return self.dp.token == tok

    def show_detail(self, it, d, tok):
        d.h1(it.title, it.sub)

    def _toggle(self, it):
        self.toggle(it)

    def toggle(self, it):
        pass

    def refresh_detail(self):
        cur = self.lp.current()
        if cur:
            self._select(cur)
        else:
            self.show_overview()

    def navigation_item(self):
        return self._pending_focus if self._pending_focus is not None else self.lp.selected

    def return_to_overview(self):
        self._pending_focus = None
        self.lp.clear_selection()
        self.show_overview()

    def focus_item(self, key):
        if self._loading or not self.loaded:
            self._pending_focus = key
            return
        if any(i.key == key for i in self.items):
            if hasattr(self.lp, "search"):
                self.lp.search.delete(0, "end")
            if self.lp.chip_defs:
                self.lp.chip = self.lp.chip_defs[0][0]
                self.lp._build_chips()
            self.lp.select(key)

    def focus_search(self):
        if hasattr(self.lp, "search"):
            self.lp.search.focus_set()
