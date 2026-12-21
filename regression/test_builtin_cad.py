"""Regression checks for the provenance boundary and legacy stage references."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "tools")]

from audit_default_pack import BUILTIN, verify
from cad_assets import Alignment, decode_mesh, plan_footprint
from layout_plans import STAGES, PLATES, plan_svg
from catalog import Catalog
from dlc_support import BUILTIN_PACK_ID, install_builtin_file, missing_dlc
from project import Project
from stage_motion import stage_body


class BuiltinCadTests(unittest.TestCase):
    def test_reviewed_inventory(self):
        verify()
        with TemporaryDirectory() as folder:
            changed = Path(folder) / "changed.opticraft-dlc"
            changed.write_bytes(BUILTIN.read_bytes())
            with ZipFile(changed, "a") as archive:
                archive.writestr("unexpected.step", b"unreviewed")
            with self.assertRaisesRegex(ValueError, "unlisted"):
                verify(changed)

    def test_stage_and_plate_plans_match_mesh_groups(self):
        layout = ROOT / "assets/layout"
        plans = json.loads((layout / "plan_views.json").read_text(encoding="utf8"))
        with ZipFile(BUILTIN) as archive:
            for part in json.loads(archive.read("parts.json")):
                slug = part["part_id"].split(".")[-1]
                if slug not in STAGES + PLATES:
                    continue
                assets = part["assets"]
                entry = plans[assets["source"]["sha256"]]
                self.assertEqual(entry["mesh_sha256"], assets["mesh"]["sha256"])
                self.assertEqual(entry["alignment"], part["alignment"])
                frame = Alignment.from_json(json.dumps(part["alignment"]))
                mesh = decode_mesh(archive.read(assets["mesh"]["path"]))
                groups = [(0, "fixed"), (1, "moving")] if slug in STAGES else [(None, "body")]
                self.assertEqual(set(entry["views"]), {name for _, name in groups})
                for index, name in groups:
                    group = stage_body(mesh, index)
                    view = entry["views"][name]
                    self.assertEqual(view["outline"], [list(p) for p in plan_footprint(group, frame)])
                    self.assertAlmostEqual(view["lowest_z"], group.points[:, 2].min())
                    self.assertEqual((layout / view["svg"]).read_text(encoding="utf8"),
                                     plan_svg(slug, name))

    def test_legacy_stage_roundtrip_with_fresh_library(self):
        path = ROOT / "regression/fixtures/AI_NOPA.opticraft"
        original = json.loads(path.read_text(encoding="utf8"))
        keys = [key for key, ref in original["model_references"].items()
                if ref.get("model", {}).get("part_id", "").startswith("thorlabs.xr25p-m-")]
        self.assertTrue(keys)
        with TemporaryDirectory() as folder:
            catalog = Catalog(Path(folder) / "catalog.db")
            install_builtin_file(catalog)
            project = Project.from_data(original)
            copy = Path(folder) / "copy.opticraft"
            project.save(copy)
            restored = Project.load(copy)
            for key in keys:
                component = restored.components[key]
                ref = component.model_revision
                self.assertEqual(ref.pack_id, BUILTIN_PACK_ID)
                self.assertTrue(ref.part_id.startswith("opticraftstudio.defaults.ocs-ts25-"))
                self.assertTrue(component.spec_label.startswith("OCS-TS25-"))
                self.assertEqual(project.components[key].optic_purchase, component.optic_purchase)
                self.assertEqual(project.placements[key], restored.placements[key])
                self.assertFalse(missing_dlc(catalog, [component], restored.dlc_requirements))
