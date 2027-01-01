# -*- mode: python ; coding: utf-8 -*-

# PySide6 test build for MTA Model Forge 2.0.0.
# Source run: python app_qt.py
# Test exe build: python -m PyInstaller --clean --noconfirm ModelModForgeQt.spec

import os, sys

app_dir = os.path.abspath(os.path.dirname(__file__))

a = Analysis(
    ["app_qt.py"],
    pathex=[app_dir],
    binaries=[],
    datas=[
        ("icons", "icons"),
        ("thumbs", "thumbs"),
        ("icon.ico", "."),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "tkinterdnd2",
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
    name="MTAModelForgeQt",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=["Qt6Core", "Qt6Gui", "Qt6Widgets"],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(app_dir, "icon.ico"),
)
