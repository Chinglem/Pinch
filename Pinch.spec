# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path


a = Analysis(
    ['pinch_pico.py'],
    pathex=[],
    binaries=[],
    datas=[('host/*.dll', 'host'), ('host/PicoHost.runtimeconfig.json', 'host'), ('templates', 'templates'), ('headset_data/PICOSpacePro', 'headset_data/PICOSpacePro'), ('meta70.txt', '.'), ('pinch.ico', '.'), ('THIRD_PARTY_NOTICES.txt', '.'), ('licenses', 'licenses'), ('LICENSE', '.'), ('README.md', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Pinch',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['pinch.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    # Ship the versioned default, not the developer's host/config.ini.
    [('host/config.ini', str(Path(SPECPATH) / 'config.default.ini'), 'DATA')],
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Pinch',
)
