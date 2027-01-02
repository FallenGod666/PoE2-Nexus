# -*- mode: python ; coding: utf-8 -*-

import os
import customtkinter as _ctk

_ctk_dir = os.path.dirname(_ctk.__file__)

_farm_hub_datas = [
    ('poe2_farm_hub\\web', 'poe2_farm_hub\\web'),
    ('poe2_farm_hub\\research_meta.json', 'poe2_farm_hub'),
]
if os.path.isfile('poe2_farm_hub\\economy_cache.json'):
    _farm_hub_datas.append(('poe2_farm_hub\\economy_cache.json', 'poe2_farm_hub'))

_v3_lab_datas = [
    ('poe2_v3_lab\\web', 'poe2_v3_lab/web'),
]

_build_architect_datas = [
    ('poe2_build_architect\\web', 'poe2_build_architect/web'),
]

_workbench_datas = [
    ('poe2_workbench\\web', 'poe2_workbench/web'),
    ('poe2_workbench\\workbench_bridge.lua', 'poe2_workbench'),
]

_nexus_shell_datas = [
    ('poe2_nexus_shell\\web', 'poe2_nexus_shell/web'),
]

a = Analysis(
    ['execution\\app_gui.py'],
    pathex=['.', 'execution', 'vaal_temple_builder'],
    binaries=[],
    datas=[
        (_ctk_dir, 'customtkinter/'),
        ('icon.ico', '.'),
        ('assets\\poe2_nexus_icon.png', 'assets'),
        ('execution\\pob_headless_bridge.lua', '.'),
    ] + _farm_hub_datas + _v3_lab_datas + _build_architect_datas + _workbench_datas + _nexus_shell_datas,
    hiddenimports=[
        'app_paths',
        'version',
        'updater',
        'win_hotkey',
        'screen_price_ocr',
        'pob_engine',
        'pob_clipboard',
        'pob_overlay_app',
        'poe2_economy',
        'poe2_trade_price',
        'upgrade_finder',
        'upgrade_finder_app',
        'waystone_analyzer',
        'companion_tools',
        'companion_tools_app',
        'farm_hub_bridge',
        'poe2_farm_hub',
        'poe2_farm_hub.economy_live',
        'poe2_farm_hub.mechanics_data',
        'poe2_farm_hub.server',
        'v3_lab_bridge',
        'poe2_v3_lab',
        'poe2_v3_lab.server',
        'poe2_v3_lab.budget_optimizer',
        'poe2_v3_lab.client_log_watcher',
        'poe2_v3_lab.copilot_engine',
        'build_architect_bridge',
        'poe2_build_architect',
        'poe2_build_architect.server',
        'poe2_build_architect.tree_loader',
        'poe2_build_architect.builds_catalog',
        'poe2_build_architect.builds_catalog_extended',
        'poe2_build_architect.twink_sets',
        'poe2_build_architect.gem_validator',
        'poe2_build_architect.gem_progression',
        'poe2_build_architect.gem_metadata',
        'poe2_build_architect.minmax_crafting',
        'poe2_build_architect.tree_assets',
        'poe2_build_architect.leveling_regex',
        'compression',
        'compression.zstd',
        'workbench_bridge',
        'poe2_workbench',
        'poe2_workbench.server',
        'poe2_workbench.engine_manager',
        'poe2_workbench.icon_resolver',
        'poe2_workbench.workbench_engine',
        'poe2_workbench.upgrade_bridge',
        'nexus_shell_bridge',
        'poe2_nexus_shell',
        'poe2_nexus_shell.server',
        'temple_engine',
        'temple_rules',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PySide6', 'shiboken6', 'PyQt5', 'PyQt6',
        'cefpython3', 'tkinterweb', 'webview2',
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PoE2-Nexus',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['icon.ico'],
)
