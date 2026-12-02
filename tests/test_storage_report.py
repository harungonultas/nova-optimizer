"""Yerel tarama geçmişi ve raporun alan sınırları."""
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from nova import diskhistory, store, support_report
from nova.pages.clean import CleanPage, dir_size
from nova.pages.diagnostics import DiagnosticsPage


class DiskHistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.enterContext(patch.object(store, "CONFIG_PATH", str(self.folder / "config.json")))
        self.enterContext(patch.object(store, "config", store.Config()))

    def test_scan_twice_and_reopen(self):
        root = self.folder / "disk"
        sub = root / "resimler"
        sub.mkdir(parents=True)
        picture = sub / "photo.bin"
        page = MagicMock()
        page.app.jobs.start.return_value.stop = threading.Event()
        page.app.bg.side_effect = lambda work, done, fail: done(work())
        picture.write_bytes(b"x" * 10)
        CleanPage._analyze(page, str(root))
        picture.write_bytes(b"x" * 100)
        (root / "file.bin").write_bytes(b"private")
        CleanPage._analyze(page, str(root))
        with patch.object(store, "config", store.Config()):
            a, b = diskhistory.scans_for(root)
        self.assertEqual(diskhistory.changes(a, b), [("resimler", 90)])
        self.assertNotIn("file.bin", str(b))
        page.app.jobs.start.return_value.stop.set()
        CleanPage._analyze(page, str(root))
        with self.assertRaises(ValueError):
            diskhistory.changes(b, diskhistory.scans_for(root)[-1])

    def test_bounded_records_and_uncertain_changes(self):
        with patch.object(diskhistory, "MAX_SCANS", 2), patch.object(diskhistory, "MAX_FOLDERS", 1):
            a = diskhistory.record(self.folder, [("a", 10, True), ("b", 9, True)], False, 0)
            b = diskhistory.record(self.folder, [("b", 20, True)], False, 0)
            self.assertEqual(diskhistory.changes(a, b), [])
            c = diskhistory.record(self.folder, [], False, 1)
            self.assertEqual(diskhistory.scans_for(self.folder), [b, c])
            with self.assertRaises(ValueError):
                diskhistory.changes(b, c)
        errors = []
        self.assertEqual(dir_size(self.folder / "missing", on_error=lambda: errors.append(1)), (0, 0))
        self.assertEqual(errors, [1])


class ReportTests(unittest.TestCase):
    def test_report_shows_exact_exportable_rows_before_saving(self):
        page = MagicMock()
        page.alive.return_value = True
        page.app.session_log = [("12:00", "bad", "secret-session-message")]
        page.app.bg.side_effect = lambda work, done, fail: done(work())
        saved = support_report.measurement_summary(SimpleNamespace(cpu=10, memory=45, duration=3,
                      peak_cpu=12, disk_mbps=None, captured="01.12.2026 12:00", top_cpu=["secret-process"]))
        with patch.object(store.config, "get", return_value=saved), patch("nova.pages.diagnostics.util.ps_json",
                 side_effect=[[{"Id": 1000, "P0": "secret-command"}], [{"Code": 22, "InstanceId": "secret-id"}], []]):
            DiagnosticsPage.make_report(page)
        sections = [(h.args[0], kv.args[0]) for h, kv in zip(page.dp.h2.call_args_list, page.dp.kv.call_args_list)]
        self.assertTrue(any(("Ortalama işlemci", "10%") in rows for _, rows in sections))
        self.assertTrue(any(("Hata", "1") in rows for _, rows in sections))
        self.assertTrue(any(("Hata kodu 22", "1 cihaz") in rows for _, rows in sections))
        self.assertFalse(page._save_report.called)
        page.dp.buttons.call_args.args[0][0][1]()
        data = page._save_report.call_args.args[0]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rapor.html"
            support_report.save_html(path, data)
            doc = path.read_text(encoding="utf-8")
        self.assertEqual(doc, support_report.render_html(sections))
        self.assertNotIn("secret-", doc)
        self.assertIn("&lt;b&gt;", support_report.render_html([("Test", [("x", "<b>")])]))
