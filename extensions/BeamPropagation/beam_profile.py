"""Physical diameter profile for the active route and a lens comparison."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget
from .gaussian_beam import locate, probes


class BeamProfile(QWidget):
    picked = Signal(int, float)
    selected = Signal(int)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(375, 225)
        self.spans = ()
        self.markers = []
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def display(self, project, cfg, spans, baseline=()):
        self.project, self.cfg = project, cfg
        self.spans, self.baseline = spans, baseline
        self.update()

    def area(self):
        return QRectF(53, 52, self.width()-78, self.height()-94)

    def sample(self, event):
        rect = self.area()
        if self.spans and rect.contains(event.position()):
            s = (event.position().x()-rect.left()) / rect.width() * self.total()
            for index, span in enumerate(self.spans):
                if s <= span.start + span.length:
                    return index, max(0., s-span.start)
        return None

    def mouseMoveEvent(self, event):
        hit = self.sample(event)
        if hit:
            i, x = hit
            span = self.spans[i]
            wavelength = span.band.caption(span.nm) if span.band else f"{span.nm:g} nm"
            self.setToolTip(f"s = {span.start+x:.3f} mm  ·  {wavelength}  ·  n={span.n:g}  ·  Ø {span.sizes(x)} µm")

    def mousePressEvent(self, event):
        hits = [i for i,pt in self.markers if (event.position()-pt).manhattanLength()<9]
        if hits:
            previous = getattr(self, "last_marker", None)
            self.last_marker = hits[(hits.index(previous)+1)%len(hits)] if previous in hits else hits[0]
            self.selected.emit(self.last_marker)
            return
        hit = self.sample(event)
        if hit:
            self.picked.emit(*hit)

    def total(self):
        return self.spans[-1].start + self.spans[-1].length

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#f6f9fc"))
        if not self.spans:
            p.drawText(self.rect(), Qt.AlignCenter, "Beam Profile · Complete the path inputs")
            return
        r, total, nm = self.area(), self.total(), self.cfg["nm"]
        comparisons = self.cfg.get("comparisons",())
        peak = max(max(s.widths(x)) for group in (self.spans, self.baseline, *(g for _,g in comparisons))
                   for s in group for x in (0, s.length)) * 1.06

        def point(s, value):
            return QPointF(r.left()+s/total*r.width(), r.bottom()-value/peak*r.height())

        p.setPen(QColor("#174565"))
        dual = any(span.split for group in (self.spans,self.baseline) for span in group)
        p.drawText(10, 18, "Ø 1/e² (mm)    ·    T solid" if dual else "Beam Profile   ·   Ø 1/e² (mm)   ·   T = S")
        if dual:
            p.setPen(QColor("#007d71"))
            p.drawText(164,18,"S dashed")
        refs = dict.fromkeys(s.nm for s in self.spans if s.band)
        if refs:
            caption = "λ " + " / ".join(f"{value:g}" for value in refs) + " nm"
            right = self.width() - (135 if self.baseline else 8)
            if right - p.fontMetrics().horizontalAdvance(caption) > 230:
                p.drawText(QRectF(230,0,right-230,28),Qt.AlignRight | Qt.AlignVCenter,caption)
        if self.baseline:
            p.setPen(QColor("#a85813"))
            p.drawText(self.width()-127, 18, "– –  Saved lens")
        for i in range(5):
            y = point(0, peak*i/4).y()
            p.setPen(QColor("#dce6ef"))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(QColor("#42566a"))
            p.drawText(QRectF(0, y-10, 47, 20), Qt.AlignRight | Qt.AlignVCenter, f"{peak*i/4:.3g}")
            p.drawText(QRectF(r.left()+r.width()*i/4-25, r.bottom()+2, 50, 19),
                       Qt.AlignCenter, f"{total*i/4:.4g}")
        p.drawText(QRectF(0, self.height()-21, self.width(), 20), Qt.AlignCenter, "Distance (mm)")
        last = -100
        for span in self.spans:
            beam = self.project.beams[span.edge]
            x = point(span.start, 0).x()
            if span.visit in (2,3,4):
                p.fillRect(QRectF(x,r.top(),span.length/total*r.width(),r.height()),QColor(58,165,144,42))
            p.setPen(QColor("#b7c9d9"))
            p.drawLine(QPointF(x,r.top()), QPointF(x,r.bottom()))
            if x > last+53:
                p.setPen(QColor("#42566a"))
                key = beam.target if span.visit in (2,4) else (span.lens_id if span.visit==1 and span.lens_id else beam.source)
                title = self.project.components[key].display_label.split("  ")[0]
                p.drawText(QRectF(x-26,26,52,20),Qt.AlignCenter,
                           p.fontMetrics().elidedText(title,Qt.ElideRight,52))
                last = x
        curves = [(group,QPen(QColor(color),1.55)) for color,group in comparisons]
        for group, pen in (*curves,(self.baseline, QPen(QColor("#bf7026"), 1.7, Qt.DashLine)),
                           (self.spans, QPen(QColor("#146ca4"), 2.2))):
            for span in group:
                xs = [span.length*i/100 for i in range(101)]
                waist = -span.q.real
                if 0 <= waist <= span.length:
                    xs.append(waist)
                p.setPen(QPen(QColor("#8a42ae"),2.2) if group is self.spans and span.nm != self.spans[0].nm else pen)
                p.drawPolyline(QPolygonF([point(span.start+x, span.width(x)) for x in sorted(xs)]))
                if group is self.spans and 0 <= waist <= span.length:
                    p.drawEllipse(point(span.start+waist, span.width(waist)), 3, 3)
                if span.split:
                    waist_s = -span.sagittal.real
                    if 0 <= waist_s <= span.length:
                        xs.append(waist_s)
                    p.setPen(QPen(QColor("#007d71" if group is self.spans else pen.color()),
                                  1.8, Qt.DotLine if group is self.baseline else Qt.DashLine))
                    p.drawPolyline(QPolygonF([point(span.start+x,span.widths(x)[1]) for x in sorted(xs)]))
                    if group is self.spans and 0 <= waist_s <= span.length:
                        p.drawEllipse(point(span.start+waist_s,span.widths(waist_s)[1]),3,3)
        p.setPen(QColor("#006d61"))
        self.markers = []
        labels = []
        for index, probe in enumerate(probes(self.cfg)):
            try:
                span, x = locate(self.spans, probe)
            except ValueError:
                continue
            pt = point(span.start+x, span.width(x))
            if span.split:
                other = point(span.start+x,span.widths(x)[1])
                p.setPen(QPen(QColor("#52988a"),1,Qt.DotLine))
                p.drawLine(pt,other)
                p.setPen(QColor("#006d61"))
                if abs(span.sagittal.real+x) < abs(span.q.real+x):
                    pt,other = other,pt
                p.drawEllipse(other,3,3)
                self.markers.append((index,other))
            self.markers.append((index,pt))
            p.setBrush(QColor("#e0fff9"))
            p.drawEllipse(pt, 4, 4)
            y = pt.y()+9 if pt.y()<r.center().y() else pt.y()-35
            label = QRectF(min(pt.x()+12,r.right()-72),y,82,19)
            for shift in (0, -22, 22, -44, 44, -66, 66):
                rect = label.translated(0,shift)
                if (rect.top()>=r.top() and rect.bottom()<=r.bottom()
                        and not any(rect.intersects(prev) for prev in labels)):
                    p.drawText(rect,Qt.AlignLeft,str(probe.get("name",""))[:10])
                    labels.append(rect)
                    break
