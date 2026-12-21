"""Regression tests for automatic schematic mirror/optic orientation on load."""

from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from project import Project
from schematic_orientation import _symbol_angle, _travel_direction, orient_schematic_project, MIRROR_SYMBOLS
from schematic_symbols import component_symbol


TEST_DIR = Path(__file__).resolve().parent


def _angular_diff(a, b, period=360.0):
    return abs((a - b + period / 2) % period - period / 2)


class SchematicOrientationTests(unittest.TestCase):
    def test_crossed_shg_mirrors_align_on_load(self):
        project = Project.load(TEST_DIR / "CrossedSHG_P6.opticraft")
        oriented = orient_schematic_project(project)
        self.assertLessEqual(_angular_diff(oriented["M6"].schematic_angle_deg, -1.43), 0.5)
        self.assertLessEqual(_angular_diff(oriented["M9"].schematic_angle_deg, -88.57), 0.5)

    def test_return_paths_mirrors_align_on_load(self):
        project = Project.load(TEST_DIR / "ReturnPaths_P5.opticraft")
        oriented = orient_schematic_project(project)
        for key, part in oriented.items():
            sym = component_symbol(part)
            if sym not in MIRROR_SYMBOLS or not part.auto_orient:
                continue
            inc, out = [], []
            for beam in project.beams.values():
                direction = _travel_direction(oriented[beam.source], oriented[beam.target])
                if direction is None:
                    continue
                if beam.target == key:
                    inc.append(direction)
                if beam.source == key and beam.exit_port != "transmitted":
                    out.append(direction)
            expected = _symbol_angle(sym, inc, out)
            self.assertIsNotNone(expected)
            self.assertLessEqual(_angular_diff(part.schematic_angle_deg, expected[0], expected[1]), 0.5)

    def test_manual_orientation_is_preserved(self):
        project = Project.load(TEST_DIR / "CrossedSHG_P6.opticraft")
        project.components["M6"] = replace(project.components["M6"], auto_orient=False, schematic_angle_deg=-135.0)
        oriented = orient_schematic_project(project)
        self.assertEqual(oriented["M6"].schematic_angle_deg, -135.0)
        self.assertLessEqual(_angular_diff(oriented["M9"].schematic_angle_deg, -88.57), 0.5)


if __name__ == "__main__":
    unittest.main()
