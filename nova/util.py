"""Komut çalıştırma, PowerShell, kayıt defteri ve biçimlendirme yardımcıları."""
import codecs
import ctypes
import json
import locale
import os
import re
import subprocess
import threading
import time
import winreg

CREATE_NO_WINDOW = 0x08000000

try:
    OEM = f"cp{ctypes.windll.kernel32.GetOEMCP()}"
    codecs.lookup(OEM)
except Exception:
    OEM = locale.getpreferredencoding(False) or "cp857"


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _decode(data: bytes) -> str:
    if not data:
        return ""
    if len(data) > 3 and data[1:2] == b"\x00" and data[3:4] == b"\x00":
        try:
            return data.decode("utf-16-le", "replace")
        except Exception:
            pass
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode(OEM, "replace")


def run(cmd, timeout=120, shell=None):
    """Komutu gizli pencerede çalıştırır. (dönüş_kodu, çıktı) verir."""
    if shell is None:
        shell = isinstance(cmd, str)
    try:
        p = subprocess.run(cmd, shell=shell, capture_output=True, timeout=timeout,
                           creationflags=CREATE_NO_WINDOW, stdin=subprocess.DEVNULL)
        out = _decode(p.stdout) + _decode(p.stderr)
        return p.returncode, out.strip()
    except subprocess.TimeoutExpired:
        return -1, "Zaman aşımı: komut yanıt vermedi."
    except Exception as e:  # noqa: BLE001
        return -1, str(e)


PS_PREFIX = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
             "$ProgressPreference='SilentlyContinue';$ErrorActionPreference='Stop';")


def ps(script, timeout=120):
    cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
           "-Command", PS_PREFIX + script]
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout,
                           creationflags=CREATE_NO_WINDOW, stdin=subprocess.DEVNULL)
        out = p.stdout.decode("utf-8", "replace")
        err = p.stderr.decode("utf-8", "replace")
        return p.returncode, (out + ("\n" + err if err.strip() else "")).strip()
    except subprocess.TimeoutExpired:
        return -1, "Zaman aşımı"
    except Exception as e:  # noqa: BLE001
        return -1, str(e)


def ps_json(script, timeout=120):
    """PowerShell çıktısını JSON listesi olarak döndürür. Hata durumunda []."""
    cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
           "-Command", PS_PREFIX + f"@({script}) | ConvertTo-Json -Depth 4 -Compress"]
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout,
                           creationflags=CREATE_NO_WINDOW, stdin=subprocess.DEVNULL)
        txt = p.stdout.decode("utf-8", "replace").strip()
        if not txt:
            return []
        data = json.loads(txt)
        if isinstance(data, dict):
            return [data]
        return data or []
    except Exception:
        return []


PCT_RE = re.compile(r"(\d{1,3}(?:[.,]\d+)?)\s*%")


