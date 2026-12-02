"""Task-based navigation for setup, diagnostics and advanced tools."""
import customtkinter as ctk

from ..theme import C, I, icon, ui
from ..widgets import DetailPane, button
from .base import Page


GROUPS = {
    "Format ve kurulum": (
        ("format-checklist", None, "Formattan önce neyi yedeklemeliyim?", "Kişisel dosyalarını ve oyun kayıtlarını listeden kontrol et."),
        ("format-plan", None, "Program listemi kaydet", "Bu bilgisayardaki uygulamalardan bir kurulum listesi hazırla."),
        ("setup", None, "Format sonrası program kur", "Office, tarayıcılar ve diğer uygulamalar arasından seçim yap."),
        ("driver-diagnosis", None, "Eksik sürücüleri bul", "Windows’un sürücüsünü bulamadığı aygıtları gör."),
        ("restart-center", None, "Yeniden başlatmam gerekiyor mu?", "Bekleyen işlemleri ve sonraki adımı kontrol et."),
        ("apps", None, "Kurulu programları yönet", "Programları incele, güncelle veya kaldır."),
    ),
    "Yavaşlık ve oyun": (
        ("diag", "boot", "Bilgisayarım geç açılıyor", "Son açılış sürelerini ve başlangıç uygulamalarını incele."),
        ("performance", None, "Bilgisayarım yavaşladı", "İşlemci ve bellek kullanımını ölç, önceki ölçümle karşılaştır."),
        ("clean", None, "Diskim doldu", "Temizlenebilen dosyaları ve büyüyen klasörleri bul."),
        ("clean", "growth", "Hangi klasörler büyüdü?", "Aynı konumda iki taramayı seçip alan değişimini karşılaştır."),
        ("game", None, "Oyunum takılıyor", "Oyun sırasında ölçüm al veya oyun için geçici ayarları seç."),
        ("startup", None, "Açılışta çalışan programları seç", "Windows ile birlikte başlayan uygulamaları yönet."),
    ),
    "Sorun giderme": (
        ("diag", "report", "Yardım için rapor hazırla", "Kaydetmeden önce paylaşacağın bilgileri kontrol et."),
        ("undo-settings", None, "Yaptığım ayarları geri al", "Bir oturumdan geri almak istediğin değişiklikleri seç."),
        ("history", None, "NOVA neyi değiştirdi?", "İşlem sonuçlarını ve önceki ayarları gör."),
        ("net", None, "İnternet bağlantımı kontrol et", "Ağ bağlantısını ve adres çözümlemesini denetle."),
        ("diag", None, "Windows neden hata verdi?", "Çökmeleri, mavi ekranları ve uyku sorunlarını incele."),
        ("repair", None, "Windows’u onar", "Sistem dosyalarını denetle veya geri yükleme noktası oluştur."),
    ),
    "Gelişmiş araçlar": (
        ("simplify", None, "Windows’u sadeleştir", "İsteğe bağlı bileşenleri ve hazır uygulamaları yönet."),
        ("hardware", None, "Donanım bilgileri", "Diskleri, ekranları ve sürücüleri incele."),
        ("power", None, "Güç ve pil", "Güç planlarını ve pil bilgilerini gör."),
        ("security", None, "Güvenlik durumu", "Windows güvenlik ayarlarını kontrol et."),
        ("services", None, "Windows hizmetleri", "Arka planda çalışan hizmetlerin durumunu gör."),
        ("tasks", None, "Zamanlanmış görevler", "Windows’un belirli aralıklarla çalıştırdığı işlemleri incele."),
    ),
}


class MaintenancePage(Page):
    key = "maintenance"
    title = "Tüm araçlar"
    glyph = I.repair

    def __init__(self, master, app):
        super().__init__(master, app)
        self.pane = DetailPane(self, app)
        self.pane.pack(fill="both", expand=True)
        self.group = next(iter(GROUPS))
        self.render()

    def render(self):
        pane = self.pane
        pane.clear()
        pane.h1("Ne yapmak istiyorsun?", "Bir konu seç veya aradığın işi kendi kelimelerinle yaz.")
        pane.buttons([("Araç ara", self.app.open_palette)])
        pane.buttons([(name, lambda n=name: self.app.show(self.key, n),
                       "primary" if name == self.group else "secondary") for name in GROUPS], top=8)
        pane.h2(self.group)
        self.tool_buttons = {}
        for key, item, title, description in GROUPS[self.group]:
            row = pane._pad(ctk.CTkFrame(pane, fg_color=C.card, corner_radius=7), 5)
            row.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(row, text=self.app.page_classes[key].glyph, font=icon(14), text_color=C.acc,
                         width=30).grid(row=0, column=0, rowspan=2, padx=6)
            labels = []
            for i, text in enumerate((title, description)):
                label = ctk.CTkLabel(row, text=text, anchor="w", justify="left", height=20,
                                     font=ui(10, "bold") if not i else ui(9), text_color=C.fg if not i else C.fg2)
                label.grid(row=i, column=1, sticky="ew", pady=(6, 0) if not i else (0, 6))
                labels.append(label)

            def wrap(event, labels=labels):
                width = max(80, round(self._reverse_widget_scaling(event.width)) - 124)
                for label in labels:
                    if label.cget("wraplength") != width:
                        label.configure(wraplength=width)

            row.bind("<Configure>", wrap, add="+")
            action = button(row, "Aç", lambda k=key, it=item: self.app.show(k, it), width=52)
            action.grid(row=0, column=2, rowspan=2, padx=8)
            self.tool_buttons[(key, item)] = action

    def navigation_item(self):
        return self.group

    def focus_item(self, key):
        if key in GROUPS and key != self.group:
            self.group = key
            self.render()
