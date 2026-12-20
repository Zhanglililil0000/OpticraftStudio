"""Export the whole table with physical page units and a 100 mm reference bar."""

from ui_language import ui_text
from math import ceil, sqrt
from pathlib import Path

from PySide6.QtCore import QIODevice, QPointF, QRect, QRectF, QSaveFile, QSize
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtSvg import QSvgGenerator

from board_view import BoardView


SVG_PIXELS_PER_MM = 5
DRAWING_MARGIN_MM = 8
SCALE_BAR_MM = 100
FOOTER_HEIGHT_MM = 12


def make_export_view(view):
    export_view = BoardView()
    export_view.geometries = view.geometries
    export_view.lowest_z = view.lowest_z
    export_view.shapes = view.shapes
    export_view.show_dimensions = True
    export_view.show_lengths = view.show_lengths
    export_view.envelope = type(view.envelope)(export_view)
    export_view.envelope.config = view.envelope.config
    export_view.envelope.scale = f"{view.envelope.factor}×"
    export_view.render_project(view.project, ())
    export_view.scene().setBackgroundBrush(QColor("#ffffff"))
    export_view.annotations.stop()
    return export_view


def export_area(view):
    bounds = QRectF(view.scene().board)
    for item in view.part_items.values():
        bounds = bounds.united(item.ink_bounds())
    for item, _ in view.dimension_items.values():
        if item.isVisible():
            bounds = bounds.united(QRectF(item.line().p1(), item.line().p2()).normalized())
    for item in view.envelope.items:
        bounds = bounds.united(item.sceneBoundingRect())
    margin = DRAWING_MARGIN_MM
    bounds.adjust(-margin, -margin, margin, margin)
    bounds.setWidth(max(bounds.width(), SCALE_BAR_MM + 30))
    return bounds


def export_layout(view, destination):
    if view.project is None:
        raise ValueError("Open a layout before exporting the table.")
    suffix = Path(destination).suffix.casefold()
    if suffix not in (".svg", ".png"):
        raise ValueError("Choose SVG or PNG for the layout export.")
    export_view = make_export_view(view)
    try:
        write_layout(export_view, destination, vector=suffix == ".svg")
    finally:
        export_view.deleteLater()


def write_layout(view, destination, *, vector):
    area = export_area(view)
    page_width, page_height = area.width(), area.height() + FOOTER_HEIGHT_MM
    if vector:
        scale = SVG_PIXELS_PER_MM
    else:
        scale = min(5, 8000 / max(page_width, page_height), sqrt(24_000_000 / (page_width * page_height)))
        scale = int(scale * 1000) / 1000
    size = QSize(ceil(page_width * scale), ceil(page_height * scale))
    file = QSaveFile(str(destination))
    if not file.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(file.errorString())
    if vector:
        output = QSvgGenerator()
        output.setOutputDevice(file)
        output.setResolution(round(25.4 * SVG_PIXELS_PER_MM))
        output.setSize(size)
        output.setViewBox(QRect(0, 0, size.width(), size.height()))
        output.setTitle(ui_text("OpticraftStudio Layout"))
    else:
        output = QImage(size, QImage.Format.Format_RGB32)
        if output.isNull():
            raise OSError("Could not allocate the layout image.")
        output.setDotsPerMeterX(round(1000 * scale))
        output.setDotsPerMeterY(round(1000 * scale))
    painter = QPainter(output)
    try:
        if not painter.isActive():
            raise OSError("Could not render the layout image.")
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(QRect(0, 0, size.width(), size.height()), QColor("#ffffff"))
        view.update_annotations(area, scale, printing=True)
        view.scene().render(painter, QRectF(0, 0, area.width() * scale, area.height() * scale), area)
        draw_scale_bar(painter, area.height(), scale)
        if view.envelope.spans:
            painter.drawText(QPointF((DRAWING_MARGIN_MM + SCALE_BAR_MM + 30) * scale,
                                     (area.height() + FOOTER_HEIGHT_MM / 2 + 1) * scale),
                             f"Beam Ø {view.envelope.factor}×")
    finally:
        if painter.isActive():
            painter.end()
    if not vector and not output.save(file, "PNG"):
        raise OSError("Could not encode the layout PNG.")
    if not file.commit():
        raise OSError(file.errorString())


def draw_scale_bar(painter, height, scale):
    start = DRAWING_MARGIN_MM * scale
    end = (DRAWING_MARGIN_MM + SCALE_BAR_MM) * scale
    y = (height + FOOTER_HEIGHT_MM / 2) * scale
    painter.setPen(QPen(QColor("#29383d"), max(1, 0.28 * scale)))
    painter.drawLine(QPointF(start, y), QPointF(end, y))
    for x in (start, end):
        painter.drawLine(QPointF(x, y - 2 * scale), QPointF(x, y + 2 * scale))
    font = QFont()
    font.setPixelSize(max(10, round(2.8 * scale)))
    painter.setFont(font)
    painter.drawText(QPointF(end + 3 * scale, y + scale), f"{SCALE_BAR_MM} mm")
