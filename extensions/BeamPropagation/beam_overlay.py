"""Scene-only visualization. Calculations and probes always use real distances."""

from PySide6.QtCore import QLineF, QPointF, Qt
from PySide6.QtGui import QColor, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsPolygonItem, QGraphicsEllipseItem

from .gaussian_beam import diameter, locate
from .media import MEDIA
from .beam_spectrum import band_from, WLG
from beam_ui import beam_style, spectral_brush
from .network import propagate, saved_probes, INLINE, SPLITTERS, CURVED, mirror_foci
from .gaussian_beam import number
from .dispersion import optical_value
from math import remainder, sqrt
from schematic_symbols import component_symbol


def propagation_lines(view, previews=None):
    # A thin lens has one reference plane even if CAD ports lie on opposite faces.
    previews = previews or {}
    lines = {}
    for key, item in view.beam_items.items():
        beam = view.project.beams.get(key)
        if not beam:
            continue
        line = item.line()
        for k, put in ((beam.source, line.setP1), (beam.target, line.setP2)):
            if component_symbol(view.project.components[k]) in INLINE | SPLITTERS | MEDIA | {"cvbg"}:
                pose = previews.get(k, view.project.placements.get(k))
                if pose:
                    put(view.optical_board_position(k, pose, "reference"))
        lines[key] = line
    return lines


def lens_planes(view, previews=None):
    planes = {}
    for k, part in view.project.components.items():
        if (part.beam_parameters or {}).get("shared_focus"):
            pose = (previews or {}).get(k,view.project.placements.get(k))
            if pose:
                point = view.optical_board_position(k,pose,"reference")
                planes[k] = point.x(),point.y(),pose.yaw_deg
    return planes


def collimation_case(view, key, axis, samples):
    """Solve Re(1/q_out)=0 on the broad-waist branch along the incident axis."""
    project = view.project
    part = project.components[key]
    kind = component_symbol(part)
    params = part.beam_parameters or {}
    incoming = [e for e in project.beams.values() if e.target==key]
    outgoing = [e for e in project.beams.values() if e.source==key]
    if len(incoming)!=1 or len(outgoing)>1 or params.get("shared_focus"):
        raise ValueError("Collimation needs one unambiguous incoming beam.")
    lines = propagation_lines(view)
    edge = incoming[0].id
    ray = lines.get(edge)
    if not ray or ray.length()<1e-6:
        raise ValueError("Place the upstream optic first.")
    routes, issues = propagate(project,lines,planes=lens_planes(view),samples=samples)
    span = next((s for r in routes for s in r.spans if s.key==(edge,1)),None)
    if span is None:
        raise ValueError(next((msg for msg in issues if "dispersion range" in msg),
                              "Check the source and upstream path in Beam Profile."))
    if params.get("conflict"):
        raise ValueError("Confirm the focal length in Properties.")
    if kind=="cylindrical_lens":
        axis = params.get("cylinder_axis",0)
    q = (span.q,span.sagittal)[axis]+span.length
    unit = (ray.p2()-ray.p1())/ray.length()
    out = lines.get(outgoing[0].id) if outgoing else None
    if outgoing and not out:
        raise ValueError("Place the downstream optic first.")

    def solve(f):
        if abs(f)<1e-6 or abs(f)<2*q.imag-1e-10:
            raise ValueError(f"No flat wavefront solution. Need |f| ≥ {2*q.imag:.3f} mm.")
        # x² - f x + zR² = 0. The root near zero gives a tight focus.
        return (f+(1 if f>0 else -1)*sqrt(max(0,f*f-4*q.imag*q.imag)))/2-q.real

    if kind in CURVED:
        if not out:
            raise ValueError("A curved mirror needs a drawn reflection.")
        # Moving a mirror changes its turn to the fixed next optic.
        delta = 0.
        for _ in range(64):
            reflected = QLineF(ray.p2()+unit*delta,out.p2())
            turn = remainder(reflected.angle()-ray.angle(),360)
            f = mirror_foci(kind,params,turn)[axis]
            candidate = solve(f)
            if abs(candidate-delta)<1e-8:
                break
            delta = candidate
        else:
            raise ValueError("No stable mirror position. Check the reflected direction.")
    else:
        delta = solve(number(optical_value(part,"f",span.nm),"focal length"))
    def residual(shift):
        if kind in CURVED:
            reflected = QLineF(ray.p2()+unit*shift,out.p2())
            turn = remainder(reflected.angle()-ray.angle(),360)
            focal = mirror_foci(kind,params,turn)[axis]
        else:
            focal = optical_value(part,"f",span.nm)
        return (1/(q+shift)).real-1/focal

    def check(shift):
        if span.length+shift<=1e-6:
            raise ValueError("Target is beyond the upstream optic. Adjust the path first.")
        if not out:
            return
        trial = dict(lines)
        pos = ray.p2()+unit*shift
        trial[edge] = QLineF(ray.p1(),pos)
        trial[outgoing[0].id] = QLineF(pos,out.p2())
        result, warnings = propagate(project,trial,planes=lens_planes(view),samples=samples)
        after = next((s for r in result for s in r.spans
                      if s.edge==outgoing[0].id and s.visit in (1,6)),None)
        if after is None or abs((1/(after.q,after.sagittal)[axis]).real-residual(shift))>1e-8:
            raise ValueError(next((v for v in warnings if "dispersion range" in v),
                                  "Check target clearance, output alignment and beam parameters."))
    return delta,unit,residual,check


