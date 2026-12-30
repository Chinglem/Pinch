# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_dynamic_libs


a = Analysis(
    ['pinch_pico.py'],
    pathex=[],
    binaries=collect_dynamic_libs('openvr', search_patterns=['libopenvr_api_64.dll']),
    datas=[('host/*.dll', 'host'), ('host/PicoHost.runtimeconfig.json', 'host'), ('host/runtime', 'host/runtime'), ('modules', 'modules'), ('templates', 'templates'), ('headset_data/PICOSpacePro', 'headset_data/PICOSpacePro'), ('meta70.txt', '.'), ('pinch.ico', '.'), ('THIRD_PARTY_NOTICES.txt', '.'), ('模块对比说明.txt', '.'), ('CHANGELOG.md', '.'), ('licenses', 'licenses'), ('LICENSE', '.'), ('README.md', '.')],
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
updater_analysis = Analysis(['update_helper.py'], pathex=[])
updater = EXE(
    PYZ(updater_analysis.pure),
    updater_analysis.scripts,
    updater_analysis.binaries,
    updater_analysis.datas,
    name='PinchUpdater',
    console=False,
    upx=True,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    Tree('host/runtime', prefix='host/runtime') if Path('host/runtime/dotnet.exe').is_file() else [],
    # Package the repository default, never a developer's local host/config.ini.
    [('host/config.ini', str(Path(SPECPATH) / 'config.default.ini'), 'DATA')],
    [('PinchUpdater.exe', updater.name, 'DATA')],
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Pinch',
)
