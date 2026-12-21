"""Regression tests for shared edit history and tabletop checks."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QUndoStack
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from cad_assets import Alignment
from component_geometry import ComponentGeometry, resolve_geometry
from hole_grid import HoleGrid
from library_types import model_key
from layout_ui import LayoutWorkspace
from placement_geometry import mounting_origin
from project import MOUNT_REFERENCE, OPTICAL_REFERENCE, Beam, Component, Placement, Project
from schematic_history import SchematicEdit
from table_check import table_issues


def pose(x, y):
    return Placement(x, y, 0, OPTICAL_REFERENCE)


class LayoutHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.project = Project()
        self.project.components = {
            key: Component(key, "Optics", key, "", "", 0, 0, symbol=symbol)
            for key, symbol in (("A", "mirror"), ("B", "lens"), ("C", "detector"), ("IN", "beam_entry"))
        }
        self.project.place_many({"A": pose(100, 50), "B": pose(150, 50)})
        self.history = QUndoStack()
        self.workspace = LayoutWorkspace(history=self.history)
        self.workspace.set_project(self.project)
        self.addCleanup(self.workspace.close)

    def test_angled_guide_aligns_optical_centers_and_round_trips(self):
        view = self.workspace.view
        view.set_selection("A")
        self.workspace.show_guides()
        panel = self.workspace.guides_panel
        panel.add_button.click()
        panel.angle.setValue(45)
        self.workspace.commit_placements({"C": pose(170, 80)})
        view.set_selection(("A", "B", "C"))
        panel.align_button.click()
        self.assertEqual(self.project.placements["A"], pose(100, 50))
        self.assertEqual(self.project.placements["B"], pose(125, 75))
        self.assertEqual(self.project.placements["C"], pose(150, 100))
        self.history.undo()
        self.assertEqual(self.project.placements["B"], pose(150, 50))
        self.assertEqual(self.project.placements["C"], pose(170, 80))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "guides.opticraft"
            self.project.save(path)
            self.assertEqual(Project.load(path).guides, self.project.guides)
        panel.remove_button.click()
        self.assertFalse(view.guide_items)
        self.history.undo()
        self.assertEqual(panel.angle.value(), 45)
        self.history.redo()
        self.assertFalse(self.project.guides)

    def test_two_point_guide_follows_preview_and_ignores_its_own_anchors(self):
        view = self.workspace.view
        view.set_selection(("A", "B"))
        self.workspace.show_guides()
        panel = self.workspace.guides_panel
        panel.add_button.click()
        self.assertFalse(panel.angle.isEnabled())
        guide = self.project.guides[panel.current]
        self.assertEqual(view.guide_line(guide).project(300, 90), (300, 50))
        view.preview_poses({"B": pose(100, 100)})
        self.assertFalse(view.guide_items[guide.id].line().isNull())
        self.assertEqual(view.guide_items[guide.id].line().dx(), 0)
        self.workspace.commit_placements({"B": pose(100, 100)})
        self.assertEqual(view.guide_line(guide).project(160, 200), (100, 200))
        self.assertIsNone(view.nearest_guide(101, 200, {"A"}, (0, 500, 0, 500)))
        self.workspace.unplace()
        self.assertFalse(view.guide_items[guide.id].isVisible())
        self.history.undo()
        self.assertTrue(view.guide_items[guide.id].isVisible())

    def test_fixed_guide_snap_precedes_grid_and_respects_visibility_and_alt(self):
        view = self.workspace.view
        self.workspace.show_guides()
        panel = self.workspace.guides_panel
        panel.add_button.click()
        panel.y.setValue(63)
        view.resetTransform()
        view.set_selection("A")
        view.begin_selection_or_drag("A", view.mapFromScene(view.scene_position(100, 50)),
                                     Qt.KeyboardModifier.NoModifier)
        target = view.scene_position(136, 66)
        def dragged(modifier=Qt.KeyboardModifier.NoModifier):
            return view.drag_placements(view.drag, target, modifier)["A"]
        self.assertEqual(dragged(), pose(136, 63))
        self.assertEqual(dragged(Qt.KeyboardModifier.AltModifier), pose(136, 66))
        panel.visible_box.click()
        self.assertFalse(view.guide_items)
        self.assertEqual(dragged(), pose(125, 75))
        view.snap_to_grid = False
        self.assertEqual(dragged(), pose(136, 66))
        view.set_show_guides(True)
        self.assertTrue(panel.visible_box.isChecked())
        self.assertEqual(dragged(), pose(136, 63))
        view.cancel_drag()

    def test_group_move_and_unplace_restore_positions_and_selection(self):
        original = self.project.placements.copy()
        moved = {"A": pose(125, 75), "B": pose(175, 75)}
        self.workspace.view.set_selection(("B", "A"))
        self.assertTrue(self.workspace.commit_placements(moved))
        self.assertEqual(self.history.count(), 1)
        self.assertEqual(self.project.placements, moved)
        self.history.undo()
        self.assertEqual(self.project.placements, original)
        self.assertTrue(self.history.isClean())
        self.history.redo()
        self.history.setClean()
        self.workspace.unplace()
        self.assertEqual(self.project.placements, {})
        self.history.undo()
        self.assertEqual(self.project.placements, moved)
        self.assertEqual(self.workspace.view.selected_ids, ("B", "A"))
        self.assertTrue(self.history.isClean())

    def test_coordinate_edits_and_unplace_keys_use_the_shared_history(self):
        view = self.workspace.view
        view.set_selection("A")
        self.workspace.x.setValue(75.25)
        self.assertEqual(self.project.placements["A"], pose(75.25, 50))
        for key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            with self.subTest(key=key):
                view.set_selection(("A", "B"))
                QTest.keyClick(view, key)
                self.assertFalse(self.project.placements)
                self.assertEqual(set(self.project.components), {"A", "B", "C", "IN"})
                self.history.undo()
                self.assertEqual(set(self.project.placements), {"A", "B"})
        self.history.undo()
        self.assertEqual(self.project.placements["A"], pose(100, 50))

    def test_auto_aim_follows_neighbor_and_undo_restores_both(self):
        self.project.place("C", pose(100, 150))
        self.project.store_beam(Beam("incident", "B", "A"))
        self.project.store_beam(Beam("reflected", "A", "C", exit_port="reflected"))
        self.workspace.refresh_board("A")
        geometry = ComponentGeometry(optical_point=(0, 0, 25))
        asset = {
            "digest": "mirror",
            "alignment": Alignment((0, 0, 0), (0, 0, 25)).to_json(),
            "metadata": json.dumps({
                "assets": {"source": {"sha256": "mirror"}},
                "interfaces": {"reflecting_surface": {"point_mm": [0, 0, 25], "normal": [1, 0, 0]}},
            }),
        }
        mirror = self.project.components["A"]
        self.workspace.view.geometries.update({"A": resolve_geometry(mirror, {model_key(mirror): asset}),
                                               "B": geometry, "C": geometry})
        self.workspace.auto_aim.click()
        self.assertEqual(self.project.auto_aim_components, {"A"})
        self.assertEqual(self.project.placements["A"].yaw_deg, 45)
        self.workspace.commit_placements({"C": pose(50, 100)})
        self.assertEqual(self.project.placements["A"].yaw_deg, 67.5)
        self.history.undo()
        self.assertEqual(self.project.placements["C"], pose(100, 150))
        self.assertEqual(self.project.placements["A"].yaw_deg, 45)
        self.history.undo()
        self.assertFalse(self.project.auto_aim_components)
        self.assertEqual(self.project.placements["A"].yaw_deg, 0)

    def test_table_validation_and_undo_preserve_size_and_height_together(self):
        original_size = (self.project.board_width_mm, self.project.board_height_mm)
        holes = HoleGrid(25.4, 12.7, 12.7, 10)
        self.workspace.update_table(500, 400, 70, holes)
        with self.assertRaises(ValueError):
            self.workspace.update_table(120, 350, 80)
        with self.assertRaises(ValueError):
            self.workspace.update_table(250, 350, -1)
        self.assertEqual(self.history.count(), 1)
        self.assertEqual((self.project.board_width_mm, self.project.board_height_mm, self.project.beam_height_mm),
                         (500, 400, 70))
        self.assertEqual(self.project.hole_grid, holes)
        self.history.undo()
        self.assertEqual((self.project.board_width_mm, self.project.board_height_mm), original_size)
        self.assertEqual(self.project.beam_height_mm, 60)
        self.assertEqual(self.project.hole_grid, HoleGrid())
        self.history.redo()
        self.assertEqual(self.workspace.view.scene().board.width(), 500)
        self.assertEqual(self.project.beam_height_mm, 70)
        self.assertEqual(self.project.hole_grid, holes)

    def test_half_steps_snap_independently_of_physical_holes(self):
        view = self.workspace.view
        self.assertEqual(view.scene().hole_axes[0][:2], (25, 50))
        for spacing, point in ((12.5, (50, 37.5)), (12.7, (50.8, 38.1))):
            with self.subTest(spacing=spacing):
                self.workspace.configure_snap(True, spacing, OPTICAL_REFERENCE)
                result = view.shifted_placements({}, "C", view.scene_position(45, 40), True)
                self.assertEqual(result["C"], pose(*point))
                self.assertEqual(view.scene().hole_axes[0][:2], (25, 50))

    def test_group_mount_snap_respects_hole_margin_and_rotated_anchor(self):
        view = self.workspace.view
        self.project.placements.clear()
        self.workspace.update_table(93.2, 85, 60, HoleGrid(25.4, 12.7, 12.7, 10))
        view.geometries["A"] = ComponentGeometry(optical_point=tuple(np.array([4.0, 3.0, 25.0])))
        self.workspace.commit_placements({"A": Placement(40, 23, 90, OPTICAL_REFERENCE), "B": pose(60, 23)})
        self.workspace.configure_snap(True, None, MOUNT_REFERENCE)
        view.set_selection(("A", "B"))
        result = view.shifted_placements(view.selected_placements(), "A", view.scene_position(150, 45), True)
        contact = mounting_origin(result["A"], view.optical_point("A"))
        self.assertAlmostEqual(contact[0], 63.5)
        self.assertAlmostEqual(contact[1], 38.1)
        self.assertAlmostEqual(result["B"].x_mm - result["A"].x_mm, 20)
        self.assertAlmostEqual(result["B"].y_mm, result["A"].y_mm)
        self.assertEqual(result["A"].reference, OPTICAL_REFERENCE)
        self.assertTrue(self.workspace.commit_placements(result))
        self.assertEqual(self.project.placements, result)

    def test_schematic_deletion_and_layout_edit_replay_in_chronological_order(self):
        self.workspace.commit_placements({"A": pose(125, 50)})
        components = self.project.components.copy()
        del components["A"]
        self.history.push(SchematicEdit(self.project, "Delete Component", components, {}, (((), ()), ((), ())),
                                        lambda *_: self.workspace.set_project(self.project)))
        self.assertNotIn("A", self.project.placements)
        self.history.undo()
        self.assertEqual(self.project.placements["A"], pose(125, 50))
        self.history.undo()
        self.assertEqual(self.project.placements["A"], pose(100, 50))
        self.history.redo()
        self.history.redo()
        self.assertNotIn("A", self.project.placements)

    def test_table_check_lists_pairs_and_leaves_virtual_source_out_of_mechanical_checks(self):
        self.workspace.commit_placements({"A": pose(0, 25), "B": pose(5, 25), "IN": pose(0, 25)})
        issues = {(issue.kind, issue.keys): issue.detail for issue in table_issues(self.project, self.workspace.view)}
        self.assertIn(("Beyond table edge", ("A",)), issues)
        self.assertIn("placeholder", issues["Overlapping footprints", ("A", "B")])
        self.assertIn(("Missing CAD", ("B",)), issues)
        self.assertIn(("Unplaced", ("C",)), issues)
        self.assertFalse(any("IN" in keys for _, keys in issues))
