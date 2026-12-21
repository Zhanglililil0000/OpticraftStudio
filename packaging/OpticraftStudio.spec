# -*- mode: python ; coding: utf-8 -*-
import sys
from pathlib import Path
from importlib.util import find_spec
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules
from PySide6.QtCore import QLibraryInfo

ROOT = Path(SPECPATH).resolve().parent
APP_DIR = ROOT / "app"
MAC = sys.platform == "darwin"

datas = [
    (str(ROOT / "Test" / "*.opticraft"), "Test"),
    (str(ROOT / "LICENSE"), "."),
    (str(APP_DIR / "locales"), "locales"),
    (str(ROOT / "dlc" / "builtin"), "dlc/builtin"),
    (str(ROOT / "assets"), "assets"),
]

zh_qm = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)) / "qtbase_zh_CN.qm"
if zh_qm.is_file():
    datas.append((str(zh_qm), "PySide6/translations"))

binaries = []
if sys.platform == "win32":
    for pkg, libs in (("OCP", "cadquery_ocp.libs"), ("vtkmodules", "vtk.libs")):
        directory = Path(find_spec(pkg).origin).parent.parent / libs
        if directory.is_dir():
            binaries.append((str(directory / "*.dll"), libs))
hiddenimports = [
    "PySide6.QtCharts",
    "PySide6.QtSvg",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "numpy", "OCP.OCP",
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
    [str(ROOT / "packaging" / "desktop.py")],
    pathex=[str(APP_DIR)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PyQt5", "PyQt6", "IPython", "notebook", "pytest", "PySide6.QtWebEngineCore",
              "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtQuickWidgets", "PySide6.QtMultimedia",
              "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtTest", "PySide6.QtPdf",
              "PySide6.Qt3DCore", "PySide6.QtBluetooth", "PySide6.QtPositioning", "PySide6.QtSensors"],
    noarchive=False,
)

pyz = PYZ(a.pure)

names = ("OpticraftStudio", "OpticraftDLCEditor")
executables = []
for name in names:
    icon = str(ROOT / "build" / (name + (".icns" if MAC else ".ico")))
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=name,
              debug=False, strip=False, upx=False, console=False, icon=icon)
    executables.append(exe)
    if MAC:
        coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=name)
        bundle = BUNDLE(coll, name=name + ".app", icon=icon,
                        bundle_identifier="studio.opticraft." + name.lower(),
                        info_plist={"NSHighResolutionCapable": True})
if not MAC:
    coll = COLLECT(*executables, a.binaries, a.datas, strip=False, upx=False, name=names[0])
