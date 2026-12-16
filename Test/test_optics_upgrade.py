"""Distances, mounting and rendering for the 1.4.0 default optics."""
from dataclasses import replace
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from catalog import Catalog
from component_geometry import resolve_geometry
from dlc_support import install_builtin_file
from layout_arrange import arrange_unplaced
from main import MainWindow
from mirror_assembly import MountModel, assembly_models
from project import Project
from scene3d import decode_mesh, face_colors, model_material
from schematic_palette import ComponentPalette


class OpticsUpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        cls.catalog = Catalog(cls.root / "library.sqlite3")
        install_builtin_file(cls.catalog)

    def setUp(self):
        self.window = MainWindow(self.catalog)
        self.addCleanup(self.window.close)
        self.addCleanup(self.window.project_history.setClean)
        self.palette = ComponentPalette(self.catalog)

    def place(self, query, xy=(0, 0)):
        self.palette.query.setText(query)
        snapshot = self.palette.snapshot()
        self.assertIsNotNone(snapshot, query)
        return self.window.add_component(snapshot, xy)

    def test_distances_and_incremental_sync(self):
        a = self.place("convex mirror", (4.2, 8))
        b = self.place("concave mirror", (105.8, 20.7))
        project = self.window.project
        for size in (500, 1200):
            project.resize_board(size, size)
            poses = arrange_unplaced(project, {})
            self.assertAlmostEqual(poses[b.id].x_mm - poses[a.id].x_mm, 101.6)
            self.assertAlmostEqual(poses[b.id].y_mm - poses[a.id].y_mm, -12.7)
        project.place(a.id, poses[a.id])
        self.assertEqual(arrange_unplaced(project, {}), {b.id: poses[b.id]})
        for p in (a, b):
            self.assertEqual(p.mount.label, "MirrorMount1inch")
            assets = self.catalog.cad_assets_for_parts(assembly_models([p]))
            geometry = resolve_geometry(p, assets)
            self.assertEqual(len(geometry.pieces), 2)
            self.assertTrue(geometry.pieces[-1].seated)
            np.testing.assert_allclose(geometry.optical_point, (15.2, 0, 25.4), atol=1e-6)
        project.save(self.root / "mirrors.opticraft")
        self.assertEqual(Project.load(self.root / "mirrors.opticraft").components, project.components)

    def test_one_inch_mount_options(self):
        mirror = self.place("convex mirror")
        models = {m.part_id: m for m in self.catalog.drawing_models()}
        for suffix, point in [("e", (21.1, 0, 25.4)), ("e-r", (21.1, 0, 25.4)),
                              ("c", (19.5, 0, 15.88))]:
            model = models["opticraftstudio.defaults.ocs-mm1-" + suffix]
            mount = MountModel("", "", model.model_revision, model.spec_label)
            part = replace(mirror, mount=mount)
            assets = self.catalog.cad_assets_for_parts(assembly_models([part]))
            geometry = resolve_geometry(part, assets)
            self.assertTrue(geometry.pieces[-1].seated)
            np.testing.assert_allclose(geometry.optical_point, point, atol=1e-6)

    def test_lens_sizes_and_axes(self):
        lens = self.place("2 inch")
        self.assertEqual(lens.mount.label, "2-inch Lens Mount")
        inspector = self.window.schematic.inspector.component
        inspector.model.setCurrentIndex(inspector.model.findText("1-inch Plano-Convex Lens"))
        inspector.commit_cad()
        self.assertEqual(self.window.project.components[lens.id].mount.label, "1-inch Fixed Lens Mount")
        axes = [self.place(query) for query in ("vertical axis", "horizontal axis")]
        self.assertNotEqual(axes[0].model_revision, axes[1].model_revision)
        self.assertEqual([self.window.items[p.id].axis_letter for p in axes], ["V", "H"])
        for p, axis in zip(axes, (2, 1)):
            assets = self.catalog.cad_assets_for_parts([p])
            mesh = decode_mesh(next(iter(assets.values()))["mesh"])
            self.assertTrue(np.allclose(np.abs(mesh.points[:, axis]), 10))

    def test_optical_materials(self):
        for symbol in ("prism", "window", "filter", "grating", "cylindrical_lens"):
            m = self.palette.models[symbol]
            mesh = decode_mesh(self.catalog.cad_asset(m.model_id, m.geometry_revision)["mesh"])
            if symbol == "grating":
                colors = face_colors(mesh)
                self.assertGreater(len(np.unique(colors, axis=0)), 40)
                self.assertEqual(len(np.unique(colors[mesh.cell_centers().points[:, 0] > .01], axis=0)), 1)
            else:
                self.assertLess(model_material(symbol, mesh).opacity, 1)
