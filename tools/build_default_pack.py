"""Rebuild the complete built-in catalog from code, without an input archive.

2.0.0 reference build on Windows x64 used Python 3.13, cadquery-ocp 8.0.1.1.0,
VTK 9.6.2, PyVista 0.49.2, NumPy 2.5.4 and Pillow 13.0.0.
"""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import numpy as np
import pyvista as pv
from PIL import Image, ImageDraw
from OCP.BRep import BRep_Builder
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
from OCP.TopoDS import TopoDS_Compound

from default_solids import SOLIDS, stage
from extend_default_optics import models
import upgrade_optics_14 as optics
from upgrade_platform_15 import platform_step
from upgrade_mounts_16 import edge, compact
from upgrade_mounts_17 import artwork, right_hand
from cad_assets import Alignment, aligned_top_view_svg, encode_mesh, import_cad
from dlc_draft import PackDraft, json_bytes
from stage_motion import STAGE_GROUP
from layout_plans import write_plans

ROOT = Path(__file__).resolve().parents[1]
VERSION = "2.0.0"


def step(path, solids):
    assembly = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(assembly)
    for solid in solids:
        builder.Add(assembly, solid)
    writer = STEPControl_Writer()
    writer.Transfer(assembly, STEPControl_AsIs)
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise RuntimeError(f"Cannot export {path}")


def preview(mesh):
    # Orthographic projection, supersampled for legible small library icons.
    image = Image.new("RGBA", (768, 768))
    draw = ImageDraw.Draw(image)
    view = np.array([.78, -.48, .4])
    view /= np.linalg.norm(view)
    right = np.cross([0, 0, 1], view)
    right /= np.linalg.norm(right)
    points = mesh.points @ np.stack([right, np.cross(right, view), view]).T
    xy = points[:, :2]
    xy = 384 + (xy-(xy.min(0)+xy.max(0))/2) * (680/np.ptp(xy, axis=0).max())
    faces = mesh.faces.reshape(-1, 4)[:, 1:]
    depth = points[faces, 2].mean(1)
    rgb = mesh.cell_data.get("RGBA")
    base = rgb[:, :3] if rgb is not None else np.array([157, 193, 220])
    light = .43 + .65*np.abs(mesh.cell_normals @ [.38, -.22, .89])
    colors = np.clip(base*light[:, None], 0, 255).astype(int).tolist()
    for i in depth.argsort():
        draw.polygon(xy[faces[i]].ravel().tolist(), tuple(colors[i]))
    output = BytesIO()
    image.resize((256, 256), Image.Resampling.LANCZOS).save(output, "PNG")
    return output.getvalue()


