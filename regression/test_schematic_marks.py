import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from catalog import Catalog
from main import MainWindow
from project import Project
from schematic_export import export_schematic


class MarkTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        self.app = QApplication.instance() or QApplication([])
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.w = MainWindow(Catalog(self.root / "db.sqlite3"))
        self.addCleanup(self.w.close)
        self.addCleanup(self.w.project_history.setClean)
        self.w.show()
        self.app.processEvents()
        self.canvas = self.w.schematic.canvas
        self.v = self.canvas.viewport()
        self.p = self.v.rect().center()
        self.left = Qt.MouseButton.LeftButton

    def drag(self, start, end):
        QTest.mousePress(self.v, self.left, pos=start)
        QTest.mouseMove(self.v, end)
        QTest.mouseRelease(self.v, self.left, pos=end)

    def test_frames(self):
        w = self.w
        w.box_action.trigger()
        self.drag(self.p, self.p - QPoint(120, 75))
        frame, = w.mark_items.values()
        self.assertFalse(frame.contains(frame.rect.center()))
        self.assertTrue(frame.contains(frame.rect.bottomRight()))
        self.drag(self.p, self.p + QPoint(20, 15))
        self.assertAlmostEqual(frame.mark.width, 140)
        old = frame.mark
        edge = self.p - QPoint(50, 75)
        self.drag(edge, edge + QPoint(10, 15))
        self.assertAlmostEqual(frame.mark.x, old.x + 10)
        w.step_history()
        self.assertEqual(frame.mark, old)
        w.step_history(redo=True)
        w.select_all()
        w.delete_action.trigger()
        self.assertFalse(w.project.marks)
        w.step_history()
        self.assertEqual(len(w.project.marks), 1)
        w.box_action.trigger()
        QTest.mousePress(self.v, self.left, pos=self.p)
        QTest.keyClick(self.v, Qt.Key.Key_Escape)
        QTest.mouseRelease(self.v, self.left, pos=self.p)
        self.assertEqual(len(w.project.marks), 1)
        self.assertFalse(self.canvas.is_drawing())

    def test_text(self):
        w = self.w
        w.text_action.trigger()
        with patch.object(QInputDialog, "getMultiLineText", return_value=("First\nLine", True)):
            QTest.mouseClick(self.v, self.left, pos=self.p)
        with patch.object(QInputDialog, "getMultiLineText", return_value=("Edited", True)):
            QTest.mouseDClick(self.v, self.left, pos=self.p + QPoint(6, 6))
        mark, = w.project.marks.values()
        self.assertEqual(mark.text, "Edited")
        self.assertTrue(w.export_svg.isEnabled())
        path = self.root / "test.opticraft"
        w.project.save(path)
        w.set_project(Project.load(path))
        self.assertEqual(w.project.marks[mark.id], mark)
        self.assertFalse(w.project.components or w.project.placements)
        export_schematic(w.schematic.scene, self.root / "test.svg")
        self.assertIn("Edited", (self.root / "test.svg").read_text(encoding="utf8"))
        w.tabs.setCurrentWidget(w.layout_workspace)
        self.assertFalse(w.box_action.isVisible())
        w.tabs.setCurrentWidget(w.maintenance_workspace)
        self.assertFalse(w.text_action.isVisible())
