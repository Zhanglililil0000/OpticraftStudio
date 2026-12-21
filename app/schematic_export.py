"""Render the complete schematic to a portable, white-background image."""

from ui_language import ui_text
from math import ceil
from pathlib import Path

from PySide6.QtCore import QIODevice, QRect, QRectF, QSaveFile, QSignalBlocker, QSize
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgGenerator


def export_schematic(scene, destination):
    bounds = scene.drawing_bounds()
    if bounds.isEmpty():
        raise ValueError("Add components before exporting a schematic.")
    bounds.adjust(-20, -20, 20, 20)
    file = QSaveFile(str(destination))
    if not file.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(file.errorString())

    vector = Path(destination).suffix.casefold() == ".svg"
    scale = min(1 if vector else 2, 5000 / max(bounds.width(), bounds.height()))
    size = QSize(ceil(bounds.width() * scale), ceil(bounds.height() * scale))
    if vector:
        output = QSvgGenerator()
        output.setOutputDevice(file)
        output.setSize(size)
        output.setViewBox(QRect(0, 0, size.width(), size.height()))
        output.setTitle(ui_text("OpticraftStudio Schematic"))
    else:
        output = QImage(size, QImage.Format.Format_RGB32)
        if output.isNull():
            raise OSError("Could not allocate the schematic image.")
        output.fill(0xFFFFFFFF)

    selection = scene.selectedItems()
    grid_visible = scene.grid_visible
    with QSignalBlocker(scene):
        scene.clearSelection()
        scene.grid_visible = False
        painter = QPainter(output)
        try:
            if not painter.isActive():
                raise OSError("Could not render the schematic image.")
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            scene.render(painter, QRectF(0, 0, size.width(), size.height()), bounds)
        finally:
            if painter.isActive():
                painter.end()
            for item in selection:
                item.setSelected(True)
            scene.grid_visible = grid_visible
    if not vector and not output.save(file, "PNG"):
        raise OSError("Could not encode the PNG image.")
    if not file.commit():
        raise OSError(file.errorString())
