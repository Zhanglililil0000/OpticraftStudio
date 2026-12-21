"""Compare a locally built portable ZIP with the extracted Windows installer."""
import argparse
from hashlib import file_digest, sha256
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def verify(folder, version):
    release = ROOT / "release"
    archive = release / f"OpticraftStudio-win64-portable-{version}.zip"
    setup = release / f"OpticraftStudio-Setup-{version}.exe"
    sums = (release / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines()
    expected = {name: value.lower() for value, name in (s.split() for s in sums if s)}
    for file in (archive, setup):
        if digest(file) != expected[file.name]:
            raise ValueError(f"SHA-256 mismatch for {file.name}")

    files = {f.relative_to(folder).as_posix(): f for f in folder.rglob("*") if f.is_file()}
    required = {"OpticraftStudio.exe", "OpticraftDLCEditor.exe", "docs/mcp.md",
                "integrations/mcp/server.py", "integrations/mcp/config.py", "integrations/mcp/requirements.txt",
                "_internal/dlc/builtin/OpticraftStudio-Defaults.opticraft-dlc",
                "docs/builtin-cad.csv", "dlc/BeamPropagation.opticraft-dlc"}
    if not required <= files.keys():
        raise ValueError(f"Missing files: {required - files.keys()}")
    for name in required:
        if not name.endswith(".exe") and digest(files[name]) != digest(ROOT / name.removeprefix("_internal/")):
            raise ValueError(f"Stale build input: {name}")
    with ZipFile(archive) as package:
        entries = [entry for entry in package.infolist() if not entry.is_dir()]
        for entry in entries:
            name = entry.filename.removeprefix("OpticraftStudio/")
            if name == entry.filename or name not in files:
                raise ValueError(f"Unexpected ZIP entry: {entry.filename}")
            if name.lower().endswith((".sqlite3", ".db", ".pyc", ".log", "whfgroup.opticraft-dlc")):
                raise ValueError(f"Unexpected release content: {name}")
            if sha256(package.read(entry)).hexdigest() != digest(files.pop(name)):
                raise ValueError(f"File mismatch: {name}")
        if files:
            raise ValueError(f"Installer-only files: {list(files)[:10]}")
    print(f"Verified SHA-256 and {len(entries)} identical files for {version}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Installer output from /EXTRACTONLY=1")
    parser.add_argument("version")
    args = parser.parse_args()
    verify(args.folder.resolve(), args.version)
