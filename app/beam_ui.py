"""Graphics and wavelength editing for directed schematic beams."""

from ui_language import ui_text
import math
import re
from appearance import dynamic_phase, is_dynamic_enabled, theme_tokens
from schematic_symbols import component_symbol

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QLinearGradient, QBrush, QColor, QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsItem, QGraphicsPathItem, QGraphicsPolygonItem, QGraphicsSimpleTextItem, QStyleOptionGraphicsItem


def parse_wavelength(text):
    text = text.strip()
    if not text:
        return None
    match = re.fullmatch(
        r"([+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*(nm|um|[µμ]m)?",
        text, flags=re.IGNORECASE,
    )
    if not match:
        raise ValueError("Enter a wavelength in nm or µm, for example 532 nm or 3.4 µm.")
    value = float(match[1]) * (1000 if match[2] and match[2].casefold() != "nm" else 1)
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Wavelength must be positive and finite.")
    return value


def beam_style(wavelength):
    if wavelength is None:
        return "#1a458c", Qt.PenStyle.SolidLine
    for limit, color in (
        (380, "#49337e"),
        (495, "#1846a3"),
        (570, "#146c46"),
        (590, "#7a5a00"),
        (625, "#a04b14"),
        (750, "#a02529"),
    ):
        if wavelength < limit:
            return color, Qt.PenStyle.DashLine if limit == 380 else Qt.PenStyle.SolidLine
    return "#842946", Qt.PenStyle.DashLine


def spectral_brush(band, start, end, alpha=255):
    gradient = QLinearGradient(start,end)
    for i,hex_color in enumerate(band.colors):
        color = QColor(hex_color)
        color.setAlpha(alpha)
        gradient.setColorAt(i/(len(band.colors)-1),color)
    return QBrush(gradient)


