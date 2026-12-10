# -*- mode: python ; coding: utf-8 -*-
# PyInstaller : pyinstaller opentoolbox.spec  (à lancer sur le système cible : Linux ou Windows)
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

hidden = collect_submodules("yt_dlp") + collect_submodules("opentoolbox.tools") + ["pillow_heif"]

a = Analysis(
    ["opentoolbox/__main__.py"],
    pathex=["."],
    datas=[("opentoolbox/assets", "assets")] + collect_data_files("barcode") + collect_data_files("tzdata")
          + collect_data_files("docx"),
    hiddenimports=hidden,
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
              "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtCharts", "PySide6.QtDataVisualization"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="OpenToolbox",
    console=False,
    icon="opentoolbox/assets/icon.ico" if sys.platform == "win32" else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="OpenToolbox")
