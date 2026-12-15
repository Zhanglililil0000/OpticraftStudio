"""Regression coverage for parts-list groups, default assemblies and render visibility."""

from dataclasses import replace
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pyvista as pv

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from catalog import Catalog
from dlc_support import BUILTIN_PACK_ID, install_builtin_file, preferred_builtin_mount, preferred_dlc_model
from hole_grid import HoleGrid
from library_types import model_key
from project import Component, Placement, Project
from purchase_part import PurchasePart
from scene3d import TableScene


class PurchaseAndMountTests(unittest.TestCase):
    def test_bill_splits_mounts_and_stages_from_optics(self):
        project = Project()
        mirror = Component("M", "Mirrors", "Mirror", "", "", 0, 0, symbol="mirror",
                           optic_purchase=PurchasePart("Test", "Optic"),
                           mount_purchase=PurchasePart("Test", "Holder"))
        project.components = {
            "M": mirror,
            "M2": replace(mirror, id="M2"),
            "ST": Component("ST", "Stages", "Stage", "", "", 0, 0, symbol="translation_stage"),
            "D": Component("D", "Detectors", "Detector", "", "", 0, 0, symbol="detector"),
        }
        self.assertEqual([(group[0].section, group[0].category, len(group)) for group in project.bill()], [
            ("Optical Components", "Mirror", 2),
            ("Optomechanics", "Mirror Mount", 2),
            ("Optomechanics", "Translation Stage", 1),
            ("Other Components", "Detector", 1),
        ])

    def test_default_mounts_use_the_builtin_fit_and_calibration(self):
        with TemporaryDirectory() as directory:
            catalog = Catalog(Path(directory) / "catalog.sqlite3")
            install_builtin_file(catalog)
            available = catalog.drawing_models()
            models = {m.symbol: preferred_dlc_model(available, m.symbol) for m in available if m.symbol}
            mounts = {"mirror": "mirror-mount-1inch", "hwp": "rotation-mount-1inch",
                      "qwp": "rotation-mount-1inch", "lens": "fixed-lens-mount-1inch"}
            for symbol, part_id in mounts.items():
                with self.subTest(symbol=symbol):
                    optic = Project().make_component({**models[symbol].snapshot(), "symbol": symbol})
                    mount = preferred_builtin_mount(catalog, optic)
                    self.assertIsNotNone(mount)
                    self.assertEqual(mount.model_revision.pack_id, BUILTIN_PACK_ID)
                    self.assertEqual(mount.model_revision.part_id, f"{BUILTIN_PACK_ID}.{part_id}")

            optic = Project().make_component({**models["lens"].snapshot(), "symbol": "lens"})
            lookup = catalog.model_records_for_parts
            for diameter, thickness, calibrated in ((12.7, 5, True), (25.4, 7, True), (25.4, 5, False)):
                with self.subTest(diameter=diameter, thickness=thickness, calibrated=calibrated):
                    def with_optic_geometry(parts):
                        records = lookup(parts)
                        key = model_key(optic)
                        record = dict(records[key])
                        metadata = json.loads(record["metadata"])
                        metadata["geometry_parameters"].update(diameter_mm=diameter, thickness_mm=thickness)
                        if not calibrated:
                            metadata["interfaces"].pop("back_face")
                        records[key] = dict(record, metadata=json.dumps(metadata))
                        return records

                    with patch.object(catalog, "model_records_for_parts", side_effect=with_optic_geometry):
                        self.assertIsNone(preferred_builtin_mount(catalog, optic))


class RenderSupportTests(unittest.TestCase):
    def test_visibility_survives_grid_and_placement_updates(self):
        project = Project()
        part = Component("L", "Lenses", "Lens", "", "", 0, 0, symbol="lens")
        project.components[part.id] = part
        project.place(part.id, Placement(120, 150, 0))
        plotter = pv.Plotter(off_screen=True)
        self.addCleanup(plotter.close)
        catalog = SimpleNamespace(cad_assets_for_parts=lambda parts: {})
        scene = TableScene(plotter, project, catalog, {})
        board = (*scene.breadboard_actors, *scene.hole_actors)
        post = scene.posts[part.id]
        optic = scene.parts[part.id][0][0]
        for breadboard, rods in ((True, False), (False, True), (False, False), (True, True)):
            with self.subTest(breadboard=breadboard, rods=rods):
                scene.set_support_visibility(show_breadboard=breadboard, show_support_rods=rods)
                self.assertTrue(all(bool(actor.visibility) == breadboard for actor in board))
                self.assertEqual(bool(post.visibility), rods)
                self.assertTrue(optic.visibility)
        scene.set_support_visibility(show_breadboard=False, show_support_rods=False)
        project.hole_grid = HoleGrid(25.4)
        project.place(part.id, Placement(140, 190, 45))
        self.assertTrue(scene.update_placements(project))
        self.assertFalse(any(actor.visibility for actor in (*board, scene.hole_dots, post)))
        self.assertTrue(optic.visibility)
        project.beam_height_mm = None
        scene.update_placements(project)
        scene.set_support_visibility(show_breadboard=True, show_support_rods=True)
        self.assertFalse(post.visibility)


if __name__ == "__main__":
    unittest.main()
