"""Build Defaults 1.4.0 from 1.3.1, preserving unaffected assets verbatim."""
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
import pyvista as pv

from extend_default_optics import Alignment, encode_mesh, import_cad, top_view


def plane(x, sign):
    return dict(point_mm=[x, 0, 0], normal=[sign, 0, 0], up=[0, 0, 1])


def lens():
    radius = np.linspace(0, 25.4, 49)
    sag = 90 - np.sqrt(90**2 - radius**2)
    points = [(r, 0, 10-z) for r, z in zip(radius, sag)] + [(25.4, 0, 0), (0, 0, 0)]
    profile = pv.lines_from_points(np.array(points))
    return profile.extrude_rotate(resolution=128, capping=False).rotate_y(90).triangulate().clean()


def holder():
    def ring(inner, x, depth):
        face = pv.Disc(inner=inner, outer=31, normal=(1, 0, 0), c_res=128)
        return face.translate((x, 0, 0)).extrude((depth, 0, 0), capping=True)
    return pv.merge([ring(23, -3, 3), ring(25.45, 0, 6)]).triangulate()


def grating():
    # Subdivide only for the preview colour ramp. Physical grooves are not modelled.
    return pv.ImageData(dimensions=(2, 97, 2), spacing=(5, 25/96, 25),
                        origin=(0, -12.5, -12.5)).extract_surface().triangulate()


def spectrum(mesh):
    centers = mesh.cell_centers().points
    front = np.abs(centers[:, 0]) < 1e-5
    colors = np.tile(np.array([123, 140, 158, 255], dtype=np.uint8), (mesh.n_cells, 1))
    stops = np.array([[115, 79, 188], [75, 121, 217], [61, 193, 217], [97, 207, 159],
                      [232, 219, 116], [243, 151, 88], [209, 84, 110]])
    for i in range(3):
        colors[front, i] = np.interp(centers[front, 1], np.linspace(-12.5, 12.5, len(stops)), stops[:, i])
    mesh.cell_data["RGBA"] = colors


def build(source, output):
    with ZipFile(source) as old, TemporaryDirectory() as tmp:
        manifest = json.loads(old.read("manifest.json"))
        if (manifest["pack_id"], manifest["version"]) != ("opticraftstudio.defaults", "1.3.1"):
            raise ValueError("Expected Defaults 1.3.1")
        manifest["version"] = "1.4.0"
        parts = json.loads(old.read("parts.json"))
        by_type = {p["type_id"]: p for p in parts}
        for kind, thickness in (("convex", 5), ("concave", 5 + 48 - np.sqrt(48**2 - 12.7**2))):
            p = by_type[f"optics.{kind}_mirror"]
            p.update(revision=2, geometry_parameters=dict(shape="round", diameter_mm=25.4,
                     thickness_mm=float(thickness), curvature_radius_mm=48),
                     interfaces=dict(back_face=plane(5, 1), reflecting_surface=plane(0, -1)))

        cylinder = by_type["optics.cylindrical_lens"]
        cylinder.update(name="Cylindrical Lens (Vertical Axis)", revision=2)
        src = Path(tmp) / "vertical.stl"
        src.write_bytes(old.read(cylinder["assets"]["source"]["path"]))
        _, vertical = import_cad(src)
        horizontal = vertical.rotate_x(90, inplace=False)
        gr = by_type["optics.grating"]
        removed = {a["path"] for a in gr["assets"].values()}
        gr.update(revision=2, assets={})

        with ZipFile(output, "x", ZIP_DEFLATED) as out:
            for path in old.namelist():
                if path not in removed and path not in ("parts.json", "manifest.json"):
                    out.writestr(path, old.read(path))

            def add(kind, slug, number, name, solid, anchor, center, parameters, interfaces):
                part = dict(part_id="opticraftstudio.defaults."+slug, type_id=kind, revision=1,
                            brand="OpticraftStudio", brand_id="opticraftstudio", number=number,
                            name=name, geometry_parameters=parameters, interfaces=interfaces, assets={},
                            alignment=dict(anchor=anchor, optical_point=center, forward="+X", up="+Z"))
                parts.append(part)
                write(part, solid)

            def write(part, solid):
                folder = "geometry/{}/{}/".format(part["part_id"], part["revision"])
                path = Path(tmp) / "source.stl"
                solid.triangulate().clean().save(path)
                _, mesh = import_cad(path)
                alignment = Alignment.from_json(json.dumps(part["alignment"]))
                if part is gr:
                    spectrum(mesh)
                svg = top_view(SimpleNamespace(spec_label=part["name"]), mesh, alignment)
                part["provenance"] = dict(source="tools/upgrade_optics_14.py", model="Generic illustrative CAD")
                for key, filename, data in (("source", path.name, path.read_bytes()),
                                            ("mesh", "mesh.vtp", encode_mesh(mesh)),
                                            ("top_view", "top.svg", svg.encode())):
                    out.writestr(folder + filename, data)
                    part["assets"][key] = dict(path=folder + filename, sha256=hashlib.sha256(data).hexdigest())

            write(gr, grating())
            add("optics.cylindrical_lens", "cylindrical-lens-horizontal", "CylindricalLensHorizontal",
                "Cylindrical Lens (Horizontal Axis)", horizontal, [0, 0, -10], [0, 0, 0], {}, {})
            add("optics.lens", "plano-convex-lens-2inch", "DEFAULT-PCX-2IN", "2-inch Plano-Convex Lens",
                lens(), [0, 0, -25.4], [5, 0, 0],
                dict(shape="round", diameter_mm=50.8, thickness_mm=10, curvature_radius_mm=90),
                dict(back_face=plane(0, -1), optical_input=plane(0, -1), optical_output=plane(10, 1)))
            add("optomechanics.lens_mount", "lens-mount-2inch", "LensMount2inch", "2-inch Lens Mount",
                holder(), [0, 0, -31], [5, 0, 0],
                dict(optic_shape="round", optic_diameter_mm=50.8, min_optic_thickness_mm=6,
                     max_optic_thickness_mm=12, opening_diameter_mm=46), dict(optic_seat=plane(0, 1)))
            out.writestr("parts.json", json.dumps(parts, indent=2))
            out.writestr("manifest.json", json.dumps(manifest, indent=2))


if __name__ == "__main__":
    build(*sys.argv[1:])