class BeamItem(QGraphicsPathItem):
    def __init__(self, beam, source, target):
        super().__init__()
        self.beam = beam
        self.band = None
        self.source_item, self.target_item = source, target
        self.offset = 0
        self.shared_path = False
        self.arrow_fraction = 0.55
        self.trace = QPainterPath()
        self.insertion_preview = False
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setZValue(-1)
        self.arrow = QGraphicsPolygonItem(self)
        self.arrow.setPen(QPen(Qt.PenStyle.NoPen))
        self.arrow.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.label = QGraphicsSimpleTextItem(self)
        font = self.label.font()
        font.setPixelSize(11)
        self.label.setFont(font)
        self.label.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.refresh_beam()

    def refresh_beam(self):
        color, style = beam_style(self.beam.wavelength_nm)
        if self.band:
            color,style = "#285f78",Qt.PenStyle.SolidLine
        self.color = QColor(color)
        self.line_style = style
        self.label.setBrush(QBrush(self.color))
        self.arrow.setBrush(QBrush(self.color))
        caption = self.beam.name.strip()
        if self.band and component_symbol(self.source_item.part) in ("source","beam_entry","crystal","nonlinear_crystal","filter"):
            caption = " · ".join(filter(None,(caption,(self.band.role+" "+self.band.limits).strip())))
        self.label.setText(caption)
        self.setToolTip(self.band.label if self.band else self.beam.label or ui_text("Beam (wavelength unspecified)"))
        self.update_pen()
        self.update_geometry()

    def update_pen(self, selected=None):
        if selected is None:
            selected = self.isSelected()
        width = 4.8 if self.insertion_preview else (3.2 if selected else 2.0)
        pen = QPen(self.color, width, self.line_style)
        if self.band and not self.trace.isEmpty():
            pen.setBrush(spectral_brush(self.band,self.trace.pointAtPercent(0),self.trace.pointAtPercent(1)))
            pen.setWidthF(width+1)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        self.setPen(pen)

    def set_insertion_preview(self, active):
        if self.insertion_preview != active:
            self.insertion_preview = active
            self.update_pen()

    def update_geometry(self):
        start = self.source_item.beam_anchor(outgoing=True)
        end = self.target_item.beam_anchor(outgoing=False)
        if self.shared_path:
            start = (start + self.source_item.beam_anchor(outgoing=False)) / 2
            end = (end + self.target_item.beam_anchor(outgoing=True)) / 2
        direction = end - start
        length = math.hypot(direction.x(), direction.y())
        if not length:
            self.trace = QPainterPath()
            self.setPath(self.trace)
            self.label.hide()
            self.arrow.hide()
            return
        normal = QPointF(-direction.y() / length, direction.x() / length)
        self.trace = QPainterPath(start)
        if self.offset:
            self.trace.quadTo((start + end) / 2 + normal * self.offset, end)
        else:
            self.trace.lineTo(end)
        self.setPath(self.trace)
        if self.band:
            self.update_pen()
        self.place_label(self.trace, normal, self.source_item.sceneBoundingRect(), self.target_item.sceneBoundingRect())
        self.place_arrow(length)

    def place_arrow(self, length):
        self._has_arrow = length >= 26
        self.arrow.setVisible(self._has_arrow and not is_dynamic_enabled())
        if not self._has_arrow:
            return
        fraction = self.arrow_fraction
        center = self.arrow_center()
        tangent = self.trace.pointAtPercent(fraction + 0.02) - self.trace.pointAtPercent(fraction - 0.02)
        forward = tangent / math.hypot(tangent.x(), tangent.y())
        side = QPointF(-forward.y(), forward.x())
        scale = min(1., length * abs(0.5 - fraction) / 7.5) if self.shared_path else 1.
        self.arrow.setPolygon(QPolygonF([
            center + forward * (7 * scale),
            center - (forward * 5 - side * 4) * scale,
            center - (forward * 5 + side * 4) * scale,
        ]))

    def arrow_center(self):
        return self.trace.pointAtPercent(self.arrow_fraction)

    def closest_point(self, point):
        best = self.trace.pointAtPercent(0.5)
        best_distance = float("inf")
        for polygon in self.trace.toSubpathPolygons():
            vertices = list(polygon)
            for start, end in zip(vertices, vertices[1:]):
                segment = end - start
                square = QPointF.dotProduct(segment, segment)
                if not square:
                    continue
                fraction = min(1, max(0, QPointF.dotProduct(point - start, segment) / square))
                candidate = start + segment * fraction
                offset = candidate - point
                distance = QPointF.dotProduct(offset, offset)
                if distance < best_distance:
                    best, best_distance = candidate, distance
        return best

    def place_label(self, curve, normal, source, target):
        name = self.label.text()
        self.label.setVisible(bool(name))
        if not name:
            return
        # Reciprocal labels follow their arrows on opposite sides of the shared line.
        if self.offset < 0 or (self.offset == 0 and not self.shared_path
                               and (normal.y() > 0 or normal.y() == 0 and normal.x() < 0)):
            normal = -normal
        size = self.label.boundingRect().size()
        half = QPointF(size.width() / 2, size.height() / 2)
        sides = (normal, -normal, QPointF(1, 0), QPointF(-1, 0), QPointF(0, -1), QPointF(0, 1))
        scene = self.scene()
        offsets = [side * (5 + abs(side.x()) * half.x() + abs(side.y()) * half.y()) for side in sides]
        positions = (self.arrow_fraction, 0.5, 1 - self.arrow_fraction) if self.shared_path else (0.5, 0.35, 0.65)
        for gap in (0, 14, 30, 60):
            for fraction in positions:
                point = curve.pointAtPercent(fraction)
                for side, offset in zip(sides, offsets):
                    origin = point + offset + side * gap - half
                    area = QRectF(origin, size).adjusted(-2, -2, 2, 2)
                    if source.intersects(area) or target.intersects(area):
                        continue
                    if scene is not None and any(item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable
                                                 for item in scene.items(area)):
                        continue
                    self.label.setPos(origin)
                    return
        self.label.setPos(curve.pointAtPercent(positions[0]) + offsets[0] - half)

    def shape(self):
        stroker = QPainterPathStroker()
        stroker.setWidth(12)
        return stroker.createStroke(self.path())

    def boundingRect(self):
        return super().boundingRect().adjusted(-10, -10, 10, 10)

    def sync_arrow_visibility(self):
        self.arrow.setVisible(getattr(self, "_has_arrow", True) and not is_dynamic_enabled())

    def paint(self, painter, option, widget=None):
        if self.trace.isEmpty():
            return
        dynamic = is_dynamic_enabled() and widget is not None
        self.arrow.setVisible(getattr(self, "_has_arrow", True) and not dynamic)
        if not dynamic:
            super().paint(painter, option, widget)
            return

        phase = dynamic_phase()
        is_dark = theme_tokens()["is_dark"]
        base_pen = QPen(self.pen())
        base_w = max(2.0, base_pen.widthF())

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        # 1. Dual-layer soft photonic outer beam glow
        outer_halo = QColor(self.color)
        outer_halo.setAlpha(54 if is_dark else 26)
        painter.setPen(QPen(outer_halo, base_w + 8.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(self.trace)

        halo = QColor(self.color)
        halo.setAlpha(108 if is_dark else 52)
        painter.setPen(QPen(halo, base_w + 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(self.trace)

        # 2. Pure continuous flowing laser pulse wave (no center dashes)
        p0 = self.trace.pointAtPercent(0.0)
        p1 = self.trace.pointAtPercent(1.0)
        dx, dy = p1.x() - p0.x(), p1.y() - p0.y()
        dist = math.hypot(dx, dy) or 1.0
        ux, uy = dx / dist, dy / dist
        wave_len = 72.0
        shift = (phase * 82.0) % wave_len
        g_start = QPointF(p0.x() + ux * shift, p0.y() + uy * shift)
        g_end = QPointF(g_start.x() + ux * wave_len, g_start.y() + uy * wave_len)

        wave_grad = QLinearGradient(g_start, g_end)
        wave_grad.setSpread(QLinearGradient.Spread.RepeatSpread)
        c_base = QColor(self.color)
        c_mid = QColor(self.color).lighter(145 if is_dark else 128)
        c_peak = QColor("#ffffff") if is_dark else QColor(self.color).lighter(185)
        c_peak.setAlpha(248)
        wave_grad.setColorAt(0.00, c_base)
        wave_grad.setColorAt(0.48, c_base)
        wave_grad.setColorAt(0.76, c_mid)
        wave_grad.setColorAt(0.89, c_peak)
        wave_grad.setColorAt(0.96, c_mid)
        wave_grad.setColorAt(1.00, c_base)

        flow_pen = QPen(QBrush(wave_grad), base_w + 0.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(flow_pen)
        painter.drawPath(self.trace)

        painter.restore()

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            self.update_pen(value)
            self.setZValue(-0.9 if value else -1)
        return super().itemChange(change, value)



