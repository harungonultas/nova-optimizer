"""Bakım araçları için kategorili giriş sayfası."""
import customtkinter as ctk

from ..theme import C, I, icon, ui
from ..widgets import DetailPane, button
from .base import Page


GROUPS = (
    ("Kurulum ve sadeleştirme", (
        ("setup", "Format Sonrası Kurulum", "Programları toplu kur ve sürücü yedeğini yükle."),
        ("format-plan", "Kişisel Format Paketi", "Program ve ayar seçimlerini bir dosyada taşı."),
        ("simplify", "Windows’u Sadeleştir", "Hazır uygulamaları kaldır ve isteğe bağlı bileşenleri düzenle."),
        ("apps", "Uygulamalar", "Kurulu programları incele ve güncelle."),
    )),
    ("Bakım ve onarım", (
        ("clean", "Derin Temizlik", "Temizlenebilecek dosyaları tara ve disk alanını incele."),
        ("repair", "Windows Onarımı", "Sistem dosyalarını denetle ve geri yükleme noktası oluştur."),
        ("diag", "Tanılama", "Açılış sürelerini, çökmeleri ve uyku sorunlarını incele."),
        ("hardware", "Donanım", "Diskleri, ekranları ve sürücüleri incele."),
        ("net", "Ağ ve DNS", "Bağlantıyı ve DNS yanıt sürelerini test et."),
    )),
    ("Windows yönetimi", (
        ("startup", "Başlangıç Programları", "Windows ile birlikte açılan programları düzenle."),
        ("power", "Güç", "Güç planlarını ve pil bilgilerini incele."),
        ("security", "Güvenlik", "Windows güvenlik ayarlarının durumunu kontrol et."),
        ("services", "Hizmetler", "Windows hizmetlerini ve çalışma durumlarını incele."),
        ("tasks", "Görevler", "Zamanlanmış görevleri incele."),
        ("history", "Geçmiş ve Geri Alma", "NOVA değişikliklerini gör ve geri alınabilir işlemleri geri al."),
    )),
)


class MaintenancePage(Page):
    key = "maintenance"
    title = "Bakım Araçları"
    glyph = I.repair

    def __init__(self, master, app):
        super().__init__(master, app)
        pane = DetailPane(self, app)
        pane.pack(fill="both", expand=True)
        pane.h1(self.title, "Açmak istediğin aracı seç.")
        self.tool_buttons = {}
        for group, entries in GROUPS:
            pane.h2(group)
            frame = pane.frame(5)
            for key, title, description in entries:
                row = ctk.CTkFrame(frame, fg_color=C.card, border_width=1, border_color=C.line2, corner_radius=7)
                row.pack(fill="x", pady=3)
                ctk.CTkLabel(row, text=app.page_classes[key].glyph, font=icon(14), text_color=C.acc,
                             width=30).pack(side="left", padx=(10, 5))
                action = button(row, "Aç", lambda target=key: app.show(target),
                                "primary" if key == "setup" else "secondary", width=56)
                action.pack(side="right", padx=10, pady=6)
                self.tool_buttons[key] = action
                labels = ctk.CTkFrame(row, fg_color="transparent")
                labels.pack(side="left", fill="x", expand=True, pady=5)
                ctk.CTkLabel(labels, text=title, font=ui(10, "bold"), anchor="w", height=20).pack(fill="x")
                ctk.CTkLabel(labels, text=description, font=ui(9), text_color=C.fg2, anchor="w",
                             justify="left", wraplength=440, height=19).pack(fill="x")
