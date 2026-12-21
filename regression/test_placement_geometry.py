"""Optical reference, calibrated ports and project format regression tests."""

from dataclasses import replace
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from cad_assets import Alignment
from component_geometry import resolve_geometry
from hole_grid import HoleGrid
from layout_arrange import arrange_unplaced
from library_types import model_key
from mirror_assembly import validate_assembly_interfaces
from placement_geometry import POST_RADIUS_MM, minimum_beam_height, mounting_origin, optical_placement, table_point
from project import MOUNT_REFERENCE, OPTICAL_REFERENCE, Beam, Component, Placement, Project


class OpticalPlacementTests(unittest.TestCase):
    def test_imperial_hole_centers_share_origin_and_edge_clearance(self):
        grid = HoleGrid(25.4, 12.7, 6.35, 10)
        self.assertEqual(grid.hole_axes(65, 55), ((12.7, 38.1), (31.75,)))
        self.assertEqual(grid.nearest_hole(60, 0, 65, 55), (38.1, 31.75))
        self.assertIsNone(grid.nearest_hole(6, 6, 15, 15))
        self.assertEqual(HoleGrid().hole_axes(50, 51), ((25,), (25, 50)))

    def test_optical_edit_preserves_legacy_mount_until_rotated(self):
        point = (15.2, 0.0, 25.4)
        saved = Placement(120, 85, 0, MOUNT_REFERENCE)
        editable = optical_placement(saved, point)
        self.assertEqual(editable.reference, OPTICAL_REFERENCE)
        np.testing.assert_allclose(mounting_origin(editable, point), (120, 85, 0))
        rotated = replace(editable, yaw_deg=90)
        np.testing.assert_allclose(table_point(point, rotated, point, 50.8), (135.2, 85, 50.8))
        np.testing.assert_allclose(mounting_origin(rotated, point, 50.8), (135.2, 69.8, 25.4))

    def test_clearance_accounts_for_an_assembly_below_its_anchor(self):
        self.assertAlmostEqual(minimum_beam_height((-17.292, 9.134, 26.232), -4.952), 31.184)

    def test_batch_placement_validates_every_member_before_moving(self):
        project = Project()
        self.assertEqual(project.beam_height_mm, 60)
        part = Component("a", "Mirrors", "Mirror", "", "", 0, 0, symbol="mirror")
        project.components[part.id] = part
        original = Placement(25, 25, 0, OPTICAL_REFERENCE)
        project.place(part.id, original)
        with self.assertRaises(ValueError):
            project.place_many({part.id: replace(original, x_mm=50), "missing": original})
        self.assertEqual(project.placements, {part.id: original})

    def test_initial_grid_places_optical_point_and_leaves_room_for_post(self):
        project = Project()
        project.resize_board(100, 100)
        part = Component("a", "Mirrors", "Mirror", "", "", 0, 0, symbol="mirror")
        project.components[part.id] = part
        optical = (-43, 0, 25)
        outline = ((-3, -3), (3, -3), (3, 3), (-3, 3))
        placement = arrange_unplaced(project, {"a": outline}, {"a": optical}, {"a"})["a"]
        self.assertEqual(placement.reference, OPTICAL_REFERENCE)
        self.assertEqual(placement.x_mm, 50)
        mount = mounting_origin(placement, optical)
        self.assertEqual(2 * POST_RADIUS_MM, 12.5)
        self.assertLessEqual(mount[0] + POST_RADIUS_MM, project.board_width_mm)

    def test_calibrated_input_and_transmission_use_the_cad_frame(self):
        part = Component("lens", "Lenses", "Lens", "Test", "L1", 0, 0, symbol="lens")
        alignment = Alignment((5, 0, 2), (12, 3, 20))
        metadata = {
            "assets": {"source": {"sha256": "test-lens"}},
            "type_id": "optics.lens",
            "interfaces": {
                "optical_input": {"point_mm": [10, 3, 20], "normal": [-1, 0, 0]},
                "transmitted_output": {"point_mm": [14, 3, 20], "normal": [1, 0, 0]},
            },
        }
        validate_assembly_interfaces(metadata)
        asset = {"digest": "test-lens", "metadata": json.dumps(metadata), "alignment": alignment.to_json()}
        geometry = resolve_geometry(part, {model_key(part): asset})
        placement = Placement(100, 80, 90, OPTICAL_REFERENCE)
        np.testing.assert_allclose(table_point(geometry.contact_point("input"), placement, geometry.optical_point, 60),
                                   (100, 78, 60))
        np.testing.assert_allclose(table_point(geometry.contact_point("transmitted"), placement, geometry.optical_point, 60),
                                   (100, 82, 60))
        self.assertEqual(geometry.contact_point("auto"), geometry.optical_point)

    def test_project_reads_legacy_mounts_and_round_trips_new_optical_settings(self):
        raw = {
            "version": 2,
            "components": [
                {"id": key, "category": "General", "spec_label": key, "maker": "", "number": "", "x": 0, "y": 0}
                for key in ("a", "b")
            ],
            "beams": [{"id": "ab", "source": "a", "target": "b"}],
            "layout": {"width_mm": 300, "height_mm": 300, "placements": {"a": {"x_mm": 35, "y_mm": 50, "yaw_deg": 0}}},
        }
        for version in (1, 2):
            with self.subTest(version=version):
                legacy = Project.from_data({**raw, "version": version})
                self.assertIsNone(legacy.beam_height_mm)
                self.assertEqual(legacy.hole_grid, HoleGrid())
                self.assertEqual(legacy.placements["a"].reference, MOUNT_REFERENCE)
                self.assertFalse(legacy.auto_aim_components)
                self.assertFalse(legacy.maintenance_notes)
        project = Project.from_data(raw)
        self.assertIsNone(project.beam_height_mm)
        self.assertEqual(project.placements["a"].reference, MOUNT_REFERENCE)
        self.assertEqual(project.beams["ab"].exit_port, "auto")
        project.place("b", Placement(100, 120, 90, OPTICAL_REFERENCE))
        project.store_beam(Beam("ab", "a", "b", exit_port="reflected"))
        project.set_beam_height(65)
        project.hole_grid = HoleGrid(25.4, 12.7, 6.35, 10)
        project.components["a"] = replace(project.components["a"], symbol="mirror")
        project.components["b"] = replace(project.components["b"], symbol="lens")
        project.auto_aim_components.update(("a", "b"))
        project.record_measurement("a", "Before sample", "Pulse Energy", 1.2, "µJ", "")
        project.record_note("a", "Adjusted the mirror.\nVerify tomorrow.")
        with patch("project.QSaveFile") as save_file:
            file = save_file.return_value
            file.open.return_value = True
            file.write.side_effect = len
            file.commit.return_value = True
            project.save(Path("roundtrip.opticraft"))
            saved = json.loads(file.write.call_args.args[0])
            recovered = Project.from_data(saved)
        self.assertEqual(saved["layout"]["auto_aim_mirrors"], ["a"])
        self.assertEqual(saved["layout"]["auto_align_components"], ["b"])
        self.assertEqual(recovered.beam_height_mm, 65)
        self.assertEqual(recovered.hole_grid, project.hole_grid)
        self.assertEqual(recovered.placements, project.placements)
        self.assertEqual(recovered.beams, project.beams)
        self.assertEqual(recovered.auto_aim_components, {"a", "b"})
        self.assertEqual(recovered.measurements, project.measurements)
        self.assertEqual(recovered.maintenance_notes, project.maintenance_notes)


if __name__ == "__main__":
    unittest.main()
