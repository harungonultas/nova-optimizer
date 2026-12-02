"""Game lifecycle and report tests using simulated processes and Windows actions."""
import os
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from nova import session


class GameTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        with patch.dict(os.environ, APPDATA=folder):
            from nova import game
        self.game = game
        self.store = self.enterContext(patch.object(game, "store"))
        self.actions = self.enterContext(patch.object(game, "actions"))
        self.util = self.enterContext(patch.object(game, "util"))
        self.util.spawn.side_effect = lambda work: work()
        self.util.jsonable.side_effect = self.util.unjson.side_effect = lambda v: v
        self.state = {}
        self.store.load_state.side_effect = lambda: self.state.copy()
        self.store.save_state.side_effect = self._save
        self.config = {"auto_game_paths": [r"C:\Games\one.exe", r"D:\Games\two.exe"]}
        self.store.config.get.side_effect = self.config.get
        self.processes = self.enterContext(patch.object(game.psutil, "process_iter"))
        self.processes.return_value = []
        self.mode = game.GameMode(Mock())
        self.actions.service_status.return_value = "stopped"
        self.actions.find_ultimate.return_value = {"guid": "target"}
        self.actions.active_plan.side_effect = lambda: self.plan
        self.plan = "prior"
        self.actions.set_plan.side_effect = self._set_plan
        self.util.reg_get.return_value = (True, 1, 4)

    def _save(self, value):
        self.state = value

    def _set_plan(self, value):
        self.plan = value
        return True, ""

    def tick(self, *paths):
        self.processes.return_value = [SimpleNamespace(info={"exe": p}) for p in paths]
        self.mode._update_running(self.game.game_running(self.game.selected_games()))

    def test_exact_paths_overlapping_games_and_restore(self):
        self.tick(r"D:\Other\one.exe", None)
        self.assertFalse(self.mode.active)
        self.tick(r"C:\GAMES\ONE.EXE")
        self.assertTrue(self.mode.automatic)
        self.assertEqual(self.plan, "target")
        self.tick(*self.config["auto_game_paths"])
        self.tick(self.config["auto_game_paths"][1])
        self.assertEqual(self.actions.set_plan.call_count, 1)
        self.tick()
        self.assertFalse(self.mode.active)
        self.assertEqual(self.plan, "prior")
        self.util.reg_set.assert_called_with(*self.game.DVR, 4, 1)
        self.assertNotIn("game", self.state)

    def test_manual_activation_preserved_and_manual_off_respected(self):
        self.mode.activate()
        game = self.config["auto_game_paths"][0]
        self.tick(game)
        self.tick()
        self.assertTrue(self.mode.active)
        self.mode.deactivate(blocking=True)
        self.tick(game)
        self.assertTrue(self.mode.automatic)
        self.mode.deactivate(blocking=True)
        self.tick(game)
        self.assertFalse(self.mode.active)
        self.tick()
        self.tick(game)
        self.assertTrue(self.mode.active)
        self.mode.shutdown()
        self.mode.activate()
        self.assertFalse(self.mode.active)

    def test_disabled_does_not_scan(self):
        self.config.clear()
        self.tick(r"C:\Games\one.exe")
        self.processes.assert_not_called()
        self.assertFalse(self.mode.active)

    def test_restore_failure_retains_only_unrestored_steps(self):
        self.mode.activate()
        self.actions.set_plan.side_effect = None
        self.actions.set_plan.return_value = False, ""
        self.mode.deactivate(blocking=True)
        self.assertEqual(self.state["game"], {"plan": {"prev": "prior"}})
        self.actions.set_plan.side_effect = self._set_plan
        self.mode.shutdown()
        self.assertEqual(self.plan, "prior")
        self.assertFalse(self.state)


class ReportTests(unittest.TestCase):
    def test_gpu_aggregates_engine_load_and_adapter_memory(self):
        engines = [("pid_1_luid_A_eng_0", 53), ("pid_2_luid_A_eng_0", 32), ("pid_1_luid_B_eng_0", 21)]
        self.assertEqual(session.gpu_metrics(engines, [("A", 1048576), ("B", 2097152)]), (85, 3))
        self.assertEqual(session.gpu_metrics([], []), (None, None))
        self.assertEqual(session.gpu_metrics([], [("A", 0)]), (None, 0))

    def test_optional_metrics_and_legacy_samples(self):
        stop, mark = threading.Event(), threading.Event()
        stop.set()
        with (patch.object(session.ctypes, "windll") as dll,
              patch.object(session, "psutil") as ps,
              patch.object(session, "GpuCounters") as counters):
            dll.user32.PeekMessageW.return_value = 0
            ps.virtual_memory.return_value.percent = 28
            ps.cpu_percent.return_value = 14
            ps.disk_io_counters.return_value = None
            report = session.record(stop, mark, Mock())
            row = report["samples"][0]
            self.assertEqual(len(row), 4)
            self.assertEqual(session.gpu_fields(row), (None, None))
            counters.assert_not_called()
            counters.return_value.sample.return_value = 79, 417
            row = session.record(stop, mark, Mock(), include_gpu=True)["samples"][0]
            self.assertEqual(session.gpu_fields(row), (79, 417))
            counters.return_value.close.assert_called_once()
            counters.side_effect = OSError()
            row = session.record(stop, mark, Mock(), include_gpu=True)["samples"][0]
            self.assertEqual(session.gpu_fields(row), (None, None))
