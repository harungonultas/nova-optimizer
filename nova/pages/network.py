"""Ağ: gerçek bağdaştırıcıya DNS uygulama (doğrulamalı), DNS hız testi, ağ araçları."""
import random
import socket
import statistics
import struct
import threading
import time

import customtkinter as ctk

from .. import store, util
from ..theme import C, I, ui
from ..widgets import Item, confirm
from .base import ListDetailPage

PROVIDERS = [
    ("cloudflare", "Cloudflare", "1.1.1.1", "1.0.0.1", "Genelde en hızlısı. Kayıt tutmama taahhüdü var."),
    ("cloudflare-family", "Cloudflare Aile", "1.1.1.3", "1.0.0.3", "Zararlı ve yetişkin içerikli siteleri engeller."),
    ("google", "Google Public DNS", "8.8.8.8", "8.8.4.4", "Hızlı ve kararlı. Sorgular geçici olarak kaydedilir."),
    ("quad9", "Quad9", "9.9.9.9", "149.112.112.112", "Bilinen zararlı alan adlarını engeller. Kâr amacı gütmeyen kuruluş."),
    ("adguard", "AdGuard DNS", "94.140.14.14", "94.140.15.15", "Reklam ve izleyicileri DNS seviyesinde engeller."),
    ("adguard-family", "AdGuard Aile", "94.140.14.15", "94.140.15.16", "Reklam engelleme + yetişkin içerik filtresi."),
    ("opendns", "OpenDNS (Cisco)", "208.67.222.222", "208.67.220.220", "Kimlik avı sitelerine karşı koruma."),
    ("cleanbrowsing", "CleanBrowsing Aile", "185.228.168.168", "185.228.169.168", "Aile filtresi; yetişkin içerik ve proxy engellenir."),
    ("controld", "Control D (Ücretsiz)", "76.76.2.0", "76.76.10.0", "Filtresiz, hızlı Kanada merkezli DNS."),
    ("comodo", "Comodo Secure", "8.26.56.26", "8.20.247.20", "Zararlı alan adı engelleme."),
    ("yandex", "Yandex DNS", "77.88.8.8", "77.88.8.1", "Türkiye'den düşük gecikmeli olabilir."),
]

ADAPTER_PS = r"""
$def=(Get-NetRoute -DestinationPrefix '0.0.0.0/0' -EA SilentlyContinue | Sort-Object {$_.RouteMetric+$_.InterfaceMetric} | Select-Object -First 1).InterfaceIndex
Get-NetAdapter -EA SilentlyContinue | Where-Object Status -eq 'Up' | ForEach-Object {
 $i=$_.ifIndex
 $dns=@((Get-DnsClientServerAddress -InterfaceIndex $i -AddressFamily IPv4 -EA SilentlyContinue).ServerAddresses)
 $ip=@((Get-NetIPAddress -InterfaceIndex $i -AddressFamily IPv4 -EA SilentlyContinue).IPAddress)
 $st=(Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces\$($_.InterfaceGuid)" -EA SilentlyContinue).NameServer
 [pscustomobject]@{Name=$_.Name;Desc=$_.InterfaceDescription;Index=$i;Mac=$_.MacAddress;Speed=$_.LinkSpeed;
  Dns=$dns;Ip=$ip;Static=[string]$st;Default=($i -eq $def);Virtual=$_.Virtual}
}
"""


def dns_query_ms(server, name="www.google.com", timeout=1.5):
    tid = random.randint(0, 65535)
    q = struct.pack(">HHHHHH", tid, 0x0100, 1, 0, 0, 0)
    q += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00" + struct.pack(">HH", 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        t = time.perf_counter()
        s.sendto(q, (server, 53))
        while True:
            data, _ = s.recvfrom(1024)
            if data[:2] == q[:2]:
                return (time.perf_counter() - t) * 1000
    except OSError:
        return None
    finally:
        s.close()


