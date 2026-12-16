"""Build Defaults 1.8.0 from 1.7.0, replacing the solid return prism with a stage plate."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from upgrade_platform_15 import (SIDE, plate, cut, cylinder, face, STEPControl_Writer,
                                 STEPControl_AsIs, IFSelect_RetDone)
from extend_default_optics import Alignment, import_cad, encode_mesh, top_view
from types import SimpleNamespace
from component_pack import load_pack

PART_ID = "opticraftstudio.defaults.square-platform-486-low"
HEIGHT = 12.0


def stage_plate(folder, out):
    # Flat bottom. Recess all mounting heads from the top.
    body = plate(SIDE/2, 3.2, 0, HEIGHT)
    for x,y in [(0,0),(-12.5,-12.5),(-12.5,12.5),(12.5,-12.5),(12.5,12.5)]:
        body = cut(body, cylinder(x,y,-1,2.25,HEIGHT+2))
        body = cut(body, cylinder(x,y,HEIGHT-4.5,4,5))
    source = folder / "OCS-PLT-486-LP.step"
    writer = STEPControl_Writer()
    writer.Transfer(body, STEPControl_AsIs)
    if writer.Write(str(source)) != IFSelect_RetDone:
        raise RuntimeError("STEP export failed")
    _, mesh = import_cad(source)
    name = "Low-Profile Stage Platform 48.6 mm"
    aligned = dict(anchor=[0,0,0], optical_point=[0,0,HEIGHT], forward="+X", up="+Z")
    svg = top_view(SimpleNamespace(spec_label=name),mesh,Alignment.from_json(json.dumps(aligned)))
    assets = {}
    for role,filename,data in [("source",source.name,source.read_bytes()),
                               ("mesh","mesh.vtp",encode_mesh(mesh)),("top_view","top.svg",svg.encode())]:
        path = f"geometry/{PART_ID}/1/{filename}"
        assets[role] = dict(path=path,sha256=sha256(data).hexdigest())
        out.writestr(path,data)
    return dict(part_id=PART_ID,revision=1,type_id="optomechanics.platform",
                brand_id="opticraftstudio",brand="OpticraftStudio",number=source.stem,name=name,
                alignment=aligned,interfaces=dict(optic_seat=face([0,0,HEIGHT],1)),
                geometry_parameters=dict(platform_width_mm=SIDE,platform_depth_mm=SIDE,deck_height_mm=HEIGHT),
                assets=assets,provenance=dict(source="tools/upgrade_platform_18.py",
                model="Illustrative flat-bottom plate. Counterbores and spacing are nominal."))


def build(source, target):
    with ZipFile(source) as old, TemporaryDirectory() as tmp:
        manifest = json.loads(old.read("manifest.json"))
        if (manifest["pack_id"],manifest["version"]) != ("opticraftstudio.defaults","1.7.0"):
            raise ValueError("Expected Defaults 1.7.0")
        manifest["version"] = "1.8.0"
        parts = json.loads(old.read("parts.json"))
        removed, = [p for p in parts if p["type_id"]=="optics.right_angle_prism"]
        parts.remove(removed)
        skip = {"manifest.json","parts.json"} | {a["path"] for a in removed["assets"].values()}
        with ZipFile(target,"x",ZIP_DEFLATED) as out:
            for name in old.namelist():
                if name not in skip:
                    out.writestr(name,old.read(name))
            parts.append(stage_plate(Path(tmp),out))
            out.writestr("manifest.json",json.dumps(manifest,indent=2))
            out.writestr("parts.json",json.dumps(parts,indent=2))
    load_pack(Path(target))


if __name__=="__main__":
    build(*sys.argv[1:])
