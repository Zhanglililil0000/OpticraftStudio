"""Stage editable examples and reading material next to the launchers."""
from importlib import metadata
from zipfile import ZipFile
from pathlib import Path
from shutil import copy2, copytree
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "tools"))
from audit_default_pack import verify

verify()
out = Path(sys.argv[1])
out.mkdir(exist_ok=True, parents=True)
for directory in ("examples", "Test"):
    copytree(root / directory, out / directory, dirs_exist_ok=True)
for file in ("docs/mcp.md", "integrations/mcp/server.py", "integrations/mcp/config.py",
             "integrations/mcp/requirements.txt", "docs/dlc-quickstart.md", "docs/dlc-authoring.md", "dlc/BeamPropagation.opticraft-dlc",
             "docs/builtin-cad.md", "docs/builtin-cad.csv", "LICENSE", "packaging/Getting-Started.txt"):
    target = out / (Path(file).name if file.startswith("packaging/") else file)
    target.parent.mkdir(exist_ok=True, parents=True)
    copy2(root / file, target)

notices = out / "licenses"
notices.mkdir(exist_ok=True)
for name in ("PySide6", "PySide6-Essentials", "PySide6-Addons", "shiboken6", "numpy",
             "vtk", "cadquery-ocp", "pyvista", "pyvistaqt", "matplotlib", "pillow", "qtpy"):
    dist = metadata.distribution(name)
    for entry in dist.files or ():
        if entry.name.lower().startswith(("license", "copying", "copyright")):
            origin = Path(dist.locate_file(entry))
            if origin.is_file():
                destination = notices / name / Path(*[p for p in entry.parts if p != ".."])
                destination.parent.mkdir(exist_ok=True, parents=True)
                copy2(origin, destination)
copy2(root / "assets/reference/LICENSE", notices / "OpticalDesigner.txt")
with ZipFile(root / "dlc/builtin/OpticraftStudio-Defaults.opticraft-dlc") as archive:
    (notices / "OpticraftStudio-Defaults.txt").write_bytes(archive.read("LICENSE.txt"))
for filename in ("LICENSE.txt", "LICENSE_PYTHON.txt", "LICENSE"):
    python_license = Path(sys.base_prefix) / filename
    if python_license.is_file():
        copy2(python_license, notices / "Python.txt")
        break

# A venv backed by Conda can hide the DLL search path from PyInstaller.
if sys.platform == "win32" and (out / "_internal").is_dir():
    library = Path(sys.base_prefix) / "Library" / "bin"
    for filename in ("libmpdec-4.dll", "libexpat.dll", "libssl-3-x64.dll", "ffi.dll",
                     "sqlite3.dll", "libcrypto-3-x64.dll", "liblzma.dll", "libbz2.dll"):
        target = out / "_internal" / filename
        if (library / filename).is_file():
            copy2(library / filename, target)
