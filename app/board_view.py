"""Shared true-scale table drawing and Layout canvas interaction."""

from ui_language import ui_message, ui_text
from dataclasses import dataclass, field, replace
from math import ceil, dist

from PySide6.QtCore import QLineF, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication, QGraphicsEllipseItem, QGraphicsItem, QGraphicsLineItem, QGraphicsPathItem, QGraphicsPolygonItem,
    QGraphicsRectItem, QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsView, QRubberBand,
)

from appearance import dynamic_phase, is_dynamic_enabled, theme_tokens
from asset_library import aligned_top_view, svg_renderer
from beam_ui import beam_style, spectral_brush
from feature_loader import EmptyOverlay
from catalog_ui import USER_DATA
from hole_grid import GRID_TOLERANCE_MM, nearest_axis_position
from library_types import model_key
from mirror_assembly import assembly_models, metadata_for
from placement_geometry import (PLACEHOLDER_OPTICAL_POINT, POST_RADIUS_MM, has_post, minimum_beam_height,
                                mounting_origin, optical_placement, table_point)
from project import MOUNT_REFERENCE, OPTICAL_REFERENCE, PLACEHOLDER_XY_BOUNDS, Placement
from schematic_symbols import component_symbol
from stage_motion import stage_body
from table_dimensions import DimensionPoint, DimensionReading, dimension_value


INK = "#27343b"
ACCENT = "#175790"
WARNING = "#ba3e32"
DIMENSION_INK = "#226663"
NO_PEN = QPen(Qt.PenStyle.NoPen)


def stroke(color, width=1, style=Qt.PenStyle.SolidLine):
    pen = QPen(QColor(color), width, style)
    pen.setCosmetic(True)
    return pen


class BoardScene(QGraphicsScene):
    def __init__(self, parent):
        super().__init__(parent)
        self.board = QRectF()
        self.staging = QRectF()
        self.hole_axes = (), ()
        self.refresh_theme()

    def refresh_theme(self):
        self.setBackgroundBrush(QColor(theme_tokens()["board_bg"]))
        self.invalidate(self.sceneRect(), QGraphicsScene.SceneLayer.BackgroundLayer)

    def set_table(self, project):
        width, depth = project.board_width_mm, project.board_height_mm
        self.board = QRectF(0, 0, width, depth)
        self.hole_pitch_mm = project.hole_grid.pitch_mm
        x_coords, y_coords = project.hole_grid.hole_axes(width, depth)
        self.hole_axes = x_coords, tuple(depth - y for y in y_coords)

    def drawBackground(self, painter, rect):
        super().drawBackground(painter, rect)
        tokens = theme_tokens()
        painter.fillRect(self.board, QColor(tokens["board_surface"]))
        visible = self.board.intersected(rect)
        scale = painter.worldTransform().m11()
        if not visible.isEmpty() and self.hole_pitch_mm * scale >= 8:
            pitch = self.hole_pitch_mm
            painter.setPen(stroke(tokens["board_hole_near"] if pitch * scale >= 25 else tokens["board_hole_far"]))
            radius = max(1.2, 1.3 / scale)
            x_coords, y_coords = self.hole_axes
            visible_y = tuple(y for y in y_coords if visible.top() - radius <= y <= visible.bottom() + radius)
            painter.save()
            painter.setClipRect(self.board, Qt.ClipOperation.IntersectClip)
            for x in x_coords:
                if visible.left() - radius <= x <= visible.right() + radius:
                    for y in visible_y:
                        painter.drawEllipse(QPointF(x, y), radius, radius)
            painter.restore()
        painter.setPen(stroke(tokens["board_border"], 1.3))
        painter.drawRect(self.board)
        if not self.staging.isEmpty():
            painter.fillRect(self.staging, QColor(tokens["staging_bg"]))
            painter.setPen(stroke(tokens["staging_border"], 1, Qt.PenStyle.DashLine))
            painter.drawRect(self.staging)


