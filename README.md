# NOVA Optimizer

**Windows’u kur, düzenle ve yaptığın değişikliğin etkisini gör.**

Format sonrası her programı ayrı ayrı aramak, Windows ile açılan uygulamaları bulmak ve hangi işlemin bilgisayarı yavaşlattığını anlamak zaman alıyor. NOVA, program kurulumunu, performans ölçümünü ve Windows bakımını tek bir masaüstü uygulamasında topluyor.

[**⬇ NOVA Optimizer’ı indir (.exe)**](https://github.com/harungonultas/nova-optimizer/releases/latest/download/NOVA_Optimizer_v2.exe) · [Sürüm notları](https://github.com/harungonultas/nova-optimizer/releases) · [Hata veya öneri gönder](https://github.com/harungonultas/nova-optimizer/issues/new)

![NOVA Performans Konsolu. Canlı kaynak grafikleri, önce–sonra karşılaştırması ve Oyun Modu.](docs/nova-performans-konsolu.png)

*Ekran görüntüsü NOVA’nın arayüzünü örnek ölçüm verileriyle gösterir.*

## NOVA ile neler yapabilirsin?

| Bölüm | Öne çıkanlar |
| --- | --- |
| **Format Sonrası Kurulum** | **75 uygulama ve bileşenlik** katalogdan seçim yap. Chrome, Firefox, Steam, 7-Zip, VLC ve diğer araçları sıraya al. Kategorilere göre filtrele ya da Günlük, Oyun ve Geliştirici hazır seçimlerinden başla. |
| **Kişisel Format Paketi** | Program listesini, NOVA tercihlerini ve desteklenen Windows ayarlarını tek dosyada sakla. Sonraki kurulumda dosyayı aç, içeriği önizle ve hangi adımları uygulayacağını seç. |
| **Performans Konsolu** | İşlemci, bellek ve disk etkinliğini canlı izle. En çok kaynak kullanan uygulamaları bul. **3 saniyelik hızlı** veya **30 saniyelik ayrıntılı** ölçüm al ve yaptığın değişiklikten sonra aynı koşullarda tekrar ölç. |
| **Windows’u Sadeleştir** | Desteklenen ön yüklü uygulamaları kaldır, isteğe bağlı Windows bileşenlerini yönet ve başlangıç programlarını topluca düzenle. İşlemi onaylamadan önce etkisini ve geri dönüş yolunu gör. |
| **Oyun Modu** | Seçtiğin güç planı ve arka plan işlemi ayarlarını oyun sırasında geçici olarak uygula. Oyun Modu’nu kapattığında NOVA önceki ayarları geri yükler. |
| **Tüm araçlar** | Temizlenebilecek dosyaları tara, disk alanını analiz et, sürücüleri yedekle, bağlantıyı test et ve Windows onarım araçlarına eriş. |
| **Geçmiş ve Geri Alma** | Hangi işlemin tamamlandığını, hangisinin hata verdiğini ve yeniden başlatma gerektiğinde bunu gör. Desteklenen değişiklikleri geri al veya kaldırdığın uygulamayı Store’da yeniden ara. |

## İlk kez kullanıyorsan

Sol menüde **Program kur** uygulama kataloğunu açar. **Tüm araçlar** bölümünde yapmak istediğin işe göre ilerleyebilirsin. [Tüm araçlar ekranını gör](docs/tum-araclar.png)

| Ne yapmak istiyorsun? | Nereden başlanır? |
| --- | --- |
| Format hazırlığı yapmak | **Format ve kurulum** bölümünde yedek kontrol listesini aç ve kurulu programlarından kişisel bir liste oluştur. |
| Yeni Windows kurulumunu tamamlamak | Aynı bölümde eksik sürücüleri ara. Yeniden başlatma ekranında bekleyen işleri ve sonraki adımları kontrol et. |
| Bir oyundaki takılmayı incelemek | **Oyun Modu** ekranında desteklenen sistemlerde ekran kartı ve ekran kartı belleği ölçümünü kayda ekle. Seçtiğin oyunun çalıştırılabilir dosyası için otomatik Oyun Modu’nu açabilirsin. Algılama NOVA açıkken çalışır. |
| Disk alanının nereye gittiğini görmek | **Yavaşlık ve oyun → Hangi klasörler büyüdü?** üzerinden aynı konumda farklı tarihlerde aldığın taramaları karşılaştır. |
| Son ayarları geri almak | **Sorun giderme → Yaptığım ayarları geri al** bölümünde oturumu ve geri almak istediğin Windows veya NOVA ayarlarını seç. |
| Birinden yardım istemek | **Sorun giderme → Yardım için rapor hazırla** ile donanım, son ölçüm ve hata özetini önizle. Paylaşmak istediğinde HTML dosyasını kaydet. |

## Word, Excel ve PowerPoint kurulumu

**Program kur → Microsoft Office** kategorisine gir. Word, Excel ve PowerPoint arasından istediklerini işaretle, lisansına uygun **Microsoft 365 Bireysel / Aile** veya **Office Ev 2024** sürümünü seç ve **Seçilenleri kur** düğmesine bas. NOVA seçimlerini tek bir Microsoft Office kurulumuna iletir. Etkinleştirme için seçtiğin sürüme ait lisans gerekir. Office seçimleri kişisel format paketine de kaydedilebilir.

## 2.7 sürümündeki yenilikler

- **Kaldığın yerden kur.** Format Sonrası Kurulum, her paketin sonucunda sırayı kaydeder. Windows yeniden başladıktan sonra **Kalan kurulumu sürdür** ile bekleyen paketleri seçebilirsin.
- **Ölç, yeniden başlat, karşılaştır.** Hızlandırma ekranı 3 ve 30 saniyelik başlangıç ölçümlerini ayrı saklar. **Bilgisayar geç açılıyor** üzerinden açılış sürelerine ve başlangıç uygulamalarına ulaşabilirsin.
- **Oyundaki takılmayı işaretle.** Oyun Modu ekranında **Kaydı başlat** düğmesine bas. Oyun sırasında **Ctrl + Alt + F8** ile takılmayı işaretle. Kaydı bitirdiğinde o ana en yakın CPU, bellek ve disk ölçümünü görürsün. Son oturum yerel olarak saklanır.
- **Konsolu küçük pencerede kullan.** Kartlar pencereye göre yerleşir. İşlem listesini CPU veya belleğe göre sıralayabilirsin. Grafiklerde ölçüm kesintileri boşluk olarak görünür.
- **Temizlik sonucunu gör.** Derin Temizlik ekranı son tarama tahminini, silinen dosyaların toplam boyutunu, atlanan öğeleri ve sistem diskindeki net boş alan değişimini gösterir. Net alan, işlem sırasında diğer programların diske yazmasından da etkilenebilir.

## İlk kullanım

1. [Son sürümün EXE dosyasını indir](https://github.com/harungonultas/nova-optimizer/releases/latest/download/NOVA_Optimizer_v2.exe) ve aç.
2. Yeni bir Windows kurulumundaysan **Program kur** ekranına gir. Programları seçip **Seçilenleri kur** düğmesini kullan.
3. Bilgisayar yavaşsa **Performansı ölç → Ayrıntılı ölçüm** ile başla. Bir değişiklik uyguladıktan sonra aynı uygulamalar açıkken tekrar ölç.
4. **Tüm araçlar** bölümünden sadeleştirme, temizlik ve geçmiş ekranlarına eriş. Önceki ekrana dönmek için **‹ Geri** veya **Alt + Sol Ok** kullan.

### Sistem gereksinimleri

- **64 bit Windows 10 veya Windows 11.** Bazı Windows araçları sürüme ve kurulu bileşenlere göre değişir.
- WinGet kataloğu internet bağlantısı ve **WinGet** gerektirir. Microsoft Office, ayrı olarak Microsoft’un Office Deployment Tool aracıyla kurulur. WinGet bulunamazsa NOVA, Microsoft Store’daki Uygulama Yükleyici’ye yönlendirir.
- Sürücü yükleme ve Windows bileşenlerini değiştirme gibi işlemler yönetici yetkisi ister.

Performans sonucu bilgisayara ve açık uygulamalara göre değişir. Karşılaştırmayı aynı koşullarda yap. Bir uygulamayı kaldırmak yerel verilerini de silebilir. Geçmiş ekranı, hangi işlemler için geri alma veya yeniden kurma seçeneği olduğunu gösterir.

## Geliştiriciler için

<details>
<summary>Kaynaktan çalıştırma ve EXE derleme</summary>

Windows PowerShell’de depo klasöründen, Python 3.12 ile çalıştır:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --no-admin
```

EXE’yi derlemek için:

```powershell
.\build.ps1
```

Çıktı `dist\NOVA_Optimizer_v2.exe` dosyasına yazılır. Yeni bir sürüm hazırlarken `nova/__init__.py` ve `version_info.txt` içindeki sürümleri birlikte güncelle ve derlenen EXE’yi GitHub Releases’e ekle.

</details>

NOVA’yı denediysen hangi Windows sürümünde kullandığını ve işine en çok yarayan özelliği paylaş. Bir sorunla karşılaşırsan, tekrarlama adımlarını bir GitHub kaydına ekleyebilirsin. [Geri bildirim gönder](https://github.com/harungonultas/nova-optimizer/issues/new)