def geometry(folder, slug, surfaces):
    source = folder / (slug + ".step")
    mesh = None
    if slug in SOLIDS:
        step(source, SOLIDS[slug]())
        recipe = "default_solids.py"
    elif slug in ("ocs-ts25-l", "ocs-ts25-r"):
        groups = stage(-1 if slug.endswith("-l") else 1)
        step(source, groups[0]+groups[1])
        pieces = []
        for index, bodies in enumerate(groups):
            path = folder / "group.step"
            step(path, bodies)
            _, piece = import_cad(path)
            piece.cell_data[STAGE_GROUP] = np.full(piece.n_cells, index, dtype=np.int32)
            pieces.append(piece)
        path.unlink()
        mesh = pv.merge(pieces, merge_points=False)
        mesh.cell_data["RGBA"] = np.array([[81, 103, 124, 255], [160, 187, 208, 255]],
                                          dtype=np.uint8)[mesh.cell_data[STAGE_GROUP]]
        recipe = "default_solids.py"
    elif slug == "square-platform-486":
        platform_step(source)
        recipe = "upgrade_platform_15.py"
    elif slug in ("ocs-mm1-e", "ocs-mm1-c"):
        step(source, compact() if slug.endswith("-c") else edge())
        recipe = "upgrade_mounts_16.py"
    elif slug == "ocs-mm1-e-r":
        right_hand(source)
        recipe = "upgrade_mounts_17.py"
    else:
        source = source.with_suffix(".stl")
        special = {"grating": optics.grating, "plano-convex-lens-2inch": optics.lens,
                   "lens-mount-2inch": optics.holder}
        if slug in special:
            surface = special[slug]()
            recipe = "upgrade_optics_14.py"
        else:
            recipe = "extend_default_optics.py"
            if slug == "cylindrical-lens-horizontal":
                surface = surfaces["cylindrical_lens"].rotate_x(90, inplace=False)
            else:
                surface = surfaces[slug.replace("-", "_")]
        surface.triangulate().clean().save(source)
    if source.suffix == ".step":
        source.write_bytes(re.sub(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", b"2000-01-01T00:00:00", source.read_bytes()))
    if mesh is None:
        _, mesh = import_cad(source)
    if slug == "grating":
        optics.spectrum(mesh)
    elif slug.startswith("ocs-mm1-"):
        compact_mount = slug.endswith("-c")
        x = mesh.cell_centers().points[:, 0]
        colors = np.tile(np.array([42, 49, 59, 255], dtype=np.uint8), (len(x), 1))
        colors[x >= (6.5 if compact_mount else 11.5), :3] = [61, 69, 80]
        brass = (x > 4) & (x < 6.5) if compact_mount else (x > -12.1) & (x < -7.51)
        colors[brass, :3] = [197, 160, 99]
        if not compact_mount:
            colors[x > 19.61, :3] = [104, 111, 120]
        mesh.cell_data["RGBA"] = colors
    elif slug == "square-platform-486":
        z = mesh.cell_centers().points[:, 2]
        colors = np.tile(np.array([49, 59, 71, 255], dtype=np.uint8), (len(z), 1))
        colors[z >= 11, :3] = [64, 77, 91]
        colors[(z > 6) & (z < 11), :3] = [162, 175, 183]
        colors[z < 0, :3] = [42, 51, 60]
        colors[(z < -8) | ((z < -2) & (z > -3)), :3] = [98, 115, 124]
        mesh.cell_data["RGBA"] = colors
    return source, mesh, recipe


def build(output, drawings):
    draft = PackDraft.create("opticraftstudio.defaults", "OpticraftStudio")
    draft.manifest["version"] = VERSION
    parts = json.loads(Path(__file__).with_name("default_parts.json").read_text(encoding="utf8"))
    surfaces = dict(models())
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "manifest.json").write_bytes(json_bytes(draft.manifest))
        (root / "LICENSE.txt").write_bytes((ROOT / "LICENSE").read_bytes())
        for part in parts:
            slug = part["part_id"].split(".")[-1]
            print(slug, flush=True)
            folder = root / "geometry" / part["part_id"] / str(part["revision"])
            folder.mkdir(parents=True)
            frame = Alignment.from_json(json.dumps(part["alignment"]))
            source, mesh, recipe = geometry(folder, slug, surfaces)
            part["provenance"] = dict(origin="OpticraftStudio procedural layout model", units="mm",
                                      generator="tools/build_default_pack.py", recipe="tools/"+recipe,
                                      parameters="tools/default_parts.json", version=VERSION,
                                      license="MIT", purpose="Nominal layout only. Not a manufacturing drawing.")
            files = dict(source=source, mesh=folder/"preview.vtp", top_view=folder/"top.svg",
                         thumbnail=folder/"preview.png")
            files["mesh"].write_bytes(encode_mesh(mesh))
            if slug.startswith("ocs-mm1-"):
                kind = {"ocs-mm1-e": "l", "ocs-mm1-e-r": "r", "ocs-mm1-c": "c"}[slug]
                files["top_view"].write_bytes(artwork(kind))
            else:
                files["top_view"].write_bytes(aligned_top_view_svg(part["name"], mesh, frame).encode())
            files["thumbnail"].write_bytes(preview(mesh))
            assets = part["assets"] = {key: dict(path=file.relative_to(root).as_posix(),
                                                  sha256=sha256(file.read_bytes()).hexdigest())
                                       for key, file in files.items()}
        (root / "parts.json").write_bytes(json_bytes(parts))
        PackDraft.open(root).export(output)
    if drawings:
        write_plans(output, drawings)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--drawings", type=Path)
    args = parser.parse_args()
    build(args.output, args.drawings)
