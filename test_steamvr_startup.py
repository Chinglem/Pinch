"""Regression coverage for automatic registration and SteamVR-owned preferences."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from steamvr_startup import APP_KEY, LAUNCH_ARG, enable_startup, register_startup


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

    def test_explicit_confirmation_enables_startup(self):
        self.assertTrue(register_startup(self.executable, self.manifest))
        self.assertTrue(enable_startup())
        self.apps.setApplicationAutoLaunch.assert_called_once_with(APP_KEY, True)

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
        self.apps.setApplicationAutoLaunch.side_effect = RuntimeError('Unavailable')
        with self.assertLogs('steamvr_startup', 'WARNING'):
            self.assertFalse(enable_startup())
        self.assertTrue(self.manifest.is_file())
        self.apps.removeApplicationManifest.assert_not_called()
        self.apps.isApplicationInstalled.return_value = True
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
        self.runtime.initInternal2.assert_not_called()
        self.assertFalse(self.manifest.exists())


if __name__ == '__main__':
    unittest.main()