def collimation_move(view,key,axis,samples=None):
    if samples is None:
        samples = getattr(view.envelope,"samples",{})
    delta,unit,residual,check = collimation_case(view,key,axis,samples)
    check(delta)
    return delta*unit.x(),-delta*unit.y()


def compromise(view,key,axis,band,weights):
    """Minimize weighted mean square exit curvature between the individual broad-waist solutions."""
    from math import isfinite
    if not 1<=len(weights)<=7 or len({nm for nm,w in weights})!=len(weights):
        raise ValueError("Use 1–7 distinct wavelengths.")
    cases = []
    for nm,w in weights:
        if not band.contains(nm) or not isfinite(w) or not 0<w<=1e9:
            raise ValueError(f"Use wavelengths in {band.limits} and positive weights ≤ 1e9.")
        samples = {**view.envelope.samples,band.origin:band.paired(nm)}
        try:
            delta,unit,residual,check = collimation_case(view,key,axis,samples)
        except ValueError as exc:
            raise ValueError(f"{nm:g} nm · {exc}") from exc
        cases.append((nm,w,delta,residual,check))

    def cost(x):
        return sum(w*residual(x)**2 for _,w,_,residual,_ in cases)

    roots = [case[2] for case in cases]
    lo,hi = min(roots),max(roots)
    step = (hi-lo)/128
    best = min(roots+[lo+i*step for i in range(129)],key=cost)
    a,b = max(lo,best-step),min(hi,best+step)
    for _ in range(60):
        if b-a<1e-10:
            break
        l,r = (2*a+b)/3,(a+2*b)/3
        if cost(l)<cost(r):
            b = r
        else:
            a = l
    shift = min(best,(a+b)/2,key=cost)
    rows = []
    for nm,w,individual,residual,check in cases:
        check(shift)
        rows.append((nm,w,individual,1000*residual(shift)))
    return shift*unit.x(),-shift*unit.y(),shift,rows


