# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules
from PySide6.QtCore import QLibraryInfo

ROOT = Path(SPECPATH).resolve().parent
APP_DIR = ROOT / "app"
ICON_PATH = ROOT / "build" / "OpticraftStudio.ico"

datas = [
    (str(APP_DIR / "locales"), "locales"),
    (str(ROOT / "dlc" / "builtin"), "dlc/builtin"),
    (str(ROOT / "assets"), "assets"),
]

zh_qm = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)) / "qtbase_zh_CN.qm"
if zh_qm.is_file():
    datas.append((str(zh_qm), "PySide6/translations"))

binaries = []
hiddenimports = [
    "PySide6.QtCharts",
    "PySide6.QtSvg",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "numpy",
    "pyvista",
    "pyvistaqt",
    "vtkmodules",
    "vtkmodules.all",
    "vtkmodules.qt.QVTKRenderWindowInteractor",
]

for pkg in ("OCP", "vtkmodules"):
    try:
        binaries += collect_dynamic_libs(pkg)
    except Exception:
        pass

for pkg in ("pyvista", "pyvistaqt"):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass

try:
    hiddenimports += collect_submodules("vtkmodules")
except Exception:
    pass

a = Analysis(
    [str(APP_DIR / "main.py")],
    pathex=[str(APP_DIR)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PyQt5", "PyQt6"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="OpticraftStudio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ICON_PATH) if ICON_PATH.is_file() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="OpticraftStudio",
)
