# NOVA Optimizer v2 – Eklenebilecek Özellikler

Hazırlanma tarihi: 29.11.2026
Kapsam: Mevcut/planlanan özellik listesinde **olmayan** fikirler. Kaynak olarak WinUtil (Chris Titus), O&O ShutUp10++, BleachBit, Sophia Script, Wise Care 365, Process Lasso, Autoruns/Sysinternals ve Windows 11 24H2/25H2 değişiklikleri incelendi. Hiçbiri birebir kopyalanmadı; yalnızca fikir kaynağı olarak kullanıldı.

**Okuma kılavuzu**
- **Risk:** düşük = geri alınabilir, sistemi bozmaz · orta = yanlış kullanımda bir özellik çalışmayabilir · yüksek = güvenlik ya da veri kaybı riski
- **Zorluk:** kolay = birkaç kayıt anahtarı veya tek PowerShell komutu · orta = ayrıştırma, birden çok adım, durum takibi · zor = Win32 API/ctypes, sürücü ya da ağ protokolü işi
- **Sayfa:** NOVA'daki mevcut sayfa adları kullanıldı. Yeni sayfa gerekiyorsa **(yeni)** diye belirtildi.

---

## 1. Mutlaka eklenmeli

Bunlar ya ölçülebilir fayda sağlıyor, ya kullanıcının gerçekten yaşadığı bir sorunu çözüyor ya da NOVA'nın "geri alınabilir, dürüst araç" kimliğini güçlendiriyor.

### 1.1 Ekran yenileme hızı denetimi
- **Ne yapar:** Her monitörün desteklediği en yüksek yenileme hızını ve şu an kullanılan hızı karşılaştırır. 144 Hz monitör 60 Hz'de çalışıyorsa uyarır ve tek tıkla düzeltir.
- **Gerçek fayda:** Çok yüksek. "Oyunlar akıcı değil" şikayetlerinin önemli bir kısmının sebebi budur. Placebo değil, gözle görülür bir fark yaratır.
- **Risk:** düşük (Windows 15 saniye içinde onaylanmayan modu zaten geri alır; NOVA da önceki modu kaydeder).
- **Zorluk:** orta (`EnumDisplaySettingsW` / `ChangeDisplaySettingsExW` için ctypes gerekiyor).
- **Sayfa:** Gösterge paneli → Öneriler; ayrıntı Donanım sayfasında.

### 1.2 Uygulama başına GPU tercihi
- **Ne yapar:** Çift GPU'lu dizüstülerde bir exe için "Yüksek performans" (harici GPU) ya da "Güç tasarrufu" seçtirir. Bunun için `HKCU\Software\Microsoft\DirectX\UserGpuPreferences` altına `GpuPreference=2;` yazılır.
- **Gerçek fayda:** Yüksek. Oyunun yanlışlıkla dahili GPU'da çalışması yaygın bir sorundur.
- **Risk:** düşük.
- **Zorluk:** kolay.
- **Sayfa:** Görev yöneticisi → işlem detayı; ayrıca Oyun Modu ayarları.

### 1.3 Kalıcı işlem önceliği (IFEO PerfOptions)
- **Ne yapar:** Görev yöneticisindeki öncelik ayarı program kapanınca kaybolur. Bu özellik ayarı `Image File Execution Options\<exe>\PerfOptions` altında `CpuPriorityClass` ve `IoPriority` değerleriyle kalıcı yapar. Process Lasso'nun en çok kullanılan özelliğinin hafif bir karşılığıdır.
- **Gerçek fayda:** Orta. Arka planda yoğun iş çalışırken (render, derleme) ön plandaki uygulamaya fayda sağlar. Boşta duran bir sistemde fark yaratmaz; bu açıkça yazılmalı.
- **Risk:** orta. "Gerçek zamanlı" önceliğe asla izin verilmemeli, sistemi kilitleyebilir. En fazla "Yüksek" sunulmalı.
- **Zorluk:** kolay.
- **Sayfa:** Görev yöneticisi.

### 1.4 Önce/sonra ölçümü (açılış süresi ve kaynak kullanımı)
- **Ne yapar:** Microsoft-Windows-Diagnostics-Performance günlüğündeki olay 100'den (BootDuration, MainPathBootTime) açılış süresini okur. Ayrıca boştaki RAM, işlem sayısı ve başlangıç öğesi sayısını kaydeder. İnce ayar ya da profil uygulandıktan sonra "Açılış 38 sn → 24 sn" gibi gerçek bir karşılaştırma gösterir.
- **Gerçek fayda:** Yüksek, hem kullanıcı hem güven için. NOVA'yı "hissettiren" araçlardan "ölçen" araç konumuna taşır. Placebo ayarlarını da ortaya çıkarır.
- **Risk:** düşük (salt okunur).
- **Zorluk:** orta (`Get-WinEvent` + XML ayrıştırma; olay günlüğü kapalı olabilir).
- **Sayfa:** Gösterge paneli; Geçmiş sayfasında her değişikliğin yanında da görünebilir.

### 1.5 Sapma tespiti (ayarlar geri döndü mü?)
- **Ne yapar:** Uygulanmış ince ayarların hâlâ geçerli olup olmadığını açılışta ya da periyodik olarak kontrol eder. Özellik güncellemeleri (24H2 → 25H2 gibi) telemetri, Copilot, başlat önerileri gibi ayarları sıkça sıfırlar. Bu durumda "Windows güncellemesi 4 ayarınızı geri aldı, yeniden uygula?" diye sorar.
- **Gerçek fayda:** Yüksek. Rakiplerin çoğunda bu yok, kullanıcı ayarlarının sessizce kaybolduğunu fark etmiyor.
- **Risk:** düşük.
- **Zorluk:** orta (her ince ayar için "durumu oku" fonksiyonu gerekiyor; zaten aç/kapa anahtarları için yazılıyor olmalı).
- **Sayfa:** İnce ayarlar (rozet) + Gösterge paneli → Öneriler.

### 1.6 Yapay zekâ özelliklerini kapatma (24H2/25H2)
- **Ne yapar:** Copilot zaten listede. Buna ek olarak **Recall** (`HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsAI`, `AllowRecallEnablement=0`), **Click to Do** (`DisableClickToDo`), Paint/Not Defteri yapay zekâ özellikleri, Edge Copilot kenar çubuğu ve arama kutusundaki "Copilot" önerileri kapatılır. Recall ise isteğe bağlı Windows özelliği olarak tamamen kaldırılabilir.
- **Gerçek fayda:** Gizlilik açısından yüksek, performans açısından düşük. Recall yalnızca Copilot+ PC'lerde çalışır; NOVA bunu algılayıp diğer cihazlarda "uygulanamaz" göstermeli.
- **Risk:** düşük.
- **Zorluk:** kolay (politika anahtarları). Microsoft anahtar adlarını sık değiştirdiği için tablonun güncel tutulması gerekiyor.
- **Sayfa:** İnce ayarlar → Gizlilik; "Gizlilik" profiline eklenmeli.

