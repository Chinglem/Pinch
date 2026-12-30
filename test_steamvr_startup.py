"""Regression coverage for automatic registration and SteamVR-owned preferences."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from steamvr_startup import APP_KEY, LAUNCH_ARG, register_startup, startup_preference


class SteamVRStartupTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.executable = root / 'Pinch portable' / 'Pinch.exe'
        self.manifest = root / 'profile' / 'pinch.vrmanifest'
        self.runtime = Mock(VRApplication_Utility=4, OpenVRError=RuntimeError)
        self.runtime.isRuntimeInstalled.return_value = True
        self.apps = self.runtime.VRApplications.return_value
        self.apps.isApplicationInstalled.return_value = False
        self.enterContext(patch.dict(sys.modules, openvr=self.runtime))

    def test_first_launch_registers_and_offers_startup_without_enabling_it(self):
        self.assertTrue(register_startup(self.executable, self.manifest))
        self.runtime.initInternal2.assert_called_once_with(self.runtime.VRApplication_Utility, None)
        app = json.loads(self.manifest.read_text(encoding='utf-8'))['applications'][0]
        self.assertEqual(app['binary_path_windows'], str(self.executable.resolve()))
        self.assertEqual(app['arguments'], LAUNCH_ARG)
        self.apps.addApplicationManifest.assert_called_once_with(str(self.manifest.resolve()))
        self.apps.setApplicationAutoLaunch.assert_not_called()
        self.runtime.shutdown.assert_called_once()
        self.apps.isApplicationInstalled.return_value = True
        self.assertFalse(register_startup(self.executable, self.manifest))
        self.apps.setApplicationAutoLaunch.assert_not_called()

    def test_writes_either_preference_and_reads_steamvr_back(self):
        self.apps.isApplicationInstalled.return_value = True
        for preference in (True, False):
            with self.subTest(preference=preference):
                self.apps.reset_mock()
                self.apps.getApplicationAutoLaunch.return_value = preference
                self.assertIs(startup_preference(preference), preference)
                self.apps.setApplicationAutoLaunch.assert_called_once_with(APP_KEY, preference)
                self.apps.getApplicationAutoLaunch.assert_called_once_with(APP_KEY)

    def test_reads_external_changes_without_writing_them_back(self):
        self.apps.isApplicationInstalled.return_value = True
        self.apps.getApplicationAutoLaunch.side_effect = [False, True, False]
        self.assertIs(startup_preference(), False)
        self.assertIs(startup_preference(), True)
        self.assertIs(startup_preference(), False)
        self.apps.setApplicationAutoLaunch.assert_not_called()

    def test_unregistered_application_has_no_preference(self):
        self.assertIsNone(startup_preference())
        self.assertIsNone(startup_preference(True))
        self.apps.setApplicationAutoLaunch.assert_not_called()

    def test_existing_steamvr_registration_without_local_manifest_skips_offer(self):
        self.apps.isApplicationInstalled.return_value = True
        self.assertFalse(register_startup(self.executable, self.manifest))
        self.assertTrue(self.manifest.is_file())
        self.apps.setApplicationAutoLaunch.assert_not_called()

    def test_subsequent_launch_and_move_leave_steamvr_preference_alone(self):
        self.assertTrue(register_startup(self.executable, self.manifest))
        self.apps.reset_mock()
        self.apps.isApplicationInstalled.return_value = True
        self.assertFalse(register_startup(self.executable, self.manifest))
        self.apps.addApplicationManifest.assert_not_called()

        moved = self.executable.parent.with_name('New portable folder') / self.executable.name
        self.assertFalse(register_startup(moved, self.manifest))
        app = json.loads(self.manifest.read_text(encoding='utf-8'))['applications'][0]
        self.assertEqual(app['binary_path_windows'], str(moved.resolve()))
        self.apps.addApplicationManifest.assert_called_once_with(str(self.manifest.resolve()))
        self.apps.setApplicationAutoLaunch.assert_not_called()

    def test_failed_first_registration_rolls_back_for_retry(self):
        self.apps.isApplicationInstalled.side_effect = [False, True, False]
        self.apps.addApplicationManifest.side_effect = [RuntimeError('Unavailable'), None]
        with self.assertLogs('steamvr_startup', 'WARNING'):
            self.assertFalse(register_startup(self.executable, self.manifest))
        self.apps.removeApplicationManifest.assert_called_once_with(str(self.manifest.resolve()))
        self.assertFalse(self.manifest.exists())
        self.runtime.shutdown.assert_called_once()

        self.assertTrue(register_startup(self.executable, self.manifest))
        self.assertEqual(self.apps.addApplicationManifest.call_count, 2)
        self.apps.setApplicationAutoLaunch.assert_not_called()

    def test_failed_enable_keeps_registration_for_steamvr_settings(self):
        self.assertTrue(register_startup(self.executable, self.manifest))
        self.apps.isApplicationInstalled.return_value = True
        self.apps.setApplicationAutoLaunch.side_effect = RuntimeError('Unavailable')
        with self.assertLogs('steamvr_startup', 'WARNING'):
            self.assertIsNone(startup_preference(True))
        self.assertTrue(self.manifest.is_file())
        self.apps.removeApplicationManifest.assert_not_called()
        self.assertFalse(register_startup(self.executable, self.manifest))

    def test_moved_application_can_be_missing_from_steamvr_on_launch(self):
        register_startup(self.executable, self.manifest)
        self.apps.reset_mock()

        moved = self.executable.parent.with_name('New portable folder') / self.executable.name
        self.assertFalse(register_startup(moved, self.manifest))
        self.apps.addApplicationManifest.assert_called_once_with(str(self.manifest.resolve()))
        self.apps.setApplicationAutoLaunch.assert_not_called()

    def test_failed_move_retries_even_if_steamvr_still_lists_pinch(self):
        register_startup(self.executable, self.manifest)
        original = self.manifest.read_bytes()
        self.apps.reset_mock()
        self.apps.isApplicationInstalled.return_value = True
        self.apps.addApplicationManifest.side_effect = [RuntimeError('Unavailable'), None]
        moved = self.executable.parent.with_name('New portable folder') / self.executable.name

        with self.assertLogs('steamvr_startup', 'WARNING'):
            register_startup(moved, self.manifest)
        self.assertEqual(self.manifest.read_bytes(), original)
        register_startup(moved, self.manifest)
        self.assertEqual(self.apps.addApplicationManifest.call_count, 2)
        app = json.loads(self.manifest.read_text(encoding='utf-8'))['applications'][0]
        self.assertEqual(app['binary_path_windows'], str(moved.resolve()))
        self.apps.setApplicationAutoLaunch.assert_not_called()
        self.apps.removeApplicationManifest.assert_not_called()

    def test_missing_runtime_leaves_no_registration_files(self):
        self.runtime.isRuntimeInstalled.return_value = False
        self.assertFalse(register_startup(self.executable, self.manifest))
        self.assertIsNone(startup_preference())
        self.runtime.initInternal2.assert_not_called()
        self.assertFalse(self.manifest.exists())


class SteamVRSettingsTest(unittest.TestCase):
    def test_refresh_keeps_keyboard_focus_and_applies_a_click_after_the_read(self):
        with patch.dict('os.environ', QT_QPA_PLATFORM='offscreen'):
            from PySide6.QtCore import Qt
            from PySide6.QtTest import QTest
            from PySide6.QtWidgets import QApplication
            import pinch_pico as pinch

            app = QApplication.instance() or QApplication([])
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))

        class TestWindow(pinch.PinchPico):
            settings_dir = directory
            profile = directory / 'space-pro.json'

        self.enterContext(patch.object(sys, 'frozen', True, create=True))
        pool = self.enterContext(patch.object(pinch, 'QThreadPool')).return_value
        preference = self.enterContext(patch.object(pinch, 'startup_preference', side_effect=[False, False, True]))
        relay = SimpleNamespace(module_version='1.0.1', groups=(), frames=[], configure_groups=lambda groups: None)
        window = TestWindow(relay)
        pool.setMaxThreadCount.assert_called_once_with(1)
        self.addCleanup(window.close)
        window.timer.stop()
        window.steamvr_refresh.stop()
        window.show()
        window.page(4)
        pool.start.call_args.args[0]()
        app.processEvents()

        toggle = window.steamvr_toggle
        self.assertFalse(toggle.isChecked())
        toggle.setFocus()
        app.processEvents()
        window.refresh_steamvr_preference()
        self.assertTrue(toggle.hasFocus())
        self.assertTrue(toggle.isEnabled())

        read = pool.start.call_args.args[0]
        QTest.keyClick(toggle, Qt.Key.Key_Space)
        self.assertEqual(pool.start.call_count, 3)
        write = pool.start.call_args.args[0]
        read()
        app.processEvents()
        self.assertTrue(toggle.isChecked())
        write()
        app.processEvents()
        self.assertTrue(toggle.isChecked())
        self.assertTrue(toggle.isEnabled())
        self.assertEqual(preference.call_args_list, [call(None), call(None), call(True)])


if __name__ == '__main__':
    unittest.main()
