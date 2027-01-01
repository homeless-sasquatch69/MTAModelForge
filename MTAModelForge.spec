# -*- mode: python ; coding: utf-8 -*-

# One-file PySide6 build for MTA Model Forge 2.0.0 (full app).
# Source run: python app_qt.py
# Build: python -m PyInstaller --clean --noconfirm MTAModelForge.spec
#
# The app only uses QtCore, QtGui and QtWidgets. The spec excludes the Qt
# addon modules and drops leftover binaries (software OpenGL, media codecs,
# WebEngine, PDF, QML) so the one-file download stays small.

import os

app_dir = os.path.abspath(SPECPATH)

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
        "PIL",
        "PySide6.QtNetwork",
        "PySide6.QtNetworkAuth",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.QtOpenGL",
        "PySide6.QtOpenGLWidgets",
        "PySide6.QtSql",
        "PySide6.QtXml",
        "PySide6.QtSvg",
        "PySide6.QtSvgWidgets",
        "PySide6.QtPrintSupport",
        "PySide6.QtMultimedia",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtDBus",
        "PySide6.QtTest",
        "PySide6.QtDesigner",
        "PySide6.QtHelp",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtBluetooth",
        "PySide6.QtPositioning",
        "PySide6.QtSensors",
        "PySide6.QtSerialPort",
        "PySide6.QtWebChannel",
        "PySide6.QtWebSockets",
    ],
    noarchive=False,
    optimize=0,
)

# Drop leftover binaries the app never uses (software OpenGL, media codecs,
# WebEngine, PDF, QML, network and other Qt addon libraries).
_DROP = (
    "opengl32sw.dll", "d3dcompiler_47.dll", "avcodec-", "avformat-",
    "avutil-", "swresample-", "swscale-", "Qt6WebEngine", "Qt6Pdf",
    "Qt6Qml", "Qt6Quick", "Qt6Network", "Qt6OpenGL", "Qt6Sql",
    "Qt6Svg", "Qt6Multimedia", "Qt6DBus", "Qt6PrintSupport",
    "Qt6Designer", "Qt6Charts", "Qt6Test", "Qt6VirtualKeyboard",
    "Qt6Positioning", "Qt6Bluetooth", "Qt6Sensors", "Qt6SerialPort",
    "Qt6WebChannel", "Qt6WebSockets", "Qt6NetworkAuth", "Qt6DataVisualization",
)
a.binaries = [b for b in a.binaries
              if not any(k.lower() in b[0].lower() for k in _DROP)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="MTAModelForge",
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
    icon=os.path.join(app_dir, "icon.ico"),
)
