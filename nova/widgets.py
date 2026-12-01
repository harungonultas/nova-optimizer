"""Atölye düzeninin yapı taşları: liste paneli, detay paneli, anahtar, rozet, onay penceresi."""
import threading
import tkinter as tk

import customtkinter as ctk

from .theme import BADGE, C, I, disp, icon, mono, tmono, tui, ui


def mix(c1, c2, t):
    """İki hex rengi t oranında karıştırır."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def option_menu(master, **options):
    return ctk.CTkOptionMenu(master, fg_color=C.panel, button_color=C.sel, button_hover_color=C.line2,
                             text_color=C.fg, dropdown_fg_color=C.card, dropdown_text_color=C.fg,
                             dropdown_hover_color=C.sel, font=ui(9), **options)


def button(master, text, command=None, kind="secondary", width=None, height=34, **kw):
    styles = {
        "primary": dict(fg_color=C.acc, hover_color=mix(C.acc, "#ffffff", .15), text_color=C.on_acc),
        "secondary": dict(fg_color=C.sel, hover_color=C.line2, text_color=C.fg),
        "danger": dict(fg_color=C.bad_bg, hover_color=mix(C.bad_bg, C.bad, .25), text_color=C.bad),
        "ghost": dict(fg_color="transparent", hover_color=C.sel, text_color=C.fg2),
    }
    opts = dict(text=text, command=command, height=height, corner_radius=7,
                font=ui(10, "bold"), **styles[kind])
    if width:
        opts["width"] = width
    opts.update(kw)
    return ctk.CTkButton(master, **opts)


class Item:
    __slots__ = ("key", "title", "sub", "state", "badge", "badge_kind", "data", "search", "busy")

    def __init__(self, key, title, sub="", state=None, badge=None, badge_kind="mut", data=None, search=""):
        self.key = key
        self.title = title
        self.sub = sub
        self.state = state
        self.badge = badge
        self.badge_kind = badge_kind
        self.data = data if data is not None else {}
        self.search = (title + " " + sub + " " + search).lower()
        self.busy = False


class Switch(tk.Canvas):
    W, H = 40, 21

    def __init__(self, master, state=False, command=None, bg=C.panel):
        super().__init__(master, width=self.W, height=self.H, bg=bg, highlightthickness=1, highlightbackground=bg, highlightcolor=C.acc,
                         bd=0, cursor="hand2", takefocus=True)
        self.state = state
        self.command = command
        self.disabled = False
        self.bind("<Button-1>", self._click)
        self.bind("<space>", self._click)
        self.bind("<Return>", self._click)
        self.draw()

    def draw(self):
        self.delete("all")
        on = bool(self.state)
        col = C.acc if on else C.track
        if self.disabled:
            col = mix(col, C.panel, .5)
        w, h, r = self.W, self.H, self.H / 2
        self.create_oval(0, 0, h, h, fill=col, outline=col)
        self.create_oval(w - h, 0, w, h, fill=col, outline=col)
        self.create_rectangle(r, 0, w - r, h, fill=col, outline=col)
        knob = "#fff4dc" if on else C.fg2
        if self.disabled:
            knob = mix(knob, C.panel, .5)
        x = w - h + 3 if on else 3
        self.create_oval(x, 3, x + h - 6, h - 3, fill=knob, outline=knob)

    def set(self, state, disabled=False):
        self.state = state
        self.disabled = disabled
        self.draw()

    def _click(self, _e):
        if self.disabled or not self.command:
            return "break"
        self.command()
        return "break"


class Tooltip:
    def __init__(self, widget, text):
        self.widget, self.text, self.tip, self.job = widget, text, None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")

    def _enter(self, _e):
        self.job = self.widget.after(350, self._show)

    def _show(self):
        if self.tip:
            return
        x = self.widget.winfo_rootx() + self.widget.winfo_width() + 6
        y = self.widget.winfo_rooty() + self.widget.winfo_height() // 2 - 13
        self.tip = tk.Toplevel(self.widget)
        self.tip.overrideredirect(True)
        self.tip.attributes("-topmost", True)
        tk.Label(self.tip, text=self.text, bg=C.sel, fg=C.fg, font=tui(9), padx=9, pady=4,
                 highlightthickness=1, highlightbackground=C.line2).pack()
        self.tip.geometry(f"+{x}+{y}")

    def _leave(self, _e):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


class Badge(ctk.CTkLabel):
    def __init__(self, master, text, kind="mut"):
        bg, fg = BADGE.get(kind, BADGE["mut"])
        super().__init__(master, text=text, fg_color=bg, text_color=fg, corner_radius=5,
                         font=ui(9), height=22, padx=8)


# ----------------------------------------------------------------------------- liste paneli
class ListPane(ctk.CTkFrame):
    MAX_ROWS = 350

    def __init__(self, master, title, on_select, on_toggle=None, chips=None, actions=None,
                 searchable=True, placeholder="Ara…", width=340):
        super().__init__(master, fg_color=C.panel, corner_radius=0, width=width)
        self.grid_propagate(False)
        self.on_select = on_select
        self.on_toggle = on_toggle
        self.on_user_select = None
        self.items = []
        self.rows = {}
        self.selected = None
        self.chip_defs = chips or []
        self.chip = self.chip_defs[0][0] if self.chip_defs else None
        self.query = ""
        self._filter_job = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(self, fg_color=C.panel, corner_radius=0)
        head.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        head.grid_columnconfigure(0, weight=1)
        top = ctk.CTkFrame(head, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew")
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text=title, font=disp(15), text_color=C.fg, anchor="w").grid(row=0, column=0, sticky="w")
        self.count_lbl = ctk.CTkLabel(top, text="", font=ui(9), text_color=C.mut)
        self.count_lbl.grid(row=0, column=1, sticky="e", padx=(6, 0))
        self.actions_frame = ctk.CTkFrame(top, fg_color="transparent")
        self.actions_frame.grid(row=0, column=2, sticky="e", padx=(6, 0))
        for a in (actions or []):
            self.add_action(*a)

        r = 1
        if searchable:
            self.search = ctk.CTkEntry(head, placeholder_text=placeholder,
                                       fg_color=C.input, border_color=C.line2, border_width=1,
                                       text_color=C.fg, placeholder_text_color=C.mut, height=32,
                                       corner_radius=7, font=ui(10))
            self.search.grid(row=r, column=0, sticky="ew", pady=(10, 0))
            self.search.bind("<KeyRelease>", lambda e: self._schedule_filter())
            r += 1
        if self.chip_defs:
            self.chips_frame = tk.Frame(head, bg=C.panel)
            self.chips_frame.grid(row=r, column=0, sticky="ew", pady=(10, 0))
            self.chip_btns = {}
            self._build_chips()

        body = tk.Frame(self, bg=C.panel)
        body.grid(row=1, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(body, bg=C.panel, highlightthickness=0, bd=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.sb = ctk.CTkScrollbar(body, command=self.canvas.yview, fg_color=C.panel,
                                   button_color=C.line2, button_hover_color=C.track, width=12)
        self.sb.grid(row=0, column=1, sticky="ns")
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.inner = None
        self.win = self.canvas.create_window(0, 0, anchor="nw")
        self._bulk = False
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        self._wheel(self.canvas)
        self._new_inner()

    # -- yardımcılar
    def _on_inner_configure(self, _e=None):
        if not self._bulk:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _wheel(self, w):
        w.bind("<MouseWheel>", self._on_wheel)

    def _on_wheel(self, e):
        if self.inner.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(int(-e.delta / 120) * 3, "units")
        return "break"

    def add_action(self, glyph, tip, cmd):
        b = ctk.CTkButton(self.actions_frame, text=glyph, font=icon(12), width=30, height=28, corner_radius=6,
                          fg_color=C.sel, hover_color=C.line2, text_color=C.fg2, command=cmd)
        b.pack(side="left", padx=(4, 0))
        Tooltip(b, tip)
        return b

    def _build_chips(self):
        for w in self.chips_frame.winfo_children():
            w.destroy()
        self.chip_btns = {}
        x = y = 0
        maxw = 300
        row_h = 0
        for label, _pred in self.chip_defs:
            on = label == self.chip
            lb = tk.Label(self.chips_frame, text=label, font=tui(9), cursor="hand2", padx=9, pady=2,
                          bg=C.acc if on else C.sel, fg=C.on_acc if on else C.fg2)
            lb.bind("<Button-1>", lambda e, l=label: self.set_chip(l))
            lb.update_idletasks()
            w, h = lb.winfo_reqwidth(), lb.winfo_reqheight()
            if x and x + w > maxw:
                x = 0
                y += row_h + 5
            lb.place(x=x, y=y)
            x += w + 5
            row_h = max(row_h, h)
            self.chip_btns[label] = lb
        self.chips_frame.configure(height=y + row_h)

    def set_chip(self, label):
        self.chip = label
        self._build_chips()
        self.render()

    def set_chip_labels(self, chips):
        self.chip_defs = chips
        if self.chip not in [c[0] for c in chips]:
            self.chip = chips[0][0] if chips else None
        if hasattr(self, "chips_frame"):
            self._build_chips()

    def _schedule_filter(self):
        if self._filter_job:
            self.after_cancel(self._filter_job)
        self._filter_job = self.after(160, self.render)

    def set_message(self, text):
        self._gen = getattr(self, "_gen", 0) + 1
        self._new_inner()
        self.rows = {}
        self.msg.configure(text=text, anchor="w")
        self.msg.pack(fill="x", ipadx=16, ipady=14)
        self.count_lbl.configure(text="")

    # -- veri
    def set_items(self, items, keep_selection=True):
        self.items = items
        if not keep_selection or (self.selected and self.selected not in {i.key for i in items}):
            self.selected = None
        self.render()

    def visible(self):
        q = self.search.get().strip().lower() if hasattr(self, "search") else ""
        pred = None
        for label, p in self.chip_defs:
            if label == self.chip:
                pred = p
        out = []
        for it in self.items:
            if pred and not pred(it):
                continue
            if q and q not in it.search:
                continue
            out.append(it)
        return out

    CHUNK_FIRST = 25   # hemen çizilen satır sayısı (ekranı doldurur)
    CHUNK = 20         # arka planda her adımda eklenen satır sayısı

    def _new_inner(self):
        """Eski satırları tek tek silmek yerine yeni bir kap oluşturur; eskisi boşta silinir."""
        old = self.inner
        self.inner = tk.Frame(self.canvas, bg=C.bg)
        self.canvas.itemconfigure(self.win, window=self.inner)
        self.inner.bind("<Configure>", self._on_inner_configure)
        self._wheel(self.inner)
        self.msg = tk.Label(self.inner, text="", bg=C.panel, fg=C.mut, font=tui(9), wraplength=280, justify="left")
        if old is not None:
            self.after_idle(old.destroy)

    def render(self):
        self._filter_job = None
        self._gen = getattr(self, "_gen", 0) + 1
        gen = self._gen
        self._wrap_w = max(self.canvas.winfo_width() - 90, 180)
        self._new_inner()
        self.rows = {}
        vis = self.visible()
        total = len(vis)
        self.count_lbl.configure(text=str(total) if self.items else "")
        if not vis:
            self.msg.configure(text="Eşleşen kayıt yok." if self.items else "Liste boş.")
            self.msg.pack(fill="x", ipadx=16, ipady=14)
        shown = vis[: self.MAX_ROWS]
        self._bulk = True
        for it in shown[: self.CHUNK_FIRST]:
            self._make_row(it)
        self._bulk = False
        self._on_inner_configure()
        self.canvas.yview_moveto(0)

        def more(start):
            if gen != self._gen:
                return
            self._bulk = True
            for it in shown[start:start + self.CHUNK]:
                self._make_row(it)
            self._bulk = False
            nxt = start + self.CHUNK
            if nxt < len(shown):
                self.after(1, lambda: more(nxt))
            else:
                if total > self.MAX_ROWS:
                    tk.Label(self.inner, text=f"+{total - self.MAX_ROWS} kayıt daha. Aramayı daraltın.",
                             bg=C.panel, fg=C.mut, font=tui(9), anchor="w").pack(fill="x", ipadx=16, ipady=10)
                self._on_inner_configure()
                if getattr(self, "_restore_pos", None) is not None:
                    self.canvas.update_idletasks()
                    self.canvas.yview_moveto(self._restore_pos)
                    self._restore_pos = None
        if len(shown) > self.CHUNK_FIRST:
            self.after(1, lambda: more(self.CHUNK_FIRST))

    def _make_row(self, it, after=None):
        sel = it.key == self.selected
        bg = mix(C.card, C.acc, .13) if sel else C.card
        row = tk.Frame(self.inner, bg=bg, cursor="hand2")
        if after is None:
            row.pack(fill="x", padx=7, pady=(0, 3))
        else:
            row.pack(fill="x", padx=7, pady=(0, 3), after=after)
        bar = tk.Frame(row, bg=C.acc if sel else bg, width=3)
        bar.pack(side="left", fill="y")
        right = None
        if it.state is not None:
            right = Switch(row, it.state, command=lambda i=it: self._toggle(i), bg=bg)
            if it.busy:
                right.set(it.state, disabled=True)
            right.pack(side="right", padx=(8, 14))
        elif it.badge:
            bgc, fgc = BADGE.get(it.badge_kind, BADGE["mut"])
            right = tk.Label(row, text=it.badge, bg=bgc, fg=fgc, font=tui(9), padx=6, pady=1)
            right.pack(side="right", padx=(8, 14))
        width = getattr(self, "_wrap_w", None) or max(self.canvas.winfo_width() - 90, 180)
        t = tk.Label(row, text=it.title, bg=bg, fg=C.fg, font=tui(10, "bold" if sel else "normal"), anchor="w", justify="left", wraplength=width)
        t.pack(side="top", fill="x", padx=(11, 0), pady=(8, 0 if it.sub else 8))
        widgets = [row, bar, t]
        s = None
        if it.sub:
            s = tk.Label(row, text=it.sub, bg=bg, fg=C.mut, font=tui(9), anchor="w", justify="left", wraplength=width)
            s.pack(side="top", fill="x", padx=(11, 0), pady=(0, 8))
            widgets.append(s)
        if isinstance(right, Switch):
            widgets.append(right)

        def paint(color, i=it, ws=widgets):
            if i.key == self.selected:
                return
            for w in ws:
                w.configure(bg=color)
                if isinstance(w, Switch):
                    w.configure(highlightbackground=color)

        clickable = list(widgets)
        if right is not None and not isinstance(right, Switch):
            clickable.append(right)
        for w in clickable:
            if not isinstance(w, Switch):
                w.bind("<Button-1>", lambda e, i=it: self.select(i.key, user=True))
            w.bind("<MouseWheel>", self._on_wheel)
        row.bind("<Enter>", lambda _e: paint(C.hover))
        row.bind("<Leave>", lambda _e: paint(C.card))
        self.rows[it.key] = (row, it, widgets, bar, t, s, right)
        return row

    def _paint_row(self, key):
        """Yalnızca bir satırın seçili/seçili değil rengini günceller (listeyi yeniden çizmez)."""
        entry = self.rows.get(key)
        if not entry:
            return
        _row, _it, widgets, bar, title = entry[:5]
        sel = key == self.selected
        bg = mix(C.card, C.acc, .13) if sel else C.card
        title.configure(font=tui(10, "bold" if sel else "normal"))
        for w in widgets:
            try:
                w.configure(bg=bg)
                if isinstance(w, Switch):
                    w.configure(highlightbackground=bg)
            except tk.TclError:
                pass
        try:
            bar.configure(bg=C.acc if sel else bg)
        except tk.TclError:
            pass

    def _toggle(self, it):
        if self.on_toggle and not it.busy:
            self.on_toggle(it)

    def select(self, key, user=False):
        prev = self.selected
        it = next((i for i in self.items if i.key == key), None)
        if user and it and key != prev and self.on_user_select:
            self.on_user_select(prev)
        self.selected = key
        if key in self.rows:
            self._paint_row(prev)
            self._paint_row(key)
        else:
            self.render_keep_scroll()
        if it and self.on_select:
            self.on_select(it)

    def clear_selection(self):
        previous, self.selected = self.selected, None
        self._paint_row(previous)

    def render_keep_scroll(self):
        pos = self.canvas.yview()[0]
        self._restore_pos = pos
        self.render()
        if len(self.rows) >= len(self.visible()[: self.MAX_ROWS]):
            self.canvas.update_idletasks()
            self.canvas.yview_moveto(pos)
            self._restore_pos = None

    def update_item(self, it):
        """Tek satırı yerinde yeniden çizer; it None ise tüm listeyi (kaydırma konumunu koruyarak)."""
        if it is None or it.key not in self.rows:
            self.render_keep_scroll()
            return
        row, _it, _w, _bar, t, s, right = self.rows[it.key]
        # Satırın yapısı değişmediyse (alt yazı, anahtar/rozet türü) yalnızca içeriği güncelle: yerleşim yeniden hesaplanmaz.
        same = (bool(it.sub) == (s is not None)) and (
            (it.state is not None and isinstance(right, Switch)) or
            (it.state is None and it.badge and isinstance(right, tk.Label)) or
            (it.state is None and not it.badge and right is None))
        if not same:
            self._make_row(it, after=row)
            row.destroy()
            return
        if t.cget("text") != it.title:
            t.configure(text=it.title)
        if s is not None and s.cget("text") != it.sub:
            s.configure(text=it.sub)
        if isinstance(right, Switch):
            right.set(it.state, disabled=it.busy)
        elif isinstance(right, tk.Label):
            bgc, fgc = BADGE.get(it.badge_kind, BADGE["mut"])
            right.configure(text=it.badge, bg=bgc, fg=fgc)

    def current(self):
        return next((i for i in self.items if i.key == self.selected), None)


# ----------------------------------------------------------------------------- detay paneli
class OutputBox(ctk.CTkTextbox):
    """İş parçacığından güvenle yazılabilen çıktı kutusu."""

    def __init__(self, master, app, height=220):
        super().__init__(master, height=height, fg_color=C.input, border_color=C.line, border_width=1,
                         text_color=C.fg2, font=mono(9), corner_radius=8, wrap="word")
        self.app = app
        self.configure(state="disabled")

    def write(self, line):
        def do():
            try:
                self.configure(state="normal")
                self.insert("end", line + "\n")
                self.see("end")
                self.configure(state="disabled")
            except tk.TclError:
                pass
        self.app.post(do)

    def clear(self):
        self.configure(state="normal")
        self.delete("1.0", "end")
        self.configure(state="disabled")


class NestedScrollFrame(ctk.CTkScrollableFrame):
    """Pass vertical wheel movement to the containing page at the catalog edges."""

    def __init__(self, master, parent_scroll, **kwargs):
        self.parent_scroll = parent_scroll
        super().__init__(master, **kwargs)
        self._parent_canvas.nested_scroll_parent = parent_scroll

    def _mouse_wheel_all(self, event):
        if not self._check_if_valid_scroll(event.widget):
            return
        if self._shift_pressed:
            super()._mouse_wheel_all(event)
            return
        top, bottom = self._parent_canvas.yview()
        delta = event.delta
        if (delta > 0 and top <= 0) or (delta < 0 and bottom >= 1):
            if delta:
                self.parent_scroll._parent_canvas.yview_scroll(-int(delta / 6), "units")
        else:
            super()._mouse_wheel_all(event)


class DetailPane(ctk.CTkScrollableFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=C.bg, corner_radius=0, scrollbar_button_color=C.line2,
                         scrollbar_button_hover_color=C.track)
        self.app = app
        self.wraps = []
        self.bind("<Configure>", self._on_resize, add="+")
        self.token = 0

    def _check_if_valid_scroll(self, widget):
        if getattr(widget, "nested_scroll_parent", None) is self:
            return False
        return super()._check_if_valid_scroll(widget)

    def _on_resize(self, e=None):
        w = max(self.winfo_width() - 70, 300)
        for lbl in list(self.wraps):
            try:
                lbl.configure(wraplength=w)
            except tk.TclError:
                self.wraps.remove(lbl)

    def clear(self):
        self.token += 1
        for w in self.winfo_children():
            w.destroy()
        self.wraps = []
        try:
            self._parent_canvas.yview_moveto(0)
        except Exception:
            pass
        return self.token

    def _pad(self, w, top=6, fill="x"):
        w.pack(anchor="w", fill=fill, padx=(28, 22), pady=(top, 0))
        return w

    def h1(self, text, sub=None):
        self._pad(ctk.CTkLabel(self, text=text, font=disp(20), text_color=C.fg, anchor="w", justify="left"), 22)
        if sub:
            lb = self._pad(ctk.CTkLabel(self, text=sub, font=ui(10), text_color=C.mut, anchor="w", justify="left"), 2)
            self.wraps.append(lb)

    def h2(self, text):
        self._pad(ctk.CTkLabel(self, text=text.upper(), font=ui(9, "bold"), text_color=C.mut, anchor="w"), 18)

    def badges(self, items):
        fr = self._pad(ctk.CTkFrame(self, fg_color="transparent"), 10)
        for text, kind in items:
            Badge(fr, text, kind).pack(side="left", padx=(0, 6))
        return fr

    def p(self, text, color=None, size=10):
        lb = ctk.CTkLabel(self, text=text, font=ui(size), text_color=color or C.fg2, anchor="w", justify="left")
        self._pad(lb, 10)
        self.wraps.append(lb)
        self.after(10, self._on_resize)
        return lb

    def kv(self, rows, key_w=150):
        fr = self._pad(ctk.CTkFrame(self, fg_color=C.card, corner_radius=8, border_width=1, border_color=C.line), 10)
        fr.grid_columnconfigure(1, weight=1)
        for r, (k, v) in enumerate(rows):
            ctk.CTkLabel(fr, text=k, font=ui(9), text_color=C.mut, anchor="w", width=key_w).grid(
                row=r, column=0, sticky="nw", padx=(14, 6), pady=(8 if r == 0 else 2, 8 if r == len(rows) - 1 else 2))
            lb = ctk.CTkLabel(fr, text=str(v), font=ui(10), text_color=C.fg, anchor="w", justify="left")
            lb.grid(row=r, column=1, sticky="w", padx=(0, 14), pady=(8 if r == 0 else 2, 8 if r == len(rows) - 1 else 2))
            self.wraps.append(lb)
        self.after(10, self._on_resize)
        return fr

    def code(self, text):
        lb = tk.Label(self, text=text, font=tmono(9), bg=C.input, fg=C.fg2, anchor="w", justify="left",
                      padx=12, pady=10, highlightthickness=1, highlightbackground=C.line)
        self._pad(lb, 10)
        self.wraps.append(lb)
        self.after(10, self._on_resize)
        return lb

    def buttons(self, specs, top=16):
        fr = self._pad(ctk.CTkFrame(self, fg_color="transparent"), top)
        out = []
        for spec in specs:
            text, cmd, kind = spec[0], spec[1], (spec[2] if len(spec) > 2 else "secondary")
            out.append(button(fr, text, cmd, kind))

        applied_columns = 0

        def layout(event=None):
            nonlocal applied_columns
            available = event.width if event else fr.winfo_width()
            widths = [b.winfo_reqwidth() + 8 for b in out]
            columns = len(out)
            while columns > 1 and sum(max(widths[index::columns]) for index in range(columns)) > available:
                columns -= 1
            if columns == applied_columns:
                return
            applied_columns = columns
            for index, widget in enumerate(out):
                widget.grid(row=index // columns, column=index % columns, sticky="w", padx=(0, 8), pady=(0, 4))

        if out:
            fr.bind("<Configure>", layout)
            layout()
        return out

    def note(self, text, kind="info"):
        bg, fg = BADGE[kind]
        fr = self._pad(ctk.CTkFrame(self, fg_color=bg, corner_radius=8), 12)
        glyph = {"info": I.info, "warn": I.warn, "bad": I.warn, "ok": I.check}.get(kind, I.info)
        ctk.CTkLabel(fr, text=glyph, font=icon(12), text_color=fg).pack(side="left", padx=(12, 8), pady=8, anchor="n")
        lb = ctk.CTkLabel(fr, text=text, font=ui(9), text_color=fg, anchor="w", justify="left")
        lb.pack(side="left", fill="x", expand=True, padx=(0, 12), pady=8)
        self.wraps.append(lb)
        self.after(10, self._on_resize)
        return fr

    def output(self, height=220):
        return self._pad(OutputBox(self, self.app, height=height), 12)

    def progress(self):
        pb = ctk.CTkProgressBar(self, mode="indeterminate", progress_color=C.acc, fg_color=C.track, height=4)
        self._pad(pb, 12)
        pb.start()
        return pb

    def frame(self, top=10):
        return self._pad(ctk.CTkFrame(self, fg_color="transparent"), top)

    def empty(self, glyph, title, text):
        fr = ctk.CTkFrame(self, fg_color="transparent")
        fr.pack(fill="both", expand=True, pady=(110, 0))
        ctk.CTkLabel(fr, text=glyph, font=icon(34), text_color=C.line2).pack()
        ctk.CTkLabel(fr, text=title, font=disp(15), text_color=C.fg2).pack(pady=(14, 4))
        ctk.CTkLabel(fr, text=text, font=ui(10), text_color=C.mut, wraplength=380, justify="center").pack()


# ----------------------------------------------------------------------------- diyaloglar
def set_icon(app, win):
    """customtkinter alt pencerelere kendi simgesini ~200 ms sonra koyar; ardından NOVA simgesini geri yükle."""
    ico = getattr(app, "ico_path", None)
    if not ico:
        return
    for ms in (0, 260, 600):
        win.after(ms, lambda: win.winfo_exists() and win.iconbitmap(ico))


def confirm(app, title, message, ok_text="Devam et", danger=False):
    result = {"ok": False}
    win = ctk.CTkToplevel(app)
    win.title(title)
    win.configure(fg_color=C.panel)
    win.resizable(False, False)
    win.transient(app)
    lines = message.split("\n")
    if len(lines) > 12:
        message = "\n".join(lines[:11] + [f"… ve {len(lines) - 11} hedef daha"])
    w = 500
    win.withdraw()
    ctk.CTkLabel(win, text=title, font=disp(15), text_color=C.fg, anchor="w").pack(fill="x", padx=24, pady=(22, 6))
    ctk.CTkLabel(win, text=message, font=ui(10), text_color=C.fg2, anchor="w", justify="left",
                 wraplength=440).pack(fill="x", padx=24)
    bar = ctk.CTkFrame(win, fg_color="transparent")
    bar.pack(side="bottom", fill="x", padx=24, pady=20)

    def done(v):
        result["ok"] = v
        win.grab_release()
        win.destroy()

    button(bar, ok_text, lambda: done(True), "danger" if danger else "primary").pack(side="right")
    button(bar, "Vazgeç", lambda: done(False), "secondary").pack(side="right", padx=(0, 8))
    win.protocol("WM_DELETE_WINDOW", lambda: done(False))
    win.bind("<Escape>", lambda e: done(False))
    win.update_idletasks()
    h = win.winfo_reqheight()
    x = app.winfo_rootx() + (app.winfo_width() - w) // 2
    y = app.winfo_rooty() + max((app.winfo_height() - h) // 3, 20)
    win.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
    win.deiconify()
    set_icon(app, win)
    win.after(60, lambda: (win.lift(), win.focus_force(), win.grab_set()))
    app.wait_window(win)
    return result["ok"]


class Toast:
    def __init__(self, app):
        self.app = app
        self.frame = None
        self.job = None

    def show(self, text, kind="ok"):
        if self.frame:
            self.frame.destroy()
            if self.job:
                self.app.after_cancel(self.job)
        bg, fg = BADGE.get(kind, BADGE["info"])
        self.frame = ctk.CTkFrame(self.app, fg_color=bg, corner_radius=8, border_width=1, border_color=mix(bg, fg, .3))
        glyph = {"ok": I.check, "warn": I.warn, "bad": I.warn}.get(kind, I.info)
        ctk.CTkLabel(self.frame, text=glyph, font=icon(12), text_color=fg).pack(side="left", padx=(12, 8), pady=10)
        ctk.CTkLabel(self.frame, text=text, font=ui(10), text_color=fg, wraplength=360, justify="left").pack(
            side="left", padx=(0, 14), pady=10)
        self.frame.place(relx=1.0, rely=1.0, anchor="se", x=-24, y=-44)
        self.frame.lift()
        self.job = self.app.after(4200, self.hide)

    def hide(self):
        if self.frame:
            self.frame.destroy()
            self.frame = None


class Sparkline(tk.Canvas):
    def __init__(self, master, color, height=46, bg=C.card, maxv=100):
        super().__init__(master, height=height, bg=bg, highlightthickness=0, bd=0)
        self.color = color
        self.maxv = maxv
        self.values = []
        self.bg = bg
        self.bind("<Configure>", lambda e: self.draw())

    def push(self, v, n=60):
        self.values.append(v)
        self.values = self.values[-n:]
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10 or len(self.values) < 2:
            return
        mx = max(self.maxv, max(self.values) * 1.1 if self.maxv == 0 else self.maxv) or 1
        n = 60
        step = w / (n - 1)
        start = n - len(self.values)
        pts = []
        for i, v in enumerate(self.values):
            x = (start + i) * step
            y = h - 3 - (min(v, mx) / mx) * (h - 8)
            pts.append((x, y))
        for gy in (0.25, 0.5, 0.75):
            self.create_line(0, h * gy, w, h * gy, fill=mix(self.bg, C.line2, .5))
        poly = [pts[0][0], h] + [c for p in pts for c in p] + [pts[-1][0], h]
        self.create_polygon(poly, fill=mix(self.bg, self.color, .18), outline="")
        self.create_line(*[c for p in pts for c in p], fill=self.color, width=2, smooth=True)
        x, y = pts[-1]
        self.create_oval(x - 3, y - 3, x + 3, y + 3, fill=self.color, outline=self.bg)


class BgTask:
    """Arka plan işi + iptal bayrağı."""

    def __init__(self):
        self.stop = threading.Event()
