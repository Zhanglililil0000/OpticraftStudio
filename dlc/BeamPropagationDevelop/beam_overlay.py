"""Scene-only visualization. Calculations and probes always use real distances."""

from PySide6.QtCore import QLineF, QPointF, Qt
from PySide6.QtGui import QColor, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsPolygonItem, QGraphicsEllipseItem, QLabel

from .gaussian_beam import diameter, locate
from .media import MEDIA
from beam_ui import beam_style
from .network import propagate, saved_probes, INLINE, SPLITTERS, CURVED, mirror_foci
from .gaussian_beam import number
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


def collimation_move(view, key, axis):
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
    routes, issues = propagate(project,lines,planes=lens_planes(view))
    span = next((s for r in routes for s in r.spans if s.key==(edge,1)),None)
    if span is None:
        raise ValueError("Check the source and upstream path in Beam Profile.")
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
        delta = solve(number(params.get("f"),"focal length"))
    if span.length+delta<=1e-6:
        raise ValueError("Target is beyond the upstream optic. Adjust the path first.")
    trial = dict(lines)
    pos = ray.p2()+unit*delta
    trial[edge] = QLineF(ray.p1(),pos)
    if out:
        trial[outgoing[0].id] = QLineF(pos,out.p2())
        result, _ = propagate(project,trial,planes=lens_planes(view))
        after = next((s for r in result for s in r.spans
                      if s.edge==outgoing[0].id and s.visit in (1,6)),None)
        if after is None or abs((1/(after.q,after.sagittal)[axis]).real)>1e-8:
            raise ValueError("Check target clearance, output alignment and beam parameters.")
    return delta*unit.x(), -delta*unit.y()


class BeamOverlay:
    def __init__(self, view):
        self.view = view
        self.config = None
        self.routes = []
        self.issues = []
        self.scale = "1×"
        self.factor = 1
        self.items = []
        self.spans = []
        self.note = QLabel(view.viewport())
        self.note.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.note.setStyleSheet("background:#edf6ff;color:#15476d;padding:5px;border:1px solid #accce5")
        self.note.move(8, 8)
        self.note.hide()

    def clear(self):
        for item in self.items:
            self.view.scene().removeItem(item)
        self.items.clear()
        self.note.hide()

    def attach(self, item):
        item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        item.setZValue(5.15)
        self.view.scene().addItem(item)
        self.items.append(item)

    def message(self, text):
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setText(text)
        self.note.setMaximumWidth(max(230, self.view.viewport().width()-16))
        self.note.adjustSize()
        self.note.show()

    def refresh(self, previews=None):
        self.clear()
        self.spans = []
        self.routes, self.issues = [], []
        if not self.config or not self.view.project:
            return
        self.lines = propagation_lines(self.view, previews)
        self.planes = lens_planes(self.view,previews)
        self.routes, self.issues = propagate(self.view.project, self.lines, planes=self.planes)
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
            self.message("Beam Profile · " + self.issues[0])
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
            self.attach(item)
        label = f"Beam Ø {factor}×" + (" (Auto)" if self.scale == "Auto" else "")
        if any(s.split for s in self.spans):
            label += " · T view / T × S"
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
        self.note.setToolTip("\n".join(captions))
        if captions:
            label += "   ·   " + "   ·   ".join(captions[:3])
            if len(captions)>3:
                label += f"   +{len(captions)-3}"
        if self.issues:
            label += f"\nBeam Profile · {len(self.issues)} issue(s) · {self.issues[0]}"
        self.message(label)
