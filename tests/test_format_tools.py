"""Format hazırlığının seçim birleştirme, hata ve yeniden açılış davranışı."""
import json
from datetime import datetime
from unittest import TestCase
from unittest.mock import MagicMock, patch

from nova.pages import format_inspection as inspection
from nova.pages.format_plan import FormatPlanPage
from nova.pages.format_tools import CHECKLIST, ChecklistPage, checklist_done


class FormatToolTests(TestCase):
    def test_checklist_roundtrip_and_legacy_config(self):
        page = MagicMock()
        page.boxes = {key: MagicMock() for key, _, _ in CHECKLIST}
        for key, box in page.boxes.items():
            box.get.return_value = int(key in {"drivers", "saves"})
        with patch("nova.pages.format_tools.store.config") as config:
            ChecklistPage._save(page)
            setting, content = config.set.call_args.args
            self.assertEqual(setting, "format_checklist")
            self.assertEqual(checklist_done(json.loads(json.dumps(content))), {"drivers", "saves"})
        self.assertEqual(checklist_done(None), set())
        self.assertEqual(checklist_done({"unknown": True, "drivers": "true"}), set())

    def test_matches_catalog_without_matching_related_products(self):
        names = ["7-Zip 24.09 (x64)", "VLC media player", "Microsoft.WindowsTerminal",
                 "Mozilla Firefox (x64 tr)", "Microsoft Edge Update", "GitHub Desktop Extension", "Git"]
        self.assertEqual(inspection.match_packages(names), {
            "7zip.7zip", "VideoLAN.VLC", "Microsoft.WindowsTerminal", "Mozilla.Firefox", "Git.Git"})

    def test_scan_merges_existing_selection_and_can_precede_setup_page(self):
        page = MagicMock()
        page.staged_packages = {"Git.Git"}
        page.detected = {"Valve.Steam"}
        page.app.pages = {}
        FormatPlanPage._add_installed(page)
        self.assertEqual(page.staged_packages, {"Git.Git", "Valve.Steam"})
        setup = MagicMock(busy=False)
        page.app.pages["setup"] = setup
        FormatPlanPage._add_installed(page)
        setup._apply_selection.assert_called_once_with({"Valve.Steam"}, replace=False)

    def test_driver_query_failed_or_empty_are_distinct(self):
        with patch.object(inspection.util, "ps", return_value=(1, "Access denied")):
            with self.assertRaises(OSError):
                inspection.driver_issues()
        with patch.object(inspection.util, "ps", return_value=(0, "[]")):
            self.assertEqual(inspection.driver_issues(), [])

    def test_old_undone_and_failed_operations_are_excluded(self):
        boot = datetime(2026, 1, 2, 10).timestamp()
        recent = {"time": "2026-01-02 11:00:00", "tag": "maintenance:setup", "title": "Kurulum",
                  "detail": "Firefox: Yeniden başlatma gerekiyor"}
        rows = [recent, dict(recent, time="2026-01-01 22:00:00", detail="Old: Yeniden başlatma gerekiyor"),
                dict(recent, undone=True, detail="Undone: Yeniden başlatma gerekiyor"),
                dict(recent, detail="Steam: Başarısız (1)"), dict(recent, detail="Git: Kuruldu")]
        self.assertEqual(inspection.nova_restart(rows, boot), ["Firefox: Yeniden başlatma gerekiyor"])
        self.assertFalse(inspection.nova_restart(rows, boot + 7200))

    def test_queue_request_survives_interruption_but_expires_after_boot(self):
        queue = {"pending": ["Git.Git"], "restart_request": {"time": 1000, "package": "Valve.Steam",
                 "status": "Yeniden başlatma gerekiyor"}}
        with patch.object(inspection.store.config, "get", return_value=queue), \
             patch.object(inspection, "windows_restart", return_value=([], [])), \
             patch.object(inspection.store.history, "items", []), \
             patch.object(inspection.psutil, "boot_time", side_effect=[900, 1100]):
            self.assertEqual(inspection.restart_report()[2:], (["Steam: Yeniden başlatma gerekiyor"], ["Git"]))
            self.assertEqual(inspection.restart_report()[2:], ([], ["Git"]))

