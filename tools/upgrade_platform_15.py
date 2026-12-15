"""Generate an original square platform STEP and upgrade Defaults 1.4.0 to 1.5.0."""
from hashlib import sha256
import json
from math import cos, sin, pi
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
from OCP.BRep import BRep_Builder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism, BRepPrimAPI_MakeCylinder
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Vec
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
from OCP.TopoDS import TopoDS_Compound

from extend_default_optics import Alignment, encode_mesh, import_cad, top_view

SIDE = 48.6
HEIGHT = 17
PART_ID = "opticraftstudio.defaults.square-platform-486"


def extrude(outline, z, height):
    polygon = BRepBuilderAPI_MakePolygon()
    for x, y in outline:
        polygon.Add(gp_Pnt(x, y, z))
    polygon.Close()
    face = BRepBuilderAPI_MakeFace(polygon.Wire()).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, height)).Shape()


def cylinder(x, y, z, r, height):
    axis = gp_Ax2(gp_Pnt(x, y, z), gp_Dir(0, 0, 1))
    return BRepPrimAPI_MakeCylinder(axis, r, height).Shape()


def cut(body, cutter):
    return BRepAlgoAPI_Cut(body, cutter).Shape()


def plate(half, bevel, z, height):
    w = half - bevel
    return extrude([(-w,-half), (w,-half), (half,-w), (half,w),
                    (w,half), (-w,half), (-half,w), (-half,-w)], z, height)


def platform_step(path):
    # All details except the user-specified span are illustrative. Local Z=0
    # is the post interface. Keep all adjusters below the optical deck.
    deck = plate(SIDE / 2, 3.2, 11, HEIGHT-11)
    for x, y in [(0, 0), (-12,-12), (12,-12), (-12,12), (12,12)]:
        deck = cut(deck, cylinder(x, y, 10, 1.65, 8))
        deck = cut(deck, cylinder(x, y, HEIGHT-.45, 2.1, 1))
    frame = plate(23, 5, 0, 6)
    for x, y in [(0,0), (-12,0), (12,0)]:
        frame = cut(frame, cylinder(x, y, -1, 2.25, 8))
        frame = cut(frame, cylinder(x, y, 2.8, 4, 4))
    bodies = [deck, frame, cylinder(-16, -16, 6, 3.3, 5)]
    for x, y in [(-16,16), (16,-16)]:
        bodies.extend([cylinder(x,y,6,2.6,5), cylinder(x,y,-2,3.5,2),
                       cylinder(x,y,-3,6,1), cylinder(x,y,-9,6,1)])
        radii = [6.35, 5.85]*32
        rim = [(x+r*cos(i*pi/32), y+r*sin(i*pi/32)) for i,r in enumerate(radii)]
        bodies.append(extrude(rim, -8, 5))
    for x, y in [(0, 16), (16, 0)]:
        bodies.append(cylinder(x,y,6,1.7,5))
        bodies.extend(cylinder(x,y,6.1+i*.8,2.6,.42) for i in range(6))
    assembly = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(assembly)
    for body in bodies:
        builder.Add(assembly, body)
    writer = STEPControl_Writer()
    writer.Transfer(assembly, STEPControl_AsIs)
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise RuntimeError("STEP export failed")


def face(point, sign):
    return dict(point_mm=point, normal=[0, 0, sign], up=[1, 0, 0])


def platform(path, out):
    platform_step(path)
    _, mesh = import_cad(path)
    alignment = dict(anchor=[0,0,0], optical_point=[0,0,HEIGHT], forward="+X", up="+Z")
    name = "Square Optical Platform 48.6 mm"
    svg = top_view(SimpleNamespace(spec_label=name), mesh, Alignment.from_json(json.dumps(alignment)))
    xyz = mesh.cell_centers().points
    z = xyz[:, 2]
    rgba = np.tile(np.array([49, 59, 71, 255], dtype=np.uint8), (mesh.n_cells, 1))
    rgba[z >= 11, :3] = [64, 77, 91]
    rgba[(z > 6) & (z < 11), :3] = [162, 175, 183]
    rgba[z < 0, :3] = [42, 51, 60]
    rgba[(z < -8) | ((z < -2) & (z > -3)), :3] = [98, 115, 124]
    mesh.cell_data["RGBA"] = rgba
    assets = {}
    for role, filename, data in [("source", path.name, path.read_bytes()),
                                 ("mesh", "mesh.vtp", encode_mesh(mesh)), ("top_view", "top.svg", svg.encode())]:
        location = f"geometry/{PART_ID}/1/{filename}"
        assets[role] = dict(path=location, sha256=sha256(data).hexdigest())
        out.writestr(location, data)
    return dict(part_id=PART_ID, revision=1, type_id="optomechanics.platform",
                brand_id="opticraftstudio", brand="OpticraftStudio", number="OCS-PLT-486", name=name,
                alignment=alignment, geometry_parameters=dict(platform_width_mm=SIDE, platform_depth_mm=SIDE,
                deck_height_mm=HEIGHT), interfaces=dict(optic_seat=face([0,0,HEIGHT],1)), assets=assets,
                provenance=dict(source="tools/upgrade_platform_15.py", model="Original illustrative platform"))


def build(source, target):
    # Bottom-centre location, minimum supported rectangle and full transverse span.
    contacts = {
        "optics.beam_splitter": ([0,0,0], [15,15], 15),
        "optics.polarizing_beam_splitter": ([0,0,0], [15,15], 15),
        "optics.crystal": ([0,0,0], [10,10], 10),
        "optics.prism": ([0,3.3925,-10], [24,20.785], 20.785),
        "optics.roof_mirror": ([2,0,-12.7], [29.4,SIDE], 50.8),
        "optics.right_angle_prism": ([12.7,0,-12.7], [25.4,SIDE], 50.8),
    }
    with ZipFile(source) as old, TemporaryDirectory() as tmp:
        manifest = json.loads(old.read("manifest.json"))
        if (manifest["pack_id"], manifest["version"]) != ("opticraftstudio.defaults", "1.4.0"):
            raise ValueError("Expected OpticraftStudio Defaults 1.4.0")
        manifest["version"] = "1.5.0"
        parts = json.loads(old.read("parts.json"))
        for p in parts:
            kind = p["type_id"]
            if kind == "optics.filter":
                p["revision"] += 1
                p["geometry_parameters"] = dict(shape="round", diameter_mm=25.4, thickness_mm=3)
                p["interfaces"] = dict(back_face=dict(point_mm=[-1.5,0,0], normal=[-1,0,0], up=[0,0,1]))
            if kind in contacts:
                p["revision"] += 1
                center, support, span = contacts[kind]
                p.setdefault("interfaces", {})["back_face"] = face(center, -1)
                params = p.setdefault("geometry_parameters", dict(p.get("parameters", {})))
                params.update(platform_contact_mm=support, body_span_mm=span)
        with ZipFile(target, "x", ZIP_DEFLATED) as out:
            for name in old.namelist():
                if name not in ("manifest.json", "parts.json"):
                    out.writestr(name, old.read(name))
            parts.append(platform(Path(tmp) / "OCS-PLT-486.step", out))
            out.writestr("manifest.json", json.dumps(manifest, indent=2))
            out.writestr("parts.json", json.dumps(parts, indent=2))


if __name__ == "__main__":
    build(*sys.argv[1:])
