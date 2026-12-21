"""Interactive drawing surface for the schematic."""

from ui_language import ui_message, ui_text
from math import floor, sin
from types import SimpleNamespace

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFontMetrics, QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import (
    QComboBox, QGraphicsItem, QGraphicsScene,
    QGraphicsSimpleTextItem, QGraphicsView, QHBoxLayout, QLineEdit, QSplitter, QWidget,
)

from appearance import dynamic_phase, is_dynamic_enabled, theme_tokens
from beam_ui import BeamItem, beam_style, parse_wavelength
from project import SCHEMATIC_CARD_SIZE
from reflectors import RETROREFLECTORS, RETURN_PITCH_MM
from schematic_marks import MarkItem, MarkTool
from schematic_drag import dragged_component
from schematic_overview import SchematicOverview
from schematic_palette import ComponentPalette
from schematic_properties import SchematicInspector
from schematic_symbols import beam_port, component_symbol, symbol_renderer


SNAP_SPACINGS = (25.4, 12.7)
SYMBOL_SIZE = 46
# Existing project coordinates store the origin of the former component card.
SYMBOL_CENTER = QPointF(*(size / 2 for size in SCHEMATIC_CARD_SIZE))
SYMBOL_RECT = QRectF(-SYMBOL_SIZE / 2, -SYMBOL_SIZE / 2, SYMBOL_SIZE, SYMBOL_SIZE)
ROTATED_SYMBOL_BOUNDS = QRectF(-33, -33, 66, 66).translated(SYMBOL_CENTER)
STAGE_SYMBOL_RECT = QRectF(-46, -46, 92, 92)
STAGE_BODY_RECT = QRectF(-33, -21, 66, 42)