class BeamOverlay:
    def __init__(self, view):
        self.view = view
        self.samples = {}
        self.config = None
        self.routes = []
        self.issues = []
        self.scale = "1×"
        self.factor = 1
        self.items = []
        self.spans = []
        self.details = ""
        self.details_changed = None

    def clear(self):
        for item in self.items:
            self.view.scene().removeItem(item)
        self.items.clear()
        self.details = ""

    def attach(self, item):
        item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        item.setZValue(5.15)
        self.view.scene().addItem(item)
        self.items.append(item)

    def message(self, text):
        self.details = text
        if self.details_changed:
            self.details_changed()

    def refresh(self, previews=None):
        self.clear()
        self.spans = []
        self.routes, self.issues = [], []
        if not self.config or not self.view.project:
            return
        # Discard stale viewing choices after editing the source, never saved probes.
        if not previews:
            for key,nm in list(self.samples.items()):
                part = self.view.project.components.get(key)
                cfg = (part.beam_parameters or {}) if part else {}
                try:
                    band = band_from(cfg,wlg=cfg.get("process")==WLG)
                except ValueError:
                    band = None
                if not band or not band.contains(nm):
                    del self.samples[key]
        self.lines = propagation_lines(self.view, previews)
        self.planes = lens_planes(self.view,previews)
        self.routes, self.issues = propagate(self.view.project, self.lines, planes=self.planes,samples=self.samples)
        by_edge = {s.key: s for r in self.routes for s in r.spans}
        self.spans = list(by_edge.values())
        self.segments = {}
        for s in self.spans:
            line = self.lines[s.edge]
            if s.return_from:
                line = QLineF(self.lines[s.return_from].p2(), line.p1())
            self.segments[s.key] = QLineF(line.pointAt(s.offset_mm/line.length()),
                                          line.pointAt((s.offset_mm+s.length)/line.length()))
        if not self.spans:
            self.message("\n".join(self.issues))
            return
        self.draw()

    def draw(self, zoom_only=False):
        if not self.spans or (zoom_only and self.scale != "Auto"):
            return
        factor = self.scale
        if factor == "Auto":
            width = max(max(s.widths(x)) for s in self.spans for x in (0, s.length))
            pixels = width * self.view.transform().m11()
            factor = min((1, 2, 5, 10, 20), key=lambda n: abs(n * pixels - 18))
        else:
            factor = int(factor[:-1])
        if zoom_only and self.factor == factor:
            return
        previous = self.factor
        self.factor = factor
        if previous != factor:
            self.view.envelopeScaleChanged.emit()
        self.clear()
        for span in self.spans:
            nm = span.nm/span.n
            beam = self.view.beam_items[span.edge]
            line = self.segments[span.key]
            normal = QPointF(-line.dy(), line.dx()) / span.length
            samples = [span.length * i / 64 for i in range(65)]
            # Include narrow waists even between the regular drawing samples.
            samples.extend(x for k in (-2, -1, 0, 1, 2)
                           if 0 < (x := -span.q.real + k * span.q.imag) < span.length)
            upper, lower = [], []
            for x in sorted(samples):
                point = line.pointAt(x / span.length)
                offset = normal * (diameter(span.q + x, nm) * factor / 2)
                upper.append(point + offset)
                lower.append(point - offset)
            item = QGraphicsPolygonItem(QPolygonF(upper + lower[::-1]))
            color = QColor(beam_style(span.nm)[0])
            color.setAlpha(155)
            item.setPen(QPen(color, 0))
            color.setAlpha(56)
            item.setBrush(color)
            if span.band:
                item.setBrush(spectral_brush(span.band,line.p1(),line.p2(),83))
                item.setPen(QPen(spectral_brush(span.band,line.p1(),line.p2(),175),0))
            self.attach(item)
        label = f"Beam Ø {factor}×" + (" (Auto)" if self.scale == "Auto" else "")
        if any(s.split for s in self.spans):
            label += " · T view / T × S"
        for band,nm in dict.fromkeys((s.band,s.nm) for s in self.spans if s.band):
            label += "\n" + band.caption(nm)
        captions = []
        for probe in saved_probes(self.view.project):
            try:
                span, x = locate(self.spans, probe)
                nm = span.nm/span.n
                p = self.segments[span.key].pointAt(x / span.length)
                marker = QGraphicsEllipseItem(-6, -6, 12, 12)
                marker.setFlag(marker.GraphicsItemFlag.ItemIgnoresTransformations)
                marker.setPos(p)
                marker.setPen(QPen(QColor("#006a65"), 2))
                marker.setBrush(QColor("#ecfffa"))
                marker.setToolTip(str(probe.get("name", "Probe")))
                self.attach(marker)
                marker.setZValue(9)
                captions.append(f"{probe.get('name', 'Probe')} Ø {span.sizes(x)} µm")
            except ValueError as error:
                captions.append(f"{probe.get('name', 'Probe')} · {error}")
        if captions:
            label += "\n\n" + "\n".join(captions)
        if self.issues:
            label += "\n\n" + "\n".join(self.issues)
        self.message(label)
