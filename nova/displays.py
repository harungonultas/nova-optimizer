"""Ekran yenileme hızı: mevcut / desteklenen en yüksek değeri okur ve değiştirir (Win32 API)."""
import ctypes
from ctypes import wintypes

WCHAR, WORD, DWORD, LONG, SHORT = wintypes.WCHAR, wintypes.WORD, wintypes.DWORD, wintypes.LONG, ctypes.c_short


class DEVMODEW(ctypes.Structure):
    _fields_ = [("dmDeviceName", WCHAR * 32), ("dmSpecVersion", WORD), ("dmDriverVersion", WORD), ("dmSize", WORD),
                ("dmDriverExtra", WORD), ("dmFields", DWORD), ("dmPositionX", LONG), ("dmPositionY", LONG),
                ("dmDisplayOrientation", DWORD), ("dmDisplayFixedOutput", DWORD), ("dmColor", SHORT), ("dmDuplex", SHORT),
                ("dmYResolution", SHORT), ("dmTTOption", SHORT), ("dmCollate", SHORT), ("dmFormName", WCHAR * 32),
                ("dmLogPixels", WORD), ("dmBitsPerPel", DWORD), ("dmPelsWidth", DWORD), ("dmPelsHeight", DWORD),
                ("dmDisplayFlags", DWORD), ("dmDisplayFrequency", DWORD), ("dmICMMethod", DWORD), ("dmICMIntent", DWORD),
                ("dmMediaType", DWORD), ("dmDitherType", DWORD), ("dmReserved1", DWORD), ("dmReserved2", DWORD),
                ("dmPanningWidth", DWORD), ("dmPanningHeight", DWORD)]


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [("cb", DWORD), ("DeviceName", WCHAR * 32), ("DeviceString", WCHAR * 128), ("StateFlags", DWORD),
                ("DeviceID", WCHAR * 128), ("DeviceKey", WCHAR * 128)]


user32 = ctypes.windll.user32
ENUM_CURRENT = -1
DM_DISPLAYFREQUENCY = 0x400000


def _dm():
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(DEVMODEW)
    return dm


def displays():
    """[{name, adapter, monitor, width, height, hz, max_hz, rates}]"""
    out = []
    i = 0
    while True:
        dd = DISPLAY_DEVICEW()
        dd.cb = ctypes.sizeof(dd)
        if not user32.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
            break
        i += 1
        if not dd.StateFlags & 0x1:  # ekrana bağlı değil
            continue
        mon = DISPLAY_DEVICEW()
        mon.cb = ctypes.sizeof(mon)
        monitor = dd.DeviceString
        if user32.EnumDisplayDevicesW(dd.DeviceName, 0, ctypes.byref(mon), 0):
            monitor = mon.DeviceString or monitor
        cur = _dm()
        if not user32.EnumDisplaySettingsW(dd.DeviceName, ENUM_CURRENT, ctypes.byref(cur)):
            continue
        rates = set()
        j = 0
        while True:
            m = _dm()
            if not user32.EnumDisplaySettingsW(dd.DeviceName, j, ctypes.byref(m)):
                break
            j += 1
            if m.dmPelsWidth == cur.dmPelsWidth and m.dmPelsHeight == cur.dmPelsHeight and m.dmDisplayFrequency > 1:
                rates.add(m.dmDisplayFrequency)
        out.append({"name": dd.DeviceName, "adapter": dd.DeviceString, "monitor": monitor, "width": cur.dmPelsWidth,
                    "height": cur.dmPelsHeight, "hz": cur.dmDisplayFrequency, "max_hz": max(rates or {cur.dmDisplayFrequency}),
                    "rates": sorted(rates), "primary": bool(dd.StateFlags & 0x4)})
    return out


def set_rate(device, hz):
    dm = _dm()
    if not user32.EnumDisplaySettingsW(device, ENUM_CURRENT, ctypes.byref(dm)):
        return False
    dm.dmDisplayFrequency = int(hz)
    dm.dmFields = DM_DISPLAYFREQUENCY
    rc = user32.ChangeDisplaySettingsExW(device, ctypes.byref(dm), None, 0x1, None)  # CDS_UPDATEREGISTRY
    return rc == 0