### 1.7 Uygulama izinleri ve son erişim denetimi (kamera, mikrofon, konum)
- **Ne yapar:** `HKCU\...\CapabilityAccessManager\ConsentStore\<webcam|microphone|location>` altındaki `LastUsedTimeStart/Stop` değerlerini okur. "Hangi uygulama kameranı en son ne zaman kullandı?" listesini gösterir ve izni uygulama bazında kapatır.
- **Gerçek fayda:** Yüksek, gerçek bir güvenlik faydası var. Şüpheli bir uygulamanın mikrofonu kullandığını yakalamak somut bir bilgi.
- **Risk:** düşük.
- **Zorluk:** orta (FILETIME dönüşümü; masaüstü uygulamaları `NonPackaged` alt anahtarında `#` ile kodlanmış yollarla tutuluyor).
- **Sayfa:** Güvenlik.

### 1.8 Zamanlanmış görevler + genişletilmiş başlangıç denetimi
- **Ne yapar:** Başlangıç sayfası şu an yalnızca StartupApproved'u kapsıyor. Kötü amaçlı yazılımlar ve "güncelleyici"ler genelde **Görev Zamanlayıcı**'da (oturum açılışında ya da boştayken tetiklenen), `HKLM\...\Run`, `RunOnce`, Başlangıç klasörü, Winlogon `Shell/Userinit` ve tarayıcı eklentilerinde saklanır. Bu özellik bunları tek listede, yayıncı ve imza durumuyla birlikte gösterir.
- **Gerçek fayda:** Yüksek. Autoruns'un en değerli kısmı. Telemetri görevleri (Compatibility Appraiser, CEIP, ProgramDataUpdater) de buradan kapatılabilir.
- **Risk:** orta. Microsoft imzalı görevlerin kapatılması uyarıyla yapılmalı. Winlogon değerleri yalnızca okunmalı, düzenleme sunulmamalı.
- **Zorluk:** orta (`Get-ScheduledTask` + `Get-AuthenticodeSignature`).
- **Sayfa:** Başlangıç programları ("Zamanlanmış görevler" sekmesi).

### 1.9 Disk sağlığı (SMART) ve SSD TRIM kontrolü
- **Ne yapar:** `Get-PhysicalDisk | Get-StorageReliabilityCounter` ile sıcaklık, aşınma yüzdesi, okuma/yazma hataları ve çalışma saatini gösterir. `fsutil behavior query DisableDeleteNotify` ile TRIM'in açık olup olmadığına bakar. İstenirse `Optimize-Volume -ReTrim` çalıştırır.
- **Gerçek fayda:** Yüksek. Ölmek üzere olan bir diski önceden haber vermek, optimizer'ın yapabileceği en değerli işlerden biri.
- **Risk:** düşük.
- **Zorluk:** orta. Bazı NVMe ve USB diskler veri döndürmez; bu durumda "bilgi yok" gösterilmeli, sahte "sağlıklı" yazılmamalı.
- **Sayfa:** Donanım; kritik durumda Gösterge paneli → Öneriler.

### 1.10 Çökme ve güvenilirlik analizi
- **Ne yapar:** Mavi ekranları (olay 1001 BugCheck, `C:\Windows\Minidump`) hata koduyla, Kernel-Power 41 beklenmedik kapanmalarını ve uygulama çökmelerini (`Win32_ReliabilityRecords`) zaman çizelgesinde gösterir. Yaygın hata kodlarına Türkçe açıklama ekler: `0x124` donanım/hız aşırtma, `0xD1` sürücü, `0x133` DPC_WATCHDOG vb.
- **Gerçek fayda:** Yüksek. "Bilgisayar neden çöküyor?" sorusu bir optimizer'ın cevaplayabileceği gerçek bir soru. Derin döküm analizi (WinDbg) kapsam dışı kalmalı.
- **Risk:** düşük (salt okunur).
- **Zorluk:** orta.
- **Sayfa:** Onarım ("Tanılama" sekmesi).

### 1.11 Uyku ve pil tanılama
- **Ne yapar:** `powercfg /requests` (uykuyu engelleyen işlem), `/lastwake` ve `/waketimers` (bilgisayarı kim uyandırdı), `/sleepstudy` (Modern Standby pil tüketimi) ve `/energy` raporlarını okunabilir hale getirir. Uyandırma yetkisi olan cihazları (`powercfg /devicequery wake_armed`) listeler ve kapatır.
- **Gerçek fayda:** Yüksek. "Çantada ısınıp pili bitiyor" ve "gece kendi kendine açılıyor" dizüstülerde çok yaygın şikayetler.
- **Risk:** düşük.
- **Zorluk:** orta (HTML ve metin çıktılarını ayrıştırmak gerekiyor).
- **Sayfa:** Güç.

### 1.12 Windows Update denetimi (kapatmadan)
- **Ne yapar:** Güncellemeyi tamamen kapatmak yerine şunları sunar: özellik güncellemesini sürüme sabitleme (`TargetReleaseVersion` + `TargetReleaseVersionInfo=25H2`), kalite güncellemelerini erteleme (en fazla 30 gün), aktif saatler, oturum açıkken zorla yeniden başlatmayı engelleme (`NoAutoRebootWithLoggedOnUsers`), Teslim İyileştirme'de internetteki bilgisayarlara yüklemeyi kapatma (`DODownloadMode=0` veya `1`) ve son güncelleme tarihi ile bekleyen güncellemeleri gösterme.
- **Gerçek fayda:** Yüksek. Kullanıcıların "güncellemeyi tamamen kapat" isteğinin arkasındaki asıl dertleri (zorla yeniden başlatma, beklenmedik sürüm atlaması) güvenlik açığı oluşturmadan çözer.
- **Risk:** orta. Erteleme süreleri sınırlı tutulmalı. Politika anahtarları Ayarlar'da "kuruluşunuz tarafından yönetiliyor" yazısı çıkarır; bunun bilgisi verilmeli.
- **Zorluk:** kolay–orta.
- **Sayfa:** İnce ayarlar → "Windows Update" kategorisi (sürücü güncellemesi ayarının yanına).

