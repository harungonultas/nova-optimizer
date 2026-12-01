"""İsteğe bağlı oyun oturumu ve Windows genel işaretleme kısayolu."""
import ctypes
import time
from ctypes import wintypes

import psutil


def record(stop, mark, ready):
    user = ctypes.windll.user32
    hotkey = user.RegisterHotKey(None, 1, 0x4003, 0x77)  # Ctrl+Alt+F8, MOD_NOREPEAT
    start = time.monotonic()
    next_sample = start + 2
    stamps, samples = [], []
    try:
        ready(bool(hotkey))
        psutil.cpu_percent()
        previous = psutil.disk_io_counters()
        last = start
        msg = wintypes.MSG()
        while True:
            now = time.monotonic()
            pressed = mark.is_set()
            if pressed:
                mark.clear()
            while user.PeekMessageW(ctypes.byref(msg), None, 0x312, 0x312, 1):
                pressed = True
            if pressed and len(stamps) < 100:
                stamps.append(round(now - start, 1))
            if now >= next_sample or stop.is_set():
                disk = psutil.disk_io_counters()
                rate = None
                if previous and disk:
                    size = disk.read_bytes + disk.write_bytes - previous.read_bytes - previous.write_bytes
                    rate = round(max(0, size) / max(.01, now - last) / 1024**2, 1)
                samples.append((round(now-start, 1), psutil.cpu_percent(), psutil.virtual_memory().percent, rate))
                last, previous, next_sample = now, disk, now + 2
            if stop.is_set() or now - start >= 1800:
                break
            stop.wait(.2)
        return {"time": time.strftime("%d.%m.%Y %H:%M"), "marks": stamps, "samples": samples}
    finally:
        if hotkey:
            user.UnregisterHotKey(None, 1)
