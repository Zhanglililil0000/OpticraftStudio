"""Regression tests for automatic schematic mirror/optic orientation on load."""

from dataclasses import replace
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from PySide6.QtWidgets import QApplication

from catalog import Catalog
from main import MainWindow
from project import Beam, Component, Project
from schematic_orientation import (_symbol_angle, _travel_direction, orient_schematic_edit,
                                   orient_schematic_project, MIRROR_SYMBOLS)
from schematic_symbols import component_symbol


TEST_DIR = Path(__file__).resolve().parent / "fixtures"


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

    def test_chained_return_ports_orient_in_dependency_order(self):
        project = Project()
        for key, symbol, x, y in (
            ("A", "beam_entry", -127, 0), ("R1", "roof_mirror", 0, 0),
            ("R2", "roof_mirror", -127, 25.4), ("M", "mirror", 40, 70),
            ("D", "detector", 0, 100),
        ):
            project.components[key] = Component(key, "", symbol, "", "", x, y, symbol=symbol)
        # Deliberately store the edges out of optical order.
        for key, source, target in (("out", "R2", "M"), ("end", "M", "D"),
                                    ("input", "A", "R1"), ("inter", "R1", "R2")):
            project.store_beam(Beam(key, source, target))
        project.components = orient_schematic_project(project)
        moved = {**project.components, "A": replace(project.components["A"], y=-80)}
        oriented = orient_schematic_edit(project, moved, project.beams)
        angle, period = _symbol_angle("mirror", [_travel_direction(oriented["R2"], oriented["M"])],
                                      [_travel_direction(oriented["M"], oriented["D"])])
        self.assertLessEqual(_angular_diff(oriented["M"].schematic_angle_deg, angle, period), 0.01)
        project.components = oriented
        # Reopening the just-oriented project must not shift its saved angles.
        self.assertEqual(orient_schematic_project(project), oriented)

    def test_manual_orientation_is_preserved(self):
        project = Project.load(TEST_DIR / "CrossedSHG_P6.opticraft")
        project.components["M6"] = replace(project.components["M6"], auto_orient=False, schematic_angle_deg=-135.0)
        oriented = orient_schematic_project(project)
        self.assertEqual(oriented["M6"].schematic_angle_deg, -135.0)
        self.assertLessEqual(_angular_diff(oriented["M9"].schematic_angle_deg, -88.57), 0.5)


class LiveOrientationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.window = MainWindow(Catalog(self.folder / "catalog.sqlite3"))
        self.addCleanup(self.close_window)

    def close_window(self):
        self.window.non_schematic_modified = False
        self.window.project_history.setClean()
        self.window.update_modified()
        self.window.close()

    def diagram(self):
        project = Project()
        for key, symbol, x, y in (
            ("source", "beam_entry", -127, 0),
            ("roof", "roof_mirror", 0, 0),
            ("mirror", "mirror", -127, 25.4),
            ("detector", "detector", -127, 200),
            ("manual", "mirror", 100, 200),
        ):
            project.components[key] = Component(key, "", symbol, "", "", x, y, symbol=symbol)
        project.components["manual"] = replace(project.components["manual"], auto_orient=False,
                                                schematic_angle_deg=73.0)
        for name, source, target, port in (
            ("input", "source", "roof", "auto"),
            ("return", "roof", "mirror", "reflected"),
            ("output", "mirror", "detector", "reflected"),
        ):
            project.store_beam(Beam(name, source, target, exit_port=port))
        return project

    def test_drag_updates_return_port_and_downstream_mirror_then_undo_redo(self):
        project = self.diagram()
        self.window.set_project(project)
        before = project.components.copy()
        original_trace = self.window.beam_items["return"].trace.pointAtPercent(0)
        before_history = self.window.project_history.count()

        source = self.window.items["source"]
        source.setPos(-127, -80)
        preview = {key: item.angle for key, item in self.window.items.items()}
        roof = self.window.items["roof"]
        trace = self.window.beam_items["return"].trace
        self.assertNotEqual(trace.pointAtPercent(0), original_trace)
        self.assertEqual(trace.pointAtPercent(0), roof.beam_anchor(outgoing=True))
        self.assertNotEqual(preview["roof"], before["roof"].schematic_angle_deg)
        self.assertNotEqual(preview["mirror"], before["mirror"].schematic_angle_deg)
        self.assertEqual(preview["manual"], 73.0)
        self.assertEqual(project.components, before)
        self.assertEqual(self.window.project_history.count(), before_history)
        self.assertFalse(self.window.isWindowModified())

        self.window.move_selection({"source": source.pos().toTuple()})
        self.assertEqual(self.window.project_history.count(), before_history + 1)
        after = project.components.copy()
        self.assertEqual(preview, {key: part.schematic_angle_deg for key, part in after.items()})
        self.window.step_history()
        self.assertEqual(project.components, before)
        self.assertEqual(self.window.beam_items["return"].trace.pointAtPercent(0), original_trace)
        self.window.step_history(redo=True)
        self.assertEqual(project.components, after)
        self.assertEqual(self.window.beam_items["return"].trace.pointAtPercent(0),
                         self.window.items["roof"].beam_anchor(outgoing=True))

    def test_cancel_drag_restores_angles_and_return_trace(self):
        project = self.diagram()
        self.window.set_project(project)
        before = project.components.copy()
        trace = self.window.beam_items["return"].trace
        source = self.window.items["source"]
        source.setSelected(True)
        view = self.window.schematic.canvas
        view.drag_anchor = source
        source.setPos(-127, -80)
        self.assertNotEqual(self.window.items["roof"].angle, before["roof"].schematic_angle_deg)
        view.cancel_drag()
        self.assertEqual(project.components, before)
        self.assertEqual(self.window.project_history.count(), 0)
        self.assertEqual({key: item.angle for key, item in self.window.items.items()},
                         {key: part.schematic_angle_deg for key, part in before.items()})
        self.assertEqual(self.window.beam_items["return"].trace, trace)

    def test_open_dirty_only_when_angles_change_and_save_reload(self):
        path = self.folder / "orientation.opticraft"
        project = self.diagram()
        project.components["roof"] = replace(project.components["roof"], schematic_angle_deg=42.0)
        project.save(path)
        original = path.read_bytes()
        self.window.set_project(Project.load(path), path)
        self.assertTrue(self.window.isWindowModified())
        self.assertTrue(self.window.project_history.isClean())
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(self.window.project.components["manual"].schematic_angle_deg, 73.0)
        self.assertEqual(self.window.project.components["roof"].schematic_angle_deg, 0.0)
        self.assertTrue(self.window.write_project(path))
        self.assertFalse(self.window.isWindowModified())
        self.window.set_project(Project.load(path), path)
        self.assertFalse(self.window.isWindowModified())
        self.assertEqual(self.window.project.components["roof"].schematic_angle_deg, 0.0)

    def test_multi_selection_preview_matches_committed_edit(self):
        project = self.diagram()
        self.window.set_project(project)
        before = project.components.copy()
        source = self.window.items["source"]
        mirror = self.window.items["mirror"]
        source.setPos(-150, -60)
        mirror.setPos(-100, 60)
        preview = {key: item.angle for key, item in self.window.items.items()}
        expected = orient_schematic_edit(project, {
            **before,
            "source": replace(before["source"], x=-150, y=-60),
            "mirror": replace(before["mirror"], x=-100, y=60),
        }, project.beams)
        self.assertEqual(preview, {key: part.schematic_angle_deg for key, part in expected.items()})
        self.assertEqual(project.components, before)
        self.window.move_selection({"source": source.pos().toTuple(), "mirror": mirror.pos().toTuple()})
        self.assertEqual(project.components, expected)



if __name__ == "__main__":
    unittest.main()
