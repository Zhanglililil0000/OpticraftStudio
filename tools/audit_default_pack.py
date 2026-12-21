"""Check the built-in release against its reviewed per-model inventory."""
import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
BUILTIN = ROOT / "dlc/builtin/OpticraftStudio-Defaults.opticraft-dlc"
LEDGER = ROOT / "docs/builtin-cad.csv"


def inventory(path):
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    kinds = ("source", "mesh", "top_view", "thumbnail")
    writer.writerow(["version", "part_id", "revision", "number", "recipe", "license", "source_path",
                     "metadata_sha256", *(kind+"_sha256" for kind in kinds)])
    with ZipFile(path) as archive:
        expected = {"manifest.json", "parts.json", "LICENSE.txt"}
        manifest = json.loads(archive.read("manifest.json"))
        if manifest["pack_id"] != "opticraftstudio.defaults":
            raise ValueError("Unexpected pack ID")
        if archive.read("LICENSE.txt").splitlines() != (ROOT/"LICENSE").read_bytes().splitlines():
            raise ValueError("Check the built-in license")
        specs = json.loads((ROOT/"tools/default_parts.json").read_text(encoding="utf8"))
        parts = json.loads(archive.read("parts.json"))
        if len(parts) != len(specs) or len(set(p["part_id"] for p in parts)) != len(parts):
            raise ValueError("Missing or duplicate model")
        for part, spec in zip(parts, specs):
            metadata = {k: v for k, v in part.items() if k not in ("assets", "provenance")}
            if metadata != spec or part["brand_id"] != "opticraftstudio":
                raise ValueError(f"Unexpected specification for {part['part_id']}")
            origin = part["provenance"]
            if (origin["version"] != manifest["version"] or origin["license"] != "MIT"
                    or origin["generator"] != "tools/build_default_pack.py"
                    or origin["parameters"] != "tools/default_parts.json"
                    or not (ROOT/origin["recipe"]).is_file()):
                raise ValueError(f"Check provenance for {part['part_id']}")
            assets = part["assets"]
            if set(assets) != set(kinds):
                raise ValueError("Unexpected asset types")
            for asset in assets.values():
                name = asset["path"]
                if name in expected or sha256(archive.read(name)).hexdigest() != asset["sha256"]:
                    raise ValueError(f"Duplicate or changed asset {name}")
                expected.add(name)
            digest = sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()
            writer.writerow([origin["version"], part["part_id"], part["revision"], part["number"],
                             origin["recipe"], origin["license"], assets["source"]["path"], digest,
                             *(assets[kind]["sha256"] for kind in kinds)])
        if sorted(archive.namelist()) != sorted(expected):
            raise ValueError("Archive has unlisted or duplicate files")
    return output.getvalue()


def verify(path=BUILTIN):
    if inventory(path) != LEDGER.read_text(encoding="utf8"):
        raise ValueError("Built-in CAD differs from docs/builtin-cad.csv. Review the changes before release.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path, nargs="?", default=BUILTIN)
    parser.add_argument("--write", action="store_true", help="Record the reviewed built-in release")
    args = parser.parse_args()
    if args.write:
        if args.pack.resolve() != BUILTIN.resolve():
            parser.error("Only the bundled release can become the reviewed inventory")
        LEDGER.write_text(inventory(BUILTIN), encoding="utf8", newline="\n")
    verify(args.pack)
    print("CAD inventory verified", args.pack)
