"""Atölye teması: renkler, yazı tipleri ve simge kodları."""
import tkinter.font as tkfont

ACCENTS = {
    "Amber": "#ffad32",
    "Turkuaz": "#2ec4b6",
    "Mercan": "#ff6b5b",
    "Mavi": "#5b8def",
    "Yeşil": "#4cc38a",
    "Lavanta": "#a78bfa",
}


class C:
    bg = "#14161a"
    rail = "#0e1013"
    panel = "#181a1f"
    hover = "#1d2026"
    sel = "#22252c"
    line = "#23262c"
    line2 = "#393e47"
    card = "#1b1e24"
    input = "#0e1013"
    fg = "#e6e8ec"
    fg2 = "#b5bac3"
    mut = "#9ca3af"
    acc = "#ffad32"
    on_acc = "#14161a"
    ok = "#7fd69b"
    ok_bg = "#1f3326"
    warn = "#f0b866"
    warn_bg = "#3a2a17"
    bad = "#ff6b6b"
    bad_bg = "#3a1d1f"
    info = "#8fb8ff"
    info_bg = "#1c2840"
    track = "#2f333b"


BADGE = {
    "ok": (C.ok_bg, C.ok),
    "warn": (C.warn_bg, C.warn),
    "bad": (C.bad_bg, C.bad),
    "info": (C.info_bg, C.info),
    "mut": (C.sel, C.fg2),
}


def set_accent(name):
    C.acc = ACCENTS.get(name, ACCENTS["Amber"])


class F:
    ui = "Segoe UI"
    disp = "Segoe UI"
    mono = "Consolas"
    icon = "Segoe MDL2 Assets"


def init_fonts(root):
    fams = set(tkfont.families(root))

    def pick(*names):
        for n in names:
            if n in fams:
                return n
        return names[-1]

    F.ui = pick("Segoe UI Variable Text", "Segoe UI")
    F.disp = pick("Segoe UI Variable Display", "Segoe UI Semibold", "Segoe UI")
    F.mono = pick("Cascadia Mono", "Cascadia Code", "Consolas")
    F.icon = pick("Segoe Fluent Icons", "Segoe MDL2 Assets")


PX = 4 / 3  # customtkinter yazı boyutunu piksel kabul eder; punto -> piksel


def ui(size=10, weight="normal"):
    """customtkinter bileşenleri için (punto cinsinden verilir)."""
    return (F.ui, round(size * PX), weight)


def disp(size=16, weight="bold"):
    return (F.disp, round(size * PX), weight)


def mono(size=9):
    return (F.mono, round(size * PX))


def icon(size=14):
    return (F.icon, round(size * PX))


def tui(size=10, weight="normal"):
    """Düz tkinter bileşenleri için (tk punto kullanır)."""
    return (F.ui, size, weight)


def tmono(size=9):
    return (F.mono, size)


class I:
    """Segoe Fluent/MDL2 simge kodları."""
    dash = ""
    game = ""
    tweak = ""
    clean = ""
    startup = ""
    services = ""
    tasks = ""
    net = ""
    shield = ""
    power = ""
    apps = ""
    chip = ""
    repair = ""
    history = ""
    settings = ""
    search = ""
    check = ""
    close = ""
    refresh = ""
    warn = ""
    info = ""
    folder = ""
    undo = ""
    arrow = ""
