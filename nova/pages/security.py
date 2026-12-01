"""Güvenlik: güvenlik duvarı profilleri, Defender, UAC, SMBv1, dinleyen portlar ve engelleme kuralları."""
import datetime
import winreg

import psutil

from .. import store, util
from ..theme import I
from ..widgets import Item, confirm
from .base import ListDetailPage

PROFILE_TR = {"Domain": "Etki alanı ağı", "Private": "Özel ağ (ev)", "Public": "Ortak ağ (kafe, otel)"}

KNOWN_PORTS = {
    21: ("FTP", "Şifrelenmemiş dosya aktarımı.", True), 22: ("SSH", "Uzak komut satırı.", False),
    23: ("Telnet", "Şifrelenmemiş uzak bağlantı. Açık olmamalı.", True), 25: ("SMTP", "E-posta sunucusu.", False),
    53: ("DNS", "Alan adı sunucusu.", False), 80: ("HTTP", "Web sunucusu.", False),
    135: ("RPC", "Windows uzak yordam çağrısı. Ağa açık olması normaldir ama internete açılmamalı.", True),
    137: ("NetBIOS", "Eski ağ adı hizmeti.", True), 139: ("NetBIOS/SMB", "Eski dosya paylaşımı.", True),
    443: ("HTTPS", "Şifreli web sunucusu.", False),
    445: ("SMB", "Windows dosya ve yazıcı paylaşımı. Ortak ağlarda risklidir.", True),
    1433: ("SQL Server", "Veritabanı sunucusu.", True), 3306: ("MySQL", "Veritabanı sunucusu.", True),
    3389: ("Uzak Masaüstü", "Bu bilgisayara uzaktan bağlanılabilir. Kullanmıyorsan kapatılmalı.", True),
    5040: ("CDP", "Bağlı cihazlar platformu (Windows).", False), 5357: ("WSD", "Ağdaki cihaz keşfi.", False),
    5900: ("VNC", "Uzak ekran paylaşımı.", True), 7680: ("Teslim İyileştirme", "Windows Update eşler arası paylaşım.", False),
    8080: ("HTTP (alternatif)", "Web sunucusu / proxy.", False),
}

SEC_PS = r"""
$fw=@(Get-NetFirewallProfile | Select-Object Name,Enabled)
$mp=$null; try { $mp=Get-MpComputerStatus | Select-Object AMServiceEnabled,AntivirusEnabled,RealTimeProtectionEnabled,
 @{n='Sig';e={$_.AntivirusSignatureLastUpdated.ToString('yyyy-MM-dd HH:mm')}},@{n='Quick';e={if($_.QuickScanEndTime){$_.QuickScanEndTime.ToString('yyyy-MM-dd HH:mm')}else{''}}},
 IsTamperProtected } catch {}
$av=@(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -EA SilentlyContinue | Select-Object -ExpandProperty displayName)
$smb=$null; try { $smb=(Get-WindowsOptionalFeature -Online -FeatureName SMB1Protocol -EA Stop).State.ToString() } catch {}
$rules=@(Get-NetFirewallRule -DisplayName 'NOVA engel *' -EA SilentlyContinue | Select-Object -ExpandProperty DisplayName)
$uac=Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' -EA SilentlyContinue
[pscustomobject]@{Fw=$fw;Mp=$mp;Av=$av;Smb=$smb;Rules=$rules;Lua=$uac.EnableLUA;Consent=$uac.ConsentPromptBehaviorAdmin}
"""


