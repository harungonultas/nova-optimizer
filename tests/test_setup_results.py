"""The installer is exercised with a simulated WinGet process boundary."""
import os
import tempfile
import unittest
from unittest.mock import Mock, patch


class SetupResultsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, APPDATA=folder):
            from nova.pages.setup import install_packages
        cls.install = staticmethod(install_packages)

    def test_interruption_checkpoints_completed_packages_only(self):
        run = Mock(return_value=(0, ""))
        checkpoint = Mock()
        results = self.install(
            [("One", "Example.One"), ("Two", "Example.Two")], run, Mock(),
            cancelled=Mock(side_effect=[False, True]), checkpoint=checkpoint,
        )
        self.assertEqual(run.call_count, 1)
        self.assertTrue(any("Kuruldu" in status for _, status in results))
        self.assertIn(("Example.One", True, "Kuruldu"), [call.args for call in checkpoint.call_args_list])
        self.assertFalse(any(call.args[0] == "Example.Two" for call in checkpoint.call_args_list))

    def test_failed_package_remains_resumable(self):
        checkpoint = Mock()
        self.install([("One", "Example.One")], Mock(return_value=(1, "install failed")), Mock(),
                     checkpoint=checkpoint)
        self.assertEqual(checkpoint.call_args.args[:2], ("Example.One", False))

    def test_success_requiring_restart_is_recorded_as_completed(self):
        checkpoint = Mock()
        self.install([("One", "Example.One")], Mock(return_value=(3010, "")), Mock(),
                     checkpoint=checkpoint)
        self.assertEqual(checkpoint.call_args.args[:2], ("Example.One", True))
