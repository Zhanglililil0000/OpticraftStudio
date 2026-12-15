import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from catalog import Catalog
from main import MainWindow
from project import Component, Project
from purchase_part import PurchasePart
from schematic_export import export_schematic


class SchematicLabelTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        self.app = QApplication.instance() or QApplication([])
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.window = MainWindow(Catalog(self.root / "db.sqlite3"))
        self.addCleanup(self.window.close)
        project = Project()
        for i in range(8):
            key = str(i)
            project.components[key] = Component(
                key, "Fiber", "Fiber Coupler", "", "CAD", 100 + i * 12, 120, symbol="fiber",
                label="F" + key, optic_purchase=PurchasePart(number="SKU-" + key, specifications="DETAILS"))
        self.window.set_project(project)

    def check_spacing(self):
        occupied = []
        for item in self.window.items.values():
            bounds = item.title.sceneBoundingRect()
            if item.subtitle.isVisible():
                bounds = bounds.united(item.subtitle.sceneBoundingRect())
            self.assertFalse(any(bounds.intersects(other) for other in occupied))
            occupied.append(bounds)

    def test_options_and_drag(self):
        w = self.window
        item = w.items["0"]
        self.assertEqual(item.subtitle.text(), "SKU-0")
        self.check_spacing()
        w.show_parameters.trigger()
        self.assertEqual(item.subtitle.text(), "SKU-0\nDETAILS")
        self.check_spacing()
        item.setPos(w.items["3"].pos())
        self.check_spacing()
        w.show_part_number.trigger()
        self.assertEqual(item.subtitle.text(), "DETAILS")
        self.check_spacing()
        w.show_parameters.trigger()
        self.assertFalse(item.subtitle.isVisible())
        self.assertTrue(item.title.isVisible())
        self.check_spacing()

    def test_export(self):
        path = self.root / "labels.svg"
        export_schematic(self.window.schematic.scene, path)
        svg = path.read_text(encoding="utf8")
        self.assertIn("SKU-0", svg)
        self.assertNotIn("DETAILS", svg)
