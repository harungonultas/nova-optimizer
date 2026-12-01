"""NOVA Optimizer giriş noktası: yönetici yükseltme, tek örnek kontrolü, uygulamayı başlatma."""
import ctypes
import os
import subprocess
import sys
import time

MUTEX_NAME = "Global\\NOVA_Optimizer_SingleInstance"


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin():
    if getattr(sys, "frozen", False):
        exe, params = sys.executable, sys.argv[1:]
    else:
        exe, params = sys.executable, [os.path.abspath(sys.argv[0])] + sys.argv[1:]
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, subprocess.list2cmdline(params), None, 1)
    return rc > 32


def single_instance(wait):
    k32 = ctypes.windll.kernel32
    k32.CreateMutexW.restype = ctypes.c_void_p
    deadline = time.time() + (6 if wait else 0)
    while True:
        h = k32.CreateMutexW(None, False, MUTEX_NAME)
        if k32.GetLastError() != 183:  # ERROR_ALREADY_EXISTS
            return h
        k32.CloseHandle(ctypes.c_void_p(h))
        if time.time() > deadline:
            return None
        time.sleep(0.4)


def headless_clean():
    """Zamanlanmış görev için: pencere açmadan seçili temizlik hedeflerini temizler."""
    from nova import store, util
    from nova.pages.clean import BY_ID, DEFAULT_SEL, clean_target
    sel = store.config.get("clean_selected")
    ids = [i for i in (DEFAULT_SEL if sel is None else sel) if i in BY_ID and not BY_ID[i].get("special")]
    freed = skipped = 0
    notes = []
    for i in ids:
        target = BY_ID[i]
        try:
            size, count, note = clean_target(target)
            freed += size
            skipped += count
            if note:
                notes.append(f"{target['title']}: {note}")
        except Exception as e:  # noqa: BLE001
            skipped += 1
            notes.append(f"{target['title']}: {e}")
    summary = f"{util.fmt_bytes(freed)} boşaltıldı ({len(ids)} hedef, {skipped} atlandı)"
    store.history.add("Zamanlanmış temizlik", "\n".join([summary, *notes]))
    status = "warn" if skipped or notes else "ok"
    store.write_log(f"[{status}] Zamanlanmış temizlik: {summary}")
    for note in notes:
        store.write_log(f"[warn] {note}")


def main():
    args = sys.argv[1:]
    if "--clean" in args:
        if is_admin() or "--no-admin" in args:
            headless_clean()
        elif not relaunch_as_admin():
            headless_clean()
        return
    if not is_admin() and "--no-admin" not in args:
        if relaunch_as_admin():
            return
        ctypes.windll.user32.MessageBoxW(None, "Yönetici izni verilmedi. NOVA sınırlı modda açılacak; sistem ayarlarını "
                                               "değiştiren işlemler çalışmayacak.", "NOVA Optimizer", 0x30)
    handle = True if "--shot" in args else single_instance(wait="--restart" in args)
    if handle is None:
        ctypes.windll.user32.MessageBoxW(None, "NOVA Optimizer zaten çalışıyor. Saatin yanındaki tepsi simgesine bak.",
                                         "NOVA Optimizer", 0x40)
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Nova.Optimizer")
    except Exception:
        pass
    from nova.app import App
    app = App()
    if "--tray" in args:
        app.after(600, app.to_tray)
    if "--shot" in args:
        from tools_shot import schedule_shots
        schedule_shots(app, args[args.index("--shot") + 1])
    app.mainloop()


if __name__ == "__main__":
    main()
