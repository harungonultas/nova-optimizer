"""Exercise the desktop UI with isolated settings and no system modifications."""
import os
import sys
import tempfile
import time
import unittest
from contextlib import ExitStack
from unittest.mock import patch


@unittest.skipUnless(sys.platform == "win32", "Windows desktop required")
class LiveWindowsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.context = ExitStack()
        cls.addClassCleanup(cls.context.close)
        directory = cls.context.enter_context(tempfile.TemporaryDirectory())
        cls.context.enter_context(patch.dict(os.environ, APPDATA=directory))

        import customtkinter as ctk
        from nova import store
        from nova.app import App
        from nova.pages.dashboard import DashboardPage

        # Redirect paths even if another test already imported the store.
        for key in ("CONFIG_PATH", "HISTORY_PATH", "STATE_PATH", "LOG_PATH"):
            path = os.path.join(directory, os.path.basename(getattr(store, key)))
            cls.context.enter_context(patch.object(store, key, path))
        cls.context.enter_context(patch.object(store, "config", store.Config()))
        cls.context.enter_context(patch.object(store, "history", store.History()))
        # Suppress background network calls, tray integration, and unrelated scans.
        for name in ("_start_tray", "_auto_update_check", "_prefetch"):
            cls.context.enter_context(patch.object(App, name, autospec=True))
        cls.context.enter_context(patch.object(DashboardPage, "_collect_suggestions", return_value=[]))
        cls.context.enter_context(patch("nova.pages.setup.winget_ok", return_value=True))
        ctk.set_widget_scaling(1.5)
        cls.context.callback(ctk.set_widget_scaling, 1.0)
        cls.app = App()
        def close_window():
            for timer in cls.app.tk.call("after", "info"):
                cls.app.tk.call("after", "cancel", timer)
            cls.app.quit_app()

        cls.context.callback(close_window)
        cls.app.geometry("980x520+0+0")
        cls.errors = []
        cls.app.report_callback_exception = lambda typ, value, tb: cls.errors.append(str(value))
        cls.app.update()

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def wait_for(self, condition, timeout=12):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.app.update()
            if condition():
                return
            time.sleep(0.025)
        self.fail("Timed out while waiting for the UI")

    def test_office_only_setup_without_winget(self):
        from nova import office, store
        self.app.show("setup")
        page = self.app.pages["setup"]
        self.wait_for(lambda: page.available)
        page.category.set("Microsoft Office")
        page.query.set("")
        self.assertEqual({row[2] for row in page.visible}, set(office.APPS))
        page._winget_status(False)
        page._apply_selection({"Office.Word", "Office.PowerPoint"})
        page.office_product.set("Office Ev 2024")
        self.assertTrue(page.office_row.winfo_manager())
        self.assertEqual(page.install_button.cget("state"), "normal")
        with patch("nova.pages.setup.confirm", return_value=True), patch.object(office, "install", return_value=(0, "")) as install:
            page.install_button.invoke()
            self.wait_for(lambda: not page.busy)
            self.assertEqual(install.call_args.args[:2], (["Office.Word", "Office.PowerPoint"], "Home2024Retail"))
            self.assertEqual(store.config.get("setup_queue")["pending"], [])
        page.category.set("Tüm kategoriler")
        page._apply_selection(set())

    def test_task_menu_navigation_and_back(self):
        app = self.app
        app.show("maintenance")
        hub = app.pages["maintenance"]
        for group, key in (("Format ve kurulum", ("format-checklist", None)),
                           ("Sorun giderme", ("undo-settings", None))):
            app.show("maintenance", group)
            app.update()
            hub.tool_buttons[key].invoke()
            self.assertEqual(app.current, key[0])
            app.go_back()
            self.assertEqual((app.current, hub.group), ("maintenance", group))

    def test_narrow_list_and_details(self):
        self.app.show("history")
        page = self.app.pages["history"]
        self.wait_for(lambda: page.compact and not page._loading)
        self.assertTrue(page.dp.winfo_ismapped())
        page.pane_switch.invoke()
        self.app.update()
        self.assertTrue(page.lp.winfo_ismapped())
        self.assertFalse(page.dp.winfo_ismapped())
        page.pane_switch.invoke()
        self.app.update()
        self.assertTrue(page.dp.winfo_ismapped())

    def test_setup_search_and_back(self):
        app = self.app
        app.show("dash")
        app.show("setup")
        setup = app.pages["setup"]
        self.wait_for(lambda: setup.available)
        setup.query.set("7-Zip")
        app.update()
        self.assertTrue(setup.visible)
        self.assertTrue(all("7-zip" in " ".join(row).lower() for row in setup.visible))
        self.assertTrue(app.back_button.winfo_ismapped())
        app.back_button.invoke()
        self.assertEqual(app.current, "dash")

    def test_live_measurement_completes(self):
        self.app.show("performance")
        page = self.app.pages["performance"]
        page._measure(3)
        self.wait_for(lambda: not page.busy)
        self.assertFalse(page.error)
        self.assertEqual(page.current.duration, 3)
        self.assertGreater(page.current.available, 0)
        self.assertLessEqual(page.current.disk_free, page.current.disk_total)
        self.assertTrue(0 <= page.current.cpu <= 100)

    def test_compact_dashboard_cards_fit_window_and_scroll(self):
        self.app.show("dash")
        self.app.update()
        page = self.app.pages["dash"]
        labels = [value for value, _, _ in page.metrics]
        self.assertEqual(len({label.master.master.grid_info()["row"] for label in labels}), 3)
        edge = self.app.winfo_rootx() + self.app.winfo_width()
        self.assertTrue(all(label.winfo_rootx() + label.winfo_width() <= edge for label in labels))
        scroll = labels[0].master.master.master.master
        canvas = scroll._parent_canvas
        canvas.yview_moveto(1)
        self.app.update()
        self.assertGreater(canvas.yview()[0], 0)
        canvas.yview_moveto(0)

    def test_live_chart_retains_elapsed_time_and_gaps(self):
        self.app.show("dash")
        page = self.app.pages["dash"]
        samples = [(970.0, 25, 40, 1), (972.0, 26, 41, 2),
                   (998.0, 55, 42, 1), (1000.0, 50, 43, 2)]
        with patch.object(page, "samples", samples), patch("nova.pages.dashboard.time.monotonic", return_value=1000):
            page._change_range("Son 1 dakika")
            chart = page.metrics[0][2]
            lines = [chart.coords(shape) for shape in chart.find_all()
                     if chart.type(shape) == "line" and chart.itemcget(shape, "width") == "2.0"]
        self.assertEqual(len(lines), 2)
        self.assertGreater(lines[0][0], chart.winfo_width() * .45)
        self.assertGreater(lines[1][0] - lines[0][-2], chart.winfo_width() * .35)

    def test_process_sort_uses_selected_resource(self):
        self.app.show("dash")
        page = self.app.pages["dash"]
        before = {1: ("CPU app", 1, 1000), 2: ("RAM app", 1, 999000)}
        after = {1: ("CPU app", 3, 1000), 2: ("RAM app", 1, 999000)}
        with patch.object(page, "process_pair", (before, after, 2), create=True):
            for order, expected in (("CPU", "CPU app"), ("Bellek", "RAM app")):
                page.order.set(order)
                page._render_processes()
                self.assertEqual(page.process_labels[0][0].cget("text"), expected)
                self.assertEqual(len(page.process_labels[0]), 3)

    def test_queue_resumes_only_failed_package_after_reload(self):
        from nova import store
        from nova.pages.setup import CATALOG

        self.app.show("setup")
        page = self.app.pages["setup"]
        self.wait_for(lambda: page.available)
        first, second = [entry[2] for entry in CATALOG[:2]]
        page._apply_selection({first, second})
        with patch("nova.pages.setup.confirm", return_value=True), patch("nova.pages.setup.util.run",
                side_effect=[(0, ""), (1, "temporary"), (0, "")]) as run:
            page.install_button.invoke()
            self.wait_for(lambda: not page.busy and page.available)
            reloaded = store.Config()
            self.assertEqual(reloaded.get("setup_queue")["pending"], [second])
            self.assertEqual(reloaded.get("setup_queue")["done"], [first])
            with patch.object(store, "config", reloaded):
                page.resume_button.invoke()
                self.wait_for(lambda: not page.busy and page.available)
                self.assertEqual(store.Config().get("setup_queue")["pending"], [])
            ids = [command.args[0][command.args[0].index("--id") + 1] for command in run.call_args_list]
            self.assertEqual(ids, [first, second, second])

    def test_cleanup_reports_test_files(self):
        from pathlib import Path
        from nova import store
        from nova.pages.clean import CleanPage
        from nova.widgets import Item

        with tempfile.TemporaryDirectory() as folder, patch.object(CleanPage, "load", return_value=[]):
            test_file = Path(folder, "created-for-this-test.bin")
            test_file.write_bytes(b"x" * 4096)
            target = {"id": "fixture", "title": "Test dosyası", "paths": lambda: [folder]}
            self.app.show("clean")
            page = self.app.pages["clean"]
            self.wait_for(lambda: not page._loading)
            page.items = [Item("fixture", "Test dosyası", data={"size": 4096, "n": 1, "t": target})]
            page._run_clean([target])
            self.wait_for(lambda: not page._cleaning and not page._loading)
            self.assertFalse(test_file.exists())
            result = dict(store.Config().get("last_clean_result"))
            self.assertEqual(result["Tarama tahmini"], result["Silinen dosyaların boyutu"])
            self.assertEqual(result["Atlanan"], "0")
            self.assertEqual(result["Durum"], "Bitti")

    def test_game_recording_survives_navigation(self):
        from nova import store

        self.app.show("game")
        page = self.app.pages["game"]
        page._record()
        self.wait_for(lambda: "başlatılıyor" not in page.record_hint)
        page.record_mark.set()
        self.app.show("dash")
        self.app.after(2300, page.record_stop.set)
        self.wait_for(lambda: page.record_stop is None)
        report = store.Config().get("last_game_session")
        self.assertEqual(len(report["marks"]), 1)
        self.assertGreaterEqual(len(report["samples"]), 2)
        self.assertGreater(report["samples"][-1][2], 0)

    def test_baseline_survives_new_page_and_config(self):
        from nova import store
        from nova.pages.performance import PerformancePage, Snapshot

        first = Snapshot(10, 45, 4096, 10000, 6000, (), (), captured="2026-12-01 10:00")
        second = Snapshot(15, 50, 4000, 10000, 5900, (), (), captured="2026-12-01 10:05")
        original = PerformancePage(self.app.host, self.app)
        self.addCleanup(original.destroy)
        original._measured(first)
        with patch.object(store, "config", store.Config()):
            reopened = PerformancePage(self.app.host, self.app)
            self.addCleanup(reopened.destroy)
            reopened._measured(second)
            self.assertEqual(reopened.baselines[3].captured, first.captured)
            reopened._reset_baseline()
            self.assertEqual(store.Config().get("baseline_3")["captured"], second.captured)
