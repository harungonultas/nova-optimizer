"""İsteğe bağlı oyun oturumu ve Windows genel işaretleme kısayolu."""
import ctypes
import time
from ctypes import wintypes

import psutil


class _CounterValue(ctypes.Structure):
    _fields_ = [("status", wintypes.DWORD), ("value", ctypes.c_double)]


class _CounterItem(ctypes.Structure):
    _fields_ = [("name", wintypes.LPWSTR), ("reading", _CounterValue)]


def gpu_metrics(engines, adapters):
    totals = {}
    for name, value in engines:
        # Windows exposes per-process counters for each physical engine.
        _, marker, engine = name.partition("_luid_")
        if marker:
            totals[engine] = totals.get(engine, 0) + value
    busy = round(min(100, max(totals.values())), 1) if totals else None
    memory = round(sum(v for _, v in adapters) / 1024**2, 1) if adapters else None
    return busy, memory


class GpuCounters:
    def __init__(self):
        self.pdh = ctypes.windll.pdh
        self.query = wintypes.HANDLE()
        self.counters = []
        if self.pdh.PdhOpenQueryW(None, 0, ctypes.byref(self.query)):
            return
        for path in (r"\GPU Engine(*)\Utilization Percentage", r"\GPU Adapter Memory(*)\Dedicated Usage"):
            handle = wintypes.HANDLE()
            status = self.pdh.PdhAddEnglishCounterW(self.query, path, 0, ctypes.byref(handle))
            self.counters.append(None if status else handle)
        self.pdh.PdhCollectQueryData(self.query)

    def _values(self, counter):
        if not counter:
            return []
        size, count = wintypes.DWORD(), wintypes.DWORD()
        get = self.pdh.PdhGetFormattedCounterArrayW
        args = (counter, 0x200, ctypes.byref(size), ctypes.byref(count))  # PDH_FMT_DOUBLE
        status = get(*args, None) & 0xFFFFFFFF
        if status != 0x800007D2 or not size.value:  # PDH_MORE_DATA
            return []
        buf = ctypes.create_string_buffer(size.value)
        if get(*args, buf):
            return []
        entries = ctypes.cast(buf, ctypes.POINTER(_CounterItem))
        return [(item.name, item.reading.value) for item in entries[:count.value]
                if item.reading.status in (0, 1) and item.name and item.reading.value >= 0]

    def sample(self):
        if not self.query or self.pdh.PdhCollectQueryData(self.query):
            return None, None
        return gpu_metrics(*(self._values(counter) for counter in self.counters))

    def close(self):
        if self.query:
            self.pdh.PdhCloseQuery(self.query)


def gpu_fields(row):
    return (row[4] if len(row) > 4 else None, row[5] if len(row) > 5 else None)


def record(stop, mark, ready, include_gpu=False):
    user = ctypes.windll.user32
    hotkey = user.RegisterHotKey(None, 1, 0x4003, 0x77)  # Ctrl+Alt+F8, MOD_NOREPEAT
    start = time.monotonic()
    next_sample = start + 2
    stamps, samples = [], []
    gpu = None
    try:
        if include_gpu:
            try:
                gpu = GpuCounters()
            except (AttributeError, OSError):
                pass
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
                row = (round(now-start, 1), psutil.cpu_percent(), psutil.virtual_memory().percent, rate)
                if include_gpu:
                    try:
                        row += gpu.sample() if gpu else (None, None)
                    except OSError:
                        row += (None, None)
                samples.append(row)
                last, previous, next_sample = now, disk, now + 2
            if stop.is_set() or now - start >= 1800:
                break
            stop.wait(.2)
        return {"time": time.strftime("%d.%m.%Y %H:%M"), "marks": stamps, "samples": samples}
    finally:
        if gpu:
            gpu.close()
        if hotkey:
            user.UnregisterHotKey(None, 1)