def stream(cmd, on_line, stop_event=None, shell=None, on_pct=None):
    """Komut çıktısını satır satır on_line'a iletir; satırda yüzde varsa on_pct(0..1) çağrılır."""
    if shell is None:
        shell = isinstance(cmd, str)
    try:
        p = subprocess.Popen(cmd, shell=shell, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
    except Exception as e:  # noqa: BLE001
        on_line(f"Başlatılamadı: {e}")
        return -1
    decoder = None
    buf = ""
    while True:
        if stop_event is not None and stop_event.is_set():
            try:
                p.kill()
            except Exception:
                pass
            on_line("İşlem kullanıcı tarafından durduruldu.")
            return -2
        chunk = p.stdout.read1(4096) if hasattr(p.stdout, "read1") else p.stdout.read(4096)
        if not chunk:
            break
        if decoder is None:
            utf16 = len(chunk) > 3 and chunk[1:2] == b"\x00" and chunk[3:4] == b"\x00"
            if utf16:
                decoder = codecs.getincrementaldecoder("utf-16-le")("replace")
            else:
                try:
                    chunk.decode("utf-8")
                    decoder = codecs.getincrementaldecoder("utf-8")("replace")
                except UnicodeDecodeError:
                    decoder = codecs.getincrementaldecoder(OEM)("replace")
        buf += decoder.decode(chunk)
        while True:
            idx = min([i for i in (buf.find("\n"), buf.find("\r")) if i >= 0], default=-1)
            if idx < 0:
                break
            line, buf = buf[:idx], buf[idx + 1:]
            line = line.strip()
            if line:
                pct_only = False
                if on_pct:
                    m = PCT_RE.search(line)
                    if m:
                        try:
                            on_pct(min(float(m.group(1).replace(",", ".")), 100) / 100)
                        except ValueError:
                            pass
                        pct_only = len(line.strip("[]=. -")) <= len(m.group(0)) + 1
                if not pct_only:
                    on_line(line)
    if buf.strip():
        on_line(buf.strip())
    return p.wait()


def spawn(target, *args):
    t = threading.Thread(target=target, args=args, daemon=True)
    t.start()
    return t


def par(*fns):
    """Bağımsız sorguları aynı anda çalıştırır, sonuçları sırayla döndürür. Hata veren sorgunun sonucu None olur."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=len(fns) or 1) as ex:
        futs = [ex.submit(f) for f in fns]
    out = []
    for f in futs:
        try:
            out.append(f.result())
        except Exception:
            out.append(None)
    return out


# Önceden ısıtılan sorgular: uygulama açılınca arka planda hesaplanır, sayfa ilk açıldığında bir kez kullanılır.
_warm = {}
_warm_lock = threading.Lock()
WARM_TTL = 600


def warm(key, fn):
    from concurrent.futures import Future
    fut = Future()
    with _warm_lock:
        if key in _warm:
            return
        _warm[key] = (time.time(), fut)
    try:
        fut.set_result(fn())
    except Exception as e:  # noqa: BLE001
        fut.set_exception(e)


def take(key, fn):
    """Isıtılmış sonuç varsa (ve tazeyse) onu, yoksa fn() sonucunu döndürür. Isıtılmış sonuç tek kullanımlıktır."""
    with _warm_lock:
        ent = _warm.pop(key, None)
    if ent and time.time() - ent[0] < WARM_TTL:
        try:
            return ent[1].result(timeout=180)
        except Exception:
            pass
    return fn()


def warm_clear():
    """Bir ayar değiştiğinde önceden alınmış veriler bayatlar."""
    with _warm_lock:
        _warm.clear()


def fmt_bytes(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            if unit in ("B", "KB"):
                return f"{n:.0f} {unit}"
            return f"{n:.1f} {unit}".replace(".", ",")
        n /= 1024
    return f"{n:.1f} TB"


def open_in_explorer(path):
    if not path:
        return
    if os.path.isfile(path):
        subprocess.Popen(["explorer.exe", "/select,", path])
    elif os.path.isdir(path):
        subprocess.Popen(["explorer.exe", path])
    else:
        parent = os.path.dirname(path)
        if os.path.isdir(parent):
            subprocess.Popen(["explorer.exe", parent])


def desktop_dir():
    """Gerçek masaüstü klasörü (OneDrive'a yönlendirilmiş olsa bile)."""
    ok, val, _ = reg_get("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders", "Desktop")
    path = os.path.expandvars(val) if ok and val else os.path.join(os.path.expanduser("~"), "Desktop")
    return path if os.path.isdir(path) else os.path.expanduser("~")


def open_target(target):
    try:
        os.startfile(target)
    except Exception:
        pass


# ------------------------------------------------------------ kayıt defteri
HIVES = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER}
TYPES = {"DWORD": winreg.REG_DWORD, "SZ": winreg.REG_SZ, "BINARY": winreg.REG_BINARY,
         "QWORD": winreg.REG_QWORD, "EXPAND_SZ": winreg.REG_EXPAND_SZ}
WOW = winreg.KEY_WOW64_64KEY


def reg_get(hive, path, name, *, strict=False):
    """(var_mı, değer, tür) döndürür."""
    try:
        with winreg.OpenKey(HIVES[hive], path, 0, winreg.KEY_READ | WOW) as k:
            val, typ = winreg.QueryValueEx(k, name)
            return True, val, typ
    except FileNotFoundError:
        return False, None, None
    except OSError:
        if strict:
            raise
        return False, None, None



def reg_key_exists(hive, path):
    try:
        with winreg.OpenKey(HIVES[hive], path, 0, winreg.KEY_READ | WOW):
            return True
    except OSError:
        return False


def reg_set(hive, path, name, typ, value):
    if isinstance(typ, str):
        typ = TYPES[typ]
    with winreg.CreateKeyEx(HIVES[hive], path, 0, winreg.KEY_WRITE | WOW) as k:
        winreg.SetValueEx(k, name, 0, typ, value)


def reg_del(hive, path, name, *, strict=False):
    try:
        with winreg.OpenKey(HIVES[hive], path, 0, winreg.KEY_WRITE | WOW) as k:
            winreg.DeleteValue(k, name)
    except FileNotFoundError:
        pass
    except OSError:
        if strict:
            raise


_advapi = ctypes.WinDLL("advapi32")
_advapi.RegDeleteTreeW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
_advapi.RegDeleteTreeW.restype = ctypes.c_long


def reg_del_tree(hive, path):
    """Anahtarı tüm alt anahtarlarıyla siler (RegDeleteTreeW). Silinemeyen alt anahtarda döngüye girmez."""
    parent, _, leaf = path.rpartition("\\")
    try:
        with winreg.OpenKey(HIVES[hive], parent, 0, winreg.KEY_ALL_ACCESS | WOW) as k:
            _advapi.RegDeleteTreeW(ctypes.c_void_p(k.handle), leaf)
    except OSError:
        pass


def reg_subkeys(root, path, access=0):
    out = []
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_READ | access) as k:
            i = 0
            while True:
                try:
                    out.append(winreg.EnumKey(k, i))
                except OSError:
                    break
                i += 1
    except OSError:
        pass
    return out


def reg_values(root, path, access=0):
    out = {}
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_READ | access) as k:
            i = 0
            while True:
                try:
                    n, v, t = winreg.EnumValue(k, i)
                except OSError:
                    break
                out[n] = (v, t)
                i += 1
    except OSError:
        pass
    return out


def jsonable(v):
    if isinstance(v, bytes):
        return {"__bytes__": v.hex()}
    return v


def unjson(v):
    if isinstance(v, dict) and "__bytes__" in v:
        return bytes.fromhex(v["__bytes__"])
    return v
