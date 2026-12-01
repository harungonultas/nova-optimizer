# NOVA Optimizer

Windows için format sonrası kurulum, performans ölçümü ve bakım uygulaması.

- WinGet ile seçilen programları toplu kurar ve kişisel format paketlerini saklar.
- Canlı kaynak kullanımı ve önce–sonra ölçümleri sunar.
- Başlangıç programlarını, desteklenen Windows öğelerini ve temizlik hedeflerini yönetir.
- Bakım sonuçlarını Geçmiş’e yazar ve desteklenen değişiklikleri geri alabilir.

## Kullanım

Yayınlanan sürümün EXE dosyasını GitHub deponun **Releases** bölümünden edin. Sistem genelinde değişiklik yapan araçlar yönetici izni gerektirir. WinGet ile uygulama kurulumu için Windows Uygulama Yükleyici gerekir.

## Kaynaktan çalıştırma ve derleme

Windows PowerShell’de, Python 3.12 ile depo klasöründen çalıştır:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --no-admin
```

EXE derlemek için:

```powershell
.\build.ps1
```

Çıktı: `dist\NOVA_Optimizer_v2.exe`.

## Yeni sürüm hazırlama

1. Kod değişikliklerini doğrula ve Git’e kaydet.
2. Uygulama sürümünü `nova/__init__.py` ve `version_info.txt` dosyalarında birlikte güncelle.
3. EXE’yi derle ve sürüm numarasını doğrula.
4. Kaynak kodu GitHub’a gönder. İndirilebilir EXE için ilgili commit’e `vX.Y.Z` etiketiyle bir **Release** oluştur, sürüm notunu yaz ve EXE’yi ekle.

Yerel ayarlar ve geçmiş Windows kullanıcı profilinde tutulur. Uygulamanın **Ayarlar → Güncellemeler** ekranı, bir yayın deposu girildiğinde GitHub’daki son sürümü denetler.
