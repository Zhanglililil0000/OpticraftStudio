"""Build a validated OpticraftStudio DLC from a draft and its original CAD files."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from xml.etree.ElementTree import ParseError

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(PROJECT_ROOT / "app"), str(PROJECT_ROOT / "tools")]

from build_asset_views import top_view
from cad_assets import Alignment, decode_mesh, encode_mesh, import_cad
from component_pack import ASSET_LIMIT, GEOMETRY_FORMATS, member_path
from dlc_draft import PackDraft, json_bytes, source_files


def stage_asset(asset, read_file, target, staging):
    source_name = asset["path"]
    contents = read_file(source_name, ASSET_LIMIT)
    digest = hashlib.sha256(contents).hexdigest()
    if asset.get("sha256") and asset["sha256"] != digest:
        raise ValueError(f"Asset checksum differs: {source_name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(contents)
    return dict(asset, path=target.relative_to(staging).as_posix(), sha256=digest)


def build_model(part, read_file, staging, number, estimate_alignment):
    directory = staging / "geometry" / f"part-{number:04d}"
    assets = part["assets"]
    source_name = member_path(assets["source"]["path"])
    if source_name.suffix.casefold() not in GEOMETRY_FORMATS["source"]:
        raise ValueError(f"Use STEP, STP, STL or PLY for {source_name}.")
    source = directory / source_name.name
    staged_assets = {"source": stage_asset(assets["source"], read_file, source, staging)}
    stage = "stage_travel" in part.get("geometry_parameters", {})
    if stage:
        if "mesh" not in assets:
            raise ValueError("Provide a VTP with StageMoving cell groups for the stage.")
        mesh_path = directory / "preview.vtp"
        staged_assets["mesh"] = stage_asset(assets["mesh"], read_file, mesh_path, staging)
        mesh = decode_mesh(mesh_path.read_bytes())
    else:
        _, mesh = import_cad(source)

    if "alignment" in part:
        alignment = Alignment.from_json(json.dumps(part["alignment"], allow_nan=False))
    elif estimate_alignment:
        alignment = Alignment.from_bounds(mesh.bounds)
        provenance = part.setdefault("provenance", {})
        if not isinstance(provenance, dict):
            raise ValueError("Expected a provenance object.")
        provenance["alignment_status"] = "estimated_from_bounds"
    else:
        raise ValueError("Provide an alignment or use --estimate-alignment for a provisional preview.")

    model = SimpleNamespace(spec_label=part["name"])
    previews = {
        "top_view": ("top.svg", top_view(model, mesh, alignment).encode("utf-8")),
    }
    if not stage:
        previews["mesh"] = ("preview.vtp", encode_mesh(mesh))
    for role, (filename, contents) in previews.items():
        target = directory / filename
        target.write_bytes(contents)
        staged_assets[role] = {
            "path": target.relative_to(staging).as_posix(),
            "sha256": hashlib.sha256(contents).hexdigest(),
        }

    for index, (role, asset) in enumerate(assets.items(), 1):
        if role in GEOMETRY_FORMATS:
            continue
        relative = member_path(asset["path"])
        target = directory / "additional" / f"{index:04d}" / relative.name
        staged_assets[role] = stage_asset(asset, read_file, target, staging)

    part["assets"] = staged_assets
    part["alignment"] = json.loads(alignment.to_json())


def build_dlc(draft_path, destination, *, estimate_alignment=False):
    if not draft_path.is_dir():
        raise ValueError("Choose a folder containing manifest.json, parts.json and the original CAD files.")
    if destination.suffix.casefold() != ".opticraft-dlc":
        raise ValueError("Use the .opticraft-dlc extension for the new file.")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Choose a new file name: {destination.name}")
    draft = PackDraft.open(draft_path)
    with TemporaryDirectory(prefix=".opticraft-build-", dir=destination.parent) as temporary:
        staging = Path(temporary)
        with source_files(draft.path) as (read_file, licenses):
            for number, part in enumerate(draft.parts, 1):
                try:
                    build_model(part, read_file, staging, number, estimate_alignment)
                except (OSError, ValueError, TypeError, KeyError, RuntimeError) as error:
                    raise ValueError(f"Model {part.get('part_id', number)}: {error}") from error
            for filename in licenses:
                (staging / filename).write_bytes(read_file(filename, ASSET_LIMIT))
        (staging / "manifest.json").write_bytes(draft.original["manifest.json"])
        (staging / "parts.json").write_bytes(json_bytes(draft.parts))
        return PackDraft.open(staging).export(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path, help="Draft folder with manifest.json, parts.json and CAD")
    parser.add_argument("--out", required=True, type=Path, help="New .opticraft-dlc file path")
    parser.add_argument("--estimate-alignment", action="store_true",
                        help="Use a labeled bounds estimate for models lacking alignment")
    args = parser.parse_args()
    try:
        pack = build_dlc(args.draft, args.out, estimate_alignment=args.estimate_alignment)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ImportError, ParseError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{pack.manifest['pack_id']} {pack.manifest['version']} | {len(pack.parts)} models | {args.out}")
    for model in pack.parts:
        if model.metadata.get("provenance", {}).get("alignment_status") == "estimated_from_bounds":
            print(f"Provisional alignment: {model.metadata['part_id']}")


if __name__ == "__main__":
    main()
