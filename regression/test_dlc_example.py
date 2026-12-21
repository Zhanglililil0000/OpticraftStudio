"""Keep the published DLC exercise in sync with the editable draft."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from catalog import Catalog
from component_geometry import resolve_geometry
from component_pack import load_pack
from dlc_draft import PackDraft
from placement_geometry import table_point
from project import OPTICAL_REFERENCE, Placement, Project


class ReferenceCellTests(unittest.TestCase):
    def test_install_and_rotate_example(self):
        source = ROOT / "examples" / "ReferenceCell"
        release = load_pack(source.with_suffix(".opticraft-dlc"))
        self.assertEqual(PackDraft.open(source).validate().digest, release.digest)
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "library.sqlite3")
            catalog.install_pack(release)
            model, = catalog.drawing_models()
            self.assertEqual(model.symbol, "cuvette")
            self.assertEqual(model.component_kind.name, "Reference Cell")
            project = Project()
            cell = project.add(model.snapshot())
            geometry = resolve_geometry(cell, catalog.cad_assets_for_parts([cell], include_mesh=False))
            for yaw, incoming, outgoing in ((0, (190, 150), (210, 150)), (90, (200, 140), (200, 160))):
                pose = Placement(200, 150, yaw, OPTICAL_REFERENCE)
                for role, expected in (("input", incoming), ("output", outgoing)):
                    point = table_point(geometry.contact_point(role), pose, geometry.optical_point)
                    self.assertEqual(point[:2], expected)
