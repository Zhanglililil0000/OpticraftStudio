"""Verify multi-component stage layout and measurement entry defaults."""

import json
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtCore import QPointF
from PySide6.QtGui import QUndoStack
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from component_geometry import ComponentGeometry
from layout_ui import LayoutWorkspace
from maintenance_ui import MaintenanceWorkspace, MeasurementDialog
from placement_geometry import mounting_origin
from project import MOUNT_REFERENCE, Beam, Component, Placement, Project
from stage_motion import StageTravel


class StageAndMaintenanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.project = Project()
        self.stage = Component("S", "Stages", "Stage", "", "", 0, 0, symbol="translation_stage")
        self.optic = Component("L", "Lenses", "Lens", "", "", 50, 0, symbol="lens")
        self.project.components = {part.id: part for part in (self.stage, self.optic)}
        self.project.place("S", Placement(150, 180, 90, stage_position_mm=4))

    def test_multiple_payloads_keep_independent_positions_and_follow_the_carriage(self):
        self.project.components["M"] = Component("M", "Mirrors", "Mirror", "", "", 80, 0, symbol="mirror")
        self.project.store_beam(Beam("B", "L", "M"))
        history = QUndoStack()
        layout = LayoutWorkspace(history=history)
        self.addCleanup(layout.close)
        layout.set_project(self.project)
        view = layout.view
        view.geometries["S"] = ComponentGeometry(optical_point=(0, 0, 0), stage_travel=StageTravel(-12.5, 12.5),
                                                 stage_deck_mm=23)
        view.geometries["L"] = ComponentGeometry(optical_point=(3, 0, 40))
        deck = ((-40, -40), (40, -40), (40, 40), (-40, 40))
        optic = ((-8, -8), (8, -8), (8, 8), (-8, 8))
        view.shapes["S"] = [(deck, None, False, True)]
        view.footprints.update({"S": deck, "L": optic, "M": optic})
        for key in ("L", "M"):
            view.shapes[key] = [(optic, None, False, False)]

        layout.pick_marker("S")
        for key in ("L", "M"):
            layout.payload_choices.setCurrentIndex(layout.payload_choices.findData(key))
            layout.attach_button.click()
        self.assertEqual(self.project.stage_payloads, {"S": ("L", "M")})
        self.assertEqual(layout.stage_members.count(), 2)
        self.assertEqual(layout.payload_choices.findData("L"), -1)
        self.assertNotEqual(self.project.placements["L"], self.project.placements["M"])
        self.assertFalse(view.clash_pairs)
        stage_layer = view.part_items["S"].zValue()
        self.assertLess(stage_layer, view.beam_items["B"].zValue())
        self.assertLess(stage_layer, view.part_items["M"].zValue())

        untouched = self.project.placements["M"]
        layout.pick_marker("L")
        beam_item = view.beam_items["B"]
        for key in ("L", "M"):
            self.assertGreater(beam_item.zValue(), view.part_items[key].zValue())
        self.assertEqual(beam_item.line(), view.beam_line(self.project.beams["B"]))
        self.assertFalse(layout.x.isReadOnly())
        layout.x.setValue(173)
        layout.configure_snap(True, None, MOUNT_REFERENCE)
        target = QPointF(173, self.project.board_height_mm - 192)
        snapped = view.shifted_placements(view.selected_placements(), "L", target, snap=True)
        self.assertTrue(layout.commit_placements(snapped))
        lens = self.project.placements["L"]
        mx, my, _ = mounting_origin(lens, view.optical_point("L"))
        grid = self.project.hole_grid
        self.assertAlmostEqual((mx - grid.origin_x_mm) / grid.pitch_mm, round((mx - grid.origin_x_mm) / grid.pitch_mm))
        self.assertAlmostEqual((my - grid.origin_y_mm) / grid.pitch_mm, round((my - grid.origin_y_mm) / grid.pitch_mm))
        self.assertEqual(self.project.placements["M"], untouched)

        layout.pick_marker("S")
        layout.x.setValue(200)
        layout.stage_position.setValue(-12.5)
        for key, before in (("L", lens), ("M", untouched)):
            pose = self.project.placements[key]
            self.assertAlmostEqual(pose.x_mm, before.x_mm + 50)
            self.assertAlmostEqual(pose.y_mm, before.y_mm - 16.5)
        layout.yaw.setValue(180)
        for key, before in (("L", lens), ("M", untouched)):
            pose = self.project.placements[key]
            self.assertAlmostEqual(pose.x_mm, 212.5 - (before.y_mm - 184))
            self.assertAlmostEqual(pose.y_mm, 180 + before.x_mm - 150)
            self.assertEqual(abs(pose.yaw_deg), 180)

        before_group = self.project.placements.copy()
        view.set_selection(("S", "L", "M"))
        group_target = QPointF(210, self.project.board_height_mm - 185)
        group = view.shifted_placements(view.selected_placements(), "S", group_target, snap=False)
        self.assertTrue(layout.commit_placements(group))
        for key, before in before_group.items():
            mx, my, _ = mounting_origin(self.project.placements[key], view.optical_point(key))
            before_x, before_y, _ = mounting_origin(before, view.optical_point(key))
            self.assertAlmostEqual(mx, before_x + 10)
            self.assertAlmostEqual(my, before_y + 5)

        layout.pick_marker("S")
        mounted = self.project.placements.copy()
        layout.stage_members.setCurrentRow(0)
        layout.detach_button.click()
        self.assertEqual(self.project.stage_payloads, {"S": ("M",)})
        self.assertEqual(self.project.placements, mounted)
        layout.stage_position.setValue(-10)
        self.assertEqual(self.project.placements["L"], mounted["L"])
        self.assertAlmostEqual(self.project.placements["M"].x_mm, mounted["M"].x_mm - 2.5)
        history.undo()
        history.undo()
        self.assertEqual(self.project.stage_payloads, {"S": ("L", "M")})
        layout.unplace()
        self.assertFalse(self.project.placements)
        history.undo()
        self.assertEqual(self.project.placements, mounted)
        self.assertEqual(self.project.stage_payloads, {"S": ("L", "M")})

    def test_stage_links_load_legacy_single_ids_and_round_trip_lists(self):
        self.project.place("L", Placement(150, 184, 90))
        self.project.stage_payloads = {"S": ("L",)}
        with TemporaryDirectory() as directory:
            path = Path(directory) / "project.opticraft"
            self.project.save(path)
            data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["layout"]["stage_payloads"], {"S": ["L"]})
        self.assertEqual(Project.from_data(data).stage_payloads, self.project.stage_payloads)
        data["layout"]["stage_payloads"]["S"] = "L"
        legacy = Project.from_data(data)
        self.assertEqual(legacy.stage_payloads, self.project.stage_payloads)
        self.assertEqual(legacy.placements, self.project.placements)
        data["layout"]["stage_payloads"]["S"] = ["L", "L"]
        with self.assertRaises(ValueError):
            Project.from_data(data)

    def test_measurement_defaults_are_specific_to_the_selected_component(self):
        first = MeasurementDialog(self.project, "L", None)
        self.addCleanup(first.close)
        self.assertEqual(first.point.text(), "Default")
        self.project.record_measurement("S", "Stage entry", "Average Power", 20, "mW", "")
        self.project.record_measurement("L", "Lens output", "Pulse Energy", 1.25, "nJ", "Prior note")
        next_measurement = MeasurementDialog(self.project, "L", None)
        self.addCleanup(next_measurement.close)
        self.assertEqual(next_measurement.point.text(), "Lens output")
        self.assertEqual(next_measurement.quantity.currentText(), "Pulse Energy")
        self.assertEqual(next_measurement.unit.currentText(), "nJ")
        self.assertEqual(next_measurement.value.value(), 0)
        self.assertEqual(next_measurement.note.toPlainText(), "")

    def test_locate_ring_clears_on_background_or_button(self):
        workspace = MaintenanceWorkspace()
        self.addCleanup(workspace.close)
        workspace.set_project(self.project)
        workspace.pick_marker("L")
        self.assertFalse(workspace.locate.isEnabled())
        workspace.pick_marker("S")
        self.assertTrue(workspace.locate.isEnabled())
        workspace.locate.click()
        self.assertTrue(workspace.location_ring.isVisible())
        workspace.view.backgroundPicked.emit()
        self.assertFalse(workspace.location_ring.isVisible())
        self.assertFalse(workspace.locate.isChecked())
        workspace.locate.click()
        workspace.locate.click()
        self.assertFalse(workspace.location_ring.isVisible())


if __name__ == "__main__":
    unittest.main()