### 1.13 winget ile toplu güncelleme ve kurulum
- **Ne yapar:** `winget upgrade` ile güncellemesi olan programları listeler, seçilenleri ya da tümünü günceller. İsteğe bağlı olarak, seçilen programları yeni bir bilgisayara tek seferde kurmak için bir "kurulum listesi" (winget import/export JSON) oluşturur.
- **Gerçek fayda:** Yüksek. Eski tarayıcı, 7-Zip, Java gibi güncellenmemiş programlar gerçek bir güvenlik açığıdır. WinUtil'in en popüler sekmesi de budur.
- **Risk:** düşük–orta (bazı güncellemeler programı yeniden başlatır).
- **Zorluk:** orta. winget çıktısı yerelleştirilmiş tablo olarak geliyor; mümkünse `Microsoft.WinGet.Client` PowerShell modülü ya da `--output json` olan sürümler kullanılmalı. winget kurulu değilse App Installer'a yönlendirilmeli.
- **Sayfa:** Uygulamalar ("Güncellemeler" sekmesi).

### 1.14 Güvenlik sıkılaştırma denetimi
- **Ne yapar:** Salt okunur bir kontrol listesi sunar ve her maddede düzeltme önerir: SMBv1 açık mı (kapatılmalı), UAC seviyesi, BitLocker/Cihaz şifrelemesi, TPM ve Güvenli Önyükleme, Bellek bütünlüğü (HVCI), LSA koruması, Defender dışlamaları (kötü amaçlı yazılımlar kendini buraya ekler), Defender'ın pasif modda olup olmadığı, PowerShell 2.0'ın yüklü olup olmadığı, otomatik oynatma, yönetici hesabı sayısı.
- **Gerçek fayda:** Yüksek. Güvenlik sayfasını "duvar aç/kapa" ekranından gerçek bir denetime dönüştürür.
- **Risk:** düşük (salt okunur; düzeltmeler ayrı ayrı onaylanır). BitLocker açma işlemi yüksek risklidir; kurtarma anahtarı yedeklenmeden yapılmamalı ve en iyisi NOVA'dan hiç sunulmamalı.
- **Zorluk:** orta.
- **Sayfa:** Güvenlik ("Denetim" sekmesi).

### 1.15 Sistem raporu dışa aktarma (destek için)
- **Ne yapar:** Donanım, sürücüler, disk sağlığı, son çökmeler, başlangıç öğeleri, yüklü programlar ve NOVA'nın yaptığı değişiklikleri tek bir HTML/TXT dosyasında toplar. Kişisel veriler (kullanıcı adı, IP, Wi-Fi adı) isteğe bağlı olarak maskelenir.
- **Gerçek fayda:** Yüksek, özellikle BT destek veren biri için. Uzaktan teşhiste ilk istenen şey budur.
- **Risk:** düşük (maskeleme varsayılan olarak açık olmalı).
- **Zorluk:** kolay–orta.
- **Sayfa:** Donanım → "Rapor oluştur"; ayrıca Ctrl+K komutu.

### 1.16 Sürücü yedekleme
- **Ne yapar:** `Export-WindowsDriver -Online -Destination` (ya da `pnputil /export-driver * <klasör>`) ile üçüncü taraf sürücüleri bir klasöre yedekler. Format sonrası `pnputil /add-driver *.inf /subdirs /install` ile geri yükler.
- **Gerçek fayda:** Yüksek, özellikle internetsiz kalınan format sonrası durumlarda (Wi-Fi sürücüsü yokken).
- **Risk:** düşük.
- **Zorluk:** kolay.
- **Sayfa:** Donanım.

### 1.17 Ağ kalite testi (gecikme dalgalanması ve paket kaybı)
- **Ne yapar:** Ağ geçidine, DNS'e ve seçilen bir oyun ya da genel sunucuya 100 ping atarak ortalama, jitter ve paket kaybını ayrı ayrı gösterir. Böylece sorunun Wi-Fi'de mi, modemde mi, internet sağlayıcısında mı olduğunu ayırır. İsteğe bağlı olarak tracert de çalıştırır.
- **Gerçek fayda:** Yüksek. "Oyunda lag var" şikayetinin kaynağını gerçekten bulur ve kullanıcıyı placebo "ping düşürücü" ayarlardan uzak tutar.
- **Risk:** düşük.
- **Zorluk:** kolay–orta (ICMP için `ping.exe` çıktısı ya da `Test-Connection`).
- **Sayfa:** Ağ.

### 1.18 Toplu "önerilen bloatware" ön ayarı
- **Ne yapar:** Mevcut Store uygulama listesinin üzerine güvenli bir ön ayar ekler: Clipchamp, Haberler, Solitaire, Bing Hava Durumu, Get Help, Feedback Hub, Microsoft Teams (kişisel), Outlook (yeni) gibi uygulamalar tek tıkla kaldırılır. **Store, App Installer, WebView2, Xbox kimlik sağlayıcısı, Fotoğraflar, Hesap Makinesi** gibi bileşenler korumalı listede tutulur. Her öğenin yanında Store'dan "yeniden yükle" bağlantısı bulunur.
- **Gerçek fayda:** Orta. Disk ve başlat menüsü temizliği sağlar; performansa etkisi küçüktür ve bu dürüstçe yazılmalı.
- **Risk:** orta (korumalı liste olmazsa Store veya Xbox oyunları bozulur).
- **Zorluk:** kolay. Hazırlanmış (provisioned) paketleri de kaldırmak (`Remove-AppxProvisionedPackage`) yeni kullanıcılar için gerekli; bu seçenek ayrıca sorulmalı.
- **Sayfa:** Uygulamalar.

---

## 2. Güzel olur

Faydası gerçek ama dar kitleye hitap ediyor ya da rakiplerde de "olsa iyi" seviyesinde.

