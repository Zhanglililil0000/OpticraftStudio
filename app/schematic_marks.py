"""Schematic-only annotations. A frame's interior never captures a click."""

from ui_language import ui_text
from appearance import theme_tokens
from dataclasses import replace
from uuid import uuid4

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainterPath, QPainterPathStroker, QPen
from PySide6.QtWidgets import QGraphicsItem, QInputDialog

from project import SchematicMark


class MarkItem(QGraphicsItem):
    def __init__(self, mark):
        super().__init__()
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.font = QFont()
        self.font.setPixelSize(15)
        self.set_mark(mark)

    def set_mark(self, mark):
        self.prepareGeometryChange()
        self.mark = mark
        self.setPos(mark.x, mark.y)
        self.setZValue(2 if mark.text else 1)
        self.rect = QRectF(0, 0, mark.width, mark.height)
        if mark.text:
            metrics = QFontMetricsF(self.font)
            lines = mark.text.split("\n")
            self.rect.setSize(QRectF(0, 0, max(metrics.horizontalAdvance(s) for s in lines) + 16,
                                     metrics.lineSpacing() * len(lines) + 12).size())
        self.update()

    def boundingRect(self):
        return self.rect.adjusted(-6, -6, 6, 6)

    def shape(self):
        path = QPainterPath()
        path.addRect(self.rect)
        if self.mark.text:
            return path
        stroke = QPainterPathStroker()
        stroke.setWidth(10)
        return stroke.createStroke(path)

    def paint(self, painter, option, widget=None):
        tokens = theme_tokens()
        color = QColor(tokens["accent"]) if self.isSelected() else QColor(tokens["border_strong"] if tokens["is_dark"] else "#455873")
        if self.mark.text:
            painter.setPen(QPen(color, 1 if self.isSelected() else 0.7))
            painter.setBrush(QColor(tokens["bg_card_subtle"]) if tokens["is_dark"] else QColor("#fffdf2"))
            painter.drawRoundedRect(self.rect, 4, 4)
            painter.setFont(self.font)
            painter.setPen(QColor(tokens["text_primary"]))
            metrics = QFontMetricsF(self.font)
            for i, line in enumerate(self.mark.text.split("\n")):
                painter.drawText(QPointF(8, 6 + metrics.ascent() + i * metrics.lineSpacing()), line)
        else:
            painter.setPen(QPen(color, 1.8, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(self.rect)
            if self.isSelected():
                painter.fillRect(QRectF(self.rect.right()-4, self.rect.bottom()-4, 8, 8), color)


class MarkTool:
    def __init__(self, view):
        self.view = view
        self.mode = None
        self.item = None

    def cancel(self):
        if self.item is not None:
            if self.mode == "box":
                self.view.scene().removeItem(self.item)
            else:
                self.item.set_mark(self.original)
        self.item = self.mode = None

    def edit_text(self, mark):
        text, ok = QInputDialog.getMultiLineText(self.view, ui_text("Text Box"), ui_text("Annotation"), mark.text)
        if ok and text.strip():
            self.view.markChanged.emit(replace(mark, text=text.strip()))

    def press(self, pos, item):
        self.start = pos
        if self.mode == "text":
            self.view.drawingCanceled.emit()
            self.edit_text(SchematicMark(uuid4().hex, *pos.toTuple()))
            return
        if self.mode == "box":
            self.item = MarkItem(SchematicMark(uuid4().hex, *pos.toTuple()))
            self.view.scene().addItem(self.item)
        else:
            self.item = item
            self.mode = "move"
            if not item.mark.text and (item.mapFromScene(pos) - item.rect.bottomRight()).manhattanLength() <= 10:
                self.mode = "resize"
            self.view.scene().clearSelection()
            item.setSelected(True)
        self.original = self.item.mark

    def move(self, pos):
        m = self.original
        delta = pos - self.start
        if self.mode == "box":
            r = QRectF(self.start, pos).normalized()
            m = replace(m, x=r.x(), y=r.y(), width=max(12, r.width()), height=max(12, r.height()))
        elif self.mode == "resize":
            m = replace(m, width=max(12, m.width + delta.x()), height=max(12, m.height + delta.y()))
        else:
            m = replace(m, x=m.x + delta.x(), y=m.y + delta.y())
        self.item.set_mark(m)

    def finish(self, pos):
        self.move(pos)
        mark = self.item.mark
        creating = self.mode == "box"
        self.cancel()
        self.view.drawingCanceled.emit()
        if creating or mark != self.original:
            self.view.markChanged.emit(mark)
