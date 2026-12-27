"""Replace the portable files after the running Pinch process exits."""

import ctypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from time import monotonic, sleep

HELPER_NAME = 'PinchUpdater.exe'
STAGE_PREFIX = '.pinch-update-'
STAGE_NAME = re.compile(re.escape(STAGE_PREFIX) + r'[a-z0-9_]+')
UPDATE_STAGE_ARG = '--pinch-update-stage='
APP_MUTEX = 'PicoSoloAppV1'
PORTABLE_FILES = ('Pinch.exe', '_internal')


def spawn(executable, *args):
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1')
    return subprocess.Popen([executable, *args], cwd=executable.parent, env=env)


def mark_update_ready(install_dir, stage_name):
    if not STAGE_NAME.fullmatch(stage_name):
        return
    stage = install_dir / stage_name
    if not stage.is_symlink() and not stage.is_junction() and (stage / 'backup/Pinch.exe').is_file():
        try:
            (stage / 'ready').touch()
        except OSError:
            pass


def apply_update(stage, start_installed):
    install_dir = stage.parent
    bundle = stage / 'bundle'
    backup = stage / 'backup'
    if not (bundle / 'Pinch.exe').is_file() or not (bundle / '_internal').is_dir():
        raise ValueError('Missing files in the staged update')
    if not (install_dir / 'Pinch.exe').is_file() or not (install_dir / '_internal').is_dir():
        raise ValueError('The destination is not a portable Pinch installation')

    relative_config = '_internal/host/config.ini'
    config = install_dir / relative_config
    if config.is_file() and (bundle / relative_config).parent.is_dir():
        shutil.copyfile(config, bundle / relative_config)

    backup.mkdir()
    moves = []
    try:
        for source_dir, destination_dir in ((install_dir, backup), (bundle, install_dir)):
            for filename in PORTABLE_FILES:
                source, destination = source_dir / filename, destination_dir / filename
                source.rename(destination)
                moves.append((source, destination))
        start_installed(install_dir / 'Pinch.exe')
    except Exception:
        rollback_error = None
        for source, destination in reversed(moves):
            try:
                destination.rename(source)
            except OSError as exc:
                rollback_error = exc
        if rollback_error is not None:
            raise RuntimeError(f'Could not restore all previous files. Backups: {backup}') from rollback_error
        raise


def wait_for_exit(kernel, pid):
    kernel.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    kernel.WaitForSingleObject.restype = ctypes.c_uint32
    process = kernel.OpenProcess(0x00100000, False, pid)
    if not process:
        if ctypes.get_last_error() != 87:
            raise ctypes.WinError(ctypes.get_last_error())
        return
    try:
        if kernel.WaitForSingleObject(process, 45_000) != 0:
            raise TimeoutError('The running Pinch process did not exit')
    finally:
        kernel.CloseHandle(process)


def restart_pinch(executable, stage):
    supports_ready = (executable.parent / '_internal' / HELPER_NAME).is_file()
    args = (UPDATE_STAGE_ARG + stage.name,) if supports_ready else ()
    process = spawn(executable, *args)
    if not supports_ready:
        # Earlier portable builds do not report when their window opens.
        try:
            if process.wait(timeout=2):
                raise OSError('The updated Pinch process exited with an error')
        except subprocess.TimeoutExpired:
            pass
        return

    deadline = monotonic() + 45
    try:
        while not (stage / 'ready').is_file():
            if process.poll() is not None or monotonic() >= deadline:
                raise OSError('The updated Pinch window did not open')
            sleep(0.1)
    except OSError:
        if process.poll() is None:
            process.kill()
            process.wait()
        raise


def run_update(stage, pid):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    kernel.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    wait_for_exit(kernel, pid)
    lock = kernel.CreateMutexW(None, False, APP_MUTEX)
    in_use = ctypes.get_last_error() == 183

    def release_lock():
        nonlocal lock
        if lock:
            kernel.CloseHandle(lock)
            lock = None

    def start_installed(executable):
        release_lock()
        restart_pinch(executable, stage)

    try:
        if in_use or not lock:
            raise OSError('Another Pinch instance is running')
        apply_update(stage, start_installed)
    finally:
        release_lock()
    shutil.rmtree(stage, ignore_errors=True)


def main():
    pid, location, language = sys.argv[1:]
    stage = Path(location)
    if (not stage.is_absolute() or not STAGE_NAME.fullmatch(stage.name) or not stage.is_dir()
            or stage.is_symlink() or stage.is_junction() or not (stage.parent / 'Pinch.exe').is_file()):
        return 2
    try:
        run_update(stage, int(pid))
    except (OSError, RuntimeError, ValueError) as exc:
        backup = stage / 'backup'
        restored = not backup.is_dir() or not any(backup.iterdir())
        if restored:
            shutil.rmtree(stage, ignore_errors=True)
        if language == 'en':
            message = 'The update failed. You can reopen the previous version.' if restored else 'The update failed. The previous files are in the backup folder.'
        else:
            message = '更新失败，可以重新打开原来的 Pinch。' if restored else '更新失败，原文件保存在备份目录。'
        ctypes.windll.user32.MessageBoxW(None, f'{message}\n\n{exc}', 'Pinch', 0x10)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
