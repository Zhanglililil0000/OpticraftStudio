"""Regression tests for persistent dimensions and physical drawing units."""

import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from PySide6.QtCore import QBuffer
from PySide6.QtGui import QImage, QUndoStack
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from component_geometry import ComponentGeometry
from hole_grid import HoleGrid
from layout_export import SVG_PIXELS_PER_MM, export_layout
from layout_ui import LayoutWorkspace
from project import OPTICAL_REFERENCE, Component, Placement, Project
from table_dimensions import DimensionPoint, TableDimension


def hole(x, y):
    return DimensionPoint("hole", x_mm=x, y_mm=y)


class MemoryFile(QBuffer):
    def commit(self):
        self.close()
        return True


class TableDimensionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.project = Project()
        self.project.resize_board(200, 150)
        self.history = QUndoStack()
        self.workspace = LayoutWorkspace(history=self.history)
        self.workspace.set_project(self.project)
        self.addCleanup(self.workspace.close)

    def test_moved_and_rotated_mount_updates_dimension_and_undo(self):
        view = self.workspace.view
        part = Component("mirror", "Optics", "Mirror", "", "", 0, 0, symbol="mirror")
        self.project.components[part.id] = part
        before = Placement(150, 90, 0, OPTICAL_REFERENCE)
        self.project.place(part.id, before)
        view.geometries[part.id] = ComponentGeometry(optical_point=(3, 4, 25))
        self.workspace.refresh_board((part.id,))
        dimension = TableDimension("dim", hole(25, 25), DimensionPoint("mount", component_id=part.id))
        self.workspace.add_dimension(dimension)
        self.assertEqual(view.dimension_reading(dimension).end, (147, 86))

        after = Placement(150, 110, 90, OPTICAL_REFERENCE)
        view.preview_poses({part.id: after})
        self.assertIn("ΔX 129.00", view.dimension_items[dimension.id][1].text())
        self.assertTrue(self.workspace.commit_placements({part.id: after}))
        self.assertEqual(view.dimension_reading(dimension).end, (154, 107))
        self.history.undo()
        self.assertEqual(view.dimension_reading(dimension).end, (147, 86))
        self.history.undo()
        self.assertNotIn(dimension.id, self.project.dimensions)
        self.history.redo()
        self.workspace.unplace()
        self.assertIsNone(view.dimension_reading(dimension))
        self.assertIn(dimension.id, self.project.dimensions)
        self.history.undo()
        self.assertIsNotNone(view.dimension_reading(dimension))

    def test_changed_hole_pattern_leaves_reference_pending_until_undo(self):
        dimension = TableDimension("dim", hole(25, 25), hole(125, 25))
        self.workspace.add_dimension(dimension)
        view = self.workspace.view
        self.workspace.update_table(200, 150, 60, HoleGrid(25.4, 12.7, 12.7))
        self.assertIsNone(view.dimension_reading(dimension))
        self.history.undo()
        self.assertEqual(view.dimension_reading(dimension).distance, 100)

    def test_dimension_round_trip_retains_unavailable_component(self):
        dimension = TableDimension("dim", hole(25, 25), DimensionPoint("optical", component_id="removed"))
        self.workspace.add_dimension(dimension)
        file = MemoryFile()
        with patch("project.QSaveFile", return_value=file):
            self.project.save(Path("layout.opticraft"))
        restored = Project.from_data(json.loads(bytes(file.data())))
        self.assertEqual(restored.dimensions, {dimension.id: dimension})

    def test_export_has_mm_dimensions_scale_bar_and_png_density(self):
        self.workspace.add_dimension(TableDimension("dim", hole(25, 25), hole(125, 25)))
        view = self.workspace.view
        for suffix in ("svg", "png"):
            with self.subTest(suffix=suffix):
                file = MemoryFile()
                with patch("layout_export.QSaveFile", return_value=file):
                    export_layout(view, f"layout.{suffix}")
                data = bytes(file.data())
                if suffix == "svg":
                    svg = ElementTree.fromstring(data)
                    self.assertTrue(svg.attrib["width"].endswith("mm"))
                    width = float(svg.attrib["width"][:-2])
                    height = float(svg.attrib["height"][:-2])
                    self.assertEqual(tuple(map(float, svg.attrib["viewBox"].split())),
                                     (0, 0, SVG_PIXELS_PER_MM * width, SVG_PIXELS_PER_MM * height))
                    labels = "".join(item.text or "" for item in svg.iter() if item.tag.endswith("}text"))
                    self.assertIn("100 mm", labels)
                    self.assertIn("ΔX 100.00", labels)
                else:
                    image = QImage.fromData(data, "PNG")
                    self.assertFalse(image.isNull())
                    self.assertEqual((image.dotsPerMeterX(), image.dotsPerMeterY()), (5000, 5000))
                    self.assertEqual((image.width(), image.height()), (1080, 890))
