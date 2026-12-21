"""Check that reciprocal rays share a straight path and remain individually selectable."""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from catalog import Catalog
from main import MainWindow
from project import Beam, Component, Project


class ReciprocalBeamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def test_common_trace_preserves_both_directions_and_arrow_selection(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        window = MainWindow(Catalog(Path(directory.name) / "catalog.sqlite3"))
        self.addCleanup(window.close)
        project = Project()
        project.components = {
            "A": Component("A", "Fiber", "Fiber Coupler", "", "", 100, 120, symbol="fiber"),
            "B": Component("B", "Gratings", "Grating", "", "", 270, 175, symbol="grating"),
        }
        project.store_beam(Beam("out", "A", "B", wavelength_nm=800))
        project.store_beam(Beam("back", "B", "A", wavelength_nm=800))
        window.set_project(project)
        forward, reverse = (window.beam_items[key] for key in ("out", "back"))
        for beam in (forward, reverse):
            self.assertEqual(beam.trace.elementCount(), 2)
        self.assertEqual(forward.trace.pointAtPercent(0), reverse.trace.pointAtPercent(1))
        self.assertEqual(forward.trace.pointAtPercent(1), reverse.trace.pointAtPercent(0))
        self.assertNotEqual(forward.arrow_center(), reverse.arrow_center())
        direction = forward.trace.pointAtPercent(1) - forward.trace.pointAtPercent(0)
        self.assertGreater(QPointF.dotProduct(direction, forward.arrow.polygon()[0] - forward.arrow_center()), 0)
        self.assertLess(QPointF.dotProduct(direction, reverse.arrow.polygon()[0] - reverse.arrow_center()), 0)

        window.show()
        self.app.processEvents()
        view = window.schematic.canvas
        view.fit_drawing()
        for beam in (forward, reverse, forward):
            QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton,
                             pos=view.mapFromScene(beam.arrow_center()))
            self.assertEqual(window.schematic.scene.selectedItems(), [beam])

        # With no return path, parallel branches in the same direction stay individually visible.
        del project.beams["back"]
        project.store_beam(Beam("parallel", "A", "B", wavelength_nm=1020))
        window.refresh_beams()
        self.assertFalse(forward.shared_path)
        self.assertNotEqual(forward.trace, window.beam_items["parallel"].trace)