class BoardPart(QGraphicsItem):
    def __init__(self, part_id):
        super().__init__()
        self.setData(USER_DATA, part_id)
        self.layer = 2
        self.setZValue(self.layer)
        self.layers = []
        self.source_shapes = None
        self.stage_position_mm = 0.0
        self.post = False
        self.outline = QPainterPath()
        self.placeholder = QPainterPath()
        self.bounds = QRectF()
        self.highlight = False
        self.clash = False
        self.staged = False

    def set_body(self, shapes, *, post=False, stage_position_mm=0.0):
        if shapes == self.source_shapes and post == self.post and stage_position_mm == self.stage_position_mm:
            return
        self.prepareGeometryChange()
        self.source_shapes = shapes
        self.stage_position_mm = stage_position_mm
        self.post = post
        self.layers.clear()
        self.outline = QPainterPath()
        self.placeholder = QPainterPath()
        self.bounds = QRectF()
        for footprint, renderer, seated, moving in shapes:
            shift = stage_position_mm if moving else 0.0
            body = QPainterPath()
            body.addPolygon(QPolygonF([QPointF(x + shift, -y) for x, y in footprint]))
            body.closeSubpath()
            self.outline = self.outline.united(body)
            self.bounds = self.bounds.united(body.boundingRect())
            drawing = renderer.viewBoxF().translated(shift, 0) if renderer is not None else None
            if drawing is not None:
                self.bounds = self.bounds.united(drawing)
            self.layers.append((body, renderer, drawing, seated or moving))
        if not self.layers:
            left, right, bottom, top = PLACEHOLDER_XY_BOUNDS
            self.bounds = QRectF(left, -top, right - left, top - bottom)
            self.placeholder.addRoundedRect(self.bounds, 2, 2)
            self.outline = QPainterPath(self.placeholder)
        if post:
            rod = QPainterPath()
            rod.addEllipse(QPointF(), POST_RADIUS_MM, POST_RADIUS_MM)
            self.outline = self.outline.united(rod)
            self.bounds = self.bounds.united(rod.boundingRect())
        self.bounds = self.bounds.adjusted(-1, -1, 1, 1)
        self.update()

    def boundingRect(self):
        return self.bounds

    def shape(self):
        return self.outline

    def ink_bounds(self):
        return self.sceneBoundingRect()

    def set_layer(self, layer):
        self.layer = layer
        self.setZValue(layer + int(self.highlight))

    def set_state(self, *, highlight, clash, staged):
        if (highlight, clash, staged) != (self.highlight, self.clash, self.staged):
            self.highlight, self.clash, self.staged = highlight, clash, staged
            self.setZValue(self.layer + int(highlight))
            self.update()

    def paint(self, painter, option, widget=None):
        painter.save()
        if self.staged:
            painter.setOpacity(0.78)
        if self.post:
            painter.setPen(stroke("#85939b"))
            painter.setBrush(QColor("#e0e7ea"))
            painter.drawEllipse(QPointF(), POST_RADIUS_MM, POST_RADIUS_MM)
        for body, renderer, drawing, seated in self.layers:
            painter.setPen(stroke("#64757b"))
            painter.setBrush(QColor("#b5d5df" if seated else "#c9d0d1"))
            # Filled plans preserve gaps between adjusters. Keep the convex
            # outline for picking, clearance checks and selection highlighting.
            if renderer is None or not renderer.elementExists("opticraft-filled-plan"):
                painter.drawPath(body)
            if renderer is not None:
                renderer.render(painter, drawing)
        if not self.layers:
            tokens = theme_tokens()
            if tokens["is_dark"]:
                painter.setPen(stroke("#6482aa", 1.3, Qt.PenStyle.DashLine))
                painter.setBrush(QColor("#1a2842"))
            else:
                painter.setPen(stroke("#7a6d60", 1.3, Qt.PenStyle.DashLine))
                painter.setBrush(QColor("#eee7dc"))
            painter.drawPath(self.placeholder)
            painter.drawLine(QPointF(-4, 0), QPointF(4, 0))
            painter.drawLine(QPointF(0, -4), QPointF(0, 4))
        if self.highlight or self.clash:
            tokens = theme_tokens()
            painter.setPen(stroke(WARNING if self.clash else tokens["accent"], 1.8,
                                  Qt.PenStyle.DashLine if self.clash else Qt.PenStyle.SolidLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(self.outline)
        painter.restore()


class BoardText(QGraphicsSimpleTextItem):
    def __init__(self, pixels=12, bold=True, color=INK):
        super().__init__()
        font = QFont()
        font.setPixelSize(pixels)
        font.setBold(bold)
        self.setFont(font)
        self.setBrush(QColor(color))
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        self.setZValue(5.5)

    def set_pixel_size(self, pixels):
        font = self.font()
        if font.pixelSize() != pixels:
            font.setPixelSize(pixels)
            self.setFont(font)


class BoardBeam(QGraphicsLineItem):
    def __init__(self):
        super().__init__()
        # Selected stage payloads reach layer 5. Draw through their mount
        # artwork to the optical port, below labels and interaction markers.
        self.setZValue(5.25)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.arrow = QGraphicsPolygonItem(QPolygonF([QPointF(5, 0), QPointF(-4, -3), QPointF(-4, 3)]), self)
        self.arrow.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        self.arrow.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.arrow.setPen(NO_PEN)
        self.arrow_fraction = 0.56
        self.band = None
        self._beam_color = QColor("#1a458c")

    def update_beam(self, beam, line, band=None):
        self.band = band
        color, style = beam_style(beam.wavelength_nm)
        self._beam_color = QColor("#285f78" if band else color)
        self.setPen(stroke(color, 2, style))
        self.arrow.setBrush(QColor(color))
        self.setToolTip(band.label if band else beam.label or ui_text("Beam (wavelength unspecified)"))
        self.move_ends(line)

    def paint(self, painter, option, widget=None):
        line = self.line()
        if line.isNull():
            return
        dynamic = is_dynamic_enabled() and widget is not None
        if dynamic and self.arrow.isVisible():
            self.arrow.hide()
        if not dynamic:
            super().paint(painter, option, widget)
            return
        phase = dynamic_phase()
        is_dark = theme_tokens()["is_dark"]
        base_w = max(2.0, self.pen().widthF())
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 1. Dual-layer soft outer beam glow
        outer_halo = QColor(self._beam_color)
        outer_halo.setAlpha(50 if is_dark else 24)
        painter.setPen(stroke(outer_halo, base_w + 7.6))
        painter.drawLine(line)

        halo = QColor(self._beam_color)
        halo.setAlpha(102 if is_dark else 48)
        painter.setPen(stroke(halo, base_w + 3.8))
        painter.drawLine(line)

        # 2. Pure continuous flowing laser pulse wave (no center dashes)
        scale = max(0.05, abs(painter.worldTransform().m11()))
        p0, p1 = line.p1(), line.p2()
        length = line.length() or 1.0
        ux, uy = (p1.x() - p0.x()) / length, (p1.y() - p0.y()) / length
        wave_len = 68.0 / scale
        shift = ((phase * 78.0) / scale) % wave_len
        g0 = QPointF(p0.x() + ux * shift, p0.y() + uy * shift)
        g1 = QPointF(g0.x() + ux * wave_len, g0.y() + uy * wave_len)

        grad = QLinearGradient(g0, g1)
        grad.setSpread(QLinearGradient.Spread.RepeatSpread)
        c_base = QColor(self._beam_color)
        c_mid = QColor(self._beam_color).lighter(145 if is_dark else 128)
        c_peak = QColor("#ffffff") if is_dark else QColor(self._beam_color).lighter(185)
        grad.setColorAt(0.00, c_base)
        grad.setColorAt(0.48, c_base)
        grad.setColorAt(0.76, c_mid)
        grad.setColorAt(0.89, c_peak)
        grad.setColorAt(0.96, c_mid)
        grad.setColorAt(1.00, c_base)
        wave_pen = stroke(c_base, base_w + 0.8)
        wave_pen.setBrush(QBrush(grad))
        painter.setPen(wave_pen)
        painter.drawLine(line)
        painter.restore()

    def move_ends(self, line):
        if self.band:
            pen = stroke("#285f78",3,Qt.PenStyle.SolidLine)
            pen.setBrush(spectral_brush(self.band,line.p1(),line.p2()))
            self.setPen(pen)
            self.arrow.setBrush(QColor("#285f78"))
        if self.line() != line:
            self.setLine(line)
            self.arrow.setPos(line.pointAt(self.arrow_fraction))
            self.arrow.setRotation(-line.angle())

    def place_arrow(self, scale, area, objects):
        line = self.line()
        if line.length() * scale >= 22:
            radius = 6 / scale
            for fraction in (0.56, 0.43, 0.69, 0.30, 0.81):
                point = line.pointAt(fraction)
                space = QRectF(point.x() - radius, point.y() - radius, 2 * radius, 2 * radius)
                if area.contains(space) and not objects.intersects(space):
                    self.arrow_fraction = fraction
                    self.arrow.setPos(point)
                    self.arrow.show()
                    return
        self.arrow.hide()


class BoardDimension(QGraphicsLineItem):
    def __init__(self):
        super().__init__()
        self.setZValue(3.5)
        self.setPen(stroke(DIMENSION_INK, 1.3))
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.guide = QGraphicsPathItem(self)
        self.guide.setPen(stroke("#70908e", 1, Qt.PenStyle.DashLine))
        self.guide.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.leader = QGraphicsLineItem(self)
        self.leader.setPen(stroke("#70908e"))
        self.leader.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.leader.hide()
        self.ends = (self.guide_marker(DIMENSION_INK), self.guide_marker("#ffffff"))

    def guide_marker(self, color):
        marker = QGraphicsEllipseItem(-2.5, -2.5, 5, 5, self)
        marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        marker.setPen(stroke(DIMENSION_INK, 1.2))
        marker.setBrush(QColor(color))
        marker.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        return marker

    def set_endpoints(self, start, end, board):
        line = QLineF(start, end)
        offset = QPointF()
        length = line.length()
        if length > GRID_TOLERANCE_MM:
            offset = QPointF(line.dy(), -line.dx()) * (min(7, length / 5) / length)
            if not (board.contains(start + offset) and board.contains(end + offset)):
                offset = -offset
        self.setLine(QLineF(start + offset, end + offset))
        guide = QPainterPath(start)
        guide.lineTo(start + offset)
        guide.moveTo(end)
        guide.lineTo(end + offset)
        self.guide.setPath(guide)
        for marker, position in zip(self.ends, (start, end)):
            marker.setPos(position)

    def point_to_label(self, tag, scale):
        center = self.line().center()
        size = tag.boundingRect()
        left, top = tag.pos().toTuple()
        nearest = QPointF(min(max(center.x(), left), left + size.width() / scale),
                          min(max(center.y(), top), top + size.height() / scale))
        line = QLineF(center, nearest)
        self.leader.setVisible(tag.isVisible() and line.length() * scale > 10)
        self.leader.setLine(line)


def label_position(tag, body, scale, area, objects, beams, labels, *, hide_conflict=False):
    size = tag.boundingRect()
    w, h = size.width() / scale, size.height() / scale
    x, y = body.center().toTuple()
    gap = 4 / scale
    candidates = []
    for distance in (gap, gap + h * 0.7):
        candidates.extend((
            QRectF(x - w / 2, body.bottom() + distance, w, h),
            QRectF(x - w / 2, body.top() - distance - h, w, h),
            QRectF(body.right() + distance, y - h / 2, w, h),
            QRectF(body.left() - distance - w, y - h / 2, w, h),
            QRectF(body.right() + distance, body.bottom() + distance, w, h),
            QRectF(body.left() - distance - w, body.top() - distance - h, w, h),
            QRectF(body.left() - distance - w, body.bottom() + distance, w, h),
            QRectF(body.right() + distance, body.top() - distance - h, w, h),
        ))
    best, score = None, float("inf")
    for candidate in candidates:
        guard = candidate.adjusted(-1 / scale, -1 / scale, 1 / scale, 1 / scale)
        if hide_conflict:
            if (area.contains(candidate) and not labels.intersects(guard) and not objects.intersects(guard)
                    and not beams.intersects(guard)):
                best = candidate
                break
            continue
        cost = (10 * labels.intersects(guard)
                + 6 * objects.intersects(guard)
                + 2 * beams.intersects(guard)
                + 12 * (not area.contains(candidate)))
        if cost < score:
            best, score = candidate, cost
        if not cost:
            break
    tag.setVisible(best is not None)
    if best is not None:
        tag.setPos(best.topLeft())
        labels.addRect(best)


@dataclass
class PartDrag:
    key: str
    press: QPoint
    pivot: QPointF
    placements: dict[str, Placement]
    moved: bool = False
    previewed: set[str] = field(default_factory=set)


class BoardView(QGraphicsView):
    markerPicked = Signal(str)
    backgroundPicked = Signal()
    placementsRequested = Signal(object)
    markerActivated = Signal(str)
    rotateRequested = Signal(str, float)
    unplaceRequested = Signal()
    selectionChanged = Signal()
    statusChanged = Signal(str)
    guidesVisibilityChanged = Signal(bool)
    dimensionPointPicked = Signal(object)
    dimensionPickCancelled = Signal()
    probePicked = Signal(object)
    envelopeScaleChanged = Signal()

    def __init__(self, *, editable=False, catalog=None, aim_preview=None, keep_table_fit=False):
        super().__init__()
        self.editable = editable
        self.catalog = catalog
        self.aim_preview = aim_preview
        self.keep_table_fit = keep_table_fit
        self.table_fitted = False
        self.project = None
        self.selected_ids = ()
        self.snap_to_grid = editable
        self.snap_step_mm = None
        self.snap_reference = OPTICAL_REFERENCE
        self.show_lengths = False
        self.show_guides = editable
        self.guide_items = {}
        self.active_guide = None
        self.show_dimensions = editable
        self.dimension_pick_kind = None
        self.drag = None
        self.band_origin = None
        self.band_modifiers = Qt.KeyboardModifier.NoModifier
        self.pan_position = None
        self.footprints = {}
        self.geometries = {}
        self.lowest_z = {}
        self.shapes = {}
        self.footprint_cache = {}
        self.part_items = {}
        self.beam_items = {}
        self.envelope = EmptyOverlay(self)
        self.part_labels = {}
        self.length_labels = {}
        self.dimension_items = {}
        self.incident = {}
        self.clash_pairs = ()
        self.clashes = set()
        self.outside = set()
        self.setScene(BoardScene(self))
        self.selection_band = QRubberBand(QRubberBand.Shape.Rectangle, self.viewport())
        self.selection_band.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.staging_title = BoardText(pixels=11, color=theme_tokens()["text_secondary"])
        self.scene().addItem(self.staging_title)
        self.staging_title.setText(ui_text("Unplaced components"))
        self.staging_title.hide()
        self.optical_marker = QGraphicsEllipseItem(-3.5, -3.5, 7, 7)
        self.optical_marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        self.optical_marker.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.optical_marker.setPen(stroke(ACCENT, 1.5))
        self.optical_marker.setBrush(QColor("#ffffff"))
        self.optical_marker.setZValue(6)
        self.scene().addItem(self.optical_marker)
        self.optical_marker.hide()
        self.mount_marker = QGraphicsRectItem(-4.5, -4.5, 9, 9)
        self.mount_marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        self.mount_marker.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.mount_marker.setPen(stroke("#167669", 1.5))
        self.mount_marker.setZValue(7)
        self.scene().addItem(self.mount_marker)
        self.mount_marker.hide()
        self.dimension_start_marker = self.make_dimension_marker(DIMENSION_INK)
        self.dimension_hover_marker = self.make_dimension_marker("#568b88")
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.annotations = QTimer(self)
        self.annotations.setSingleShot(True)
        self.annotations.timeout.connect(self.update_annotations)

    def make_dimension_marker(self, color):
        marker = QGraphicsEllipseItem(-5, -5, 10, 10)
        marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        marker.setPen(stroke(color, 2))
        marker.setBrush(QColor("#ffffff"))
        marker.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        marker.setZValue(8)
        self.scene().addItem(marker)
        marker.hide()
        return marker

    @property
    def selected_id(self):
        return self.selected_ids[0] if self.selected_ids else None

    def scene_position(self, x, y):
        return QPointF(x, self.scene().board.height() - y)

    def optical_point(self, key):
        geometry = self.geometries.get(key)
        return geometry.optical_point if geometry is not None else None

    def optical_board_position(self, key, placement, port):
        geometry = self.geometries.get(key)
        point = geometry.contact_point(port) if geometry is not None else None
        if point is None:
            point = self.optical_point(key) or PLACEHOLDER_OPTICAL_POINT
        x, y, _ = table_point(point, placement, self.optical_point(key))
        return self.scene_position(x, y)

    def nearest_table_hole(self, x, y):
        return self.project.hole_grid.nearest_hole(
            x, y, self.project.board_width_mm, self.project.board_height_mm,
        )

    def dimension_point(self, reference, previews=None):
        if reference.kind == "hole":
            coords = reference.x_mm, reference.y_mm
            hole = self.nearest_table_hole(*coords)
            return hole if hole is not None and dist(coords, hole) <= GRID_TOLERANCE_MM else None
        key = reference.component_id
        pose = (previews or {}).get(key, self.project.placements.get(key))
        if pose is None:
            return None
        optical = self.optical_point(key)
        if reference.kind == "mount":
            if optical is None or component_symbol(self.project.components[key]) == "beam_entry":
                return None
            return mounting_origin(pose, optical)[:2]
        point = optical_placement(pose, optical)
        return point.x_mm, point.y_mm

    def dimension_reading(self, dimension, previews=None):
        start = self.dimension_point(dimension.start, previews)
        end = self.dimension_point(dimension.end, previews)
        return DimensionReading(start, end) if start is not None and end is not None else None

    def dimension_reference_at(self, position):
        if self.dimension_pick_kind == "hole":
            world = self.mapToScene(position)
            hole = self.nearest_table_hole(world.x(), self.scene().board.height() - world.y())
            if hole is not None and dist(position.toTuple(), self.mapFromScene(self.scene_position(*hole)).toTuple()) <= 12:
                return DimensionPoint("hole", x_mm=hole[0], y_mm=hole[1])
            return None
        key = self.pick_part(position)
        if key in self.project.placements:
            reference = DimensionPoint(self.dimension_pick_kind, component_id=key)
            if self.dimension_point(reference) is not None:
                return reference
        return None

    def set_dimension_pick(self, kind, first=None):
        if kind is not None and self.dimension_pick_kind is None:
            self.cancel_drag()
            self.cancel_band()
        self.dimension_pick_kind = kind
        self.viewport().setMouseTracking(kind is not None)
        self.set_dimension_marker(self.dimension_start_marker, first)
        self.dimension_hover_marker.hide()
        if kind is not None:
            self.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.unsetCursor()

    def set_dimension_marker(self, marker, reference):
        coords = self.dimension_point(reference) if reference is not None else None
        marker.setVisible(coords is not None)
        if coords is not None:
            marker.setPos(self.scene_position(*coords))

    def local_pivot(self, key):
        x, y, _ = self.optical_point(key) or PLACEHOLDER_OPTICAL_POINT
        return QPointF(x, -y)

    def update_optical_marker(self):
        item = self.part_items.get(self.selected_id)
        self.optical_marker.setVisible(item is not None)
        if item is not None:
            self.optical_marker.setPos(item.mapToScene(self.local_pivot(self.selected_id)))
        show_mount = (item is not None and not item.staged and self.snap_to_grid
                      and self.mount_snap_target(self.selected_id))
        self.mount_marker.setVisible(show_mount)
        if show_mount:
            self.mount_marker.setPos(item.mapToScene(QPointF()))

    def mount_snap_target(self, key):
        return (self.snap_reference == MOUNT_REFERENCE
                and component_symbol(self.project.components[key]) != "beam_entry")

    def snap_spacing(self, grid):
        return grid.pitch_mm if self.snap_step_mm is None else self.snap_step_mm

    def minimum_height(self, key):
        point = self.optical_point(key)
        if point is None or not has_post(self.project.components[key]):
            return 0.0
        return self.stage_deck(key) + minimum_beam_height(point, self.lowest_z.get(key, 0.0))

    def stage_deck(self, key):
        stage = self.geometries.get(self.project.stage_for(key))
        return (stage.stage_deck_mm or 0.) if stage is not None else 0.

    def post_on_board(self, key):
        height = self.project.beam_height_mm
        return (height is not None and has_post(self.project.components[key])
                and height + 0.005 >= self.minimum_height(key)
                and height > self.stage_deck(key) + minimum_beam_height(self.optical_point(key)) + 1e-6)

    def set_part_body(self, key, *, placed, stage_position_mm=0.0):
        shapes = self.shapes.get(key, ())
        self.part_items[key].set_body(shapes, post=placed and self.post_on_board(key),
                                      stage_position_mm=stage_position_mm)
        geometry = self.geometries.get(key)
        if geometry is not None and geometry.stage_travel is not None:
            self.footprints[key] = tuple((x + (stage_position_mm if moving else 0), y)
                                         for outline, _, _, moving in shapes for x, y in outline)

    def refresh_footprints(self, project, *, include_unplaced=False):
        self.footprints.clear()
        self.geometries.clear()
        self.lowest_z.clear()
        self.shapes.clear()
        if self.catalog is None:
            return
        parts = (list(project.components.values()) if include_unplaced else
                 [project.components[key] for key in project.placements])
        assets = self.catalog.cad_assets_for_parts(assembly_models(parts), include_mesh=False)
        if not assets:
            self.footprint_cache.clear()
            return
        try:
            from board_plan import prepared_plan
            from cad_assets import decode_mesh, plan_footprint
            from component_geometry import resolve_geometry
        except ImportError:
            return

        self.geometries = {part.id: resolve_geometry(part, assets) for part in parts}
        active_cache, missing, pieces_by_part = {}, {}, {}
        for part_id, geometry in self.geometries.items():
            pieces = pieces_by_part[part_id] = []
            for piece in geometry.pieces:
                drawing = metadata_for(piece.asset).get("assets", {}).get("top_view", {})
                key = piece.footprint_key, piece.seated, drawing.get("sha256")
                pieces.append((piece, key))
                if key not in active_cache:
                    cached = self.footprint_cache.get(key) or prepared_plan(piece)
                    if cached is None:
                        missing[key] = piece
                    else:
                        active_cache[key] = cached
        full_assets = (self.catalog.cad_assets_for_parts((piece.model for piece in missing.values()),
                                                         include_top_view=True) if missing else {})
        stage_meshes = {}
        for key, piece in missing.items():
            try:
                asset = full_assets[model_key(piece.model)]
                if piece.stage_group is None:
                    mesh = decode_mesh(asset["mesh"])
                else:
                    digest = piece.mesh_key[:2]
                    if digest not in stage_meshes:
                        stage_meshes[digest] = decode_mesh(asset["mesh"])
                    mesh = stage_body(stage_meshes[digest], piece.stage_group)
                path = aligned_top_view(asset) if piece.stage_group is None and not piece.seated else None
                active_cache[key] = plan_footprint(mesh, piece), float(piece.transform(mesh.points)[:, 2].min()), path
            except (KeyError, TypeError, ValueError, RuntimeError):
                active_cache[key] = (), 0.0, None
        for part_id, pieces in pieces_by_part.items():
            shapes = []
            for piece, key in pieces:
                outline, lowest, path = active_cache[key]
                self.lowest_z[part_id] = min(self.lowest_z.get(part_id, 0.0), lowest)
                if len(outline) >= 3:
                    shapes.append((outline, svg_renderer(path) if path is not None else None,
                                   piece.seated, piece.stage_group == 1))
            self.shapes[part_id] = shapes
            self.footprints[part_id] = tuple(point for outline, _, _, _ in shapes for point in outline)
        self.footprint_cache = active_cache

    def render_project(self, project, selection):
        self.cancel_drag()
        self.cancel_band()
        changed_project = project is not self.project
        self.project = project
        scene = self.scene()
        scene.set_table(project)
        desired = project.components if self.editable else project.placements
        before = self.selected_ids
        keys = (selection,) if isinstance(selection, str) else selection or ()
        self.selected_ids = tuple(key for key in dict.fromkeys(keys) if key in desired)
        for key in self.part_items.keys() - desired.keys():
            scene.removeItem(self.part_items.pop(key))
            scene.removeItem(self.part_labels.pop(key))
        staged = []
        for key in desired:
            part = project.components[key]
            if key not in self.part_items:
                self.part_items[key] = item = BoardPart(key)
                self.part_labels[key] = label = BoardText()
                label.setData(USER_DATA, key)
                scene.addItem(item)
                scene.addItem(label)
            item = self.part_items[key]
            stage = component_symbol(part) == "translation_stage"
            item.set_layer(-2 if stage else 4 if project.stage_for(key) is not None else 2)
            label = self.part_labels[key]
            label.setZValue(0.5 if stage else 5)
            label.setText(part.display_label)
            pose = project.placements.get(key)
            if pose is not None:
                self.set_part_pose(key, pose)
            else:
                self.set_part_body(key, placed=False)
                item.setRotation(0)
                item.setToolTip(ui_message(f"{part.caption}\nUnplaced"))
                staged.append(key)
        self.arrange_staging(staged)
        self.sync_beams()
        self.sync_dimensions()
        self.sync_guides()
        self.update_clashes()
        self.update_optical_marker()
        if changed_project:
            self.fit_board()
        self.schedule_annotations()
        if self.selected_ids != before:
            self.selectionChanged.emit()

    def arrange_staging(self, staged):
        scene = self.scene()
        board = scene.board
        scene.staging = QRectF()
        if staged:
            items = [self.part_items[key] for key in staged]
            padding = max(18, max(board.width(), board.height()) * 0.036)
            cell_width = max(52, max(item.boundingRect().width() for item in items) + padding)
            cell_height = max(47, max(item.boundingRect().height() for item in items) + 1.4 * padding)
            columns = max(1, int(board.width() // cell_width))
            rows = ceil(len(items) / columns)
            top = board.bottom() + 10
            scene.staging = QRectF(0, top, max(board.width(), cell_width), 1.6 * padding + rows * cell_height)
            for index, item in enumerate(items):
                center = QPointF((index % columns + 0.5) * cell_width,
                                 top + padding + (index // columns + 0.5) * cell_height)
                item.setPos(center - item.boundingRect().center())
            self.staging_title.setPos(5, top + 4)
        self.staging_title.setVisible(bool(staged))
        self.update_extent()
        scene.invalidate(scene.sceneRect(), QGraphicsScene.SceneLayer.BackgroundLayer)

    def update_extent(self):
        scene = self.scene()
        board = scene.board
        bounds = board.united(scene.staging)
        for key in self.project.placements:
            bounds = bounds.united(self.part_items[key].ink_bounds())
        margin = max(4, max(board.width(), board.height()) * 0.035)
        scene.setSceneRect(bounds.adjusted(-margin, -margin, margin, margin))

    def apply_poses(self, keys):
        self.preview_poses({key: self.project.placements[key] for key in keys})
        self.update_extent()

    def set_part_pose(self, key, pose):
        item = self.part_items[key]
        point = self.optical_point(key)
        x, y, _ = mounting_origin(pose, point)
        item.setPos(self.scene_position(x, y))
        item.setRotation(-pose.yaw_deg)
        self.set_part_body(key, placed=True, stage_position_mm=pose.stage_position_mm)
        part = self.project.components[key]
        px, py, _ = table_point(point or PLACEHOLDER_OPTICAL_POINT, pose, point)
        stage = component_symbol(part) == "translation_stage"
        position = f"\nCarriage {pose.stage_position_mm:g} mm" if stage else ""
        item.setToolTip(ui_message(f"{part.caption}\n{part.model_description}\n"
                        f"{'Base' if stage else 'Optical'} X {px:.2f} mm · Y {py:.2f} mm · yaw {pose.yaw_deg:g}°"
                        f"{position}"))

    def sync_beams(self):
        bands = self.project.spectral_edges()
        placements = self.project.placements
        shown = {key: beam for key, beam in self.project.beams.items()
                 if beam.source in placements and beam.target in placements}
        for key in self.beam_items.keys() - shown.keys():
            self.scene().removeItem(self.beam_items.pop(key))
            self.scene().removeItem(self.length_labels.pop(key))
        self.incident.clear()
        for key, beam in shown.items():
            if key not in self.beam_items:
                self.beam_items[key] = item = BoardBeam()
                self.length_labels[key] = label = BoardText(pixels=10, bold=False, color=theme_tokens()["text_secondary"])
                self.scene().addItem(item)
                self.scene().addItem(label)
            self.beam_items[key].update_beam(beam, self.beam_line(beam),bands.get(key))
            for part_id in (beam.source, beam.target):
                self.incident.setdefault(part_id, []).append(key)

        self.envelope.refresh()

    def beam_line(self, beam, previews=None):
        previews = previews or {}
        points = [self.optical_board_position(
            key, previews.get(key, self.project.placements.get(key)), port)
            for key, port in ((beam.source, beam.exit_port), (beam.target, self.project.beam_input_port(beam)))]
        return QLineF(*points)

    def guide_line(self, guide, previews=None):
        def point(key):
            pose = (previews or {}).get(key, self.project.placements.get(key))
            if pose is None:
                return None
            optical = optical_placement(pose, self.optical_point(key))
            return optical.x_mm, optical.y_mm
        return guide.resolve(point)

    def set_show_guides(self, enabled):
        if self.show_guides != enabled:
            self.show_guides = enabled
            self.sync_guides()
            self.guidesVisibilityChanged.emit(enabled)

    def sync_guides(self, previews=None):
        guides = self.project.guides if self.project and self.show_guides else {}
        for key in self.guide_items.keys() - guides.keys():
            self.scene().removeItem(self.guide_items.pop(key))
        board = self.scene().board
        for key, guide in guides.items():
            if key not in self.guide_items:
                self.guide_items[key] = item = QGraphicsLineItem()
                item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                item.setZValue(-0.5)
                self.scene().addItem(item)
            item = self.guide_items[key]
            line = self.guide_line(guide, previews)
            ends = line.clipped(board.width(), board.height()) if line else None
            item.setVisible(bool(ends))
            if ends:
                active = key == self.active_guide
                pen = QPen(QColor("#e18229" if active else "#119da7"), 2 if active else 1.4, Qt.PenStyle.DashLine)
                pen.setCosmetic(True)
                item.setPen(pen)
                item.setLine(QLineF(*(self.scene_position(*end) for end in ends)))

    def nearest_guide(self, x, y, moving, limits):
        best = None
        radius = 8 / self.transform().m11()
        left, right, bottom, top = limits
        for guide in self.project.guides.values():
            if not moving.isdisjoint(guide.anchors):
                continue
            line = self.guide_line(guide)
            if line is None:
                continue
            px, py = line.project(x, y)
            delta = dist((x, y), (px, py))
            if delta <= radius and left <= px <= right and bottom <= py <= top:
                best, radius = (px, py), delta
        return best

    def sync_dimensions(self, previews=None):
        desired = self.project.dimensions if self.show_dimensions else {}
        for key in self.dimension_items.keys() - desired.keys():
            for item in self.dimension_items.pop(key):
                self.scene().removeItem(item)
        for key, dimension in desired.items():
            if key not in self.dimension_items:
                self.dimension_items[key] = (BoardDimension(), BoardText(pixels=10, color=DIMENSION_INK))
                for item in self.dimension_items[key]:
                    self.scene().addItem(item)
            item, label = self.dimension_items[key]
            reading = self.dimension_reading(dimension, previews)
            item.setVisible(reading is not None)
            label.setVisible(reading is not None)
            if reading is not None:
                item.set_endpoints(self.scene_position(*reading.start), self.scene_position(*reading.end),
                                   self.scene().board)
                label.setText(f"{dimension_value(reading.distance)} mm\n"
                              f"ΔX {dimension_value(reading.dx)}  ΔY {dimension_value(reading.dy)}")
        self.schedule_annotations()

    def set_show_dimensions(self, enabled):
        self.show_dimensions = enabled
        if self.project is not None:
            self.sync_dimensions()

    def update_clashes(self, moving=()):
        placed = self.project.placements.keys() | set(moving)
        outlines = {key: self.part_items[key].mapToScene(self.part_items[key].shape()) for key in placed
                    if component_symbol(self.project.components[key]) != "beam_entry"}
        rectangles = {key: path.boundingRect() for key, path in outlines.items()}
        board = self.scene().board.adjusted(-0.001, -0.001, 0.001, 0.001)
        self.outside = {key for key, rect in rectangles.items() if not board.contains(rect)}
        supported_pairs = {frozenset((stage, payload)) for stage, payloads in self.project.stage_payloads.items()
                           for payload in payloads if self.stage_deck(payload)}
        keys = sorted(rectangles)
        self.clash_pairs = tuple((key, other) for index, key in enumerate(keys) for other in keys[index + 1:]
                                 if rectangles[key].intersects(rectangles[other])
                                 and frozenset((key, other)) not in supported_pairs
                                 and outlines[key].intersects(outlines[other]))
        self.clashes = {key for pair in self.clash_pairs for key in pair}
        for key, item in self.part_items.items():
            item.set_state(highlight=key in self.selected_ids, clash=key in self.clashes or key in self.outside,
                           staged=key not in placed)
        self.show_status()

    def show_status(self):
        key = self.selected_id
        height = self.project.beam_height_mm
        minimum = self.minimum_height(key) if key in self.project.placements else 0.0
        if height is not None and height + 0.005 < minimum:
            status = f"Selected optic needs at least {minimum:.2f} mm beam height"
        elif key in self.outside:
            status = "Selected footprint extends beyond the table"
        elif key in self.clashes:
            status = "Selected footprint overlaps another component"
        elif self.clashes or self.outside:
            status = f"{len(self.clashes)} overlapping · {len(self.outside)} beyond table"
        elif len(self.selected_ids) > 1:
            status = f"{len(self.selected_ids)} selected · Drag or use arrow keys to move · Del / Backspace to unplace"
        elif self.editable and key in self.project.placements:
            status = "Drag or use arrow keys to move · Del / Backspace to unplace"
        elif self.editable:
            status = "Drag empty space to select · Middle-drag to pan · Wheel to zoom"
        else:
            status = "Middle-drag to pan · Wheel to zoom"
        self.statusChanged.emit(status)

    def set_selection(self, keys):
        keys = (keys,) if isinstance(keys, str) else keys or ()
        keys = tuple(key for key in dict.fromkeys(keys) if key in self.part_items)
        if self.selected_ids == keys:
            return
        previous = self.selected_ids
        self.selected_ids = keys
        for key in set(previous) | set(keys):
            item = self.part_items[key]
            item.set_state(highlight=key in keys, clash=item.clash, staged=item.staged)
        self.update_optical_marker()
        self.schedule_annotations()
        self.show_status()
        self.selectionChanged.emit()

    def set_show_lengths(self, show):
        self.show_lengths = show
        self.schedule_annotations()

    def schedule_annotations(self):
        if not self.annotations.isActive():
            self.annotations.start(16)

    def update_annotations(self, visible=None, scale=None, *, printing=False):
        scale = self.transform().m11() if scale is None else scale
        if scale <= 0:
            return
        if visible is None:
            visible = self.mapToScene(self.viewport().rect()).boundingRect()
        self.envelope.draw(zoom_only=True)
        bodies = {key: item.ink_bounds() for key, item in self.part_items.items()}
        labels = QPainterPath()
        labels.setFillRule(Qt.FillRule.WindingFill)
        if self.staging_title.isVisible():
            size = self.staging_title.boundingRect()
            origin = self.staging_title.pos()
            labels.addRect(QRectF(origin.x(), origin.y(), size.width() / scale, size.height() / scale))
        objects = QPainterPath()
        objects.setFillRule(Qt.FillRule.WindingFill)
        for rect in bodies.values():
            if visible.intersects(rect):
                objects.addRect(rect)
        rays = QPainterPath()
        for item in self.beam_items.values():
            line = item.line()
            rays.moveTo(line.p1())
            rays.lineTo(line.p2())
        line_ink = QPainterPathStroker()
        line_ink.setWidth(2 / scale)
        beams = line_ink.createStroke(rays)
        area = visible.adjusted(2 / scale, 2 / scale, -2 / scale, -2 / scale)
        staging_area = area.intersected(self.scene().staging)
        board_area = area.intersected(self.scene().board)
        pixels = max(10, round(3.2 * scale)) if printing else 9 if scale < 0.75 else 10 if scale < 1.25 else 12
        tokens = theme_tokens()
        keys = sorted(bodies, key=lambda key: key not in self.selected_ids)
        for key in keys:
            tag = self.part_labels[key]
            if printing:
                tag_color = ACCENT if key in self.selected_ids else INK
            else:
                tag_color = tokens["accent_text"] if key in self.selected_ids else tokens["text_primary"]
            tag.setBrush(QColor(tag_color))
            if not visible.intersects(bodies[key]):
                tag.hide()
                continue
            tag.set_pixel_size(pixels)
            if self.part_items[key].staged:
                label_area = staging_area
            else:
                label_area = area if printing or key in self.outside else board_area
            label_position(tag, bodies[key], scale, label_area, objects, beams, labels,
                           hide_conflict=not printing and key != self.selected_id)
        for item, tag in self.dimension_items.values():
            center = item.line().center()
            if not item.isVisible() or not visible.contains(center):
                tag.hide()
                item.leader.hide()
                continue
            tag.set_pixel_size(max(10, round(2.8 * scale)) if printing else 10)
            radius = 2 / scale
            middle = QRectF(center.x() - radius, center.y() - radius, 2 * radius, 2 * radius)
            for rect in bodies.values():
                if rect.contains(center):
                    middle = middle.united(rect)
            label_position(tag, middle, scale, area, objects, beams, labels)
            item.point_to_label(tag, scale)
        for key, item in self.beam_items.items():
            line = item.line()
            item.place_arrow(scale, area, objects)
            tag = self.length_labels[key]
            if self.show_lengths and line.length() * scale >= 36 and visible.contains(line.center()):
                tag.setBrush(QColor("#53616a" if printing else tokens["text_secondary"]))
                tag.setText(f"{line.length():.1f} mm")
                middle = QRectF(line.center().x() - 1 / scale, line.center().y() - 1 / scale, 2 / scale, 2 / scale)
                label_position(tag, middle, scale, area, objects, beams, labels, hide_conflict=True)
            else:
                tag.hide()

    def refresh_theme(self):
        tokens = theme_tokens()
        self.scene().refresh_theme()
        self.staging_title.setBrush(QColor(tokens["text_secondary"]))
        for label in self.length_labels.values():
            label.setBrush(QColor(tokens["text_secondary"]))
        for key, tag in self.part_labels.items():
            tag.setBrush(QColor(tokens["accent_text"] if key in self.selected_ids else tokens["text_primary"]))
        for item in self.part_items.values():
            item.update()
        self.update_annotations()
        self.viewport().update()

    def fit_rect(self, rect):
        self.table_fitted = False
        if not rect.isEmpty() and self.viewport().width() > 1 and self.viewport().height() > 1:
            margin = max(4, max(rect.width(), rect.height()) * 0.05)
            self.fitInView(rect.adjusted(-margin, -margin, margin, margin), Qt.AspectRatioMode.KeepAspectRatio)
            self.schedule_annotations()

    def fit_board(self):
        self.fit_rect(self.scene().board.united(self.scene().staging))
        self.table_fitted = True

    def fit_parts(self):
        bounds = QRectF()
        if self.project is not None:
            for key in self.project.placements:
                bounds = bounds.united(self.part_items[key].ink_bounds())
        self.fit_rect(bounds if not bounds.isEmpty() else self.scene().board)

    def fit_dimension(self, dimension):
        reading = self.dimension_reading(dimension)
        if reading is not None:
            bounds = QRectF(self.scene_position(*reading.start), self.scene_position(*reading.end)).normalized()
            self.fit_rect(bounds.adjusted(-20, -20, 20, 20))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if (self.keep_table_fit and self.table_fitted
                or event.oldSize().width() <= 1 or not event.oldSize().isValid()):
            self.fit_board()
        self.schedule_annotations()

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        if hasattr(self, "annotations"):
            self.schedule_annotations()

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120
        if steps != 0:
            self.table_fitted = False
            current = self.transform().m11()
            target = min(30, max(0.025, current * 1.18 ** steps))
            self.scale(target / current, target / current)
            self.schedule_annotations()
        event.accept()

    def pick_part(self, position):
        return next((item.data(USER_DATA) for item in self.items(position)
                     if isinstance(item.data(USER_DATA), str)), None)

    def merge_selection(self, keys, modifiers):
        current = tuple(key for key in self.selected_ids if key in self.project.placements)
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            remaining = tuple(key for key in current if key not in keys)
            added = tuple(key for key in keys if key not in current)
            self.set_selection((*remaining, *added))
        elif modifiers & Qt.KeyboardModifier.ShiftModifier:
            self.set_selection((*current, *keys))
        else:
            self.set_selection(keys)

    def selected_placements(self):
        placed = self.project.placements
        return {key: optical_placement(placed[key], self.optical_point(key))
                for key in self.selected_ids if key in placed}

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            self.pan_position = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            position = event.position().toPoint()
            if self.dimension_pick_kind is not None:
                self.dimensionPointPicked.emit(self.dimension_reference_at(position))
                event.accept()
                return
            key = self.pick_part(position)
            if not self.editable and key is None and self.envelope.spans:
                hits = []
                for index, span in enumerate(self.envelope.spans):
                    line = self.envelope.segments[span.key]
                    delta = self.mapToScene(position) - line.p1()
                    x = QPointF.dotProduct(delta, line.p2() - line.p1()) / span.length
                    if 0 <= x <= span.length:
                        distance = (position - self.mapFromScene(line.pointAt(x / span.length))).manhattanLength()
                        if distance <= 7:
                            hits.append((index, round(x, 6)))
                if hits:
                    self.probePicked.emit(hits[0] if len(hits) == 1 else (-1, 0))
                    event.accept()
                    return
            if key is None:
                self.backgroundPicked.emit()
            if key is not None or self.editable:
                if self.editable:
                    self.begin_selection_or_drag(key, position, event.modifiers())
                if key is not None:
                    self.markerPicked.emit(key)
                event.accept()
                return
        super().mousePressEvent(event)

    def begin_selection_or_drag(self, key, position, modifiers):
        if key is None:
            self.band_origin = position
            self.band_modifiers = modifiers
            return

        placed = key in self.project.placements
        if placed and modifiers & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            self.merge_selection((key,), modifiers)
            return

        if key in self.selected_ids and placed:
            self.set_selection((key, *self.selected_ids))
        else:
            self.set_selection(key)
        pivot = self.part_items[key].mapToScene(self.local_pivot(key))
        if any(self.project.movement_lock(k) for k in self.selected_ids):
            return
        self.drag = PartDrag(key, position, pivot, self.selected_placements())

    def mouseDoubleClickEvent(self, event):
        if self.dimension_pick_kind is not None and event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        key = self.pick_part(event.position().toPoint())
        if self.editable and key is not None and event.button() == Qt.MouseButton.LeftButton:
            self.cancel_drag()
            self.markerActivated.emit(key)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def snapped_xy(self, key, x, y, yaw, x_limits, y_limits):
        board = self.scene().board
        grid = self.project.hole_grid
        spacing = self.snap_spacing(grid)
        mount = self.mount_snap_target(key)
        offset_x, offset_y = 0.0, 0.0
        if mount:
            pose = Placement(0, 0, yaw, OPTICAL_REFERENCE)
            offset_x, offset_y, _ = mounting_origin(pose, self.optical_point(key))
        left, right = (limit + offset_x for limit in x_limits)
        bottom, top = (limit + offset_y for limit in y_limits)
        if mount and spacing == grid.pitch_mm:
            first_x, last_x = grid.center_limits(board.width())
            first_y, last_y = grid.center_limits(board.height())
            left, right = max(left, first_x), min(right, last_x)
            bottom, top = max(bottom, first_y), min(top, last_y)
        xx = nearest_axis_position(x + offset_x, left, right, grid.origin_x_mm, spacing)
        yy = nearest_axis_position(y + offset_y, bottom, top, grid.origin_y_mm, spacing)
        if xx is None or yy is None:
            return None
        return float(xx - offset_x), float(yy - offset_y)

    def shifted_placements(self, placements, key, point, snap, *, guides=False):
        board = self.scene().board
        left, right, bottom, top = 0, board.width(), 0, board.height()
        original = placements.get(key, Placement(0, 0, 0, OPTICAL_REFERENCE))
        if placements:
            carried = [self.project.placements[payload] for stage in placements
                       for payload in self.project.stage_payloads.get(stage, ()) if payload not in placements]
            constrained = [*placements.values(), *carried]
            left = original.x_mm - min(pose.x_mm for pose in constrained)
            right += original.x_mm - max(pose.x_mm for pose in constrained)
            bottom = original.y_mm - min(pose.y_mm for pose in constrained)
            top += original.y_mm - max(pose.y_mm for pose in constrained)
        if left > right or bottom > top:
            return placements
        x, y = point.x(), board.height() - point.y()
        if guides and self.show_guides and self.project.guides:
            moving = set(placements) | {key}
            for stage in placements:
                moving.update(self.project.stage_payloads.get(stage, ()))
            guided = self.nearest_guide(x, y, moving, (left, right, bottom, top))
            if guided is not None:
                x, y = guided
                snap = False
        if snap:
            snapped = self.snapped_xy(key, x, y, original.yaw_deg, (left, right), (bottom, top))
            if snapped is None:
                return placements
            x, y = snapped
        x, y = min(max(x, left), right), min(max(y, bottom), top)
        if placements:
            dx, dy = x - original.x_mm, y - original.y_mm
            moved = {member: replace(pose, x_mm=min(max(pose.x_mm + dx, 0), board.width()),
                                     y_mm=min(max(pose.y_mm + dy, 0), board.height()))
                     for member, pose in placements.items()}
        else:
            moved = {key: Placement(x, y, 0, OPTICAL_REFERENCE)}
        if (snap and key in self.project.auto_aim_components and self.mount_snap_target(key)
                and (not placements or moved[key] != original)):
            pose = moved[key]
            mx, my, _ = mounting_origin(pose, self.optical_point(key))
            if 0 <= mx <= board.width() and 0 <= my <= board.height():
                moved[key] = Placement(float(mx), float(my), pose.yaw_deg, MOUNT_REFERENCE)
        return moved

    def drag_position(self, mouse):
        return self.drag.pivot + self.mapToScene(mouse) - self.mapToScene(self.drag.press)

    def drag_placements(self, drag, point, modifiers):
        snap = not bool(modifiers & Qt.KeyboardModifier.AltModifier)
        return self.shifted_placements(drag.placements, drag.key, point, snap and self.snap_to_grid, guides=snap)

    def mouseMoveEvent(self, event):
        mouse = event.position().toPoint()
        if self.pan_position is not None:
            delta = mouse - self.pan_position
            if not delta.isNull():
                self.table_fitted = False
            self.pan_position = mouse
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
            return
        if self.dimension_pick_kind is not None:
            self.set_dimension_marker(self.dimension_hover_marker, self.dimension_reference_at(mouse))
            event.accept()
            return
        if self.band_origin is not None:
            if (mouse - self.band_origin).manhattanLength() >= QApplication.startDragDistance():
                self.selection_band.setGeometry(QRect(self.band_origin, mouse).normalized())
                self.selection_band.show()
            event.accept()
            return
        if self.drag is not None:
            drag = self.drag
            if drag.moved or (mouse - drag.press).manhattanLength() >= QApplication.startDragDistance():
                drag.moved = True
                point = self.drag_position(mouse)
                poses = (self.drag_placements(drag, point, event.modifiers())
                         if drag.placements or self.scene().board.contains(point) else {})
                if poses:
                    self.preview_drag_poses(poses)
                else:
                    if drag.previewed:
                        self.preview_drag_poses({})
                    key = drag.key
                    self.set_part_body(key, placed=False)
                    self.part_items[key].setPos(point - self.local_pivot(key))
                    if not self.part_items[key].staged:
                        self.update_clashes()
                    self.update_optical_marker()
                    self.schedule_annotations()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def preview_drag_poses(self, poses):
        if poses and self.aim_preview is not None:
            poses = self.aim_preview(poses)
        placed = self.project.placements
        restore = {key: placed[key] for key in self.drag.previewed - poses.keys() if key in placed}
        self.preview_poses({**restore, **poses})
        self.drag.previewed = set(poses)

    def preview_poses(self, poses):
        for key, pose in poses.items():
            self.set_part_pose(key, pose)
        beam_ids = {beam_id for key in poses for beam_id in self.incident.get(key, ())}
        for beam_id in beam_ids:
            beam = self.project.beams.get(beam_id)
            if beam is not None and {beam.source, beam.target} <= self.project.placements.keys() | poses.keys():
                self.beam_items[beam_id].move_ends(self.beam_line(beam, poses))
        self.envelope.refresh(poses)
        self.sync_dimensions(poses)
        self.sync_guides(poses)
        self.update_clashes(poses)
        self.update_optical_marker()
        self.schedule_annotations()

    def mouseReleaseEvent(self, event):
        if self.pan_position is not None and event.button() == Qt.MouseButton.MiddleButton:
            self.pan_position = None
            if self.dimension_pick_kind is None:
                self.unsetCursor()
            else:
                self.setCursor(Qt.CursorShape.CrossCursor)
            event.accept()
            return
        if self.band_origin is not None and event.button() == Qt.MouseButton.LeftButton:
            self.finish_band(event.position().toPoint())
            event.accept()
            return
        if self.drag is not None and event.button() == Qt.MouseButton.LeftButton:
            drag = self.drag
            mouse = event.position().toPoint()
            point = self.drag_position(mouse)
            moved = drag.moved or (mouse - drag.press).manhattanLength() >= QApplication.startDragDistance()
            if moved and (drag.placements or self.scene().board.contains(point)):
                poses = self.drag_placements(drag, point, event.modifiers())
                self.cancel_drag()
                if poses != drag.placements:
                    self.placementsRequested.emit(poses)
            else:
                self.cancel_drag()
                if not moved:
                    self.set_selection(drag.key)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def finish_band(self, position):
        hits = []
        if (position - self.band_origin).manhattanLength() >= QApplication.startDragDistance():
            area = QPainterPath()
            area.addPolygon(self.mapToScene(QRect(self.band_origin, position).normalized()))
            area.closeSubpath()
            bounds = area.boundingRect()
            for key in self.project.placements:
                item = self.part_items[key]
                if item.sceneBoundingRect().intersects(bounds) and item.mapToScene(item.shape()).intersects(area):
                    hits.append(key)
        modifiers = self.band_modifiers
        self.cancel_band()
        self.merge_selection(hits, modifiers)

    def cancel_band(self):
        self.band_origin = None
        self.selection_band.hide()

    def cancel_drag(self):
        if self.drag is None:
            return
        drag = self.drag
        self.drag = None
        placed = self.project.placements
        if not drag.placements and drag.key in self.part_items:
            self.set_part_body(drag.key, placed=False)
            self.part_items[drag.key].setPos(drag.pivot - self.local_pivot(drag.key))
        restore = drag.previewed | drag.placements.keys()
        self.preview_poses({key: placed[key] for key in restore if key in placed})

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape and self.dimension_pick_kind is not None:
            self.dimensionPickCancelled.emit()
        elif key == Qt.Key.Key_Escape and self.drag is not None:
            self.cancel_drag()
        elif key == Qt.Key.Key_Escape and self.band_origin is not None:
            self.cancel_band()
        elif self.drag is not None or self.band_origin is not None:
            super().keyPressEvent(event)
            return
        elif key == Qt.Key.Key_F:
            self.fit_board()
        elif key == Qt.Key.Key_Z:
            self.fit_parts()
        elif (self.editable and self.dimension_pick_kind is None and self.project is not None
              and self.selected_id in self.project.placements):
            directions = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
                          Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
            if (key in directions or key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace, Qt.Key.Key_R)) and any(
                    self.project.movement_lock(k) for k in self.selected_ids):
                event.accept()
                return
            if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                self.unplaceRequested.emit()
            elif key == Qt.Key.Key_R and len(self.selected_ids) == 1:
                self.rotateRequested.emit(self.selected_id,
                                          -45 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 45)
            elif key in directions:
                dx, dy = directions[key]
                fine = event.modifiers() & Qt.KeyboardModifier.ShiftModifier
                distance = self.snap_spacing(self.project.hole_grid) if self.snap_to_grid and not fine else 1
                point = self.optical_marker.pos() + QPointF(dx * distance, dy * distance)
                original = self.selected_placements()
                poses = self.shifted_placements(original, self.selected_id, point, snap=False)
                if poses != original:
                    self.placementsRequested.emit(poses)
            else:
                super().keyPressEvent(event)
                return
        else:
            super().keyPressEvent(event)
            return
        event.accept()
