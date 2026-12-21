"""Layout position locks protect direct edits, selections and carried optics."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QUndoStack
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from layout_ui import LayoutWorkspace
from project import Component, Placement, Project
from schematic_history import SchematicEdit


class LayoutLockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        p = self.project = Project()
        for i,(key,symbol) in enumerate((("L","lens"),("S","translation_stage"),("M","mirror"))):
            p.components[key] = Component(key,"Optics",key,"","",100*i,0,symbol=symbol)
            p.place(key,Placement(100+60*i,100,0))
        self.stack = QUndoStack()
        self.ws = LayoutWorkspace(history=self.stack)
        self.addCleanup(self.ws.close)
        self.ws.set_project(p)
        self.ws.pick_marker("L")
        self.ws.lock_position.click()

    def test_lock_input_and_restore(self):
        p,ws = self.project,self.ws
        self.assertEqual(p.position_locks,{"L"})
        self.assertFalse(ws.x.isEnabled())
        self.assertFalse(ws.focus_position.isEnabled())
        old = p.placements.copy()
        ws.view.begin_selection_or_drag("L",QPoint(),Qt.KeyboardModifier.NoModifier)
        self.assertIsNone(ws.view.drag)
        for key in (Qt.Key.Key_Right,Qt.Key.Key_R,Qt.Key.Key_Delete):
            QTest.keyClick(ws.view,key)
        ws.edit_placement("x_mm",170)
        ws.unplace()
        self.assertEqual(p.placements,old)
        self.assertEqual(self.stack.count(),1)
        with TemporaryDirectory() as folder:
            path = Path(folder)/"locks.opticraft"
            p.save(path)
            restored = Project.load(path)
            self.assertEqual(restored.position_locks,{"L"})
            with self.assertRaises(ValueError):
                restored.place("L",Placement(20,20,0))
        self.stack.undo()
        self.assertTrue(ws.x.isEnabled())
        self.stack.redo()
        self.assertTrue(ws.lock_position.isChecked())
        ws.lock_position.click()
        ws.edit_placement("x_mm",170)
        self.assertEqual(ws.inspector_pose("L").x_mm,170)

    def test_group_and_stage(self):
        p,ws = self.project,self.ws
        old = p.placements.copy()
        ws.view.set_selection(("L","M"))
        self.assertEqual(ws.lock_position.checkState(),Qt.CheckState.PartiallyChecked)
        ws.view.begin_selection_or_drag("M",QPoint(),Qt.KeyboardModifier.NoModifier)
        self.assertIsNone(ws.view.drag)
        ws.unplace()
        self.assertEqual(p.placements,old)
        ws.lock_position.click()
        self.assertEqual(p.position_locks,{"L","M"})
        self.stack.undo()
        p.stage_payloads = {"S":("L",)}
        ws.pick_marker("S")
        self.assertFalse(ws.coordinates.isEnabled())
        self.assertFalse(ws.commit_placements({"S":Placement(170,110,90)}))
        self.assertEqual(p.placements,old)
        ws.pick_marker("L")
        ws.lock_position.click()
        self.assertTrue(ws.commit_placements({"S":Placement(170,110,0)}))
        self.assertEqual(p.placements["L"].x_mm,110)

    def test_delete_in_schematic_and_undo(self):
        p = self.project
        remaining = p.components.copy()
        del remaining["L"]
        self.stack.push(SchematicEdit(p,"Delete",remaining,{},((),()),lambda *_: None))
        self.assertFalse(p.position_locks)
        self.stack.undo()
        self.assertEqual(p.position_locks,{"L"})
        self.assertIn("L",p.placements)
        self.stack.redo()
        self.assertFalse(p.position_locks)
