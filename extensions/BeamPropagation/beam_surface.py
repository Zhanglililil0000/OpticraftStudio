"""Sample true elliptical sections along the same planar paths as Layout."""
from PySide6.QtCore import QLineF
from schematic_symbols import component_symbol
from beam_ui import beam_style
from .network import INLINE, SPLITTERS, MEDIA, propagate, saved_probes


def rings(span, start, end, scale, stations, count=40):
    import numpy as np
    start, end = np.asarray(start,float), np.asarray(end,float)
    axis = (end-start)/np.linalg.norm(end-start)
    tangent = np.cross((0.,0.,1.),axis)
    tangent /= np.linalg.norm(tangent)
    sagittal = np.cross(axis,tangent)
    angles = np.arange(count)*(2*np.pi/count)
    x = np.asarray(stations)
    # Profile stations are XY distances. Interpolate Z with the same fraction
    # so a raised platform cannot leave the final ring short of its port.
    centers = start+(span.offset_mm+x[:,None])*(end-start)/np.linalg.norm((end-start)[:2])
    widths = np.asarray([span.widths(z) for z in x])*scale/2
    return (centers[:,None,:] + widths[:,0,None,None]*np.cos(angles)[None,:,None]*tangent
            + widths[:,1,None,None]*np.sin(angles)[None,:,None]*sagittal)


def draw(scene, project, factor, samples=None):
    import numpy as np
    import pyvista as pv
    from scene3d_effects import spectrum_rgb
    lines, points = {}, {}
    for key, visual in scene.beams.items():
        edge = visual.beam
        coords = []
        for k,port in ((edge.source,edge.exit_port),(edge.target,"input")):
            if component_symbol(project.components[k]) in INLINE | SPLITTERS | MEDIA | {"cvbg"}:
                port = "reference"
            coords.append(scene.beam_contact(k,port))
        a,b = coords
        points[key] = coords
        lines[key] = QLineF(a[0],-a[1],b[0],-b[1])
    planes = {}
    for key,part in project.components.items():
        if (part.beam_parameters or {}).get("shared_focus") and key in scene.geometries:
            x,y,z = scene.beam_contact(key,"reference")
            planes[key] = x,-y,scene.placements[key].yaw_deg
    routes, issues = propagate(project,lines,planes=planes,samples=samples)
    def endpoints(span):
        a,b = points[span.edge]
        return (points[span.return_from][1],a) if span.return_from else (a,b)

    slopes = {}
    lens_offsets = set()
    sections = {}
    for route in routes:
        for span in route.spans:
            a,b = endpoints(span)
            if abs(a[2]-b[2]) > .005:
                edge = project.beams[span.edge]
                src = project.components[edge.source].display_label
                dst = project.components[edge.target].display_label
                slopes[span.key] = f"{src} → {dst} Δz {b[2]-a[2]:+.3f} mm"
            if span.lens_id:
                distance = span.offset_mm + (span.length if span.visit==6 else 0)
                z = a[2]+(b[2]-a[2])*distance/lines[span.edge].length()
                if abs(z-scene.beam_contact(span.lens_id,"reference")[2])>.005:
                    lens_offsets.add(project.components[span.lens_id].display_label)
            sections[span.key] = span
    actors = []
    for span in sections.values():
        a,b = endpoints(span)
        stations = set(np.linspace(0.,span.length,65))
        for q in (span.q,span.sagittal):
            stations.update(x for i in (-2,-1,0,1,2) if 0<(x:=-q.real+i*q.imag)<span.length)
        data = rings(span,a,b,factor,sorted(stations))
        rows,cols,_ = data.shape
        i = np.arange((rows-1)*cols)
        j = i+1-(i%cols==cols-1)*cols
        faces = np.column_stack((np.full_like(i,4),i,j,j+cols,i+cols))
        mesh = pv.PolyData(data.reshape(-1,3),faces.ravel())
        color = beam_style(span.nm)[0]
        options = dict(color=color)
        if span.band:
            fractions = np.repeat(np.array(sorted(stations))/span.length,cols)
            mesh["spectrum"] = spectrum_rgb(span.band,fractions)
            options = dict(scalars="spectrum",rgb=True)
        actors.append(scene.plotter.add_mesh(mesh,**options,opacity=.26,lighting=False,
                      pickable=False,reset_camera=False,render=False))
        for probe in saved_probes(project):
            if span.key != (probe.get("edge"),probe.get("visit")):
                continue
            try:
                pos = span.offset(probe)
            except ValueError:
                continue
            section = rings(span,a,b,factor,[pos])[0]
            loop = pv.lines_from_points(section,close=True)
            actors.append(scene.plotter.add_mesh(loop,color="#008a78",line_width=2,
                          lighting=False,pickable=False,reset_camera=False,render=False))
    note = f"Envelope {factor}×"
    if samples:
        values = dict.fromkeys(s.nm for r in routes for s in r.spans if s.band)
        if values:
            note += " · " + ", ".join(f"{nm:g} nm" for nm in values)
    if slopes:
        note += f" · XY profile · {next(iter(slopes.values()))}"
        if len(slopes)>1:
            note += f" (+{len(slopes)-1})"
    if lens_offsets:
        note += " · Check lens height: " + ", ".join(sorted(lens_offsets))
    if issues:
        note += f" · Profile issues: {len(issues)}"
    return actors,note