def bench(server, n=4):
    res = []
    for host in ("www.google.com", "www.youtube.com", "www.microsoft.com", "www.wikipedia.org")[:n]:
        ms = dns_query_ms(server, host)
        if ms is not None:
            res.append(ms)
    return statistics.median(res) if res else None


def get_adapters():
    data = util.ps_json(ADAPTER_PS, timeout=40)
    out = []
    for a in data:
        a["Dns"] = [x for x in (a.get("Dns") or []) if x]
        a["Ip"] = [x for x in (a.get("Ip") or []) if x]
        out.append(a)
    out.sort(key=lambda a: (not a.get("Default"), bool(a.get("Virtual")), a.get("Name", "")))
    return out


PING_RE = __import__("re").compile(r"[=<]\s*(\d+)\s*ms", __import__("re").I)


def ping_series(host, count, on_tick=None):
    """ping.exe ile count paket gönderir; (süreler, kayıp) döndürür."""
    times, lost = [], [0]

    def line(l):
        m = PING_RE.search(l)
        if m and ("TTL" in l.upper()):
            times.append(int(m.group(1)))
            on_tick and on_tick()
        elif any(w in l.lower() for w in ("timed out", "zaman aşımı", "unreachable", "ulaşılamıyor", "general failure")):
            lost[0] += 1
            on_tick and on_tick()
    util.stream(["ping", "-n", str(count), "-w", "1000", host], line)
    return times, lost[0]


def summarize(times, lost, total):
    if not times:
        return {"loss": 100.0}
    jit = sum(abs(a - b) for a, b in zip(times, times[1:])) / max(len(times) - 1, 1)
    return {"avg": sum(times) / len(times), "min": min(times), "max": max(times), "jitter": jit,
            "loss": (total - len(times)) / total * 100 if total else 0}


TOOLS = [
    ("quality", "Ağ kalite testi", "Ağ geçidine (modem) ve internete aynı anda ping atarak gecikme, dalgalanma (jitter) ve "
     "paket kaybını ölçer. Oyunlardaki 'lag' sorununun modemde mi yoksa internet sağlayıcısında mı olduğunu gösterir. "
     "Yaklaşık 30 saniye sürer.", "safe"),
    ("flush", "DNS önbelleğini temizle", "Bilgisayarın hatırladığı alan adı adreslerini siler. Bir site açılmıyor ya da "
     "DNS değiştirdikten sonra eski adrese gidiyorsa işe yarar.", "safe"),
    ("renew", "IP adresini yenile", "Modemden yeni IP adresi ister. İnternet birkaç saniye kesilir.", "safe"),
    ("test", "Bağlantı testi", "İnternete, DNS'e ve ağ geçidine erişimi sırayla kontrol eder.", "safe"),
    ("ipconfig", "Ağ yapılandırmasını göster", "ipconfig /all çıktısı: tüm bağdaştırıcılar, IP, DNS, MAC adresleri.", "safe"),
    ("reset", "Ağ ayarlarını sıfırla", "Winsock ve TCP/IP yığınını varsayılana döndürür. Bozuk VPN/proxy kalıntılarından "
     "kaynaklanan bağlantı sorunlarını çözer. Yeniden başlatma gerekir; VPN bağdaştırıcılarını yeniden kurman gerekebilir.", "care"),
]


