"""Add generic schematic optics to a 1.2.0 or 1.3.0 defaults archive, retaining all existing assets."""

import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
import pyvista as pv

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "tools")]
from build_asset_views import top_view
from cad_assets import Alignment, encode_mesh, import_cad
from reflectors import RETROREFLECTORS, RETURN_PITCH_MM
from library_types import PART_TYPES, TYPES_BY_SYMBOL


def slab(points, depth=20):
    vertices = np.array([(x, y, -depth/2) for x, y in points], float)
    face = pv.PolyData(vertices, [len(points), *range(len(points))])
    return face.triangulate().extrude((0, 0, depth), capping=True).triangulate()


def disc(thickness, radius=12.7):
    return pv.Cylinder(direction=(1, 0, 0), radius=radius, height=thickness, resolution=72)


def curved(sign, parabola=False):
    # Vertex at the origin, reflecting side facing -X. Circular aperture.
    r = np.linspace(0, 12.7, 25)
    sag = r**2 / 72 if parabola else 48 - np.sqrt(48**2 - r**2)
    profile = [(radius, 0, sign*x) for radius, x in zip(r, sag)]
    profile.extend([(12.7, 0, 5), (0, 0, 5)])
    mesh = pv.lines_from_points(np.array(profile)).extrude_rotate(resolution=72, capping=False)
    return mesh.rotate_y(90).triangulate().clean()


def models():
    yield "filter", disc(3)
    yield "window", disc(1.5)
    yield "convex_mirror", curved(1)
    yield "concave_mirror", curved(-1)
    yield "parabolic_mirror", curved(-1, True)
    # Incoming +X at y=+h. Return -X at y=-h. The two roof faces
    # meet at (h, 0), so the two specular contacts are both at x=0.
    h = RETURN_PITCH_MM / 2
    yield "roof_mirror", slab([(-h, -2*h), (h, 0), (-h, 2*h),
                               (4-h, 2*h), (h+4, 0), (4-h, -2*h)], 2*h)
    yield "right_angle_prism", slab([(0, -2*h), (2*h, 0), (0, 2*h)], 2*h)
    yield "prism", slab([(-12, -7), (12, -7), (0, 13.785)])
    yield "cylindrical_lens", slab([(3, -10), (3, 10)] +
                                   [(16 - np.sqrt(19**2-y*y), y) for y in np.linspace(10, -10, 41)])
    yield "grating", pv.Box(bounds=(0, 5, -12.5, 12.5, -12.5, 12.5))
    yield "mask", pv.merge([pv.Box(bounds=(-0.5, 0.5, a, b, c, d)) for a, b, c, d in
                            [(-12, -1, -12, 12), (1, 12, -12, 12), (-1, 1, 8, 12), (-1, 1, -12, -8)]])
    # The beam passes through an open sector, away from the rotation axis.
    wheel = [disc(1, 10)]
    for angle in range(0, 360, 30):
        arc = np.deg2rad(np.linspace(angle+7, angle+23, 9))
        section = [(r*np.cos(t), r*np.sin(t)) for r, angles in [(25, arc), (10, arc[::-1])] for t in angles]
        wheel.append(slab(section, 1).rotate_y(90))
    yield "chopper", pv.merge(wheel).translate((0, 0, 18))
    ring = pv.Disc(inner=6, outer=14, normal=(1, 0, 0), c_res=64)
    ring = ring.translate((-3, 0, 0)).extrude((6, 0, 0), capping=True)
    yield "shutter", pv.merge([ring, pv.Box(bounds=(-3, 3, -10, 10, -23, -11))])


def build(source, target):
    with ZipFile(source) as old, TemporaryDirectory() as temp:
        manifest = json.loads(old.read("manifest.json"))
        parts = json.loads(old.read("parts.json"))
        if manifest["version"] not in ("1.2.0", "1.3.0") or manifest["pack_id"] != "opticraftstudio.defaults":
            raise ValueError("Expected OpticraftStudio Defaults 1.2.0 or 1.3.0")
        upgrade = manifest["version"] == "1.3.0"
        changed = {TYPES_BY_SYMBOL[key] for key in RETROREFLECTORS}
        replaced = {asset["path"] for p in parts if p["type_id"] in changed for asset in p["assets"].values()}
        parts = [p for p in parts if p["type_id"] not in changed]
        manifest["version"] = "1.3.1"
        with ZipFile(target, "x", ZIP_DEFLATED) as out:
            for path in old.namelist():
                if path not in ("manifest.json", "parts.json") and path not in replaced:
                    out.writestr(path, old.read(path))
            for key, solid in models():
                if upgrade and key not in RETROREFLECTORS:
                    continue
                revision = 2 if key in RETROREFLECTORS else 1
                path = Path(temp) / (key + ".stl")
                solid.triangulate().clean().save(path)
                _, mesh = import_cad(path)
                alignment = dict(anchor=[0, 0, mesh.bounds[4]], optical_point=[0, 0, 0], forward="+X", up="+Z")
                interfaces = {}
                if key in RETROREFLECTORS:
                    h = RETURN_PITCH_MM / 2
                    alignment.update(anchor=[0, h, -h], optical_point=[0, h, 0])
                    inlet = dict(point_mm=[0, h, 0], normal=[-1, 0, 0], up=[0, 0, 1])
                    outlet = dict(point_mm=[0, -h, 0], normal=[-1, 0, 0], up=[0, 0, 1])
                    interfaces = dict(optical_input=inlet, optical_output=outlet, reflected_output=outlet)
                frame = Alignment.from_json(json.dumps(alignment))
                type_id = TYPES_BY_SYMBOL[key]
                name = PART_TYPES[type_id].name
                part_id = "opticraftstudio.defaults." + key.replace("_", "-")
                assets = {}
                for role, file, data in [
                    ("source", path.name, path.read_bytes()),
                    ("mesh", "mesh.vtp", encode_mesh(mesh)),
                    ("top_view", "top.svg", top_view(SimpleNamespace(spec_label=name), mesh, frame).encode()),
                ]:
                    location = f"geometry/{part_id}/{revision}/{file}"
                    assets[role] = dict(path=location, sha256=hashlib.sha256(data).hexdigest())
                    out.writestr(location, data)
                parts.append(dict(part_id=part_id, revision=revision, type_id=type_id, brand_id="opticraftstudio",
                                  brand="OpticraftStudio", number="".join(s.title() for s in key.split("_")),
                                  name=name, alignment=alignment, assets=assets,
                                  **({"interfaces": interfaces} if interfaces else {}),
                                  provenance=dict(source="tools/extend_default_optics.py",
                                                  model="Generic illustrative geometry, not vendor dimensions")))
            out.writestr("parts.json", json.dumps(parts, indent=2))
            out.writestr("manifest.json", json.dumps(manifest, indent=2))


if __name__ == "__main__":
    build(*sys.argv[1:])
