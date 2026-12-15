"""Exercise the shipped schematic optics through the actual palette and project."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from cad_assets import decode_mesh
from catalog import Catalog
from dlc_support import install_builtin_file
from main import MainWindow
from project import Project
from schematic_symbols import beam_port, symbol_renderer
from schematic_palette import ComponentPalette
from schematic_export import export_schematic


QUERIES = {
    "filter": "滤镜", "convex_mirror": "凸面镜", "concave_mirror": "凹面镜",
    "roof_mirror": "中空屋脊", "parabolic_mirror": "抛物面镜", "prism": "Prism",
    "window": "窗口片", "grating": "光栅", "chopper": "斩波器", "shutter": "快门",
    "right_angle_prism": "直角棱镜", "cylindrical_lens": "柱透镜", "mask": "Mask",
}


class DefaultOpticsTests(unittest.TestCase):
    def test_symbols(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        catalog = Catalog(root / "catalog.sqlite3")
        install_builtin_file(catalog)
        window = MainWindow(catalog)
        self.addCleanup(window.close)
        self.addCleanup(window.project_history.setClean)
        palette = ComponentPalette(catalog)
        for i, (key, query) in enumerate(QUERIES.items()):
            with self.subTest(key=key):
                palette.query.setText(query)
                self.assertEqual(palette.selected_symbol(), key)
                self.assertIsNot(symbol_renderer(key), symbol_renderer("generic"))
                model = palette.models[key]
                self.assertTrue(decode_mesh(catalog.cad_asset(model.model_id)["mesh"]).n_cells)
                part = window.add_component(palette.snapshot(), (i % 5 * 140, i // 5 * 120))
                self.assertEqual(part.symbol, key)
        for key in ("roof_mirror", "right_angle_prism"):
            self.assertNotEqual(beam_port(key, False), beam_port(key, True))
        window.project.save(root / "sample.opticraft")
        self.assertEqual(Project.load(root / "sample.opticraft").components, window.project.components)
        export_schematic(window.schematic.scene, root / "drawing.svg")
