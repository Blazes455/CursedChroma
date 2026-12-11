# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_submodules

ROOT_DIR = os.path.abspath(".")
ASSETS_DIR = os.path.join(ROOT_DIR, "app", "assets")

hidden = [
    "app",
    "app.backend",
    "app.backend.hardware",
    "app.jjk_standalone",
    "app.ui_qt",
    "pydantic",
] + collect_submodules("app")

datas = [
    (ASSETS_DIR, os.path.join("app", "assets")),
    (os.path.join(ROOT_DIR, "config.example.json"), "."),
]

excludes = [
    "tkinter",
    "_tkinter",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtSql",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtDesigner",
    "PySide6.QtCharts",
    "PySide6.QtBluetooth",
]

a = Analysis(
    ["jjk_rgb_app.py"],
    pathex=[ROOT_DIR],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CursedChroma",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=os.path.join(ASSETS_DIR, "jjk_icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    name="CursedChroma",
)
