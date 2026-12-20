"""Interactive thumbnail of the schematic and its current viewport."""

from ui_language import ui_text
from appearance import theme_tokens
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QTransform
from PySide6.QtWidgets import QWidget


class SchematicOverview(QWidget):
    def __init__(self, canvas):
        super().__init__(canvas.viewport())
        self.canvas = canvas
        self.nodes = ()
        self.beams = ()
        self.bounds = QRectF()
        self.setFixedSize(184, 116)
        self.setAccessibleName(ui_text("Schematic Overview"))
        self.setToolTip(ui_text("Click or drag to navigate. Double-click to fit the drawing."))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hide()

    def refresh(self):
        components, beams = self.canvas.scene().diagram_items()
        self.nodes = tuple(item.symbol_center() for item in components)
        self.beams = tuple((item.trace, item.color) for item in beams if not item.trace.isEmpty())
        bounds = self.canvas.scene().drawing_bounds()
        self.bounds = bounds.adjusted(-22, -22, 22, 22) if not bounds.isEmpty() else bounds
        self.update()

    def map_area(self):
        return QRectF(self.rect()).adjusted(8, 24, -8, -8)

    def diagram_transform(self):
        if self.bounds.isEmpty():
            return QTransform()
        area = self.map_area()
        scale = min(area.width() / self.bounds.width(), area.height() / self.bounds.height())
        offset = area.center() - self.bounds.center() * scale
        return QTransform(scale, 0, 0, scale, offset.x(), offset.y())

    def paintEvent(self, event):
        tokens = theme_tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(tokens["border_default"]), 1))
        painter.setBrush(QColor(tokens["bg_card"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        painter.setPen(QColor(tokens["text_secondary"]))
        painter.drawText(QRectF(9, 3, self.width() - 18, 19), Qt.AlignmentFlag.AlignVCenter, ui_text("Overview"))
        if self.bounds.isEmpty():
            painter.end()
            return
        transform = self.diagram_transform()
        mapped_bounds = transform.mapRect(self.bounds)
        painter.setClipRect(mapped_bounds.adjusted(-1, -1, 1, 1))
        for path, color in self.beams:
            painter.setPen(QPen(color, 1))
            painter.drawPath(transform.map(path))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(tokens["text_muted"]))
        for node in self.nodes:
            painter.drawEllipse(transform.map(node), 2.2, 2.2)
        visible = self.canvas.mapToScene(self.canvas.viewport().rect()).boundingRect()
        window = transform.mapRect(visible).intersected(mapped_bounds)
        if not window.isEmpty():
            accent = QColor(tokens["accent"])
            fill = QColor(accent)
            fill.setAlpha(46)
            painter.setPen(QPen(accent, 1.2))
            painter.setBrush(fill)
            painter.drawRect(window)
        painter.end()

    def pan(self, position):
        if not self.bounds.isEmpty():
            inverse, _ = self.diagram_transform().inverted()
            point = inverse.map(position)
            self.canvas.centerOn(QPointF(min(max(point.x(), self.bounds.left()), self.bounds.right()),
                                        min(max(point.y(), self.bounds.top()), self.bounds.bottom())))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.map_area().contains(event.position()):
            self.pan(event.position())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.pan(event.position())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.canvas.fit_drawing()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)
