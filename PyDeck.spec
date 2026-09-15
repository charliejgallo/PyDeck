# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller recipe for PyDeck. The same file works on macOS and Windows.

PyInstaller does not cross-compile: the .app is built on a Mac and the .exe on
Windows. The CI workflow does both.
"""
import re
import sys

IS_WINDOWS = sys.platform.startswith("win")
IS_MACOS = sys.platform == "darwin"
VERSION = re.search(r'__version__ = "([^"]+)"', open("pydeck/__init__.py").read()).group(1)

# Qt modules PyDeck does not use; leaving them out makes the bundle much lighter.
EXCLUDES = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtQuick", "PySide6.QtQuick3D", "PySide6.QtQuickWidgets", "PySide6.QtQml",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtGraphs", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.QtDesigner", "PySide6.QtUiTools", "PySide6.QtBluetooth", "PySide6.QtNfc",
    "PySide6.QtPositioning", "PySide6.QtLocation", "PySide6.QtSerialPort", "PySide6.QtSql",
    "PySide6.QtTest", "PySide6.QtHelp", "PySide6.Qt3DCore", "PySide6.Qt3DRender",
    "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtSensors", "PySide6.QtSpatialAudio",
    "PySide6.QtTextToSpeech", "PySide6.QtWebSockets", "PySide6.QtWebChannel",
    "tkinter", "unittest", "pydoc_data", "numpy", "matplotlib", "PIL", "pytest",
]

ICON = "PyDeck.ico" if IS_WINDOWS else "PyDeck.icns"

a = Analysis(
    ["run.py"],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PyDeck",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,           # a windowed app: no console behind it
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="PyDeck",
)

if IS_MACOS:
    app = BUNDLE(
        coll,
        name="PyDeck.app",
        icon=ICON,
        bundle_identifier="io.github.charliejgallo.pydeck",
        version=VERSION,
        info_plist={
            "CFBundleName": "PyDeck",
            "CFBundleDisplayName": "PyDeck",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHighResolutionCapable": True,
            # Qt's own frameworks are built for 13.0 (vtool -show-build QtCore).
            "LSMinimumSystemVersion": "13.0",
            # A Dock icon as well as the menu bar icon.
            "LSUIElement": False,
            "NSSupportsAutomaticGraphicsSwitching": True,
        },
    )
