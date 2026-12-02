"""Tanılama raporunun önizleme ve HTML çıktısı aynı alan listesini kullanır."""
import html
import os
import tempfile

METRICS = (("cpu", "Ortalama işlemci", "%"), ("peak_cpu", "En yüksek işlemci", "%"),
           ("memory", "Bellek kullanımı", "%"), ("duration", "Ölçüm süresi", " sn"),
           ("disk_mbps", "Disk aktarımı", " MiB/sn"))


def measurement_summary(snapshot):
    return {"captured": snapshot.captured, **{key: getattr(snapshot, key) for key, _, _ in METRICS}}


def measurement_rows(saved):
    if not isinstance(saved, dict):
        return [("Durum", "Henüz performans ölçümü kaydedilmedi.")]
    rows = [("Tarih", saved.get("captured", "—"))]
    for key, label, unit in METRICS:
        value = saved.get(key)
        if isinstance(value, (float, int)):
            rows.append((label, f"{value:g}{unit}"))
    return rows


def render_html(sections):
    esc = lambda value: html.escape(str(value))
    body = []
    for title, rows in sections:
        cells = "".join(f"<tr><th>{esc(key)}</th><td>{esc(value)}</td></tr>" for key, value in rows)
        body.append(f"<h2>{esc(title)}</h2><table>{cells}</table>")
    return ("<!doctype html><html lang='tr'><meta charset='utf-8'><title>NOVA tanılama raporu</title>"
            "<style>body{font:16px system-ui;max-width:800px;margin:36px auto;padding:0 16px}"
            "table{border-collapse:collapse;width:100%}td,th{padding:6px;text-align:left;border-bottom:1px solid #aaa}"
            "</style><h1>NOVA tanılama raporu</h1>" + "".join(body) + "</html>")


def save_html(path, sections):
    folder = os.path.dirname(os.path.abspath(path))
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        name = tmp.name
    try:
        with open(name, "w", encoding="utf-8") as out:
            out.write(render_html(sections))
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