class NetworkPage(ListDetailPage):
    key = "net"
    title = "Ağ ve DNS"
    glyph = I.net
    empty_glyph = I.net

    def __init__(self, master, app):
        super().__init__(master, app)
        self.adapters = []
        self.target = None
        self.bench = {}

    @classmethod
    def search_index(cls):
        return ([("DNS hız testi", "dns-test")] + [(f"DNS: {p[1]}", "dns:" + p[0]) for p in PROVIDERS] +
                [(t[1], "tool:" + t[0]) for t in TOOLS])

    def get_chips(self):
        return [("Tümü", None), ("DNS", lambda i: i.data.get("kind") in ("dns", "dhcp", "bench")),
                ("Bağdaştırıcılar", lambda i: i.data.get("kind") == "adapter"),
                ("Araçlar", lambda i: i.data.get("kind") == "tool")]

    def get_actions(self):
        return [(I.refresh, "Yenile", self.reload)]

    @classmethod
    def prefetch(cls):
        return [("net.adapters", get_adapters)]

    def load(self):
        self.adapters = util.take("net.adapters", get_adapters)
        if self.adapters and (self.target is None or self.target not in [a["Index"] for a in self.adapters]):
            self.target = self.adapters[0]["Index"]
        return self._build_items()

    def _cur(self):
        return next((a for a in self.adapters if a["Index"] == self.target), None)

    def _build_items(self):
        cur = self._cur()
        cur_dns = set(cur["Dns"]) if cur else set()
        static = bool(cur and cur.get("Static"))
        items = [Item("dns-test", "DNS hız testi", "Tüm sağlayıcıları ölç, en hızlıyı bul", badge="Ölç", badge_kind="info",
                      data={"kind": "bench"}),
                 Item("dns:dhcp", "Otomatik (modem/DHCP)", "İnternet sağlayıcının DNS'i",
                      badge="Kullanılıyor" if cur and not static else None, badge_kind="ok", data={"kind": "dhcp"})]
        for pid, name, a, b, desc in PROVIDERS:
            used = static and a in cur_dns
            ms = self.bench.get(pid)
            if used:
                badge, kind = "Kullanılıyor", "ok"
            elif ms is not None:
                badge, kind = f"{ms:.0f} ms", "info"
            elif pid in self.bench:
                badge, kind = "yanıt yok", "bad"
            else:
                badge, kind = None, "mut"
            items.append(Item("dns:" + pid, name, f"{a} · {b}", badge=badge, badge_kind=kind,
                              data={"kind": "dns", "id": pid, "a": a, "b": b, "desc": desc}, search=desc))
        for ad in self.adapters:
            items.append(Item(f"ad:{ad['Index']}", ad["Name"], ad.get("Desc") or "",
                              badge="Hedef" if ad["Index"] == self.target else ("Varsayılan" if ad.get("Default") else None),
                              badge_kind="ok" if ad["Index"] == self.target else "mut", data={"kind": "adapter", "a": ad}))
        for tid, title, desc, risk in TOOLS:
            items.append(Item("tool:" + tid, title, "Araç" + (" · dikkat" if risk == "care" else ""),
                              data={"kind": "tool", "id": tid, "desc": desc, "risk": risk}))
        return items

    def _rebuild(self):
        self.items = self._build_items()
        self.lp.set_items(self.items)

    def show_overview(self):
        d = self.dp
        d.clear()
        d.h1("Ağ ve DNS")
        cur = self._cur()
        if cur:
            self._adapter_picker(d)
            d.kv([("DNS sunucuları", ", ".join(cur["Dns"]) or "—"),
                  ("DNS türü", "Elle ayarlanmış" if cur.get("Static") else "Otomatik (DHCP)"),
                  ("IP adresi", ", ".join(cur["Ip"]) or "—")], key_w=120)
        d.p("DNS, alan adlarını IP adresine çeviren hizmettir. Hızlı bir DNS siteleri daha hızlı açmaz ama ilk "
            "bağlantıyı hızlandırır; filtreli DNS'ler reklam veya zararlı siteleri engelleyebilir. Önce hız testini çalıştır.")

    def _adapter_picker(self, d):
        if not self.adapters:
            return
        fr = d.frame(12)
        ctk.CTkLabel(fr, text="Uygulanacak bağdaştırıcı", font=ui(9), text_color=C.mut).pack(anchor="w")
        names = [f"{a['Name']}  ({a.get('Desc') or ''})" for a in self.adapters]
        cur = next((n for n, a in zip(names, self.adapters) if a["Index"] == self.target), names[0])

        def pick(v):
            self.target = self.adapters[names.index(v)]["Index"]
            self._rebuild()
            self.refresh_detail()
        om = ctk.CTkOptionMenu(fr, values=names, command=pick, width=420, height=32, fg_color=C.sel, button_color=C.line2,
                               button_hover_color=C.track, dropdown_fg_color=C.panel, dropdown_hover_color=C.sel,
                               text_color=C.fg, font=ui(10), dropdown_font=ui(10))
        om.set(cur)
        om.pack(anchor="w", pady=(4, 0))

    # ------------------------------------------------------------------ detay
    def show_detail(self, it, d, tok):
        k = it.data["kind"]
        if k == "bench":
            d.h1("DNS hız testi", "Her sağlayıcıya 4 sorgu gönderilir, ortanca yanıt süresi alınır.")
            if self.bench:
                rows = sorted(((v, p) for p, v in self.bench.items() if v is not None))
                names = {p[0]: p[1] for p in PROVIDERS}
                d.kv([(f"{i + 1}. {names.get(p, p)}", f"{v:.0f} ms") for i, (v, p) in enumerate(rows)], key_w=200)
                if rows:
                    best = rows[0][1]
                    d.buttons([(f"En hızlıyı uygula: {names[best]}", lambda: self.focus_item("dns:" + best), "primary"),
                               ("Testi tekrarla", self.run_bench)])
                    return
            d.buttons([("Testi başlat", self.run_bench, "primary")])
            return
        if k in ("dns", "dhcp"):
            d.h1(it.title, it.sub if k == "dns" else None)
            if k == "dns":
                ms = self.bench.get(it.data["id"])
                d.badges([(f"{ms:.0f} ms" if ms else "Ölçülmedi", "info" if ms else "mut")] +
                         ([("Kullanılıyor", "ok")] if it.badge == "Kullanılıyor" else []))
                d.p(it.data["desc"])
            else:
                d.p("Modeminin verdiği DNS sunucularını kullanır. DNS ile ilgili bir sorun yaşarsan buraya dön.")
            self._adapter_picker(d)
            d.buttons([("Uygula", lambda: self.apply_dns(it), "primary")])
            return
        if k == "adapter":
            a = it.data["a"]
            d.h1(a["Name"], a.get("Desc"))
            d.kv([("IP", ", ".join(a["Ip"]) or "—"), ("DNS", ", ".join(a["Dns"]) or "—"),
                  ("DNS türü", "Elle" if a.get("Static") else "Otomatik"), ("MAC", a.get("Mac") or "—"),
                  ("Hız", a.get("Speed") or "—"), ("Varsayılan yol", "Evet" if a.get("Default") else "Hayır")], key_w=110)
            if a["Index"] != self.target:
                d.buttons([("DNS için hedef yap", lambda: (setattr(self, "target", a["Index"]), self._rebuild(),
                                                         self.refresh_detail()), "primary")])
            return
        if k == "tool":
            d.h1(it.title)
            d.badges([("Güvenli" if it.data["risk"] == "safe" else "Dikkat", "info" if it.data["risk"] == "safe" else "warn")])
            d.p(it.data["desc"])
            holder = {}

            def run():
                if it.data["risk"] == "care" and not confirm(self.app, it.title, it.data["desc"] + "\n\nDevam edilsin mi?", "Sıfırla"):
                    return
                box = holder.get("box") or d.output(280)
                holder["box"] = box
                box.clear()
                self.app.job(it.title, lambda job: self.run_tool(it.data["id"], box.write, job),
                             lambda msg: self.app.log(msg, "ok"))
            d.buttons([("Çalıştır", run, "primary")])

    # ------------------------------------------------------------------ işlemler
    def run_bench(self):
        self.app.log("DNS hız testi çalışıyor…")
        d = self.dp
        d.clear()
        d.h1("DNS hız testi", "Ölçülüyor… İlerleme alttaki çubukta.")

        def work(job):
            res = {}
            threads = []
            for p in PROVIDERS:
                t = threading.Thread(target=lambda p=p: res.__setitem__(p[0], bench(p[2])), daemon=True)
                t.start()
                threads.append(t)
            cur = self._cur()
            if cur and cur["Dns"] and not cur.get("Static"):
                res["_isp"] = bench(cur["Dns"][0])
            for n, t in enumerate(threads):
                t.join(10)
                job.progress((n + 1) / len(threads))
            return res

        def done(res):
            isp = res.pop("_isp", None)
            self.bench = res
            self._rebuild()
            best = min(((v, k) for k, v in res.items() if v is not None), default=None)
            msg = "DNS testi bitti." + (f" En hızlı: {dict((p[0], p[1]) for p in PROVIDERS)[best[1]]} ({best[0]:.0f} ms)." if best else "")
            if isp:
                msg += f" Şu anki (modem) DNS: {isp:.0f} ms."
            self.app.log(msg, "ok")
            if self.app.current == self.key:
                self.lp.select("dns-test")
        self.app.job("DNS hız testi", work, done)

    def apply_dns(self, it):
        cur = self._cur()
        if not cur:
            self.app.log("Etkin bağdaştırıcı bulunamadı.", "bad")
            return
        idx, name = cur["Index"], cur["Name"]
        prev_static = [x for x in (cur.get("Static") or "").replace(" ", ",").split(",") if x]
        if prev_static:
            undo_script = f"Set-DnsClientServerAddress -InterfaceIndex {idx} -ServerAddresses ({','.join(repr(x) for x in prev_static)})"
        else:
            undo_script = f"Set-DnsClientServerAddress -InterfaceIndex {idx} -ResetServerAddresses"
        if it.data["kind"] == "dhcp":
            script = f"Set-DnsClientServerAddress -InterfaceIndex {idx} -ResetServerAddresses; Clear-DnsClientCache"
            want = None
        else:
            a, b = it.data["a"], it.data["b"]
            script = f"Set-DnsClientServerAddress -InterfaceIndex {idx} -ServerAddresses ('{a}','{b}'); Clear-DnsClientCache"
            want = a

        def work():
            rc, out = util.ps(script, timeout=40)
            adapters = get_adapters()
            now = next((x for x in adapters if x["Index"] == idx), None)
            ok = rc == 0 and now is not None and ((want in now["Dns"]) if want else not now.get("Static"))
            if ok:
                store.history.add(f"DNS: {name} → {it.title}", ", ".join(now["Dns"]), {"kind": "ps", "script": undo_script})
            return ok, out, adapters

        def done(res):
            ok, out, adapters = res
            self.adapters = adapters or self.adapters
            self._rebuild()
            if ok:
                self.app.log(f"{name} bağdaştırıcısında DNS: {it.title}. Doğrulandı.", "ok")
            else:
                self.app.log(f"DNS uygulanamadı. {out[:200] or 'Yönetici izni gerekebilir.'}", "bad")
            self.refresh_detail()
        self.app.bg(work, done)

    def run_tool(self, tid, w, job=None):
        if tid == "quality":
            rc, out = util.ps("(Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object RouteMetric | Select-Object -First 1).NextHop")
            gw = out.strip().splitlines()[0] if out.strip() else None
            res = {}
            n = 30
            done = [0]
            total_ticks = n * (2 if gw else 1)

            def tick():
                done[0] += 1
                if job:
                    job.progress(done[0] / total_ticks)

            def run(name, host):
                t, lost = ping_series(host, n, tick)
                res[name] = summarize(t, lost, n)
            ths = [threading.Thread(target=run, args=("İnternet (1.1.1.1)", "1.1.1.1"), daemon=True)]
            if gw:
                ths.append(threading.Thread(target=run, args=(f"Modem ({gw})", gw), daemon=True))
            w(f"{n} paket gönderiliyor…")
            for t in ths:
                t.start()
            for t in ths:
                t.join(90)
            verdict = []
            for name, r in res.items():
                if r.get("loss") == 100:
                    w(f"{name}: yanıt yok")
                    continue
                w(f"{name}: ortalama {r['avg']:.0f} ms · en düşük {r['min']} · en yüksek {r['max']} · "
                  f"dalgalanma {r['jitter']:.1f} ms · kayıp %{r['loss']:.0f}")
            net = next((r for k, r in res.items() if k.startswith("İnternet")), {})
            gwr = next((r for k, r in res.items() if k.startswith("Modem")), {})
            if gwr.get("loss", 0) > 2 or gwr.get("jitter", 0) > 10:
                verdict.append("Sorun evin içinde: modeme giden bağlantı dalgalı. Wi-Fi ise kabloyla dene ya da modeme "
                               "yaklaş; kabloluysa kabloyu değiştir.")
            elif net.get("loss", 0) > 2 or net.get("jitter", 0) > 15:
                verdict.append("Modem bağlantın temiz ama internet tarafında kayıp/dalgalanma var. Sorun internet "
                               "sağlayıcında olabilir; birkaç farklı saatte tekrar test edip sağlayıcına bildir.")
            else:
                verdict.append("Bağlantı kararlı görünüyor.")
            w("")
            w("SONUÇ: " + " ".join(verdict))
            store.history.add("Ağ kalite testi", "\n".join(f"{k}: {v}" for k, v in res.items()))
            return "Ağ kalite testi bitti. " + verdict[0]
        if tid == "flush":
            rc, out = util.run(["ipconfig", "/flushdns"])
            w(out)
            return "DNS önbelleği temizlendi."
        if tid == "renew":
            w("IP bırakılıyor…")
            util.stream(["ipconfig", "/release"], w)
            w("Yeni IP isteniyor…")
            util.stream(["ipconfig", "/renew"], w)
            return "IP adresi yenilendi."
        if tid == "ipconfig":
            util.stream(["ipconfig", "/all"], w)
            return "Ağ yapılandırması listelendi."
        if tid == "test":
            cur = self._cur()
            w("1) İnternet erişimi (1.1.1.1:443)…")
            try:
                t = time.perf_counter()
                socket.create_connection(("1.1.1.1", 443), 3).close()
                w(f"   Başarılı, {(time.perf_counter() - t) * 1000:.0f} ms")
            except OSError as e:
                w(f"   BAŞARISIZ: {e}")
            w("2) Alan adı çözümleme (www.google.com)…")
            try:
                t = time.perf_counter()
                ip = socket.gethostbyname("www.google.com")
                w(f"   Başarılı: {ip}, {(time.perf_counter() - t) * 1000:.0f} ms")
            except OSError as e:
                w(f"   BAŞARISIZ: {e}. DNS sorunu olabilir; Otomatik DNS'e dönmeyi dene.")
            w("3) Ağ geçidi (ping)…")
            rc, out = util.ps("(Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object RouteMetric | Select-Object -First 1).NextHop")
            gw = out.strip().splitlines()[0] if out.strip() else ""
            if gw:
                util.stream(["ping", "-n", "3", gw], w)
            else:
                w("   Ağ geçidi bulunamadı.")
            return "Bağlantı testi bitti."
        if tid == "reset":
            for c in (["netsh", "winsock", "reset"], ["netsh", "int", "ip", "reset"], ["ipconfig", "/flushdns"]):
                w("> " + " ".join(c))
                util.stream(c, w)
            store.history.add("Ağ ayarları sıfırlandı", "Winsock + TCP/IP")
            w("Bitti. Değişikliklerin geçerli olması için bilgisayarı yeniden başlat.")
            return "Ağ ayarları sıfırlandı. Yeniden başlatma gerekiyor."
        return ""
