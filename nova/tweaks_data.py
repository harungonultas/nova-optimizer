"""İnce ayar tanımları. Her ayar durumunu okuyabilir, uygulanabilir ve geri alınabilir.

Eski sürümdeki etkisiz/zararlı ayarlar çıkarıldı:
- Prefetch klasörünü silmek (açılışı yavaşlatır)
- LargeSystemCache=1 (masaüstünde bellek baskısını artırır)
- NonBestEffortLimit=0 (Windows zaten bant genişliği ayırmıyor; efsane)
- NoThumbnailCache (gezgini hızlandırmaz, küçük resimleri her seferinde yeniden üretir)
- USB\\DisableIdleOnSuspend (Windows'ta böyle bir ayar yok)
- Nagle ayarı kök anahtara yazılıyordu; artık her ağ arayüzüne ayrı yazılıyor.
"""
import winreg

from . import actions, util

DW, SZ = "DWORD", "SZ"
HKLM, HKCU = "HKLM", "HKCU"

CTX_KEY = r"Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}"


class Tweak:
    def __init__(self, id, title, cat, desc, ops=(), risk="safe", restart=None, defaults=None,
                 check=None, apply=None, note=None, ops_fn=None):
        self.id, self.title, self.cat, self.desc = id, title, cat, desc
        self._ops = list(ops)          # (hive, path, name, type, value[, cleanup_key])
        self.ops_fn = ops_fn
        self.risk = risk               # safe | care
        self.restart = restart         # None | explorer | signout | reboot
        self.defaults = defaults or {} # name -> varsayılan değer (None = sil)
        self._check = check
        self._apply = apply
        self.note = note

    def ops(self):
        return self.ops_fn() if self.ops_fn else self._ops

    def is_on(self):
        if self._check:
            return self._check()
        ops = self.ops()
        if not ops:
            return False
        for op in ops:
            hive, path, name, typ, val = op[:5]
            ok, cur, _ = util.reg_get(hive, path, name)
            if not ok:
                return False
            if typ == DW and cur != val:
                return False
            if typ == SZ and str(cur) != str(val):
                return False
        return True

    def command_text(self):
        if self._apply:
            return self._apply("describe")
        lines = []
        for op in self.ops():
            hive, path, name, typ, val = op[:5]
            nm = f'/v {name}' if name else "/ve"
            lines.append(f'reg add "{hive}\\{path}" {nm} /t REG_{typ} /d {val} /f')
        return "\n".join(lines) or "(bu bilgisayarda uygulanacak arayüz bulunamadı)"


# ---------------------------------------------------------------- özel ayarlar
def _nagle_ops():
    base = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
    ops = []
    for sub in util.reg_subkeys(winreg.HKEY_LOCAL_MACHINE, base):
        vals = util.reg_values(winreg.HKEY_LOCAL_MACHINE, base + "\\" + sub)
        ip = vals.get("DhcpIPAddress", (None,))[0] or vals.get("IPAddress", (None,))[0]
        if isinstance(ip, list):
            ip = ip[0] if ip else None
        if ip and ip != "0.0.0.0":
            p = base + "\\" + sub
            ops.append((HKLM, p, "TcpAckFrequency", DW, 1))
            ops.append((HKLM, p, "TCPNoDelay", DW, 1))
    return ops


def _ultimate(mode):
    if mode == "describe":
        return ("powercfg -duplicatescheme e9a42b02-d5df-448d-aa00-03f14749eb61\n"
                "powercfg /setactive <yeni plan>")
    if mode == "check":
        p = actions.find_ultimate()
        return bool(p and p["active"])
    # apply -> (ok, msg, undo)
    plans = actions.power_plans()
    prev = actions.active_plan()
    existing = actions.find_ultimate(plans)
    created = None
    guid = existing["guid"] if existing else None
    if not guid:
        guid = created = actions.add_ultimate()
    if not guid:
        return False, "Nihai Performans planı eklenemedi (bu Windows sürümü desteklemiyor olabilir).", None
    ok, out = actions.set_plan(guid)
    cmds = [f"powercfg /setactive {prev}"] if prev else []
    if created:
        cmds.append(f"powercfg -delete {created}")
    return ok, ("Nihai Performans planı etkin." if ok else out), {"kind": "cmd", "cmds": cmds}