HARD_PS = r"""
$sb=$null; try{$sb=Confirm-SecureBootUEFI -EA Stop}catch{}
$tpm=$null; try{$t=Get-Tpm -EA Stop; $tpm=[pscustomobject]@{Present=$t.TpmPresent;Ready=$t.TpmReady}}catch{}
$bl=@(); try{$v=(New-Object -ComObject Shell.Application).NameSpace('C:').Self.ExtendedProperty('System.Volume.BitLockerProtection'); if($v){$bl=@([pscustomobject]@{MountPoint='C:';P=$(if(@(1,3,6) -contains [int]$v){'On'}else{'Off'})})}}catch{}
$dg=Get-CimInstance -Namespace root\Microsoft\Windows\DeviceGuard -ClassName Win32_DeviceGuard -EA SilentlyContinue
$ex=@(); try{$p=Get-MpPreference -EA Stop; $ex=@($p.ExclusionPath)+@($p.ExclusionProcess)+@($p.ExclusionExtension) | Where-Object {$_}}catch{}
[pscustomobject]@{SB=$sb;Tpm=$tpm;BL=$bl;VBS=$dg.VirtualizationBasedSecurityStatus;Running=@($dg.SecurityServicesRunning);Excl=@($ex)}
"""
HVCI = r"SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity"
CONSENT = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
CAPS = [("webcam", "Kamera"), ("microphone", "Mikrofon"), ("location", "Konum")]


def _ft(v):
    try:
        v = int(v or 0)
        if v <= 0:
            return None
        return datetime.datetime.fromtimestamp(v / 1e7 - 11644473600)
    except Exception:
        return None


def consent(cap):
    """[(uygulama, son_başlangıç, şu_an_kullanıyor)] ve genel izin."""
    root = winreg.HKEY_CURRENT_USER
    base = CONSENT + "\\" + cap
    allowed = (util.reg_values(root, base).get("Value", ("Allow",))[0] or "Allow") != "Deny"
    rows = []
    for sub_ in util.reg_subkeys(root, base):
        if sub_ == "NonPackaged":
            for np in util.reg_subkeys(root, base + "\\NonPackaged"):
                v = util.reg_values(root, base + "\\NonPackaged\\" + np)
                rows.append((np.replace("#", "\\"), _ft(v.get("LastUsedTimeStart", (0,))[0]),
                             _ft(v.get("LastUsedTimeStart", (0,))[0]) is not None and not v.get("LastUsedTimeStop", (1,))[0]))
            continue
        v = util.reg_values(root, base + "\\" + sub_)
        name = sub_.split("_")[0].replace("Microsoft.", "")
        rows.append((name, _ft(v.get("LastUsedTimeStart", (0,))[0]),
                     _ft(v.get("LastUsedTimeStart", (0,))[0]) is not None and not v.get("LastUsedTimeStop", (1,))[0]))
    rows.sort(key=lambda r: r[1] or datetime.datetime.min, reverse=True)
    return allowed, rows


def listening():
    out = {}
    try:
        conns = psutil.net_connections(kind="inet")
    except Exception:
        return out
    names = {}
    for c in conns:
        if not c.laddr:
            continue
        if c.type == 1 and c.status != psutil.CONN_LISTEN:
            continue
        if c.type == 2 and c.raddr:
            continue
        proto = "TCP" if c.type == 1 else "UDP"
        key = f"{proto}:{c.laddr.port}"
        e = out.setdefault(key, {"proto": proto, "port": c.laddr.port, "addrs": set(), "pids": set()})
        e["addrs"].add(c.laddr.ip)
        if c.pid:
            e["pids"].add(c.pid)
    for e in out.values():
        pn = []
        for pid in e["pids"]:
            if pid not in names:
                try:
                    p = psutil.Process(pid)
                    names[pid] = (p.name(), p.exe())
                except Exception:
                    names[pid] = ("?", "")
            pn.append(names[pid])
        e["procs"] = pn
        e["exposed"] = any(a in ("0.0.0.0", "::") or not a.startswith(("127.", "::1")) for a in e["addrs"])
    return out


