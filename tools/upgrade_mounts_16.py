"""Add two original 25.4 mm mounts to Defaults 1.5.0. Arguments: old pack, new pack."""
import json
import sys
from hashlib import sha256
from math import cos, sin, pi
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
from upgrade_platform_15 import (
    BRep_Builder, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon,
    BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism, TopoDS_Compound,
    STEPControl_Writer, STEPControl_AsIs, IFSelect_RetDone,
    gp_Ax2, gp_Dir, gp_Pnt, gp_Vec, cut, cylinder,
    Alignment, encode_mesh, import_cad, top_view,
)


def disk(x, y, z, radius, length):
    axis = gp_Ax2(gp_Pnt(x,y,z), gp_Dir(1,0,0))
    return BRepPrimAPI_MakeCylinder(axis, radius, length).Shape()


def slab(x, depth, points):
    polygon = BRepBuilderAPI_MakePolygon()
    for y,z in points:
        polygon.Add(gp_Pnt(x,y,z))
    polygon.Close()
    face = BRepBuilderAPI_MakeFace(polygon.Wire()).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(depth,0,0)).Shape()


def arc(y,z,r,start,end,n=12):
    return [(y+r*cos(t),z+r*sin(t)) for t in np.linspace(start,end,n+1)]


def wheel(x,y,z,r,length,flutes):
    points = []
    for i in range(2*flutes):
        radius = r - (i % 2)*.32
        angle = i*pi/flutes
        points.append((y+radius*cos(angle),z+radius*sin(angle)))
    return cut(slab(x,length,points),disk(x-.1,y,z,1.8,length+.2))


def compact():
    # Rear block and floating plate. The carrier is shown with a 5 mm optic.
    h = 15.88
    def block(x,d,b):
        outline = []
        for i,(y,z) in enumerate([(9.7,25.58),(-9.7,25.58),(-9.7,b+3),(9.7,b+3)]):
            outline += arc(y,z,3,i*pi/2,(i+1)*pi/2)
        return slab(x,d,outline)
    back = cut(block(-4,8,0),cylinder(0,0,-1,2,9))
    back = cut(back,disk(-5,0,h,2,6))
    for y in (-8.7,8.7):
        for z in (h-8.7,h+8.7):
            back = cut(back,disk(-5,y,z,1.25,10))
            yield disk(-3.4,y,z,1.2,9.9)
    for y,z in [(8.7,7.18),(-8.7,24.58)]:
        yield wheel(-5.8,y,z,3,1.8,20)
    yield back
    yield block(6.5,6,3.18)
    yield disk(12.5,0,h,14.3,2)
    yield cut(wheel(14.5,0,h,14.3,4.7,80),disk(14,0,h,12.76,7))


def edge():
    # Recessed L frame and open saddle. The upper and right edges remain free.
    outline = ([(-19.4,0),(17.6,0)] + arc(17.6,6,6,-pi/2,pi/2)
               + [(13,12),(7,18),(-9,34),(-13.4,38.4)]
               + arc(-19.4,43,6,0,pi) + arc(-19.4,6,6,pi,1.5*pi)[:-1])
    frame = cut(slab(-7.5,15,outline),disk(-8,0,25.4,16,17))
    yield cut(frame,cylinder(0,0,-1,3,10))
    yield slab(11.5,4.6,outline)
    saddle = cut(slab(16.1,3.5,outline),disk(14,0,25.4,12.76,7))
    yield saddle
    for y,z in [(-19.4,43),(17.6,6)]:
        yield disk(-12,y,z,4.9,4.5)
        yield wheel(-23.1,y,z,6,6,32)
        yield disk(-17.1,y,z,3,5.1)
        yield disk(7.5,y,z,2.8,4)
    yield disk(7.5,-19.4,6,3.5,4)
    for y,z in [(-15.2,24),(0,10.2)]:
        yield cut(disk(19.6,y,z,2.2,.4),disk(19,y,z,1,2))


def model(folder,out,small):
    code = "OCS-MM1-C" if small else "OCS-MM1-E"
    name = '1 inch ' + ('Compact' if small else 'Edge-Free') + ' Mirror Mount'
    pid = 'opticraftstudio.defaults.' + code.lower()
    path = folder / (code+'.step')
    assembly = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(assembly)
    for item in (compact() if small else edge()):
        builder.Add(assembly,item)
    writer = STEPControl_Writer()
    writer.Transfer(assembly,STEPControl_AsIs)
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise RuntimeError('STEP export failed')
    h = 15.88 if small else 25.4
    seat = [14.5 if small else 16.1,0,h]
    alignment = dict(anchor=[0,0,0], optical_point=seat, forward='+X', up='+Z')
    _, mesh = import_cad(path)
    svg = top_view(SimpleNamespace(spec_label=name),mesh,Alignment.from_json(json.dumps(alignment)))
    x = mesh.cell_centers().points[:,0]
    colors = np.tile(np.array([42,49,59,255],dtype=np.uint8),(len(x),1))
    colors[x >= (6.5 if small else 11.5),:3] = [61,69,80]
    colors[(x>4)&(x<6.5) if small else (x>-12.1)&(x<-7.51),:3] = [197,160,99]
    colors[x>19.61,:3] = [104,111,120] if not small else [61,69,80]
    mesh.cell_data['RGBA'] = colors
    assets = {}
    for role,file,data in [('source',path.name,path.read_bytes()),('mesh','mesh.vtp',encode_mesh(mesh)),
                           ('top_view','top.svg',svg.encode())]:
        location = f'geometry/{pid}/1/{file}'
        assets[role] = dict(path=location,sha256=sha256(data).hexdigest())
        out.writestr(location,data)
    params = dict(optic_shape='round',optic_diameter_mm=25.4,optic_axis_height_mm=h,
                  max_optic_thickness_mm=10 if small else 6.6)
    if small:
        params['min_optic_thickness_mm'] = 2.5
    return dict(part_id=pid,revision=1,type_id='optomechanics.mirror_mount',
                brand_id='opticraftstudio',brand='OpticraftStudio',number=code,name=name,
                geometry_parameters=params,assets=assets,alignment=alignment,
                interfaces=dict(optic_seat=dict(point_mm=seat,normal=[1,0,0],up=[0,0,1])),
                provenance=dict(source='tools/upgrade_mounts_16.py',
                                model='Illustrative design based on user dimensions; nominal 5 mm setting'))


def build(source,target):
    with ZipFile(source) as old, TemporaryDirectory() as tmp:
        manifest = json.loads(old.read('manifest.json'))
        if (manifest['pack_id'],manifest['version']) != ('opticraftstudio.defaults','1.5.0'):
            raise ValueError('Expected Defaults 1.5.0')
        manifest['version'] = '1.6.0'
        parts = json.loads(old.read('parts.json'))
        with ZipFile(target,'x',ZIP_DEFLATED) as out:
            for name in old.namelist():
                if name not in ('manifest.json','parts.json'):
                    out.writestr(name,old.read(name))
            parts.extend(model(Path(tmp),out,small) for small in (False,True))
            out.writestr('manifest.json',json.dumps(manifest,indent=2))
            out.writestr('parts.json',json.dumps(parts,indent=2))


if __name__ == '__main__':
    build(*sys.argv[1:])
