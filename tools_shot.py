"""Geliştirme aracı: her sayfaya geçip pencerenin ekran görüntüsünü kaydeder (python main.py --no-admin --shot <klasör>)."""
import os

from PIL import ImageGrab


def schedule_shots(app, outdir):
    os.makedirs(outdir, exist_ok=True)
    keys = [p for p in app.page_classes]
    state = {"i": 0}

    def grab(name):
        app.update()
        x, y = app.winfo_rootx(), app.winfo_rooty()
        w, h = app.winfo_width(), app.winfo_height()
        ImageGrab.grab((x, y, x + w, y + h), all_screens=True).save(os.path.join(outdir, f"{name}.png"))

    def step():
        if state["i"] >= len(keys):
            app.quit_app()
            return
        key = keys[state["i"]]
        app.show(key)
        page = app.pages[key]

        def after_load():
            grab(f"{state['i']:02d}-{key}")
            lp = getattr(page, "lp", None)
            if lp and lp.items:
                first = next((it for it in lp.visible() if it.key), None)
                if first:
                    lp.select(first.key)
                    app.after(2500, lambda: (grab(f"{state['i']:02d}-{key}-detail"), nxt()))
                    return
            nxt()

        def nxt():
            state["i"] += 1
            app.after(300, step)
        app.after(9000 if key in ("hardware", "apps", "security") else 5000, after_load)

    app.after(1500, step)