class SchematicScene(QGraphicsScene):
    grid_visible = True
    grid_spacing = SNAP_SPACINGS[0]

    def set_grid_visible(self, visible):
        self.grid_visible = visible
        self.invalidate(self.sceneRect(), QGraphicsScene.SceneLayer.BackgroundLayer)

    def set_grid_spacing(self, spacing):
        self.grid_spacing = spacing
        self.invalidate(self.sceneRect(), QGraphicsScene.SceneLayer.BackgroundLayer)

    def drawing_bounds(self):
        bounds = QRectF()
        for item in self.items():
            if item.isVisible() and isinstance(item.parentItem() or item, (ComponentItem, BeamItem, MarkItem)):
                bounds = bounds.united(item.sceneBoundingRect())
        return bounds

    def diagram_items(self):
        items = self.items()
        return ([item for item in items if isinstance(item, ComponentItem)],
                [item for item in items if isinstance(item, BeamItem)])

    def drawBackground(self, painter, rect):
        super().drawBackground(painter, rect)
        if not self.grid_visible:
            return
        spacing = self.grid_spacing
        scale = abs(painter.worldTransform().m11())
        if not scale:
            return
        while spacing * scale < 8:
            spacing *= 2
        painter.save()
        pen = QPen(QColor(theme_tokens()["bg_canvas_grid"]), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        pen.setCosmetic(True)
        painter.setPen(pen)
        # Batch the grid by column instead of crossing into Qt for every dot.
        rows = range(floor(rect.top() / spacing), floor(rect.bottom() / spacing) + 1)
        points = QPolygonF([QPointF(0, row * spacing) for row in rows])
        for column in range(floor(rect.left() / spacing), floor(rect.right() / spacing) + 1):
            painter.drawPoints(points.translated(column * spacing, 0))
        painter.restore()


class SchematicGlyph(QGraphicsItem):
    def __init__(self, key, angle=0):
        super().__init__()
        self.axis_letter = None
        self.set_glyph(key, angle)

    def set_glyph(self, key, angle):
        self.prepareGeometryChange()
        self.key = key
        self.angle = angle
        self.renderer = symbol_renderer(key)
        self.body = QPainterPath()
        if key in RETROREFLECTORS:
            # The stored grid point is the entrance. SVG ports (-8,-8) and
            # (-8,+8) span half the viewBox, independent of the display zoom.
            pitch = RETURN_PITCH_MM
            self.symbol_rect = QRectF(-pitch/2, -pitch/2, 2*pitch, 2*pitch)
            self.body.addRoundedRect(self.symbol_rect.adjusted(7, 2, -3, -2), 4, 4)
            transform = QTransform().translate(SYMBOL_CENTER.x(), SYMBOL_CENTER.y()).rotate(angle)
            self.body = transform.map(self.body)
            self.glyph_bounds = transform.mapRect(self.symbol_rect).adjusted(-2, -2, 2, 2)
        elif key == "translation_stage":
            self.symbol_rect = STAGE_SYMBOL_RECT
            self.body.addRoundedRect(STAGE_BODY_RECT, 3, 3)
            self.body = QTransform().translate(SYMBOL_CENTER.x(), SYMBOL_CENTER.y()).rotate(angle).map(self.body)
            self.glyph_bounds = self.body.boundingRect().adjusted(-2, -2, 2, 2)
        else:
            self.symbol_rect = SYMBOL_RECT
            self.body.addEllipse(SYMBOL_CENTER, 25, 25)
            self.glyph_bounds = ROTATED_SYMBOL_BOUNDS
        self.update()

    def set_axis_letter(self, part):
        ref = getattr(part, "model_revision", None)
        self.axis_letter = None
        if self.key == "cylindrical_lens" and ref and ref.pack_id == "opticraftstudio.defaults":
            self.axis_letter = {"opticraftstudio.defaults.cylindrical-lens": "V",
                                "opticraftstudio.defaults.cylindrical-lens-horizontal": "H"}.get(ref.part_id)
        self.update()

    def boundingRect(self):
        return self.glyph_bounds

    def paint(self, painter, option, widget=None):
        dynamic = is_dynamic_enabled() and widget is not None
        phase = dynamic_phase() if dynamic else 0.0
        pulse = 0.5 + 0.5 * sin(phase * 3.6) if dynamic else 0.0
        tokens = theme_tokens()

        # Subtle dynamic optical aura behind active/nonlinear/source components
        if dynamic:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.translate(SYMBOL_CENTER)
            painter.rotate(self.angle)
            if self.key in ("source", "beam_entry"):
                glow = QColor(tokens["highlight"])
                glow.setAlpha(int(26 + 44 * pulse))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(glow)
                r = 12.0 + 4.5 * pulse
                painter.drawEllipse(QPointF(0, 0), r, r)
            elif self.key in ("nonlinear_crystal", "crystal", "cvbg"):
                glow = QColor(tokens["highlight"] if self.key == "nonlinear_crystal" else tokens["accent"])
                glow.setAlpha(int(22 + 46 * pulse))
                painter.setPen(QPen(glow, 1.4))
                glow_fill = QColor(glow)
                glow_fill.setAlpha(int(14 + 26 * pulse))
                painter.setBrush(glow_fill)
                s = 13.0 + 3.0 * pulse
                painter.drawRoundedRect(QRectF(-s, -s * 0.72, s * 2, s * 1.44), 5, 5)
            elif self.key == "detector":
                glow = QColor(tokens["accent"])
                glow.setAlpha(int(24 + 42 * pulse))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(glow)
                r = 10.5 + 3.5 * pulse
                painter.drawEllipse(QPointF(-2, 0), r, r)
            elif self.key == "beam_dump":
                glow = QColor(tokens["highlight"])
                glow.setAlpha(int(18 + 30 * pulse))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(glow)
                painter.drawEllipse(QPointF(-3, 0), 8.5 + 2.5 * pulse, 8.5 + 2.5 * pulse)
            painter.restore()

        painter.save()
        painter.translate(SYMBOL_CENTER)
        angle = self.angle + (phase * 115.0 if (dynamic and self.key == "chopper") else 0.0)
        painter.rotate(angle)
        self.renderer.render(painter, self.symbol_rect)
        if dynamic and self.key == "translation_stage":
            # Subtle scanning indicator moving along stage axis
            offset_x = 8.5 * sin(phase * 2.4)
            dot = QColor(tokens["highlight"])
            dot.setAlpha(210)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(dot)
            painter.drawEllipse(QPointF(offset_x, 0), 2.4, 2.4)
        painter.restore()

        if self.axis_letter:
            # Keep the cylinder axis readable even when the beam changes direction.
            painter.save()
            painter.translate(SYMBOL_CENTER + QPointF(12, -21))
            painter.setPen(QPen(QColor(tokens["sym_stroke"]), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            if self.axis_letter == "H":
                painter.drawLine(0, 0, 0, 8)
                painter.drawLine(6, 0, 6, 8)
                painter.drawLine(0, 4, 6, 4)
            else:
                painter.drawLine(0, 0, 3, 8)
                painter.drawLine(3, 8, 6, 0)
            painter.restore()

    def symbol_center(self):
        return self.mapToScene(SYMBOL_CENTER)


class ComponentItem(SchematicGlyph):
    def __init__(self, part, moved):
        super().__init__(component_symbol(part), part.schematic_angle_deg)
        self.part = part
        self.moved = moved
        self.setPos(part.x, part.y)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        tokens = theme_tokens()
        self.title = self.text_item(13, tokens["text_primary"], bold=True)
        self.subtitle = self.text_item(11, tokens["text_secondary"])
        self.set_component(part)

    def refresh_theme(self):
        tokens = theme_tokens()
        self.renderer = symbol_renderer(self.key)
        self.title.setBrush(QBrush(QColor(tokens["text_primary"])))
        self.subtitle.setBrush(QBrush(QColor(tokens["text_secondary"])))
        self.update()

    def text_item(self, size, color, *, bold=False):
        text = QGraphicsSimpleTextItem(self)
        font = text.font()
        font.setPixelSize(size)
        font.setBold(bold)
        text.setFont(font)
        text.setBrush(QBrush(QColor(color)))
        text.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        return text

    def set_component(self, part):
        self.prepareGeometryChange()
        self.part = part
        self.set_glyph(component_symbol(part), part.schematic_angle_deg)
        self.set_axis_letter(part)
        self.setZValue(-3 if self.key == "translation_stage" else 0)
        self.title.setText(QFontMetrics(self.title.font()).elidedText(part.display_label, Qt.TextElideMode.ElideRight, 130))
        self.set_label_details(True, False)
        self.position_labels()
        tooltip = "\n".join(value for value in (part.caption, part.category, part.model_description, part.notes) if value)
        self.setToolTip(tooltip)
        self.setPos(part.x, part.y)

    def shape(self):
        body = QPainterPath(self.body)
        for item in self.label_items():
            body.addRect(item.mapRectToParent(item.boundingRect()))
        return body

    def boundingRect(self):
        bounds = super().boundingRect()
        for item in self.label_items():
            bounds = bounds.united(item.mapRectToParent(item.boundingRect()))
        return bounds

    def label_items(self):
        return (item for item in self.childItems() if item.isVisible())

    def set_label_details(self, number, parameters):
        purchase = self.part.optic_purchase
        lines = []
        if number and purchase and purchase.number:
            lines.append(purchase.number)
        if parameters and self.part.schematic_parameters:
            lines.append(self.part.schematic_parameters)
        text = "\n".join(lines)
        if text != self.subtitle.text() or bool(text) != self.subtitle.isVisible():
            self.prepareGeometryChange()
            self.subtitle.setText(text)
            self.subtitle.setVisible(bool(text))

    def position_labels(self, beam_strokes=(), occupied=()):
        labels = list(self.label_items())
        if not labels:
            return QRectF()
        width = max(label.boundingRect().width() for label in labels)
        height = sum(label.boundingRect().height() for label in labels)
        body = self.body.boundingRect().translated(-SYMBOL_CENTER)
        preferred = (
            QPointF(-width / 2, body.bottom() + 4),
            QPointF(body.right() + 3, -height / 2),
            QPointF(body.left() - 3 - width, -height / 2),
            QPointF(-width / 2, body.top() - 4 - height),
        )
        # Prefer nearby positions clear of both text and incident beams.
        # If all directions are blocked, expand vertically until a row is free.
        row = 0
        while True:
            free = []
            for offset in preferred:
                dy = row * (height + 5) * (-1 if offset.y() < -height / 2 else 1)
                candidate = SYMBOL_CENTER + offset + QPointF(0, dy)
                area = self.mapRectToScene(QRectF(candidate.x(), candidate.y(), width, height))
                padded = area.adjusted(-2, -2, 2, 2)
                if any(rect.intersects(padded) for rect in occupied):
                    continue
                crosses = any(stroke.intersects(padded) for stroke in beam_strokes)
                free.append((crosses, candidate, area))
                if not crosses:
                    break
            if free:
                _, placement, area = free[-1] if not free[-1][0] else free[0]
                break
            row += 1
        for label in labels:
            size = label.boundingRect().size()
            position = placement + QPointF((width - size.width()) / 2, 0)
            if label.pos() != position:
                self.prepareGeometryChange()
                label.setPos(position)
            placement += QPointF(0, size.height())
        return area

    def paint(self, painter, option, widget=None):
        if self.isSelected():
            painter.save()
            painter.setPen(QPen(QColor("#487eac"), 0, Qt.PenStyle.DashLine))
            painter.setBrush(QColor(221, 237, 253, 130))
            painter.drawPath(self.body)
            painter.restore()
        super().paint(painter, option, widget)

    def beam_anchor(self, *, outgoing):
        x, y = beam_port(self.key, outgoing)
        offset = self.symbol_rect.center() + QPointF(x, y) * (self.symbol_rect.width() / 32)
        return self.mapToScene(SYMBOL_CENTER + QTransform().rotate(self.angle).map(offset))

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.moved(self.part.id)
        elif change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            self.update()
        return super().itemChange(change, value)


class SchematicView(QGraphicsView):
    markChanged = Signal(object)
    componentPicked = Signal(str)
    componentActivated = Signal(str)
    beamActivated = Signal(str)
    placementRequested = Signal(QPointF, object)
    componentDropped = Signal(dict, QPointF, object)
    insertExistingRequested = Signal(str, QPointF, str)
    beamDrawn = Signal(str, str)
    moveRequested = Signal(dict)
    drawingCanceled = Signal()
    gestureChanged = Signal()

    def __init__(self, scene):
        super().__init__(scene)
        self.mark_tool = MarkTool(self)
        self.connecting = False
        self.snap_spacing = SNAP_SPACINGS[0]
        self.placement_preview = None
        self.beam_preview = None
        self.beam_source = None
        self.beam_target = None
        self.direct_connection = False
        self.new_beam_color = beam_style(None)[0]
        self.port_component = None
        self.component_drag = None
        self.insertion_beam = None
        self.drag_anchor = None
        self.pan_from = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.viewport().setMouseTracking(True)
        self.overview_enabled = True
        self.overview = SchematicOverview(self)
        scene.changed.connect(self.refresh_overview)

    def update_extent(self):
        self.port_component = None
        drawing = self.scene().drawing_bounds()
        self.setSceneRect(drawing.united(QRectF(0, 0, 1, 1)).adjusted(-25000, -25000, 25000, 25000))
        self.refresh_overview()

    def refresh_overview(self):
        self.overview.refresh()
        self.update_overview_visibility()

    def update_overview_visibility(self):
        self.overview.setVisible(self.overview_enabled and not self.is_drawing() and not self.overview.bounds.isEmpty())
        self.anchor_overview()

    def set_overview_enabled(self, enabled):
        self.overview_enabled = enabled
        self.update_overview_visibility()

    def anchor_overview(self):
        size = self.viewport().size()
        self.overview.move(max(0, size.width() - self.overview.width() - 10),
                           max(0, size.height() - self.overview.height() - 10))

    def viewportEvent(self, event):
        result = super().viewportEvent(event)
        if event.type() == QEvent.Type.Resize and hasattr(self, "overview"):
            self.anchor_overview()
        return result

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        if hasattr(self, "overview"):
            # The viewport scroll translates child widgets along with the scene pixels.
            self.anchor_overview()
            self.overview.update()

    def fit_drawing(self):
        bounds = self.scene().drawing_bounds()
        self.resetTransform()
        if bounds.isEmpty():
            self.centerOn(0, 0)
            return
        bounds.adjust(-28, -28, 28, 28)
        self.fitInView(bounds, Qt.AspectRatioMode.KeepAspectRatio)
        if self.transform().m11() > 1:
            self.resetTransform()
            self.centerOn(bounds.center())
        self.overview.update()

    def wheelEvent(self, event):
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if not delta:
            super().wheelEvent(event)
            return
        point = event.position().toPoint()
        self.zoom(1.2 ** (delta / 120), point)
        self.update_previews(point, event.modifiers())
        event.accept()

    def zoom(self, factor, point=None):
        if point is None:
            point = self.viewport().rect().center()
        scene_point = self.mapToScene(point)
        scale = self.transform().m11()
        target = min(3.5, max(min(0.08, scale), scale * factor))
        self.scale(target / scale, target / scale)
        center = self.mapToScene(self.viewport().rect().center())
        self.centerOn(center + scene_point - self.mapToScene(point))
        self.overview.update()

    def set_snap(self, spacing):
        self.snap_spacing = spacing
        if spacing is not None:
            self.scene().set_grid_spacing(spacing)

    def set_connecting(self, active):
        self.connecting = active
        if not active:
            self.clear_beam_preview()
        self.reset_pointer()
        if active:
            self.setFocus()

    def clear_beam_preview(self):
        self.beam_source = None
        self.beam_target = None
        if self.beam_preview is not None:
            self.scene().removeItem(self.beam_preview)
            self.beam_preview = None

    def set_beam_source(self, item, color):
        self.beam_source = item
        if self.beam_preview is None:
            self.beam_preview = self.scene().addLine(0, 0, 0, 0)
            self.beam_preview.setZValue(-2)
        self.beam_preview.setPen(QPen(QColor(color), 1.5, Qt.PenStyle.DashLine))
        self.beam_preview.hide()

    def set_placing(self, snapshot):
        if self.placement_preview is not None:
            self.scene().removeItem(self.placement_preview)
            self.placement_preview = None
        self.set_insertion_beam(None)
        if snapshot is not None:
            part = SimpleNamespace(**{"symbol": "auto", **snapshot})
            self.placement_preview = SchematicGlyph(component_symbol(part))
            self.placement_preview.set_axis_letter(part)
            self.placement_preview.setOpacity(0.55)
            self.placement_preview.setZValue(3)
            self.scene().addItem(self.placement_preview)
            self.placement_preview.hide()
            self.setFocus()
        self.reset_pointer()

    def is_drawing(self):
        return self.mark_tool.mode is not None or self.connecting or self.direct_connection or self.placement_preview is not None

    def reset_pointer(self):
        self.port_component = None
        self.update_cursor()
        self.update_overview_visibility()
        self.viewport().update()

    def update_cursor(self):
        cursor = Qt.CursorShape.ArrowCursor
        if self.pan_from is not None:
            cursor = Qt.CursorShape.ClosedHandCursor
        elif self.is_drawing():
            cursor = Qt.CursorShape.CrossCursor
        self.viewport().setCursor(cursor)

    def item_under(self, position, *, ignore=None):
        candidates = {}
        for item in self.items(position):
            root = item.parentItem() or item
            if root is not ignore and isinstance(root, (ComponentItem, BeamItem)):
                candidates.setdefault(root, None)
        if not candidates:
            return None
        first = next(iter(candidates))
        if isinstance(first, BeamItem):
            return self.beam_at_position([item for item in candidates if isinstance(item, BeamItem)], position)
        return first

    def beam_at_position(self, candidates, position):
        first = candidates[0]
        if not first.shared_path:
            return first
        endpoints = {first.beam.source, first.beam.target}
        group = [item for item in candidates if item.shared_path and {item.beam.source, item.beam.target} == endpoints]
        for hit in self.items(position):
            parent = hit.parentItem()
            if parent in group:
                return parent
        point = self.mapToScene(position)

        def distance(beam):
            delta = beam.arrow_center() - point
            return QPointF.dotProduct(delta, delta)

        return min(group, key=distance)

    def beam_under(self, position, *, ignore=None):
        if isinstance(self.item_under(position, ignore=ignore), ComponentItem):
            return None
        search = QRect(position - QPoint(9, 9), position + QPoint(9, 9))
        paths = {}
        for item in self.items(search, Qt.ItemSelectionMode.IntersectsItemBoundingRect):
            root = item.parentItem() or item
            if (isinstance(root, BeamItem) and root not in paths and not root.trace.isEmpty()
                    and ignore not in (root.source_item, root.target_item)):
                paths[root] = self.viewportTransform().map(root.trace)
        cursor = QPointF(position)
        stroker = QPainterPathStroker()
        for width in (5, 10, 18):
            stroker.setWidth(width)
            candidates = [item for item, trace in paths.items() if stroker.createStroke(trace).contains(cursor)]
            if candidates:
                return self.beam_at_position(candidates, position)
        return None

    def port_point(self, item):
        scale = self.transform().m11()
        body = item.body.boundingRect()
        if (body.width() - 4) * scale < 20:
            return None
        if item.key in RETROREFLECTORS:
            return self.mapFromScene(item.beam_anchor(outgoing=True))
        edge = item.mapToScene(QPointF(body.right() - 3, SYMBOL_CENTER.y()))
        return self.mapFromScene(edge) + QPoint(8, 0)

    def hovered_port(self, point, radius=9):
        if self.port_component is not None:
            handle = self.port_point(self.port_component)
            if handle is not None and (point - handle).manhattanLength() <= radius:
                return self.port_component
        return None

    def drawForeground(self, painter, rect):
        super().drawForeground(painter, rect)
        tokens = theme_tokens()
        if self.beam_target is not None:
            painter.setPen(QPen(QColor(tokens["accent"]), 0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(self.beam_target.mapToScene(self.beam_target.body))
        if self.port_component is not None and not self.is_drawing():
            point = self.port_point(self.port_component)
            if point is not None:
                painter.save()
                painter.resetTransform()
                painter.setPen(QPen(QColor(tokens["accent"]), 1.4))
                painter.setBrush(QColor(tokens["accent_soft"]))
                painter.drawEllipse(QPointF(point), 6, 6)
                painter.drawLine(point - QPoint(2, 0), point + QPoint(2, 0))
                painter.drawLine(point - QPoint(0, 2), point + QPoint(0, 2))
                painter.restore()

    def cancel_gestures(self):
        self.mark_tool.cancel()
        self.component_drag = None
        if self.direct_connection:
            self.direct_connection = False
            self.clear_beam_preview()
        self.set_placing(None)
        self.gestureChanged.emit()

    def dragEnterEvent(self, event):
        snapshot = dragged_component(event.mimeData())
        if snapshot is None or not event.possibleActions() & Qt.DropAction.CopyAction:
            event.ignore()
            return
        self.drawingCanceled.emit()
        self.cancel_drag()
        self.component_drag = snapshot
        self.set_placing(snapshot)
        self.update_previews(event.position().toPoint(), event.modifiers())
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        self.gestureChanged.emit()

    def dragMoveEvent(self, event):
        if self.component_drag is None:
            event.ignore()
            return
        self.update_previews(event.position().toPoint(), event.modifiers())
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def dragLeaveEvent(self, event):
        self.cancel_gestures()
        event.accept()

    def dropEvent(self, event):
        snapshot = self.component_drag
        if snapshot is None:
            event.ignore()
            return
        point = event.position().toPoint()
        beam = self.beam_under(point)
        position = self.placement_position(point, event.modifiers(), beam)
        beam_id = beam.beam.id if beam is not None else None
        self.cancel_gestures()
        self.componentDropped.emit(snapshot, position, beam_id)
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def set_insertion_beam(self, item):
        if self.insertion_beam is item:
            return
        if self.insertion_beam is not None:
            self.insertion_beam.set_insertion_preview(False)
        self.insertion_beam = item
        if item is not None:
            item.set_insertion_preview(True)

    def snapped(self, position, modifiers):
        spacing = self.snap_spacing
        if spacing is not None and not modifiers & Qt.KeyboardModifier.AltModifier:
            center = position + SYMBOL_CENTER
            return QPointF(*(round(value / spacing) * spacing for value in center.toTuple())) - SYMBOL_CENTER
        return position

    def placement_position(self, position, modifiers, beam=None):
        point = self.mapToScene(position)
        if beam is not None:
            return beam.closest_point(point) - SYMBOL_CENTER
        return self.snapped(point - SYMBOL_CENTER, modifiers)

    def update_previews(self, position, modifiers):
        if self.placement_preview is not None:
            beam = self.beam_under(position)
            self.set_insertion_beam(beam)
            self.placement_preview.setPos(self.placement_position(position, modifiers, beam))
            self.placement_preview.show()
        elif self.beam_preview is not None:
            end = self.mapToScene(position)
            start = self.beam_source.beam_anchor(outgoing=True)
            target = self.item_under(position)
            self.beam_target = None
            if isinstance(target, ComponentItem) and target is not self.beam_source:
                self.beam_target = target
                end = target.beam_anchor(outgoing=False)
            self.beam_preview.setLine(start.x(), start.y(), end.x(), end.y())
            self.beam_preview.setVisible(target is not self.beam_source and start != end)
            self.viewport().update()

    def leaveEvent(self, event):
        for preview in (self.placement_preview, self.beam_preview):
            if preview is not None:
                preview.hide()
        self.set_insertion_beam(None)
        self.beam_target = None
        self.port_component = None
        self.viewport().update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        button, point = event.button(), event.position().toPoint()
        if button == Qt.MouseButton.MiddleButton:
            self.pan_from = point
            self.update_cursor()
            event.accept()
            return
        if button == Qt.MouseButton.RightButton and self.is_drawing():
            self.drawingCanceled.emit()
            event.accept()
            return
        if button == Qt.MouseButton.LeftButton:
            top = self.itemAt(point)
            if self.mark_tool.mode or (not self.is_drawing() and isinstance(top, MarkItem)):
                self.mark_tool.press(self.mapToScene(point), top)
                event.accept()
                return
            item = self.item_under(point)
            if self.placement_preview is not None:
                beam = self.beam_under(point)
                self.placementRequested.emit(self.placement_position(point, event.modifiers(), beam),
                                             beam.beam.id if beam else None)
                event.accept()
                return
            if self.connecting:
                if isinstance(item, ComponentItem):
                    self.componentPicked.emit(item.part.id)
                    self.update_previews(point, event.modifiers())
                event.accept()
                return
            if (source := self.hovered_port(point)) is not None:
                self.direct_connection = True
                self.set_beam_source(source, self.new_beam_color)
                self.reset_pointer()
                self.update_previews(point, event.modifiers())
                self.gestureChanged.emit()
                event.accept()
                return
            if isinstance(item, BeamItem) and item.shared_path:
                self.drag_anchor = None
                if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                    item.setSelected(not item.isSelected())
                else:
                    self.scene().clearSelection()
                    item.setSelected(True)
                event.accept()
                return
            super().mousePressEvent(event)
            self.drag_anchor = item if isinstance(item, ComponentItem) and item.isSelected() else None
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        point = event.position().toPoint()
        if self.pan_from is not None:
            offset = point - self.pan_from
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - offset.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - offset.y())
            self.pan_from = point
        if self.mark_tool.item is not None:
            self.mark_tool.move(self.mapToScene(point))
            event.accept()
            return
        if self.is_drawing() or self.pan_from is not None:
            self.update_previews(point, event.modifiers())
            event.accept()
            return
        super().mouseMoveEvent(event)
        anchor = self.drag_anchor
        insertion = self.insertion_for_drag(point, event.modifiers())
        self.set_insertion_beam(insertion)
        if anchor is not None and anchor.pos() != QPointF(anchor.part.x, anchor.part.y):
            target = (self.placement_position(point, event.modifiers(), insertion) if insertion is not None
                      else self.snapped(anchor.pos(), event.modifiers()))
            offset = target - anchor.pos()
            if not offset.isNull():
                for item in self.scene().selectedItems():
                    if isinstance(item, ComponentItem):
                        item.setPos(item.pos() + offset)
        hovered = self.item_under(point) if anchor is None else None
        if not isinstance(hovered, ComponentItem):
            hovered = self.hovered_port(point, radius=14) if anchor is None else None
        if hovered is not self.port_component:
            self.port_component = hovered
            self.viewport().update()

    def insertion_for_drag(self, position, modifiers):
        anchor = self.drag_anchor
        if (anchor is not None and modifiers & Qt.KeyboardModifier.ShiftModifier
                and self.scene().selectedItems() == [anchor]
                and anchor.pos() != QPointF(anchor.part.x, anchor.part.y)):
            return self.beam_under(position, ignore=anchor)
        return None

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.mark_tool.item is not None:
            self.mark_tool.finish(self.mapToScene(event.position().toPoint()))
            event.accept()
            return
        if event.button() == Qt.MouseButton.MiddleButton and self.pan_from is not None:
            self.pan_from = None
            self.update_cursor()
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self.direct_connection:
            point = event.position().toPoint()
            target = self.item_under(point) if self.viewport().rect().contains(point) else None
            source = self.beam_source
            self.cancel_gestures()
            if isinstance(target, ComponentItem) and target is not source:
                self.beamDrawn.emit(source.part.id, target.part.id)
            event.accept()
            return
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and self.drag_anchor is not None:
            anchor = self.drag_anchor
            point = event.position().toPoint()
            insertion = self.insertion_for_drag(point, event.modifiers())
            self.drag_anchor = None
            self.set_insertion_beam(None)
            if insertion is not None:
                position = self.placement_position(point, event.modifiers(), insertion)
                self.insertExistingRequested.emit(anchor.part.id, position, insertion.beam.id)
                return
            if anchor.pos() == QPointF(anchor.part.x, anchor.part.y):
                return
            offset = self.snapped(anchor.pos(), event.modifiers()) - anchor.pos()
            positions = {}
            for item in self.scene().selectedItems():
                if isinstance(item, ComponentItem) and item.pos() != QPointF(item.part.x, item.part.y):
                    position = item.pos() + offset
                    item.setPos(position)
                    positions[item.part.id] = position.toTuple()
            if positions:
                self.moveRequested.emit(positions)

    def cancel_drag(self):
        self.set_insertion_beam(None)
        if self.drag_anchor is None:
            return
        self.drag_anchor = None
        grabbed = self.scene().mouseGrabberItem()
        if grabbed is not None:
            grabbed.ungrabMouse()
        for item in self.scene().selectedItems():
            if isinstance(item, ComponentItem):
                item.setPos(item.part.x, item.part.y)

    def mouseDoubleClickEvent(self, event):
        top = self.itemAt(event.position().toPoint())
        if isinstance(top, MarkItem) and event.button() == Qt.MouseButton.LeftButton and not self.is_drawing():
            if top.mark.text:
                self.mark_tool.edit_text(top.mark)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and not self.is_drawing():
            item = self.item_under(event.position().toPoint())
            if isinstance(item, BeamItem):
                self.beamActivated.emit(item.beam.id)
                event.accept()
                return
            if isinstance(item, ComponentItem):
                self.componentActivated.emit(item.part.id)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        drawing = self.is_drawing()
        if drawing and event.key() == Qt.Key.Key_Escape:
            self.drawingCanceled.emit()
            event.accept()
            return
        direction = {
            Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
            Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1),
        }.get(event.key())
        if not drawing and direction is not None:
            selected = [item for item in self.scene().selectedItems() if isinstance(item, ComponentItem)]
            if not selected:
                super().keyPressEvent(event)
                return
            free = event.modifiers() & Qt.KeyboardModifier.AltModifier
            step = 1 if free else (self.snap_spacing or 1)
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                step *= 5
            reference = selected[0].pos()
            destination = self.snapped(reference + QPointF(*(axis * step for axis in direction)), event.modifiers())
            delta = destination - reference
            shift = QPointF(delta.x() if direction[0] else 0, delta.y() if direction[1] else 0)
            self.moveRequested.emit({item.part.id: (item.pos() + shift).toTuple() for item in selected})
            event.accept()
            return
        super().keyPressEvent(event)


class SchematicWorkspace(QWidget):
    def __init__(self, catalog):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        self.outer_split = QSplitter(Qt.Orientation.Vertical)
        self.outer_split.setChildrenCollapsible(False)
        layout.addWidget(self.outer_split)

        self.top_split = QSplitter(Qt.Orientation.Horizontal)
        self.top_split.setChildrenCollapsible(False)
        self.outer_split.addWidget(self.top_split)

        self.browser = ComponentPalette(catalog)
        self.browser.setMinimumWidth(214)
        self.top_split.addWidget(self.browser)

        self.wavelength = QLineEdit(self)
        self.wavelength.setPlaceholderText(ui_text("e.g. 532 nm or 3.4 µm"))
        self.wavelength.setMaximumWidth(125)
        self.snap = QComboBox(self)
        self.snap.setAccessibleName(ui_text("Schematic placement snap"))
        self.snap.setToolTip(ui_text("Snap symbol centers. Hold Alt to move freely."))
        for spacing in SNAP_SPACINGS:
            self.snap.addItem(f"{spacing:g} mm", spacing)
        self.snap.addItem(ui_message("Free"), None)
        self.scene = SchematicScene(self)
        self.scene.setBackgroundBrush(QBrush(QColor(theme_tokens()["bg_canvas"])))
        self.canvas = SchematicView(self.scene)
        self.canvas.setMinimumWidth(270)
        self.snap.currentIndexChanged.connect(lambda: self.canvas.set_snap(self.snap.currentData()))
        self.wavelength.textChanged.connect(self.preview_wavelength)
        self.top_split.addWidget(self.canvas)
        self.inspector = SchematicInspector(catalog)
        self.inspector.setMinimumWidth(220)
        self.top_split.addWidget(self.inspector)
        self.top_split.setSizes([250, 890, 260])
        self.top_split.setStretchFactor(1, 1)
        self._compact_layout = False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = event.size().width()
        if not self._compact_layout and w < 1040:
            self._set_compact_layout(True)
        elif self._compact_layout and w > 1100:
            self._set_compact_layout(False)

    def _set_compact_layout(self, compact):
        self._compact_layout = compact
        if compact:
            self.outer_split.addWidget(self.inspector)
            self.inspector.setMinimumHeight(180)
            self.outer_split.setStretchFactor(0, 3)
            self.outer_split.setStretchFactor(1, 1)
            h = max(480, self.height())
            self.outer_split.setSizes([int(h * 0.68), int(h * 0.32)])
            self.top_split.setSizes([230, max(320, self.width() - 250)])
        else:
            self.inspector.setMinimumHeight(0)
            self.top_split.addWidget(self.inspector)
            self.top_split.setStretchFactor(1, 1)
            w = max(1100, self.width())
            self.top_split.setSizes([248, max(480, w - 520), 260])

    def new_beam_wavelength(self):
        return parse_wavelength(self.wavelength.text())

    def preview_wavelength(self):
        try:
            wavelength = self.new_beam_wavelength()
        except ValueError:
            wavelength = None
        self.canvas.new_beam_color = beam_style(wavelength)[0]

    def refresh_theme(self):
        tokens = theme_tokens()
        self.scene.setBackgroundBrush(QBrush(QColor(tokens["bg_canvas"])))
        self.scene.invalidate(self.scene.sceneRect(), QGraphicsScene.SceneLayer.BackgroundLayer)
        for item in self.scene.items():
            if isinstance(item, ComponentItem):
                item.refresh_theme()
            elif isinstance(item, BeamItem):
                item.sync_arrow_visibility()
                item.update()
            elif isinstance(item, MarkItem):
                item.update()
        self.browser.refresh_theme()
        self.canvas.overview.update()
        self.canvas.viewport().update()