def _hibernate(mode):
    if mode == "describe":
        return "powercfg -h off"
    if mode == "check":
        ok, v, _ = util.reg_get(HKLM, r"SYSTEM\CurrentControlSet\Control\Power", "HibernateEnabled")
        return ok and v == 0
    rc, out = util.run(["powercfg", "-h", "off"])
    return rc == 0, ("Hazırda bekletme kapatıldı, hiberfil.sys silindi." if rc == 0 else out), \
        {"kind": "cmd", "cmds": ["powercfg -h on"]}


TWEAKS = [
    # ----------------------------------------------------------- Gizlilik
    Tweak("telemetry", "Telemetriyi en aza indir", "Gizlilik",
          "Windows'un Microsoft'a gönderdiği tanılama verisini en düşük seviyeye indirir. Pro sürümde "
          "'yalnızca gerekli veriler' seviyesine iner. Performans etkisi küçüktür; asıl kazanç gizlilik.",
          [(HKLM, r"SOFTWARE\Policies\Microsoft\Windows\DataCollection", "AllowTelemetry", DW, 0)],
          defaults={"AllowTelemetry": None}),
    Tweak("adid", "Reklam kimliğini kapat", "Gizlilik",
          "Uygulamaların sana özel reklam göstermek için kullandığı reklam kimliğini kapatır.",
          [(HKCU, r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "Enabled", DW, 0)],
          defaults={"Enabled": 1}),
    Tweak("suggest", "Başlat menüsü önerilerini ve reklamları kapat", "Gizlilik",
          "Başlat menüsündeki 'önerilen uygulamalar', ipuçları ve kendiliğinden kurulan uygulamaları kapatır.",
          [(HKCU, r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SubscribedContent-338388Enabled", DW, 0),
           (HKCU, r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SystemPaneSuggestionsEnabled", DW, 0),
           (HKCU, r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SilentInstalledAppsEnabled", DW, 0),
           (HKCU, r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SoftLandingEnabled", DW, 0)],
          defaults={"SubscribedContent-338388Enabled": 1, "SystemPaneSuggestionsEnabled": 1,
                    "SilentInstalledAppsEnabled": 1, "SoftLandingEnabled": 1}),
    Tweak("activity", "Etkinlik geçmişini kapat", "Gizlilik",
          "Açtığın uygulama ve dosyaların geçmişinin toplanmasını ve buluta yüklenmesini durdurur.",
          [(HKLM, r"SOFTWARE\Policies\Microsoft\Windows\System", "PublishUserActivities", DW, 0),
           (HKLM, r"SOFTWARE\Policies\Microsoft\Windows\System", "UploadUserActivities", DW, 0)],
          defaults={"PublishUserActivities": None, "UploadUserActivities": None}),
    Tweak("websearch", "Başlat aramasında web sonuçlarını kapat", "Gizlilik",
          "Başlat menüsü araması yalnızca bilgisayarındaki uygulama, ayar ve dosyaları gösterir; yazdıkların "
          "Bing'e gönderilmez. Gezgin yeniden başlatılınca etkinleşir.",
          [(HKCU, r"Software\Policies\Microsoft\Windows\Explorer", "DisableSearchBoxSuggestions", DW, 1),
           (HKCU, r"Software\Microsoft\Windows\CurrentVersion\Search", "BingSearchEnabled", DW, 0)],
          restart="explorer", defaults={"DisableSearchBoxSuggestions": None, "BingSearchEnabled": None}),
    Tweak("copilot", "Copilot'u kapat", "Gizlilik",
          "Görev çubuğundaki Copilot düğmesini ve kısayolunu ilke ile kapatır.",
          [(HKCU, r"Software\Policies\Microsoft\Windows\WindowsCopilot", "TurnOffWindowsCopilot", DW, 1)],
          restart="explorer", defaults={"TurnOffWindowsCopilot": None}),
    Tweak("tailored", "Kişiselleştirilmiş deneyimleri kapat", "Gizlilik",
          "Tanılama verilerine göre ipucu ve öneri gösterilmesini kapatır.",
          [(HKCU, r"Software\Microsoft\Windows\CurrentVersion\Privacy", "TailoredExperiencesWithDiagnosticDataEnabled", DW, 0)],
          defaults={"TailoredExperiencesWithDiagnosticDataEnabled": 1}),

    # ----------------------------------------------------------- Oyun
    Tweak("gamedvr", "Xbox Game DVR arka plan kaydını kapat", "Oyun",
          "Game Bar'ın oyun sırasında arka planda sürekli video kaydı tutmasını kapatır. Kayıt özelliğini "
          "kullanmıyorsan açık kalmasının faydası yok.",
          [(HKCU, r"System\GameConfigStore", "GameDVR_Enabled", DW, 0),
           (HKCU, r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled", DW, 0)],
          defaults={"GameDVR_Enabled": 1, "AppCaptureEnabled": 1}),
    Tweak("gamemode", "Windows Oyun Modunu aç", "Oyun",
          "Windows'un kendi Oyun Modu, oyun açıkken arka plan güncellemelerini ve bildirimleri kısıtlar. "
          "Genelde açık olması önerilir.",
          [(HKCU, r"Software\Microsoft\GameBar", "AutoGameModeEnabled", DW, 1)],
          defaults={"AutoGameModeEnabled": None}),
    Tweak("hags", "Donanım hızlandırmalı GPU zamanlaması", "Oyun",
          "Ekran kartının kendi belleğini daha doğrudan yönetmesini sağlar. Güncel NVIDIA/AMD kartlarda "
          "gecikmeyi azaltabilir; eski kart veya sürücülerde sorun çıkarabilir.",
          [(HKLM, r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "HwSchMode", DW, 2)],
          risk="care", restart="reboot", defaults={"HwSchMode": 1}),
    Tweak("mouseaccel", "Fare ivmesini kapat", "Oyun",
          "'İşaretçi hassasiyetini artır' seçeneğini kapatır. Fareyi aynı mesafe hareket ettirdiğinde imleç "
          "hıza bakmadan aynı mesafeye gider; nişan alırken tutarlılık sağlar.",
          [(HKCU, r"Control Panel\Mouse", "MouseSpeed", SZ, "0"),
           (HKCU, r"Control Panel\Mouse", "MouseThreshold1", SZ, "0"),
           (HKCU, r"Control Panel\Mouse", "MouseThreshold2", SZ, "0")],
          restart="signout", defaults={"MouseSpeed": "1", "MouseThreshold1": "6", "MouseThreshold2": "10"}),
    Tweak("sysresp", "Oyunlara daha fazla işlemci önceliği", "Oyun",
          "Çoklu ortam zamanlayıcısının arka plan işlere ayırdığı payı %20'den %10'a düşürür. Dürüst not: çoğu "
          "sistemde ölçülebilir bir fark yaratmaz.",
          [(HKLM, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile", "SystemResponsiveness", DW, 10)],
          restart="reboot", defaults={"SystemResponsiveness": 20}),

    # ----------------------------------------------------------- Ağ
    Tweak("nagle", "Nagle algoritmasını kapat (düşük gecikme)", "Ağ",
          "Küçük ağ paketlerinin biriktirilmeden hemen gönderilmesini sağlar. Bazı eski çevrim içi oyunlarda "
          "gecikmeyi azaltır. Her etkin ağ arayüzüne ayrı ayrı yazılır. Dürüst not: modern oyunların çoğu bunu "
          "zaten kendi içinde kapatır; fark genelde görülmez.",
          ops_fn=_nagle_ops, restart="reboot", defaults={"TcpAckFrequency": None, "TCPNoDelay": None}),

    # ----------------------------------------------------------- Arayüz
    Tweak("menudelay", "Menü açılma gecikmesini kaldır", "Arayüz",
          "Alt menülerin açılmadan önce beklediği 400 ms gecikmeyi sıfırlar. Performansı değil, hissi etkiler.",
          [(HKCU, r"Control Panel\Desktop", "MenuShowDelay", SZ, "0")],
          restart="signout", defaults={"MenuShowDelay": "400"}),
    Tweak("autoend", "Yanıt vermeyen uygulamaları otomatik kapat", "Arayüz",
          "Kapatma veya oturum kapatma sırasında yanıt vermeyen uygulamalar için beklemeden kapatır.",
          [(HKCU, r"Control Panel\Desktop", "AutoEndTasks", SZ, "1")],
          defaults={"AutoEndTasks": None}),
    Tweak("startdelay", "Açılışta başlangıç programı gecikmesini kaldır", "Arayüz",
          "Windows, oturum açtıktan sonra başlangıç programlarını birkaç saniye geciktirir. Bu ayar beklemeyi kaldırır.",
          [(HKCU, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Serialize", "StartupDelayInMSec", DW, 0)],
          defaults={"StartupDelayInMSec": None}),
    Tweak("fileext", "Dosya uzantılarını göster", "Arayüz",
          "Gezgin'de dosya uzantılarını (.exe, .pdf gibi) gösterir. 'fatura.pdf.exe' gibi sahte dosyaları fark etmeyi sağlar.",
          [(HKCU, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "HideFileExt", DW, 0)],
          restart="explorer", defaults={"HideFileExt": 1}),
    Tweak("classicmenu", "Klasik sağ tık menüsü (Windows 11)", "Arayüz",
          "Windows 11'in kısaltılmış sağ tık menüsü yerine tüm seçeneklerin olduğu klasik menüyü getirir.",
          [(HKCU, CTX_KEY + r"\InprocServer32", "", SZ, "", CTX_KEY)],
          restart="explorer", defaults={"": None}),
    Tweak("thispc", "Gezgin 'Bu bilgisayar' ile açılsın", "Arayüz",
          "Dosya Gezgini Giriş yerine sürücülerin listelendiği 'Bu bilgisayar' görünümüyle açılır.",
          [(HKCU, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "LaunchTo", DW, 1)],
          defaults={"LaunchTo": None}),

    # ----------------------------------------------------------- Sistem
    Tweak("ultimate", "Nihai Performans güç planı", "Sistem",
          "Gizli 'Nihai Performans' planını ekler ve etkinleştirir. İşlemci hiç düşük güç durumuna inmez. "
          "Masaüstü için uygundur; dizüstünde pili hızlı tüketir.",
          risk="care", check=lambda: _ultimate("check"), apply=_ultimate),
    Tweak("hibernate", "Hazırda bekletmeyi kapat (hiberfil.sys sil)", "Sistem",
          "Hazırda bekletme dosyasını silerek RAM boyutunun yaklaşık %40'ı kadar disk alanı açar. "
          "Hızlı Başlatma da kapanır. Dizüstünde hazırda bekletme kullanıyorsan açma.",
          risk="care", check=lambda: _hibernate("check"), apply=_hibernate),
    Tweak("faststartup", "Hızlı Başlatmayı kapat", "Sistem",
          "Kapat'a basınca sistemin tam kapanmasını sağlar. Çift önyükleme, sürücü güncellemeleri ve "
          "'yeniden başlatınca düzelen' sorunlar için faydalıdır. Açılış birkaç saniye uzayabilir.",
          [(HKLM, r"SYSTEM\CurrentControlSet\Control\Session Manager\Power", "HiberbootEnabled", DW, 0)],
          defaults={"HiberbootEnabled": 1}),
    Tweak("wudrivers", "Windows Update sürücü güncellemelerini durdur", "Sistem",
          "Windows Update'in ekran kartı gibi sürücüleri kendiliğinden değiştirmesini engeller. Sürücüleri "
          "üreticinin sitesinden kendin güncellemen gerekir.",
          [(HKLM, r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate", "ExcludeWUDriversInQualityUpdate", DW, 1)],
          risk="care", defaults={"ExcludeWUDriversInQualityUpdate": None}),
    Tweak("bgapps", "Mağaza uygulamalarının arka planda çalışmasını kapat", "Sistem",
          "Microsoft Store uygulamalarının kapalıyken arka planda çalışmasını ilke ile engeller. Bu "
          "uygulamaların bildirimleri gecikebilir.",
          [(HKLM, r"SOFTWARE\Policies\Microsoft\Windows\AppPrivacy", "LetAppsRunInBackground", DW, 2)],
          risk="care", defaults={"LetAppsRunInBackground": None}),
    Tweak("verbose", "Açılış/kapanışta ayrıntılı durum mesajları", "Sistem",
          "Açılış ve kapanışta 'Lütfen bekleyin' yerine Windows'un o an ne yaptığını gösterir. Takılmaları teşhis etmeye yarar.",
          [(HKLM, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System", "VerboseStatus", DW, 1)],
          defaults={"VerboseStatus": None}),
]

def _display_version():
    ok, v, _ = util.reg_get(HKLM, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "DisplayVersion")
    return str(v) if ok else "25H2"


EDGE = r"SOFTWARE\Policies\Microsoft\Edge"
WU = r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate"
AI = r"Software\Policies\Microsoft\Windows\WindowsAI"

TWEAKS += [
    # ----------------------------------------------------------- Yapay zekâ
    Tweak("recall", "Recall'u kapat", "Yapay zekâ",
          "Ekranının düzenli aralıklarla görüntüsünü alıp aranabilir hale getiren Recall özelliğini ilke ile kapatır. "
          "Yalnızca Copilot+ bilgisayarlarda bulunur; diğerlerinde ayar etkisizdir ama zararı yoktur.",
          [(HKCU, AI, "DisableAIDataAnalysis", DW, 1),
           (HKLM, r"SOFTWARE\Policies\Microsoft\Windows\WindowsAI", "AllowRecallEnablement", DW, 0)],
          restart="reboot", defaults={"DisableAIDataAnalysis": None, "AllowRecallEnablement": None}),
    Tweak("clicktodo", "Click to Do'yu kapat", "Yapay zekâ",
          "Ekrandaki metin ve resimlere yapay zekâ işlemleri öneren Click to Do özelliğini kapatır.",
          [(HKCU, AI, "DisableClickToDo", DW, 1)], defaults={"DisableClickToDo": None}),
    Tweak("aisettings", "Ayarlar'daki yapay zekâ aracısını kapat", "Yapay zekâ",
          "Ayarlar uygulamasındaki doğal dil ile arama/değiştirme aracısını kapatır.",
          [(HKLM, r"SOFTWARE\Policies\Microsoft\Windows\WindowsAI", "DisableSettingsAgent", DW, 1)],
          defaults={"DisableSettingsAgent": None}),
    Tweak("paintai", "Paint ve Not Defteri yapay zekâ özelliklerini kapat", "Yapay zekâ",
          "Paint'teki görüntü oluşturucu/üretken doldurma ve Not Defteri'ndeki yeniden yazma özelliklerini ilke ile kapatır.",
          [(HKLM, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Paint", "DisableImageCreator", DW, 1),
           (HKLM, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Paint", "DisableGenerativeFill", DW, 1),
           (HKLM, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Paint", "DisableCocreator", DW, 1),
           (HKLM, r"SOFTWARE\Policies\WindowsNotepad", "DisableAIFeatures", DW, 1)],
          defaults={"DisableImageCreator": None, "DisableGenerativeFill": None, "DisableCocreator": None,
                    "DisableAIFeatures": None}),

    # ----------------------------------------------------------- Güncelleme
    Tweak("wu-noreboot", "Güncelleme sonrası zorla yeniden başlatmayı engelle", "Güncelleme",
          "Oturum açıkken Windows Update'in bilgisayarı kendiliğinden yeniden başlatmasını engeller. Güncellemeler "
          "yine kurulur; yeniden başlatmayı sen yaparsın.",
          [(HKLM, WU + r"\AU", "NoAutoRebootWithLoggedOnUsers", DW, 1)], defaults={"NoAutoRebootWithLoggedOnUsers": None}),
    Tweak("wu-defer", "Özellik güncellemelerini 90 gün ertele", "Güncelleme",
          "Büyük sürüm güncellemeleri (ör. 25H2 → 26H1) çıktıktan 90 gün sonra gelir; ilk hatalar o sürede düzelir. "
          "Güvenlik güncellemeleri etkilenmez.",
          [(HKLM, WU, "DeferFeatureUpdates", DW, 1), (HKLM, WU, "DeferFeatureUpdatesPeriodInDays", DW, 90)],
          defaults={"DeferFeatureUpdates": None, "DeferFeatureUpdatesPeriodInDays": None}),
    Tweak("wu-quality7", "Kalite güncellemelerini 7 gün ertele", "Güncelleme",
          "Aylık toplu güncellemeler çıktıktan 7 gün sonra kurulur. Sorunlu bir güncelleme geri çekilirse sana gelmez.",
          [(HKLM, WU, "DeferQualityUpdates", DW, 1), (HKLM, WU, "DeferQualityUpdatesPeriodInDays", DW, 7)],
          defaults={"DeferQualityUpdates": None, "DeferQualityUpdatesPeriodInDays": None}),
    Tweak("wu-p2p", "Güncellemeleri internetteki diğer bilgisayarlara yüklemeyi kapat", "Güncelleme",
          "Teslim İyileştirme'nin senin bağlantını kullanarak başka bilgisayarlara güncelleme dağıtmasını kapatır. "
          "İndirme yine Microsoft'tan yapılır. Kotalı bağlantıda faydalı.",
          [(HKLM, r"SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization", "DODownloadMode", DW, 0)],
          defaults={"DODownloadMode": None}),
    Tweak("wu-pin", "Windows sürümünü sabitle (yükseltmeyi durdur)", "Güncelleme",
          "Bilgisayarı şu anki Windows 11 sürümünde tutar; o sürümün desteği bitene kadar yalnızca güvenlik "
          "güncellemeleri gelir. Destek bitince ayarı kapatmayı unutma.",
          ops_fn=lambda: [(HKLM, WU, "TargetReleaseVersion", DW, 1), (HKLM, WU, "ProductVersion", SZ, "Windows 11"),
                          (HKLM, WU, "TargetReleaseVersionInfo", SZ, _display_version())],
          risk="care", defaults={"TargetReleaseVersion": None, "ProductVersion": None, "TargetReleaseVersionInfo": None}),

    # ----------------------------------------------------------- Edge
    Tweak("edge-boost", "Edge başlangıç hızlandırmasını kapat", "Edge",
          "Edge, sen açmasan bile Windows açılışında arka planda başlar. Bu ayar onu kapatır.",
          [(HKLM, EDGE, "StartupBoostEnabled", DW, 0)], defaults={"StartupBoostEnabled": None}),
    Tweak("edge-bg", "Edge kapatılınca arka planda çalışmasın", "Edge",
          "Edge penceresi kapanınca uzantıların ve Edge'in arka planda çalışmaya devam etmesini engeller.",
          [(HKLM, EDGE, "BackgroundModeEnabled", DW, 0)], defaults={"BackgroundModeEnabled": None}),
    Tweak("edge-sidebar", "Edge kenar çubuğunu ve Copilot'u kapat", "Edge",
          "Sağdaki kenar çubuğunu (Copilot, araçlar) kaldırır.",
          [(HKLM, EDGE, "HubsSidebarEnabled", DW, 0), (HKLM, EDGE, "CopilotPageContext", DW, 0)],
          defaults={"HubsSidebarEnabled": None, "CopilotPageContext": None}),
    Tweak("edge-shopping", "Edge alışveriş asistanını kapat", "Edge",
          "Alışveriş sitelerinde çıkan fiyat karşılaştırma ve kupon önerilerini kapatır.",
          [(HKLM, EDGE, "EdgeShoppingAssistantEnabled", DW, 0)], defaults={"EdgeShoppingAssistantEnabled": None}),
    Tweak("edge-news", "Edge yeni sekme haberlerini ve önerileri kapat", "Edge",
          "Yeni sekme sayfasındaki haber akışını, Edge içi önerileri ve bildirim balonlarını kapatır.",
          [(HKLM, EDGE, "NewTabPageContentEnabled", DW, 0), (HKLM, EDGE, "ShowRecommendationsEnabled", DW, 0),
           (HKLM, EDGE, "SpotlightExperiencesAndRecommendationsEnabled", DW, 0)],
          defaults={"NewTabPageContentEnabled": None, "ShowRecommendationsEnabled": None,
                    "SpotlightExperiencesAndRecommendationsEnabled": None}),
    Tweak("edge-telemetry", "Edge veri toplamasını kapat", "Edge",
          "Edge'in kullanım ve tanılama verisi göndermesini ve göz atma geçmişine göre kişiselleştirmeyi kapatır.",
          [(HKLM, EDGE, "DiagnosticData", DW, 0), (HKLM, EDGE, "PersonalizationReportingEnabled", DW, 0)],
          defaults={"DiagnosticData": None, "PersonalizationReportingEnabled": None}),
    Tweak("edge-firstrun", "Edge ilk açılış sihirbazını ve varsayılan tarayıcı uyarısını kapat", "Edge",
          "Edge'in 'varsayılan tarayıcı yap', 'hesabınla giriş yap' gibi açılış ekranlarını kapatır.",
          [(HKLM, EDGE, "HideFirstRunExperience", DW, 1), (HKLM, EDGE, "DefaultBrowserSettingEnabled", DW, 0)],
          defaults={"HideFirstRunExperience": None, "DefaultBrowserSettingEnabled": None}),
]
TWEAKS = [t for t in TWEAKS if t is not None]

BY_ID = {t.id: t for t in TWEAKS}

PROFILES = {
    "p-game": ("Oyun profili", "Oyun için önerilen ayarların tamamı.",
               ["gamedvr", "gamemode", "mouseaccel", "sysresp", "nagle", "ultimate"]),
    "p-privacy": ("Gizlilik profili", "Veri toplama ve reklamla ilgili ayarların tamamı.",
                  ["telemetry", "adid", "suggest", "activity", "websearch", "copilot", "tailored"]),
    "p-clean": ("Sade Windows profili", "Gereksiz öneri, gecikme ve dikkat dağıtıcıları kaldırır.",
                ["suggest", "websearch", "menudelay", "startdelay", "fileext", "classicmenu", "thispc", "autoend"]),
    "p-laptop": ("Dizüstü/pil profili", "Pil ömrü için arka plan etkinliğini azaltır.",
                 ["bgapps", "gamedvr", "suggest", "edge-boost", "edge-bg"]),
    "p-edge": ("Edge sadeleştirme", "Edge'in arka planda çalışmasını, reklam/önerilerini, kenar çubuğunu ve veri "
               "toplamasını kapatır.",
               ["edge-boost", "edge-bg", "edge-sidebar", "edge-shopping", "edge-news", "edge-telemetry", "edge-firstrun"]),
    "p-ai": ("Yapay zekâ özelliklerini kapat", "Recall, Click to Do, Copilot ve uygulama içi yapay zekâ özellikleri.",
             ["recall", "clicktodo", "aisettings", "paintai", "copilot"]),
    "p-update": ("Güncelleme denetimi", "Güncellemeleri kapatmadan kontrolü sana verir: zorla yeniden başlatma yok, "
                 "erteleme var.", ["wu-noreboot", "wu-defer", "wu-quality7", "wu-p2p"]),
}
