"""Upgrade Defaults 1.6 to 1.7 with filled plan artwork and a mirrored mount."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.gp import gp_Trsf, gp_Ax2, gp_Pnt, gp_Dir
from upgrade_mounts_16 import (
    edge, TopoDS_Compound, BRep_Builder, STEPControl_Writer, STEPControl_AsIs,
    IFSelect_RetDone, import_cad, encode_mesh,
)


def artwork(kind):
    # Local X points out of the mirror. SVG Y increases towards the left arm.
    compact = kind == 'c'
    box = '-7 -15.5 28 31' if compact else '-24.5 -25 46 52'
    flip = 'scale(1,-1)' if kind == 'r' else 'scale(1,1)'
    if kind == 'r':
        box = '-24.5 -27 46 52'
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">',
             f'<g id="opticraft-filled-plan" transform="{flip}" stroke="#283746" stroke-width=".32">']

    def plate(x,y,w,h,fill='#536676',radius=.45):
        lines.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}"/>')

    def line(x,y,u,v,color='#9babba',width=.22):
        lines.append(f'<path d="M{x} {y} L{u} {v}" stroke="{color}" stroke-width="{width}"/>')

    def ribs(x,y,w,h,count):
        for i in range(1,count):
            a = y+h*i/count
            line(x+.4,a,x+w-.4,a)

    if compact:
        for y in [-8.7,8.7]:
            plate(-5.8,y-3,2,6,'#334553')
            ribs(-5.8,y-3,2,6,6)
            plate(3.6,y-1.25,3.3,2.5,'#c8a16b')
        plate(-4,-12.7,8,25.4)
        plate(6.5,-12.7,6,25.4,'#708392')
        plate(12.5,-14.3,6.7,28.6,'#405364')
        line(13.9,-14,13.9,14)
        ribs(14.5,-14.3,4.7,28.6,32)
    else:
        for y in [-17.6,19.4]:
            plate(-18,y-3,7,6,'#a8b6bd')
            plate(-12,y-4.9,5,9.8,'#d2ae71')
            line(-10.7,y-4.6,-10.7,y+4.6,'#fff0c6',.45)
            plate(-23.1,y-6,6,12,'#374958',.7)
            ribs(-23.1,y-6,6,12,12)
            plate(7,y-2.8,5,5.6,'#b5c0c8')
        # Lighter lower rail and raised shoulder stay legible when zoomed out.
        plate(-7.5,-23.6,15,49,'#8496a3')
        plate(11.5,-23.6,4.6,49,'#9babb5')
        plate(16.1,-23.6,3.5,10.84,'#8496a3')
        plate(16.1,12.76,3.5,12.64,'#405364')
        plate(-7.5,13.4,15,12,'#405364',.8)
        plate(11.5,12.76,4.6,12.64,'#536676')
        line(-7,19.4,7,19.4)
        line(-7,-17.6,7,-17.6,'#c9d6dc')
    w = 4 if compact else 7.5
    h = 12.7 if compact else 23.6
    line(-w+.55,-h+.55,-w+.55,h-.55,'#899eac',.36)
    for radius,color in [(2.2 if compact else 3.3,'#acbbc4'),(1.45 if compact else 2.25,'#263746')]:
        lines.append(f'<circle cx="0" cy="0" r="{radius}" fill="{color}"/>')
    return (''.join(lines)+'</g></svg>').encode()


def right_hand(path):
    transform = gp_Trsf()
    transform.SetMirror(gp_Ax2(gp_Pnt(0,0,0),gp_Dir(0,1,0)))
    assembly = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(assembly)
    for body in edge():
        builder.Add(assembly,BRepBuilderAPI_Transform(body,transform,True).Shape())
    writer = STEPControl_Writer()
    writer.Transfer(assembly,STEPControl_AsIs)
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise RuntimeError('STEP export failed')
    _,mesh = import_cad(path)
    x = mesh.cell_centers().points[:,0]
    colors = np.tile(np.array([42,49,59,255],dtype=np.uint8),(len(x),1))
    colors[x>=11.5,:3] = [61,69,80]
    colors[(x>-12.1)&(x<-7.51),:3] = [197,160,99]
    colors[x>19.61,:3] = [104,111,120]
    mesh.cell_data['RGBA'] = colors
    return path.read_bytes(),encode_mesh(mesh)


def build(source,target):
    with ZipFile(source) as old, TemporaryDirectory() as tmp:
        manifest = json.loads(old.read('manifest.json'))
        if (manifest['pack_id'],manifest['version']) != ('opticraftstudio.defaults','1.6.0'):
            raise ValueError('Expected Defaults 1.6.0')
        manifest['version'] = '1.7.0'
        parts = json.loads(old.read('parts.json'))
        models = {p['number']:p for p in parts}
        left = models['OCS-MM1-E']
        right = dict(left,part_id=left['part_id']+'-r',number='OCS-MM1-E-R')
        parts.append(right)
        updated = [left,models['OCS-MM1-C'],right]
        skip = {a['path'] for p in updated for a in p['assets'].values()}
        with ZipFile(target,'x',ZIP_DEFLATED) as out:
            for name in old.namelist():
                if name not in skip and name not in ('manifest.json','parts.json'):
                    out.writestr(name,old.read(name))
            for p,kind in zip(updated,'lcr'):
                if kind != 'c':
                    p['name'] += ' - ' + ('Left' if kind=='l' else 'Right')
                if kind == 'r':
                    step,mesh = right_hand(Path(tmp)/'OCS-MM1-E-R.step')
                else:
                    p['revision'] += 1
                    step,mesh = (old.read(p['assets'][key]['path']) for key in ('source','mesh'))
                p['assets'] = {}
                p['provenance'] = dict(p['provenance'],source='tools/upgrade_mounts_17.py')
                for role,file,data in [('source',p['number']+'.step',step),('mesh','mesh.vtp',mesh),
                                       ('top_view','top.svg',artwork(kind))]:
                    location = f"geometry/{p['part_id']}/{p['revision']}/{file}"
                    p['assets'][role] = dict(path=location,sha256=sha256(data).hexdigest())
                    out.writestr(location,data)
            out.writestr('manifest.json',json.dumps(manifest,indent=2))
            out.writestr('parts.json',json.dumps(parts,indent=2))


if __name__ == '__main__':
    build(*sys.argv[1:])
