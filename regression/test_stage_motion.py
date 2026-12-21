"""Verify packaged stage bodies, placement transforms, and project compatibility."""

from dataclasses import replace
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np
import pyvista as pv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from cad_assets import Alignment, decode_mesh
from component_geometry import Piece
from component_pack import load_pack
from dlc_support import BUILTIN_PACK_ID, BUILTIN_PACK_PATH
from project import Component, Placement, Project
from scene3d import actor_matrix
from stage_motion import STAGE_GROUP, StageTravel, stage_body


class StageMotionTests(unittest.TestCase):
    def test_released_variants_have_mirrored_fixed_bodies(self):
        pack = load_pack(BUILTIN_PACK_PATH)
        parts = {part.metadata["part_id"]: part for part in pack.parts
                 if part.metadata["type_id"] == "optomechanics.translation_stage"}
        expected = {"opticraftstudio.defaults.ocs-ts25-l", "opticraftstudio.defaults.ocs-ts25-r"}
        self.assertEqual(set(parts), expected)
        for side, sign in (("left", -1), ("right", 1)):
            part = parts[f"opticraftstudio.defaults.ocs-ts25-{side[0]}"]
            travel = StageTravel.from_metadata(part.metadata)
            self.assertEqual(travel, StageTravel(-12.5, 12.5))
            mesh = decode_mesh(part.mesh)
            frame = Alignment.from_json(part.alignment)
            fixed, carriage = (stage_body(mesh, group) for group in (0, 1))
            fixed_points = frame.transform(fixed.points)
            carriage_points = frame.transform(carriage.points)
            self.assertAlmostEqual(fixed_points[:, 2].min(), 0, places=5)
            self.assertAlmostEqual(carriage_points[:, 2].max(), 23, places=4)
            self.assertGreater(sign * (fixed_points[:, 1].max() + fixed_points[:, 1].min()), 0)

    def test_old_stage_bindings_resolve_to_builtin(self):
        data = json.loads((ROOT / "regression" / "fixtures" / "AI_NOPA.opticraft").read_text(encoding="utf8"))
        for side in ("left", "right"):
            part_id = "thorlabs.xr25p-m-" + side
            for revision in (None, 1):
                legacy = dict(part_id=part_id, pack_id="opticraftstudio.thorlabs-models")
                if revision:
                    legacy["revision"] = revision
                key = next(k for k, ref in data["model_references"].items()
                           if ref["model"]["part_id"].startswith("thorlabs.xr25p-m-"))
                data["model_references"][key]["model"] = legacy
                data["dlc_requirements"] = [dict(legacy, publisher="ThorlabsModels")]
                project = Project.from_data(data)
                ref = project.components[key].model_revision
                resolved = part_id if revision else "opticraftstudio.defaults.ocs-ts25-" + side[0]
                self.assertEqual((ref.pack_id, ref.part_id, ref.revision), (BUILTIN_PACK_ID, resolved, revision))
                self.assertIn(resolved, {dep.part_id for dep in project.dlc_requirements.values()})
                self.assertEqual(next(iter(project.dlc_requirements.values())).pack_id, BUILTIN_PACK_ID)

    def test_stages_require_a_fixed_and_moving_group(self):
        mesh = pv.Cube().triangulate()
        travel = StageTravel(-12.5, 12.5)
        with self.assertRaisesRegex(ValueError, STAGE_GROUP):
            travel.validate_mesh(mesh)
        mesh.cell_data[STAGE_GROUP] = np.zeros(mesh.n_cells, dtype=np.uint8)
        with self.assertRaisesRegex(ValueError, STAGE_GROUP):
            travel.validate_mesh(mesh)
        mesh.cell_data[STAGE_GROUP][:3] = 1
        travel.validate_mesh(mesh)
        self.assertEqual(stage_body(mesh, 1).n_cells, 3)

    def test_world_travel_rotates_with_the_base(self):
        part = Component("stage", "Translation Stages", "Stage", "", "", 0, 0, symbol="translation_stage")
        fixed = Piece(part, {}, (0, 0, 0), np.eye(3), stage_group=0)
        moving = replace(fixed, stage_group=1)
        neutral = Placement(110, 90, 90)
        extended = replace(neutral, stage_position_mm=12.5)
        np.testing.assert_allclose(actor_matrix(fixed, extended), actor_matrix(fixed, neutral))
        np.testing.assert_allclose(actor_matrix(moving, extended)[:3, 3], (110, 102.5, 0))

    def test_optional_project_travel_defaults_to_zero_and_round_trips(self):
        part = Component("stage", "Translation Stages", "Stage", "", "", 0, 0, symbol="translation_stage")
        project = Project()
        project.components[part.id] = part
        pose = Placement(100, 95, -45, stage_position_mm=-7.25)
        project.place(part.id, pose)
        with patch("project.QSaveFile") as save_file:
            output = save_file.return_value
            output.open.return_value = True
            output.write.side_effect = len
            output.commit.return_value = True
            project.save("stages.opticraft")
        data = json.loads(output.write.call_args.args[0])
        self.assertEqual(data["layout"]["stage_positions_mm"], {part.id: -7.25})
        self.assertEqual(Project.from_data(data).placements[part.id], pose)
        del data["layout"]["stage_positions_mm"]
        self.assertEqual(Project.from_data(data).placements[part.id], replace(pose, stage_position_mm=0))


if __name__ == "__main__":
    unittest.main()