| Kısa ad | Ne yapar | Gerçek fayda | Risk | Zorluk | Sayfa |
|---|---|---|---|---|---|
| **Görev çubuğu ve Başlat düzenleyici** | Widget'lar, Haberler, görev çubuğu hizalaması (sol/orta), arama kutusu biçimi, Görev Görünümü düğmesi, Başlat'taki "Önerilen" bölümü, kilit ekranı "eğlenceli bilgiler" gibi öğeleri tek yerden yönetir. | Görsel sadelik sağlar. Widget'ları kapatmak arka planda çalışan bir WebView işlemini durdurur; küçük ama gerçek bir kaynak tasarrufu. | düşük | kolay (Widget politikası `AllowNewsAndInterests=0`) | İnce ayarlar → "Sade Windows" |
| **Edge sadeleştirme** | Politika anahtarlarıyla Başlangıç Hızlandırma, arka planda çalışma, alışveriş asistanı, kenar çubuğu, ilk açılış sihirbazı ve "Microsoft'un önerdiği" içerikler kapatılır. | Orta. "Başlangıç Hızlandırma" ve arka plan modu kapatılınca RAM tasarrufu ölçülebilir. **Edge'i kaldırma kesinlikle sunulmamalı** (bkz. 3. grup). | düşük | kolay (`HKLM\SOFTWARE\Policies\Microsoft\Edge`) | İnce ayarlar |
| **Sağ tık menüsü temizleyici** | Programların eklediği bağlam menüsü öğelerini (shellex, ContextMenuHandlers, `shell\*`) listeler ve geçici olarak devre dışı bırakır (`LegacyDisable` değeriyle). | Orta. Kötü bir kabuk eklentisi Gezgin'de sağ tıklamayı saniyelerce yavaşlatabilir; bu gerçek bir sorun. | orta | orta | İnce ayarlar ya da Onarım |
| **Dosya kilidi çözücü** | "Bu dosya başka bir programda açık" hatasında, dosyayı kilitleyen işlemi Restart Manager API ile bulur ve kapatmayı önerir. | Yüksek ama ara sıra lazım olan bir özellik. | orta (kaydedilmemiş veri kaybı olabilir) | orta–zor (`RmStartSession`/`RmGetList` için ctypes) | Görev yöneticisi + Gezgin sağ tık entegrasyonu |
| **En büyük dosyalar ve kopya dosya bulucu** | Disk analizine klasörlerin yanında "en büyük 100 dosya" ve boyut + hash ile kopya dosya taraması eklenir. Silme Geri Dönüşüm Kutusu'na yapılır. | Orta–yüksek. Asıl disk dolduran şey genelde eski ISO dosyaları, video kopyaları ve indirilenlerdir. | orta (kullanıcı verisi; asla kalıcı silmemeli) | orta (`send2trash` paketi + önce boyuta, sonra kısmi hash'e bakan hızlı karşılaştırma) | Derin temizlik → Disk analizi |
| **Depolama Algılayıcı yapılandırma** | Windows'un kendi otomatik temizleyicisini (Storage Sense) açar ve sıklığını, Geri Dönüşüm Kutusu ve İndirilenler kurallarını ayarlar. | Orta. NOVA'nın zamanlanmış temizliğine yerleşik ve güvenilir bir alternatif. | düşük (İndirilenler kuralı varsayılan olarak kapalı olmalı) | kolay | Derin temizlik |
| **Ayrılmış depolama** | `DISM /Online /Set-ReservedStorageState /State:Disabled` ile güncellemeler için ayrılan yaklaşık 7 GB alanı geri kazandırır. | Orta, ancak yalnızca küçük SSD'lerde anlamlı. Alan azken güncellemelerin başarısız olma ihtimali artar; bu açıkça yazılmalı. | orta | kolay | Derin temizlik |
| **CompactOS ve NTFS sıkıştırma** | `compact /compactos:always` ile sistem dosyaları sıkıştırılarak 2–5 GB alan kazanılır. | 64–128 GB eMMC'li ucuz cihazlar için gerçek bir fayda; normal SSD'lerde gereksiz. Zayıf CPU'da hafif bir yavaşlama olabilir. | düşük–orta | kolay | Derin temizlik |
| **Kayıtlı Wi-Fi ağları** | Kayıtlı ağları ve şifrelerini (`netsh wlan show profile name=... key=clear`) gösterir, eskilerini siler, QR kod olarak paylaşır. | Orta. Destek senaryolarında ve yeni telefona bağlanırken çok işe yarar. | orta (şifre görünürlüğü; ekranda gizli başlamalı) | kolay | Ağ |
| **Hosts dosyası düzenleyici** | Hosts dosyasını yedekler, düzenler, bozuk satırları ve kötü amaçlı yazılımın eklediği yönlendirmeleri (ör. microsoft.com'u başka adrese yönlendirme) bulur. | Orta. Engelleme listesi yüklemek yerine **denetim** amaçlı kullanılması daha doğru (bkz. 3. grup). | orta | kolay (Defender, hosts değişikliğini bazen "HostsFileHijack" olarak işaretler; bu bilinmeli) | Ağ veya Güvenlik |
| **Windows isteğe bağlı özellikleri** | WSL, Hyper-V, Windows Sandbox, .NET 3.5, Telnet istemcisi, Medya Özellikleri, IE modu gibi özellikleri durum bilgisiyle açar/kapatır (`Get-WindowsOptionalFeature`, `Get-WindowsCapability`). | Orta. Geliştiriciler ve eski oyun çalıştıranlar için kolaylık. | orta (Hyper-V bazı eski anti-cheat ve VM yazılımlarıyla çakışır) | kolay–orta | Onarım veya **(yeni)** "Windows Özellikleri" bölümü |
| **Bellek tanılama planla** | `mdsched.exe` ile bir sonraki açılışta RAM testi planlar, sonucu olay günlüğünden (MemoryDiagnostics-Results) okuyup gösterir. | Orta. Rastgele çökme ve BSOD teşhisinde ilk adım. | düşük | kolay | Onarım → Tanılama |
| **Lisans ve etkinleştirme durumu** | Windows sürümü, etkinleştirme durumu, lisans türü (OEM/Retail/Volume) ve OEM anahtarının BIOS'ta olup olmadığını (`SoftwareLicensingService.OA3xOriginalProductKey`) salt okunur gösterir. | Orta. Format öncesinde faydalı. Anahtar ekranda maskeli gösterilmeli. | düşük | kolay | Donanım → Sistem bilgisi |
| **Yapışkan Tuşlar ve kısayol tuzakları** | Shift'e 5 kez basınca açılan Yapışkan Tuşlar, Filtre Tuşları kısayolu, Alt+Shift dil değiştirme ve Win tuşunun oyunda devre dışı bırakılması gibi ayarlar. | Oyuncular için gerçek, küçük bir kolaylık. | düşük | kolay | İnce ayarlar → Oyun |
| **Bildirim ve Odak ayarları** | Uygulama bazında bildirimleri ve "Rahatsız Etmeyin" zamanlamasını ayarlar; Oyun Modu açılınca otomatik Rahatsız Etmeyin'i açar. | Orta. Oyun sırasında bildirim kaynaklı takılmaları ve odak kaybını önler. | düşük | orta (bazı ayarlar WinRT bildirim API'si gerektirir) | Oyun Modu + İnce ayarlar |
| **OneDrive yönetimi** | Başlangıçta açılmasını engeller, Gezgin kenar çubuğundan kaldırır, isteğe bağlı olarak tamamen kaldırır. | Orta. Kullanmayanlar için RAM ve başlangıç tasarrufu. | **yüksek** (Bilinen Klasör Taşıma açıksa Masaüstü ve Belgeler OneDrive'dadır; kaldırma sırasında kullanıcı dosyalarını "kaybolmuş" sanabilir). Önce KFM kontrolü zorunlu. | orta | Uygulamalar |
| **Güç planı ince ayarları** | Etkin planın gizli ayarlarını gösterir: USB seçici askıya alma, PCIe Link State Power Management, işlemci min/max durum, çekirdek park etme (yalnızca okunur bilgi). Dizüstüde şarj/pil için ayrı değerler sunar. | Orta. USB seçici askıya alma, mouse ve ses kartı kopmalarını gerçekten çözebilir. | düşük–orta | orta (`powercfg /attributes ... -ATTRIB_HIDE` + GUID tablosu) | Güç |
| **GPU sürücü yaşı uyarısı** | GPU sürücü sürümünü ve tarihini okur; 6 aydan eskiyse üreticinin indirme sayfasına bağlantı verir. **Sürücüyü kendisi indirip kurmaz.** | Orta. Yeni oyunlarda sürücü güncellemesi gerçekten fark yaratır. | düşük | kolay | Donanım + Öneriler |
| **Klasik sistem araçları kısayolları** | Denetim Masası, Aygıt Yöneticisi, Olay Görüntüleyicisi, Güvenilirlik İzleyicisi, msconfig, Kaynak İzleyicisi, Ağ bağlantıları (`ncpa.cpl`) gibi araçları Ctrl+K içinden açar. | Orta. Ucuz bir özellik ama günlük kullanımda çok işe yarar. WinUtil'in "Legacy Panels" bölümünün karşılığı. | düşük | kolay | Ctrl+K komut paleti |
| **Bellek bütünlüğü (VBS/HVCI) bilgisi** | VBS ve Bellek bütünlüğünün durumunu gösterir. Oyun profilinde kapatma seçeneğini **uyarıyla** sunar. | Bazı oyunlarda %3–10 FPS kazancı ölçülmüştür, yani gerçek bir fayda var. Karşılığında kernel düzeyinde koruma kaybedilir ve bazı anti-cheat'ler (Valorant, FACEIT) bunu ister hale geliyor. Varsayılan olarak **açık** bırakılmalı. | yüksek | kolay (yeniden başlatma gerekir) | Güvenlik (Oyun profiline dahil edilmemeli; ayrı onaylı seçenek olmalı) |
| **Fare ve klavye tepki ayarları** | Fare ivmesi zaten listede. Buna ek olarak klavye tekrar gecikmesi ve hızı ile fare imleç hızı sayısal değer olarak (6/11 gibi) gösterilir. | Düşük–orta. Sadece konfor sağlar. | düşük | kolay | İnce ayarlar |

---

## 3. Önerilmez / efsane

Bunlar internette ve "optimizer" araçlarında sık önerilen ama işe yaramayan, ölçülemeyecek kadar küçük etki yaratan ya da **zarar veren** ayarlar. NOVA'nın bunları **sunmaması**, ya da sunacaksa "efsane" rozetiyle ve açıklamayla göstermesi, aracın güvenilirliğini artırır. İsteğe bağlı bir fikir: Ctrl+K'da bu ayarlardan biri arandığında "Bu neden yok?" kartı göstermek.

### 3.1 Kesinlikle eklenmemeli (zararlı)

| Ayar / araç | Neden önerilmez |
|---|---|
| **RAM temizleyici / "belleği boşalt"** | `EmptyWorkingSet` ya da standby listesini temizlemek RAM'i sadece *görünürde* boşaltır. Windows bu sayfaları birkaç saniye içinde diskten geri okur, sonuç daha fazla disk G/Ç ve **takılma** olur. Boş RAM boşa harcanmış RAM'dir. Tek istisna: eski Windows sürümlerindeki standby list sızıntısı hatası, ki o da düzeltildi. |
| **Registry cleaner** | Binlerce "geçersiz kayıt" silmenin ölçülebilir bir performans etkisi yoktur. Kayıt defteri bellekte eşlenir ve boyutu önemsizdir. Yanlış silme ise programları, dosya ilişkilendirmelerini ya da COM kayıtlarını bozar. Microsoft da registry cleaner'ları resmi olarak desteklemiyor. NOVA'daki "bozuk başlangıç kaydı silme" hedefli ve güvenli bir işlem olduğu için sorun değil; genel tarama yapılmamalı. |
| **Spectre/Meltdown korumasını kapatma** (`FeatureSettingsOverride`, InSpectre) | Modern CPU'larda (Intel 10. nesil ve sonrası, Ryzen 3000 ve sonrası) korumaların büyük kısmı donanımda olduğu için kazanç ~%0–3'tür. Buna karşılık tarayıcıdaki JavaScript ile kernel belleği okunabilir hale gelir. Fayda/risk oranı çok kötü. |
| **Windows Update'i tamamen kapatma** (hizmeti devre dışı bırakma, `wuauserv`/`WaaSMedicSvc` izinlerini bozma) | Güvenlik yamaları gelmez. WaaSMedic hizmeti zaten bunu onarır, kullanıcı da sürekli "neden bozuk" döngüsüne girer. Doğru çözüm 1.12'deki erteleme ve sürüm sabitleme. |
| **Defender'ı tamamen kaldırma ya da kapatma** | Kurcalama Koruması bunu zaten engeller. Zorla yapılması (TrustedInstaller hileleri) sistemi korumasız bırakır ve özellik güncellemesinde kırılır. Performans kazancı ise sadece dosya kopyalama ve derleme sırasında görülür; bunun doğru çözümü belirli klasörler için dışlama eklemektir (ve bu da uyarıyla yapılmalı). |
| **Edge, WebView2 ya da Store'u kaldırma** | WebView2'yi Widget'lar, Teams, Outlook, birçok oyun başlatıcısı ve üçüncü taraf uygulamalar kullanır. Edge'i zorla kaldırmak güncellemelerde geri gelir ve bazı ayarlar sayfalarını bozar. Store'u kaldırmak Xbox oyunlarını ve uygulama güncellemelerini bozar. |
| **Toplu hizmet kapatma listeleri** ("kapatılabilecek 80 hizmet") | Kazanç birkaç MB RAM ile sınırlıdır. Bunun karşılığında Bluetooth, yazıcı, VPN, Wi-Fi, Windows Hello, saat senkronu gibi özellikler aylar sonra açıklanamayan şekilde bozulur. NOVA'daki "güvenle kapatılabilecekler önerisi" bu yüzden kısa ve gerekçeli tutulmalı. |
| **Sayfa dosyasını (pagefile) kapatma** | Bol RAM olsa bile bazı uygulamalar (Adobe, oyunlar, sanal makineler) commit limiti dolunca çöker. Çökme dökümleri de oluşmaz, BSOD teşhisi imkânsız hale gelir. Otomatik yönetim en iyisidir. |
| **"Driver updater" işlevi (sürücüleri otomatik indirip kurma)** | Üçüncü taraf sürücü veritabanları yanlış ya da eski sürücü kurabilir, OEM'e özel dizüstü sürücülerini bozabilir. Bu tür araçların çoğu da PUP olarak işaretlenir. Sadece sürücü yaşı bilgisi verip üreticiye yönlendirmek yeterli (bkz. 2. grup). |
| **"Ping düşürücü" / "FPS booster" tek tuşları** | Genelde yukarıdaki zararlı ayarların bir karışımı ya da sadece RAM temizleme yapıyorlar. Dürüst bir alternatif sunmak gerekirse ağ kalite testi (1.17) ve önce/sonra ölçümü (1.4) var. |

### 3.2 Placebo ya da etkisi ölçülemeyecek kadar küçük

| Ayar | Gerçek durum |
|---|---|
| **MMCSS hileleri** (`Tasks\Games` altında `GPU Priority=8`, `Priority=6`, `Scheduling Category=High`, `SFIO Priority=High`) | Bu değerler sadece MMCSS'e kayıtlı iş parçacıklarını etkiler. Oyunların büyük çoğunluğu kendini "Games" görevine kaydetmez, bu yüzden değişiklik hiçbir şey yapmaz. Ses gibi gerçekten MMCSS kullanan iş parçacıklarında ise ters etki yapabilir. |
| **NetworkThrottlingIndex = FFFFFFFF** | Vista döneminde multimedya oynatılırken ağ paketlerini sınırlayan bir mekanizma için eklenmişti. Modern sürümlerde oyun gecikmesine ölçülebilir bir etkisi yok, bazı yüksek hızlı ağlarda DPC yükünü artırabilir. |
| **"QoS %20 bant genişliği ayırması"nı kapatma** | Bu bir efsane. Windows varsayılan olarak bant genişliği ayırmaz; ayırma sadece bir uygulama QoS isterse ve hat doluysa devreye girer. |
| **TCP Autotuning'i kapatma / "TCP optimizer" ayarları** | Modern bağlantılarda indirme hızını **düşürür**. Varsayılan `normal` değeri doğru olanıdır. |
| **"Oyun DNS'i" ile ping düşürme** | DNS sadece adres çözümlemesinde, yani bağlantı kurulurken kullanılır. Oyun içi ping'i etkilemez. NOVA'daki DNS hız testi sayfa açılış hızı için anlamlı; arayüzde "oyun ping'ini etkilemez" notu olmalı. |
| **Timer resolution araçları, `bcdedit /set useplatformclock`, `disabledynamictick`, HPET'i kapatma** | Windows 10 2004 ve sonrasında zamanlayıcı çözünürlüğü işlem başına çalışıyor, bu yüzden global hile artık işe yaramıyor. `useplatformclock=true` ise çoğu sistemde gecikmeyi **artırır**. Bu bcdedit ayarları ayrıca açılış sorunlarına yol açabilir. |
| **Win32PrioritySeparation "sihirli değerleri"** (26, 28, 2A vb.) | Varsayılan değer (2) ön plandaki uygulamaya zaten öncelik veriyor. Forumlardaki farklar ölçüm hatası seviyesinde. |
| **CPU çekirdek park etmeyi kapatma ("unpark cores")** | Modern zamanlayıcı ve CPPC ile Ryzen/Intel hibrit işlemcilerde zararlı olabilir. Intel P/E çekirdeklerinde Thread Director'ın kararlarını bozar. Nihai Performans planı zaten çoğunu kapsıyor. |
| **msconfig'de "işlemci sayısı" ve "maksimum bellek"** | Bu ayarlar hata ayıklama amaçlıdır. Açılışı hızlandırmaz; yanlış ayarlanırsa çekirdek ya da RAM sınırlanır. |
| **SSD'de SysMain/Prefetch'i kapatma** | SSD'de etkisi küçük ama çoğu zaman olumsuzdur (uygulama açılışları yavaşlar). Oyun Modu'nda geçici durdurmak sorun değil; kalıcı kapatma önerilmemeli. |
| **LargeSystemCache, DisablePagingExecutive, IoPageLockLimit, SvcHostSplitThreshold** | XP/sunucu döneminden kalma ayarlar. Masaüstünde ya etkisizler ya da bellek baskısında zarar veriyorlar. |
| **SSD birleştirme (defrag) kapatma / "SSD'yi asla optimize etme"** | Windows SSD'de birleştirme yapmaz, TRIM gönderir. "Sürücüleri iyileştir" görevini kapatmak TRIM'i de durdurur. Görev açık kalmalı. |
| **Görsel efektleri tamamen kapatma** | Modern GPU'larda kazanç sıfıra yakın, kullanım deneyimi kötüleşiyor. Sadece çok zayıf iGPU'lu ya da uzak masaüstü kullanılan sistemlerde anlamlı. Dizüstü profiline koyulabilir ama "performans" vaadiyle sunulmamalı. |
| **Engelleme listeli hosts dosyası (on binlerce satır)** | Uzun hosts dosyası DNS istemci hizmetini yavaşlatır ve bazı Microsoft hizmetlerini (Store, Xbox, aktivasyon) bozar. Reklam engelleme için tarayıcı eklentisi ya da DNS düzeyinde filtre (NextDNS, AdGuard DNS) daha doğru. NOVA'nın DNS sağlayıcı listesine "reklam engelleyen DNS" seçeneği eklemek buna iyi bir alternatif. |

### 3.3 Mevcut listedeki ayarlar hakkında dürüst notlar

Yeni öneri değil, ama arayüzdeki açıklamalara ve risk rozetlerine yansıtılması gerekiyor:

- **SystemResponsiveness:** 3.2'deki MMCSS ailesinden. Etkisi çoğu kullanıcıda ölçülemez. "Placebo olabilir" notu eklenmeli ya da değer 10'un altına düşürülmemeli.
- **Interface başına Nagle (`TcpAckFrequency`, `TCPNoDelay`):** Sadece TCP kullanan eski oyunlarda (bazı MMO'lar) fark eder. Modern oyunların çoğu UDP kullanıyor ya da `TCP_NODELAY`'i zaten kendisi ayarlıyor. Açıklama bunu söylemeli.
- **Menü gecikmesi (`MenuShowDelay`):** Gerçek ama sadece kozmetik bir değişiklik. "Performans" kategorisinde değil, "Arayüz" kategorisinde olmalı.
- **HAGS:** Etkisi GPU, sürücü ve oyuna göre değişiyor. DLSS Frame Generation için gerekli; bazı eski sistemlerde takılmaya yol açıyor. "Deneyip ölçün" önerisiyle sunulmalı.
- **Hızlı Başlatma'yı kapatma:** Sorun gidermede faydalı (gerçek bir yeniden başlatma yapılır, çift önyüklemede disk kilidi kalkar), ama soğuk açılışı yavaşlatır. Kullanıcıya bu takas anlatılmalı.
- **Hazırda bekletmeyi kapatma:** Dizüstülerde pil bittiğinde oturumu kurtaran tek mekanizma bu. Dizüstü profilinde kapatılmamalı, en fazla `powercfg /h /type reduced` önerilmeli.
- **Game DVR'ı kapatma:** Eskiden gerçek bir etkisi vardı; artık sadece arka plan kaydı açıksa önemli. Zararsız olduğu için kalabilir.

---

## 4. Uygulama kalitesi önerileri

### 4.1 Dağıtım, güven ve güncelleme

| Konu | Öneri | Öncelik |
|---|---|---|
| **Kod imzalama / SmartScreen** | PyInstaller ile üretilen imzasız tek exe dosyaları Defender ve diğer antivirüslerde **yanlış pozitif** üretmesiyle bilinir; SmartScreen de "Windows bilgisayarınızı korudu" uyarısı gösterir. Öneriler: (1) **Azure Artifact Signing** (eski adıyla Trusted Signing; aylık ücretli, bireysel geliştiriciye de açık, EV sertifikası gerektirmeden itibar kazanır) ya da bir OV sertifikası; (2) her sürümün Microsoft'un WDSI portalına "yanlış pozitif" olarak gönderilmesi; (3) `--onefile` yerine `--onedir` ve Inno Setup kurulumu (onefile'ın kendini temp'e açma davranışı sezgisel tespitleri tetikliyor) ya da Nuitka ile derleme; (4) exe'ye sürüm bilgisi (VERSIONINFO) ve şirket/ürün adı eklenmesi. | Mutlaka |
| **Otomatik güncelleme kontrolü** | GitHub Releases API'sinden en son sürüm kontrol edilir ve kullanıcıya **sorulur**, sessizce kurulmaz. İndirilen dosyanın SHA-256 özeti ve Authenticode imzası doğrulanmadan çalıştırılmamalı; yönetici yetkiyle çalışan bir araçta güncelleme kanalı en büyük saldırı yüzeyidir. Kontrol Ayarlar'dan kapatılabilmeli. | Mutlaka |
| **İnce ayar tanımlarının koddan ayrılması** | Her ince ayar JSON ya da YAML dosyasında tanımlanmalı: id, başlık, açıklama, risk, min/max Windows build, uygula/geri al/durum oku adımları, kaynak bağlantısı. Faydaları: uygulama yeniden derlenmeden tanımlar güncellenebilir, çeviri kolaylaşır, test yazılabilir. WinUtil ve Sophia da bu modeli kullanıyor. | Mutlaka |
| **Sürüm uyumluluk etiketi** | Her ince ayar hangi Windows build'lerinde test edildiğini belirtmeli (`CurrentBuild` + `UBR` okunur). Desteklenmeyen sürümde anahtar gri görünmeli ve "Bu sürümde test edilmedi" yazmalı. Insider build'lerde (bu PC 28000) ayrıca uyarı gösterilmeli. | Mutlaka |
| **Tek örnek (single instance)** | Adlandırılmış mutex ile ikinci bir kopya açılması engellenmeli, mevcut pencere öne getirilmeli. Tepsiye küçülen bir uygulamada iki kopyanın aynı anda `history.json`'a yazması veri bozulmasına yol açar. | Mutlaka |
| **Taşınabilir mod** | Exe'nin yanında `portable.txt` varsa veriler `%APPDATA%` yerine exe klasöründe tutulur. USB bellekle destek veren biri için çok kullanışlı. | Güzel olur |

### 4.2 Güvenlik ağı ve geri alma

| Konu | Öneri | Öncelik |
|---|---|---|
| **Geri yükleme noktası tuzakları** | (1) Windows varsayılan olarak **24 saatte bir**den fazla geri yükleme noktası oluşturmaz (`SystemRestorePointCreationFrequency`); NOVA ikinci noktayı "oluşturuldu" sanabilir. Değer geçici olarak 0 yapılmalı ya da sonuç doğrulanmalı. (2) Sistem Koruması C: için kapalı olabilir; bu durum kontrol edilip açılması önerilmeli. (3) Oluşturma başarısız olursa riskli işlem **durdurulmalı**, sessizce devam edilmemeli. | Mutlaka |
| **`history.json` dayanıklılığı** | Önce geçici dosyaya yazılıp sonra `os.replace` ile değiştirilmeli (atomik yazım). Bozulursa yedekten açılmalı. Belirli boyutta döndürülmeli. Her kayıtta "önceki değer"in yanında "değer yoktu" bilgisi de tutulmalı; geri alma işlemi anahtarı silmeli, 0 yazmamalı. | Mutlaka |
| **Önizleme / kuru çalıştırma** | "Uygula"dan önce tam olarak hangi kayıt anahtarlarının hangi değere döneceği ve hangi komutların çalışacağı gösterilmeli. Detay panelinde komut zaten gösteriliyor; bu bilgi profiller ve toplu işlemler için de bir özet listesi olarak sunulmalı. | Mutlaka |
| **"Her şeyi Windows varsayılanına döndür"** | Geçmiş dosyası kaybolsa bile çalışan, her ince ayarın bilinen Windows varsayılanını uygulayan bir acil durum düğmesi. | Güzel olur |
| **Grup İlkesi / yönetilen cihaz tespiti** | Cihaz Intune, AD ya da domain üzerinden yönetiliyorsa (`dsregcmd /status`, mevcut Policies anahtarları) uyarılmalı. Kurumsal politikanın üzerine yazmak ya hemen geri alınır ya da BT ile sorun çıkarır. | Güzel olur |
| **Anti-cheat ve VPN uyumluluk notları** | Bazı ince ayarlar (VBS kapatma, test imzalama, belirli hizmetler) anti-cheat sistemlerini (Vanguard, FACEIT, EAC) etkiler. Detay panelinde "uyumluluk" rozeti gösterilmeli. | Güzel olur |

### 4.3 Profiller, otomasyon ve komut satırı

| Konu | Öneri | Öncelik |
|---|---|---|
| **Dışa/içe aktarılabilir ayar profili** | Seçili ince ayarlar ve NOVA ayarları şema sürümlü bir `.nova.json` dosyasına aktarılır. İçe aktarırken neyin değişeceği önizlenir ve bilinmeyen ya da desteklenmeyen öğeler atlanıp raporlanır. Sayısal imza ya da en azından "kaynağı bilinmeyen profil" uyarısı olmalı, çünkü profil dosyası yönetici yetkisiyle komut çalıştırma anlamına geliyor. **Profiller asla serbest komut içermemeli, sadece id listesi içermeli.** | Mutlaka |
| **Zamanlanmış temizlik** | Görev Zamanlayıcı'ya `NOVA.exe --headless --clean temp,wer,thumbs` görevi eklenir (en yüksek ayrıcalıkla, boştayken, şarjdayken). Sadece "güvenli" hedefler seçilebilmeli; Windows.old, DISM ve tarayıcı önbellekleri hariç tutulmalı. Sonuç tepsi bildirimi ve geçmiş dosyasıyla raporlanmalı. | Güzel olur |
| **Komut satırı arayüzü** | `--apply-profile`, `--clean`, `--report`, `--undo-last`, `--list` gibi parametreler. Destek senaryolarında ve toplu kurulumda çok işe yarar; ayrıca test yazmayı kolaylaştırır. | Güzel olur |
| **Oyun Modu otomatik tetikleme** | Seçilen exe'ler çalışmaya başladığında Oyun Modu açılır, kapandığında kapanır (WMI `Win32_ProcessStartTrace` ya da psutil ile yoklama). Process Lasso'daki "kural" fikrinin sadeleştirilmiş hali. | Güzel olur |

### 4.4 Arayüz, dil ve erişilebilirlik

| Konu | Öneri | Öncelik |
|---|---|---|
| **Çok dilli destek** | Tüm metinler `tr.json` / `en.json` dosyalarına taşınmalı (ya da gettext kullanılmalı). İlk sürümden yapılması sonradan yapılmasından çok daha ucuz. Varsayılan dil Windows arayüz diline göre seçilmeli. Komut çıktılarını ayrıştırırken **yerelleştirilmiş metinlere güvenilmemeli** (ör. `netsh`, `powercfg` Türkçe çıktı verir); mümkünse WMI/CIM ya da `-OutputFormat`/JSON kullanılmalı. | Mutlaka |
| **Erişilebilirlik** | customtkinter, ekran okuyucu (Narrator/NVDA) desteği açısından zayıf; bu bilinmeli. Yapılabilecekler: (1) tüm işlevlere klavyeyle erişim (Tab sırası, Enter/Boşluk ile anahtar, Esc ile kapatma, belirgin odak çerçevesi); (2) risk ve durumun **sadece renkle** değil, metin ve ikonla da gösterilmesi; (3) Windows "metin boyutu" ayarına ve DPI'ya uyum (`SetProcessDpiAwareness` + `ctk.set_widget_scaling`); (4) Windows yüksek karşıtlık modunun algılanıp karşıtlığı yüksek bir tema sunulması; (5) Windows "animasyon efektleri" kapalıysa mini grafik ve geçiş animasyonlarının azaltılması. | Mutlaka |
| **Sonuç dili** | Başarı mesajları abartısız olmalı: "%40 daha hızlı" yerine "3 hizmet durduruldu, 1,2 GB temizlendi" gibi ölçülebilir bilgiler verilmeli. Yeniden başlatma ya da oturumu kapatma gerektiren değişiklikler toplanıp tek bir "yeniden başlatma bekleniyor" şeridinde gösterilmeli. | Mutlaka |
| **Uzun işlemlerde iptal** | sfc, DISM, derin tarama ve chkdsk gibi işlemler arka plan iş parçacığında çalışmalı; ilerleme ve "iptal" düğmesi olmalı. Arayüz donmamalı (tkinter ana iş parçacığına sadece `after()` ile dönülmeli). | Mutlaka |

### 4.5 Gözlemlenebilirlik ve test

| Konu | Öneri | Öncelik |
|---|---|---|
| **Günlük ve çökme raporu** | `logging` + `RotatingFileHandler` ile `%APPDATA%\NOVA\logs` altına yazılmalı. Yakalanmamış istisnalar için "raporu kopyala" penceresi gösterilmeli. **Telemetri olmamalı**; bu bir gizlilik aracı. Ayarlar'da "NOVA hiçbir veriyi dışarı göndermez" yazısı bulunmalı. | Mutlaka |
| **Test ortamı** | İnce ayarlar Windows Sandbox ya da anlık görüntülü bir VM'de "uygula → durum oku → geri al → durum oku" döngüsüyle otomatik test edilmeli. Tanımlar JSON'a taşınırsa bu tek bir pytest dosyasıyla yapılabilir. | Güzel olur |
| **Değişiklik günlüğü** | Uygulama içinde "Yenilikler" penceresi; özellikle bir ince ayarın davranışı ya da riski değiştiğinde kullanıcı bilgilendirilmeli. | Güzel olur |

---

## 5. Kaynaklar

- [WinUtil – Chris Titus Tech (GitHub sürümleri)](https://github.com/ChrisTitusTech/winutil/releases)
- [WinUtil in 2026 – christitus.com](https://christitus.com/winutil-in-2026/)
- [WinUtil Tweaks dokümantasyonu](https://winutil.christitus.com/dev/tweaks/)
- [The 5 Best Tools to Tweak Windows Settings in 2026 – Online Tech Tips](https://www.online-tech-tips.com/best-tools-to-tweak-windows-settings/)
- [What's new in Windows 11, version 25H2 – Microsoft Learn](https://learn.microsoft.com/en-us/windows/whats-new/whats-new-windows-11-version-25h2)
- [Microsoft shares full list of new features in Windows 11 25H2 – Neowin](https://www.neowin.net/news/microsoft-shares-full-list-of-new-features-in-windows-11-25h2-2025-update/)
- [Disable Recall in Windows – Winaero](https://winaero.com/disable-recall-windows)
- [Remove Click-to-Do – ElevenForum](https://www.elevenforum.com/t/remove-click-to-do.34961/latest)
- Ayrıca genel bilgi: Sysinternals Autoruns ve Process Lasso dokümantasyonu, O&O ShutUp10++ ve Sophia Script ayar kategorileri, BleachBit temizleyici tanımları, Microsoft'un MMCSS, Storage Sense, Windows Update for Business ve Restart Manager API belgeleri.

> Not: Kayıt defteri anahtar adları ve politika yolları (özellikle yapay zekâ özellikleri ve Widget'lar) Windows sürümleri arasında değişiyor. Koda eklemeden önce her birini hedef build'de ve Microsoft Learn'ün güncel politika (CSP/ADMX) belgelerinde doğrulayın.
