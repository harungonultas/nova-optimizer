"""Gerçek Tk denetimleriyle yalıtılmış disk geçmişi ve rapor akışı."""
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import customtkinter as ctk

from nova import store
from nova.pages.clean import CleanPage
from nova.pages.diagnostics import DiagnosticsPage
from nova.widgets import Item


class StorageUiTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.tmp = Path(tmp)
        self.enterContext(patch.object(store, "CONFIG_PATH", str(self.tmp / "settings.json")))
        self.enterContext(patch.object(store, "config", store.Config()))
        self.window = ctk.CTk()
        self.window.withdraw()
        self.addCleanup(self.close_window)
        self.errors = []
        self.window.report_callback_exception = lambda typ, val, tb: self.errors.append(val)
        self.window.jobs = MagicMock()
        self.window.jobs.start.return_value.stop = threading.Event()
        self.window.bg = lambda fn, done, fail=None: done(fn())
        self.window.session_log = []
        self.window.log = MagicMock()

    def close_window(self):
        for timer in self.window.tk.call("after", "info"):
            self.window.tk.call("after", "cancel", timer)
        self.window.destroy()

    def widgets(self, widget):
        for child in widget.winfo_children():
            yield child
            yield from self.widgets(child)

    def control(self, kind, title):
        self.window.update_idletasks()
        return next(w for w in self.widgets(self.page.dp) if isinstance(w, kind) and w.cget("text") == title)

    def page_for(self, cls):
        self.page = cls(self.window, self.window)
        self.page.pack(fill="both", expand=True)
        self.window.current = self.page.key
        return self.page

    def test_scan_twice_select_saved_pair_after_reopening(self):
        root = self.tmp / "drive"
        folder = root / "Foto"
        folder.mkdir(parents=True)
        file = folder / "image"
        file.write_bytes(b"x" * 32)
        page = self.page_for(CleanPage)
        page._disk_detail(str(root), page.dp, None)
        self.control(ctk.CTkButton, "Analiz et").invoke()
        file.write_bytes(b"x" * 64)
        self.control(ctk.CTkButton, "Yeniden analiz et").invoke()
        file.write_bytes(b"x" * 100)
        self.control(ctk.CTkButton, "Yeniden analiz et").invoke()
        self.window.after(30, self.window.quit)
        self.window.mainloop()
        page.destroy()
        with patch.object(store, "config", store.Config()):
            page = self.page_for(CleanPage)
            page.loaded = True
            page._loaded([Item("growth", "Klasör büyüme geçmişi", data={"kind": "growth"})])
            page.focus_item("growth")
            self.control(ctk.CTkButton, "Taramaları göster").invoke()
            menus = [w for w in self.widgets(page.dp) if isinstance(w, ctk.CTkOptionMenu)]
            self.assertEqual(len(menus), 2)
            menus[0].set(menus[0].cget("values")[0])
            menus[0].cget("command")(menus[0].get())
            self.control(ctk.CTkLabel, "+68 B   Foto")
        self.assertFalse(self.errors)

    def test_preview_with_missing_data_cancel_and_save(self):
        page = self.page_for(DiagnosticsPage)
        page.on_show()
        page.focus_item("report")
        with patch("nova.pages.diagnostics.util.ps_json", return_value=[]):
            self.control(ctk.CTkButton, "Raporu önizle").invoke()
        self.control(ctk.CTkLabel, "Henüz performans ölçümü kaydedilmedi.")
        self.control(ctk.CTkLabel, "Okunabilen kayıt yok")
        button = self.control(ctk.CTkButton, "Dosyaya kaydet…")
        path = self.tmp / "destek.html"
        with patch("nova.pages.diagnostics.filedialog.asksaveasfilename", side_effect=["", str(path)]):
            button.invoke()
            self.assertFalse(path.exists())
            button.invoke()
        self.assertIn("Henüz performans ölçümü kaydedilmedi.", path.read_text(encoding="utf-8"))
        self.assertNotIn(os.environ["USERNAME"] + "\\", path.read_text(encoding="utf-8"))
        self.assertFalse(self.errors)
