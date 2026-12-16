"""Check default platform seating, port locations and filter fit."""
from math import dist
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from cad_assets import decode_mesh
from catalog import Catalog
from component_geometry import resolve_geometry
from dlc_support import install_builtin_file, preferred_builtin_mount
from mirror_assembly import assembly_models
from placement_geometry import table_point
from project import Project, Placement, OPTICAL_REFERENCE


class PlatformTests(unittest.TestCase):
    def test_seating_and_ports(self):
        with TemporaryDirectory() as tmp:
            c = Catalog(Path(tmp) / "library.sqlite3")
            install_builtin_file(c)
            models = {m.symbol: m for m in c.drawing_models()}
            project = Project()
            for symbol in ("prism", "splitter", "pbs", "roof_mirror", "crystal", "filter"):
                with self.subTest(symbol=symbol):
                    part = project.add(dict(models[symbol].snapshot(), symbol=symbol))
                    part.mount = preferred_builtin_mount(c, part)
                    assets = c.cad_assets_for_parts(assembly_models([part]))
                    g = resolve_geometry(part, assets)
                    mount, optic = g.pieces
                    self.assertTrue(optic.seated)
                    points = optic.transform(decode_mesh(optic.asset["mesh"]).points)
                    if symbol == "filter":
                        self.assertEqual(part.mount.label, "1-inch Fixed Lens Mount")
                        self.assertAlmostEqual(points[:, 0].min(), -3)
                        self.assertAlmostEqual(points[:, 0].max(), 0)
                        continue
                    self.assertEqual(part.mount.model_revision.part_id, "opticraftstudio.defaults.square-platform-486")
                    base = mount.transform(decode_mesh(mount.asset["mesh"]).points)
                    np.testing.assert_allclose(np.ptp(base[:, :2], axis=0), [48.6, 48.6], atol=1e-4)
                    self.assertAlmostEqual(points[:, 2].min(), base[:, 2].max(), places=5)
                    np.testing.assert_allclose(points[:, :2].min(0) + points[:, :2].max(0), 0, atol=.001)
                    pose = Placement(200, 200, 45, OPTICAL_REFERENCE)
                    contacts = {k: table_point(v, pose, g.optical_point, 60) for k, v in g.ports.items()}
                    for pt in contacts.values():
                        self.assertAlmostEqual(pt[2], 60)
                    if symbol == "roof_mirror":
                        self.assertAlmostEqual(dist(contacts["input"], contacts["output"]), 25.4)
                    if symbol in ("pbs", "splitter"):
                        self.assertIn("reflected", contacts)
            path = Path(tmp) / "seated.opticraft"
            project.save(path)
            self.assertEqual(Project.load(path).components, project.components)

    def test_stage_plate_and_retired_prism(self):
        from dataclasses import replace
        from mirror_assembly import MountModel
        from schematic_symbols import SYMBOLS
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "library.sqlite3")
            install_builtin_file(catalog)
            models = catalog.drawing_models()
            self.assertNotIn("right_angle_prism", SYMBOLS)
            self.assertFalse(any(m.symbol=="right_angle_prism" for m in models))
            self.assertTrue(any(m.symbol=="prism" for m in models))
            plate = next(m for m in models if m.part_id.endswith(".square-platform-486-low"))
            mirror = next(m for m in models if m.symbol=="roof_mirror")
            part = Project().make_component(mirror.snapshot())
            part = replace(part, mount=MountModel("", "", plate.model_revision, plate.spec_label))
            g = resolve_geometry(part, catalog.cad_assets_for_parts(assembly_models([part])))
            base, optic = g.pieces
            points = base.transform(decode_mesh(base.asset["mesh"]).points)
            np.testing.assert_allclose([points[:,2].min(), points[:,2].max()], [0,12], atol=1e-5)
            self.assertTrue(optic.seated)
            self.assertAlmostEqual(g.optical_point[2],24.7)
            self.assertAlmostEqual(dist(g.ports["input"], g.ports["output"]),25.4)
