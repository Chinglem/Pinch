"""Register the portable Pinch executable with SteamVR on launch."""

from contextlib import contextmanager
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


def write_manifest(path: Path, manifest: str) -> None:
    pending_path = path.with_suffix('.tmp')
    pending_path.write_text(manifest, encoding='utf-8')
    pending_path.replace(path)


@contextmanager
def steamvr_applications():
    import openvr

    try:
        if not openvr.isRuntimeInstalled():
            yield None
            return
        # Utility clients can register an application before the SteamVR dashboard starts.
        openvr.initInternal2(openvr.VRApplication_Utility, None)
        try:
            yield openvr.VRApplications()
        finally:
            openvr.shutdown()
    except openvr.OpenVRError as exc:
        raise RuntimeError(str(exc) or type(exc).__name__) from exc


def register_startup(executable: Path, manifest_path: Path) -> bool:
    """Register or refresh the executable. Return whether to offer auto-launch."""
    try:
        with steamvr_applications() as apps:
            if apps is None:
                return False
            installed = apps.isApplicationInstalled(APP_KEY)
            manifest_path = manifest_path.resolve()
            manifest = json.dumps(manifest_for(executable.resolve()), indent=2) + '\n'
            try:
                previous_manifest = manifest_path.read_text(encoding='utf-8')
            except FileNotFoundError:
                previous_manifest = None
            if installed and previous_manifest == manifest:
                return False
            # SteamVR can drop a moved app from its list before Pinch refreshes the manifest.
            first_registration = not installed and previous_manifest is None
            if previous_manifest != manifest:
                manifest_path.parent.mkdir(parents=True, exist_ok=True)
                write_manifest(manifest_path, manifest)
            try:
                apps.addApplicationManifest(str(manifest_path))
            except Exception:
                if previous_manifest is None:
                    try:
                        if first_registration and apps.isApplicationInstalled(APP_KEY):
                            apps.removeApplicationManifest(str(manifest_path))
                    finally:
                        manifest_path.unlink(missing_ok=True)
                elif previous_manifest != manifest:
                    # A matching path would skip the retry if SteamVR still lists the old app.
                    write_manifest(manifest_path, previous_manifest)
                raise
        return first_registration
    except (ImportError, OSError, RuntimeError) as exc:
        LOGGER.warning('Could not register Pinch with SteamVR: %s', str(exc) or type(exc).__name__)
        return False


def startup_preference(enabled: bool | None = None) -> bool | None:
    """Read SteamVR's preference, optionally setting it first."""
    try:
        with steamvr_applications() as apps:
            if apps is None or not apps.isApplicationInstalled(APP_KEY):
                return None
            if enabled is not None:
                apps.setApplicationAutoLaunch(APP_KEY, enabled)
            return bool(apps.getApplicationAutoLaunch(APP_KEY))
    except (ImportError, OSError, RuntimeError) as exc:
        log = LOGGER.debug if enabled is None else LOGGER.warning
        log('Could not access the SteamVR startup preference: %s', str(exc) or type(exc).__name__)
        return None