class SecurityPage(ListDetailPage):
    key = "security"
    title = "Güvenlik"
    glyph = I.shield
    empty_glyph = I.shield

    @classmethod
    def search_index(cls):
        return [("Güvenlik duvarı", "fw:Public"), ("Microsoft Defender", "defender"), ("Kullanıcı Hesabı Denetimi (UAC)", "uac"),
                ("SMBv1 protokolü", "smb1"), ("Açık portlar", None)]

    def get_chips(self):
        return [("Tümü", None), ("Koruma", lambda i: i.data.get("kind") not in ("port", "perm", "hard")),
                ("Sıkılaştırma", lambda i: i.data.get("kind") == "hard"), ("İzinler", lambda i: i.data.get("kind") == "perm"),
                ("Portlar", lambda i: i.data.get("kind") == "port"),
                ("Ağa açık", lambda i: i.data.get("kind") == "port" and i.data["exposed"])]

    @classmethod
    def prefetch(cls):
        return [("sec", lambda: util.ps_json(SEC_PS, timeout=60)),
                ("sec.hard", lambda: util.ps_json(HARD_PS, timeout=60))]

    def load(self):
        s, hd = util.par(lambda: util.take("sec", lambda: util.ps_json(SEC_PS, timeout=60)),
                         lambda: util.take("sec.hard", lambda: util.ps_json(HARD_PS, timeout=60)))
        s, hd = (s or [{}])[0], (hd or [{}])[0]
        self.rules = set(s.get("Rules") or [])
        items = []
        for p in s.get("Fw") or []:
            name = p.get("Name")
            items.append(Item(f"fw:{name}", f"Güvenlik duvarı: {PROFILE_TR.get(name, name)}", "Windows Defender Güvenlik Duvarı",
                              state=bool(p.get("Enabled")), data={"kind": "fw", "name": name}))
        mp = s.get("Mp") or {}
        av = [a for a in (s.get("Av") or []) if a]
        rt = mp.get("RealTimeProtectionEnabled")
        third = [a for a in av if "defender" not in a.lower()]
        items.append(Item("defender", "Microsoft Defender", ", ".join(av) or "Antivirüs",
                          badge=("Koruma açık" if rt else ("Başka antivirüs" if third else "Koruma kapalı")),
                          badge_kind="ok" if rt or third else "bad", data={"kind": "defender", "mp": mp, "av": av}))
        lua = s.get("Lua")
        items.append(Item("uac", "Kullanıcı Hesabı Denetimi (UAC)", "Yönetici izni istemleri",
                          badge="Açık" if lua != 0 else "Kapalı", badge_kind="ok" if lua != 0 else "bad",
                          data={"kind": "uac", "lua": lua, "consent": s.get("Consent")}))
        smb = s.get("Smb")
        if smb:
            items.append(Item("smb1", "SMBv1 protokolü", "Eski dosya paylaşım protokolü",
                              badge="Kapalı" if smb.startswith("Disabled") else "Açık",
                              badge_kind="ok" if smb.startswith("Disabled") else "bad", data={"kind": "smb", "state": smb}))
        sb = hd.get("SB")
        items.append(Item("h:sb", "Güvenli Önyükleme (Secure Boot)", "Önyükleme zararlılarına karşı koruma",
                          badge={True: "Açık", False: "Kapalı"}.get(sb, "Bilinmiyor"), badge_kind="ok" if sb else "warn",
                          data={"kind": "hard", "id": "sb", "val": sb}))
        tpm = hd.get("Tpm") or {}
        items.append(Item("h:tpm", "TPM güvenlik yongası", "Şifreleme anahtarlarını donanımda saklar",
                          badge="Hazır" if tpm.get("Ready") else ("Var" if tpm.get("Present") else "Bilinmiyor"),
                          badge_kind="ok" if tpm.get("Ready") else "warn", data={"kind": "hard", "id": "tpm", "val": tpm}))
        bl = next((v for v in hd.get("BL") or [] if (v.get("MountPoint") or "").upper().startswith("C")), None)
        items.append(Item("h:bl", "BitLocker disk şifreleme (C:)", "Bilgisayar çalınırsa dosyaları korur",
                          badge=("Açık" if bl and bl.get("P") == "On" else "Kapalı") if bl else "Bilinmiyor",
                          badge_kind="ok" if bl and bl.get("P") == "On" else "mut", data={"kind": "hard", "id": "bl", "val": bl}))
        hvci_on = 2 in (hd.get("Running") or [])
        items.append(Item("h:hvci", "Bellek bütünlüğü (HVCI)", "Çekirdeğe zararlı kod enjeksiyonunu engeller",
                          badge="Açık" if hvci_on else "Kapalı", badge_kind="ok" if hvci_on else "mut",
                          data={"kind": "hard", "id": "hvci", "val": hvci_on, "vbs": hd.get("VBS")}))
        excl = [e for e in hd.get("Excl") or [] if e and not str(e).startswith("N/A")]
        items.append(Item("h:excl", "Defender dışlamaları", "Antivirüsün taramadığı konumlar",
                          badge=f"{len(excl)} dışlama" if excl else "Yok", badge_kind="warn" if excl else "ok",
                          data={"kind": "hard", "id": "excl", "val": excl}))
        for cap, label in CAPS:
            allowed, rows = consent(cap)
            now = [r for r in rows if r[2]]
            items.append(Item("perm:" + cap, f"{label} izinleri", f"{len(rows)} uygulama erişim istemiş",
                              badge=("Şu an kullanımda" if now else ("Açık" if allowed else "Kapalı")),
                              badge_kind="warn" if now else ("mut" if allowed else "ok"),
                              data={"kind": "perm", "cap": cap, "label": label, "allowed": allowed, "rows": rows}))
        for key, e in sorted(listening().items(), key=lambda kv: (kv[1]["proto"], kv[1]["port"])):
            known = KNOWN_PORTS.get(e["port"])
            pname = ", ".join(sorted({p[0] for p in e["procs"]})) or "Sistem"
            blocked = f"NOVA engel {e['proto']} {e['port']}" in self.rules
            title = f"{e['proto']} {e['port']}" + (f" · {known[0]}" if known else "")
            if blocked:
                badge, kind = "Engellendi", "info"
            elif e["exposed"]:
                badge, kind = "Ağa açık", "warn" if (known and known[2]) else "mut"
            else:
                badge, kind = "Yalnızca yerel", "mut"
            items.append(Item("port:" + key, title, pname, badge=badge, badge_kind=kind,
                              data={"kind": "port", **e, "known": known, "blocked": blocked}))
        return items

    def show_overview(self):
        d = self.dp
        d.clear()
        d.h1("Güvenlik")
        fw_off = [i for i in self.items if i.data.get("kind") == "fw" and not i.state]
        if fw_off:
            d.note("Güvenlik duvarı şu profillerde kapalı: " + ", ".join(i.title.split(": ")[1] for i in fw_off), "bad")
        exposed = [i for i in self.items if i.data.get("kind") == "port" and i.badge_kind == "warn"]
        d.p("Bu sayfa güvenlik duvarını, antivirüsü ve bilgisayarında ağdan bağlantı kabul eden programları gösterir. "
            "'Ağa açık' portlar yerel ağındaki diğer cihazlardan erişilebilir; modem arkasındaysan internetten "
            "doğrudan erişilemezler.")
        if exposed:
            d.note(f"Dikkat edilmesi gereken {len(exposed)} açık port var: " + ", ".join(i.title for i in exposed[:6]), "warn")

    def show_detail(self, it, d, tok):
        k = it.data["kind"]
        if k == "fw":
            d.h1(it.title)
            d.badges([("Açık" if it.state else "Kapalı", "ok" if it.state else "bad")])
            d.p("Güvenlik duvarı, izin vermediğin programların ağdan bağlantı kabul etmesini engeller. Kapatman "
                "önerilmez; bir program çalışmıyorsa o programa izin vermek daha güvenlidir.")
            d.buttons([("Kapat" if it.state else "Aç", lambda: self.toggle(it), "danger" if it.state else "primary"),
                       ("Gelişmiş ayarlar", lambda: util.open_target("wf.msc"))])
        elif k == "defender":
            mp, av = it.data["mp"], it.data["av"]
            d.h1("Antivirüs", ", ".join(av) or "Microsoft Defender")
            if mp:
                d.kv([("Gerçek zamanlı koruma", "Açık" if mp.get("RealTimeProtectionEnabled") else "Kapalı"),
                      ("Kurcalama koruması", "Açık" if mp.get("IsTamperProtected") else "Kapalı"),
                      ("İmza güncellemesi", mp.get("Sig") or "—"), ("Son hızlı tarama", mp.get("Quick") or "Yapılmamış")], key_w=170)
            else:
                d.note("Defender durumu okunamadı. Başka bir antivirüs kuruluysa Defender pasif moddadır; bu normaldir.")
            holder = {}

            def run(script, label):
                box = holder.get("box") or d.output(140)
                holder["box"] = box
                box.write(f"{label} başladı… (birkaç dakika sürebilir)")
                self.app.job(label, lambda job: util.ps(script, timeout=1800),
                             lambda r: (box.write("Bitti." if r[0] == 0 else r[1][:400]),
                                        self.app.log(f"{label} bitti." if r[0] == 0 else f"{label} başarısız.",
                                                     "ok" if r[0] == 0 else "bad")))
            d.buttons([("Hızlı tarama", lambda: run("Start-MpScan -ScanType QuickScan", "Hızlı tarama"), "primary"),
                       ("İmzaları güncelle", lambda: run("Update-MpSignature", "İmza güncellemesi")),
                       ("Windows Güvenliği'ni aç", lambda: util.open_target("windowsdefender:"))])
        elif k == "uac":
            d.h1(it.title)
            on = it.data["lua"] != 0
            d.badges([("Açık" if on else "Kapalı", "ok" if on else "bad")])
            d.p("UAC, bir program yönetici izni istediğinde seni uyarır. Kapalıysa zararlı yazılımlar sessizce sistem "
                "değişikliği yapabilir. Açık olmalı.")
            d.buttons([("UAC ayarlarını aç", lambda: util.open_target("UserAccountControlSettings.exe"), "primary")])
        elif k == "smb":
            on = not it.data["state"].startswith("Disabled")
            d.h1(it.title)
            d.badges([("Açık" if on else "Kapalı", "bad" if on else "ok")])
            d.p("SMBv1, WannaCry fidye yazılımının yayıldığı eski dosya paylaşım protokolüdür. Çok eski NAS veya "
                "yazıcılar dışında kullanılmaz ve kapalı olmalıdır.")
            if on:
                d.buttons([("SMBv1'i kapat", self.disable_smb1, "primary")])
        elif k == "hard":
            self._hard_detail(it, d)
        elif k == "perm":
            x = it.data
            d.h1(it.title, "Bu uygulamaların erişimini Windows kaydediyor.")
            d.badges([("Genel erişim açık" if x["allowed"] else "Genel erişim kapalı", "mut" if x["allowed"] else "ok")])
            if x["rows"]:
                d.kv([(("● ŞU AN  " if now else "") + (t.strftime("%d.%m.%Y %H:%M") if t else "hiç kullanmadı"), name)
                      for name, t, now in x["rows"][:25]], key_w=170)
            else:
                d.p("Hiçbir uygulama erişim istememiş.")
            d.buttons([("Tüm uygulamalar için kapat" if x["allowed"] else "Yeniden aç", lambda: self.set_consent(it),
                        "danger" if x["allowed"] else "primary"),
                       ("Gizlilik ayarları", lambda: util.open_target(f"ms-settings:privacy-{x['cap']}"))])
        elif k == "port":
            x = it.data
            known = x["known"]
            d.h1(it.title, known[1] if known else "Bilinen bir Windows portu değil; dinleyen programa bak.")
            d.badges([(it.badge, it.badge_kind)])
            procs = x["procs"] or [("Sistem", "")]
            d.kv([("Program", "\n".join(f"{n}  {p}" for n, p in procs)),
                  ("Dinlediği adresler", ", ".join(sorted(x["addrs"]))),
                  ("Kapsam", "Ağdaki diğer cihazlardan erişilebilir" if x["exposed"] else "Yalnızca bu bilgisayar")], key_w=140)
            if x["blocked"]:
                d.buttons([("Engel kuralını kaldır", lambda: self.unblock(it))])
            elif x["exposed"]:
                d.buttons([("Gelen bağlantıları engelle", lambda: self.block(it), "danger")])
                d.p("Güvenlik duvarına bu port için gelen bağlantıları engelleyen bir kural eklenir. Program çalışmaya devam "
                    "eder ama dışarıdan ulaşılamaz. Kural Geçmiş'ten geri alınabilir.", size=9)
            if procs[0][1]:
                d.buttons([("Dosya konumunu aç", lambda: util.open_in_explorer(procs[0][1]))], top=8)

    def _hard_detail(self, it, d):
        x = it.data
        d.h1(it.title, it.sub)
        d.badges([(it.badge, it.badge_kind)])
        hid = x["id"]
        if hid == "sb":
            d.p("Güvenli Önyükleme, bilgisayar açılırken yalnızca imzalı önyükleme yazılımlarının çalışmasını sağlar. "
                "Windows 11 ve bazı oyunların hile önleyicileri (Valorant, Battlefield 6 vb.) bunu ister. BIOS/UEFI "
                "ayarlarından açılır; bu uygulamadan değiştirilemez.")
        elif hid == "tpm":
            d.p("TPM, BitLocker ve Windows Hello anahtarlarını donanımda saklar. Windows 11 için zorunludur. Kapalıysa "
                "BIOS'ta Intel PTT ya da AMD fTPM seçeneğini aç.")
            d.buttons([("TPM yönetimi", lambda: util.open_target("tpm.msc"))])
        elif hid == "bl":
            d.p("BitLocker, disk çalındığında veya başka bilgisayara takıldığında dosyaların okunmasını engeller. "
                "Kurtarma anahtarını mutlaka Microsoft hesabına ya da kağıda kaydet. SSD'lerde performans etkisi çok azdır.")
            d.buttons([("BitLocker ayarları", lambda: util.spawn(util.run, "control /name Microsoft.BitLockerDriveEncryption"))])
        elif hid == "hvci":
            d.p("Bellek bütünlüğü, zararlı sürücülerin çekirdeğe kod enjekte etmesini engeller. Oyunlarda %0–5 arası "
                "performans kaybına yol açabilir; bazı eski sürücüler açılmasını engeller. Değişiklik yeniden başlatınca geçerli olur.")
            d.buttons([("Kapat" if x["val"] else "Aç", lambda: self.set_hvci(not x["val"]), "secondary" if x["val"] else "primary"),
                       ("Çekirdek yalıtımı ayarları", lambda: util.open_target("windowsdefender://coreisolation"))])
        elif hid == "excl":
            if x["val"]:
                d.p("Defender bu konum ve dosyaları taramıyor. Tanımadığın bir dışlama varsa zararlı yazılım eklemiş olabilir.")
                d.code("\n".join(x["val"]))
            else:
                d.p("Defender dışlaması yok; antivirüs her yeri tarıyor.")
            d.buttons([("Windows Güvenliği", lambda: util.open_target("windowsdefender://threatsettings"))])

    def set_hvci(self, on):
        if not confirm(self.app, "Bellek bütünlüğü", f"Bellek bütünlüğü {'açılacak' if on else 'kapatılacak'}. Yeniden "
                       "başlatma gerekir.", "Devam et"):
            return
        op = store.reg_backup("HKLM", HVCI, "Enabled")
        try:
            util.reg_set("HKLM", HVCI, "Enabled", "DWORD", 1 if on else 0)
        except OSError as e:
            self.app.log(f"Değiştirilemedi: {e}", "bad")
            return
        store.history.add(f"Bellek bütünlüğü {'açıldı' if on else 'kapatıldı'}", "Yeniden başlatma gerekir",
                          {"kind": "reg", "ops": [op]})
        self.app.log("Ayar kaydedildi. Yeniden başlatınca geçerli olur.", "ok")

    def set_consent(self, it):
        x = it.data
        new = "Deny" if x["allowed"] else "Allow"
        path = CONSENT + "\\" + x["cap"]
        op = store.reg_backup("HKCU", path, "Value")
        util.reg_set("HKCU", path, "Value", "SZ", new)
        store.history.add(f"{x['label']} erişimi {'kapatıldı' if new == 'Deny' else 'açıldı'}", "", {"kind": "reg", "ops": [op]})
        self.app.log(f"{x['label']} erişimi {'kapatıldı' if new == 'Deny' else 'açıldı'}.", "ok")
        self.reload(quiet=True)

    # ------------------------------------------------------------------ işlemler
    def toggle(self, it):
        if it.data.get("kind") != "fw":
            return
        name, on = it.data["name"], not it.state
        if not on and not confirm(self.app, "Güvenlik duvarını kapat",
                                  f"{PROFILE_TR.get(name, name)} profilinde güvenlik duvarı kapatılacak. Bilgisayarın "
                                  "ağdaki saldırılara açık hale gelir. Emin misin?", "Kapat", danger=True):
            return
        val, back = ("True", "False") if on else ("False", "True")

        def work():
            rc, out = util.ps(f"Set-NetFirewallProfile -Profile {name} -Enabled {val}")
            if rc == 0:
                store.history.add(f"Güvenlik duvarı ({PROFILE_TR.get(name, name)}) {'açıldı' if on else 'kapatıldı'}", "",
                                  {"kind": "ps", "script": f"Set-NetFirewallProfile -Profile {name} -Enabled {back}"})
            return rc == 0, out

        def done(r):
            ok, out = r
            if ok:
                it.state = on
                self.lp.update_item(it)
            self.app.log(f"Güvenlik duvarı {'açıldı' if on else 'kapatıldı'}." if ok else f"Değiştirilemedi: {out[:160]}",
                         ("ok" if on else "warn") if ok else "bad")
            self.refresh_detail()
        self.app.bg(work, done)

    def block(self, it):
        x = it.data
        name = f"NOVA engel {x['proto']} {x['port']}"
        if not confirm(self.app, "Portu engelle", f"{x['proto']} {x['port']} için gelen bağlantılar engellensin mi?", "Engelle"):
            return
        cmd = f'netsh advfirewall firewall add rule name="{name}" dir=in action=block protocol={x["proto"]} localport={x["port"]}'

        def work():
            rc, out = util.run(cmd)
            if rc == 0:
                store.history.add(f"Port engellendi: {x['proto']} {x['port']}", name,
                                  {"kind": "cmd", "cmds": [f'netsh advfirewall firewall delete rule name="{name}"']})
            return rc == 0, out
        self.app.bg(work, lambda r: (self.app.log(f"{x['proto']} {x['port']} engellendi." if r[0] else f"Kural eklenemedi: {r[1][:160]}",
                                                  "ok" if r[0] else "bad"), self.reload(quiet=True)))

    def unblock(self, it):
        x = it.data
        name = f"NOVA engel {x['proto']} {x['port']}"
        self.app.bg(lambda: util.run(f'netsh advfirewall firewall delete rule name="{name}"'),
                    lambda r: (self.app.log("Engel kuralı kaldırıldı." if r[0] == 0 else "Kural kaldırılamadı.", "ok" if r[0] == 0 else "bad"),
                               store.history.add(f"Port engeli kaldırıldı: {x['proto']} {x['port']}", name),
                               self.reload(quiet=True)))

    def disable_smb1(self):
        if not confirm(self.app, "SMBv1'i kapat", "SMBv1 kapatılacak. Değişiklik yeniden başlatmadan sonra tamamlanır.", "Kapat"):
            return
        self.app.log("SMBv1 kapatılıyor…")
        self.app.bg(lambda: util.ps("Disable-WindowsOptionalFeature -Online -FeatureName SMB1Protocol -NoRestart | Out-Null", 600),
                    lambda r: (self.app.log("SMBv1 kapatıldı. Yeniden başlatınca tamamlanır." if r[0] == 0 else f"Kapatılamadı: {r[1][:160]}",
                                            "ok" if r[0] == 0 else "bad"),
                               r[0] == 0 and store.history.add("SMBv1 kapatıldı", "", {"kind": "ps", "script":
                                   "Enable-WindowsOptionalFeature -Online -FeatureName SMB1Protocol -NoRestart | Out-Null"}),
                               self.reload(quiet=True)))
