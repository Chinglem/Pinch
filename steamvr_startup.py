"""Register the portable Pinch executable with SteamVR on launch."""

import json
import logging
from pathlib import Path

APP_KEY = 'io.github.chinglem.pinch'
LAUNCH_ARG = '--steamvr-launch'
LOGGER = logging.getLogger(__name__)


def manifest_for(executable):
    return {'source': 'Pinch', 'applications': [{
        'app_key': APP_KEY,
        'launch_type': 'binary',
        'binary_path_windows': str(executable),
        'arguments': LAUNCH_ARG,
        'is_dashboard_overlay': True,
        'strings': {'en_us': {'name': 'Pinch'}, 'zh_cn': {'name': 'Pinch'}},
    }]}


def register_startup(executable: Path, manifest_path: Path) -> None:
    try:
        import openvr
    except (ImportError, OSError) as exc:
        LOGGER.warning('Could not load OpenVR: %s', exc)
        return

    try:
        if not openvr.isRuntimeInstalled():
            return
        # Utility clients can register an application before the SteamVR dashboard starts.
        openvr.initInternal2(openvr.VRApplication_Utility, None)
        try:
            apps = openvr.VRApplications()
            installed = apps.isApplicationInstalled(APP_KEY)
            manifest_path = manifest_path.resolve()
            manifest = json.dumps(manifest_for(executable.resolve()), indent=2) + '\n'
            try:
                previous_manifest = manifest_path.read_text(encoding='utf-8')
            except FileNotFoundError:
                previous_manifest = None
            if installed and previous_manifest == manifest:
                return
            # SteamVR can drop a moved app from its list before Pinch refreshes the manifest.
            first_registration = not installed and previous_manifest is None
            if previous_manifest != manifest:
                manifest_path.parent.mkdir(parents=True, exist_ok=True)
                pending_path = manifest_path.with_suffix('.tmp')
                pending_path.write_text(manifest, encoding='utf-8')
                pending_path.replace(manifest_path)
            try:
                apps.addApplicationManifest(str(manifest_path))
                if first_registration:
                    apps.setApplicationAutoLaunch(APP_KEY, True)
            except openvr.OpenVRError:
                if first_registration:
                    try:
                        if apps.isApplicationInstalled(APP_KEY):
                            apps.removeApplicationManifest(str(manifest_path))
                    finally:
                        manifest_path.unlink(missing_ok=True)
                raise
        finally:
            openvr.shutdown()
    except (OSError, openvr.OpenVRError) as exc:
        LOGGER.warning('Could not register Pinch with SteamVR: %s', str(exc) or type(exc).__name__)
