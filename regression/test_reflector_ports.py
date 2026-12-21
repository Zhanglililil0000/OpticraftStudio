"""Two independent reflector ports survive snapping, rotations and CAD transforms."""
from dataclasses import replace
from math import dist
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from beam_paths import compare_paths
from catalog import Catalog
from dlc_support import install_builtin_file
from hole_grid import HoleGrid
from layout_arrange import arrange_unplaced
from main import MainWindow
from project import Beam, BeamPath, Project, OPTICAL_REFERENCE, Placement
from scene3d import TableScene
from schematic_orientation import orient_schematic_edit
from schematic_ui import SYMBOL_CENTER


class ReflectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.catalog = Catalog(Path(directory.name) / "catalog.sqlite3")
        install_builtin_file(cls.catalog)
        cls.models = {m.symbol: m for m in cls.catalog.drawing_models()}

    def setUp(self):
        self.w = MainWindow(self.catalog)
        self.addCleanup(self.w.close)
        self.addCleanup(self.w.project_history.setClean)

    def diagram(self, symbol, angle=0):
        p = Project()
        p.hole_grid = HoleGrid(25.4)
        for key, kind, x, y in (("a", "beam_entry", -127, 0), ("b", symbol, 0, 0),
                                ("c", "beam_entry", -152.4, 25.4)):
            if angle == 90:
                x, y = -y, x
            pt = self.w.schematic.canvas.snapped(QPointF(x, y) - SYMBOL_CENTER, Qt.KeyboardModifier.NoModifier)
            part = p.make_component(dict(self.models[kind].snapshot(), symbol=kind), pt.toTuple())
            p.components[key] = replace(part, id=key)
        p.store_beam(Beam("in", "a", "b"))
        p.store_beam(Beam("out", "b", "c", exit_port="reflected"))
        p.components = orient_schematic_edit(Project(), p.components, p.beams)
        self.w.set_project(p)
        return p

    def test_orthogonal_and_reciprocal(self):
        for angle in (0, 90):
            p = self.diagram("roof_mirror", angle)
            axis = 0 if angle else 1
            layout = arrange_unplaced(p, {})
            self.assertEqual(layout["b"].yaw_deg, -angle)
            across = "x_mm" if angle else "y_mm"
            self.assertAlmostEqual(abs(getattr(layout["b"], across) - getattr(layout["c"], across)), 25.4)
            a, b = [self.w.beam_items[k].trace for k in ("in", "out")]
            for path in (a, b):
                self.assertAlmostEqual(path.pointAtPercent(0).toTuple()[axis],
                                       path.pointAtPercent(1).toTuple()[axis])
            self.assertAlmostEqual(dist(a.pointAtPercent(1).toTuple(), b.pointAtPercent(0).toTuple()), 25.4)
            p.store_beam(Beam("back", "b", "a"))
            self.w.refresh_beams()
            start = self.w.beam_items["back"].trace.pointAtPercent(0)
            self.assertAlmostEqual(dist(a.pointAtPercent(1).toTuple(), start.toTuple()), 25.4)

    def test_michelson_returns_retrace_splitter_arms(self):
        for symbol in ("splitter", "pbs"):
            p = Project()
            for key, kind, x, y in (("in", "beam_entry", 100, 200), ("bs", symbol, 200, 200),
                                    ("m1", "mirror", 300, 200), ("m2", "mirror", 200, 300),
                                    ("det", "detector", 200, 100)):
                part = p.make_component(self.models[kind].snapshot(), (x, y))
                p.components[key] = replace(part, id=key)
                p.place(key, Placement(x, y, 0, OPTICAL_REFERENCE))
            p.store_beam(Beam("in", "in", "bs"))
            p.store_beam(Beam("det", "bs", "det"))
            for key, port in (("m1", "transmitted"), ("m2", "reflected")):
                p.store_beam(Beam(key, "bs", key, exit_port=port))
                p.store_beam(Beam(key + "back", key, "bs"))
                p.store_beam_path(BeamPath(key, key, ("bs", key, "bs")))
            self.w.set_project(p)
            self.w.layout_workspace.set_project(p)
            view = self.w.layout_workspace.view
            paths = compare_paths(p, self.catalog)
            self.assertEqual(p.beam_input_port(p.beams["in"]), "input")
            for key in ("m1", "m2"):
                forward = view.beam_line(p.beams[key])
                reverse = view.beam_line(p.beams[key + "back"])
                self.assertEqual(forward.p1(), reverse.p2())
                self.assertEqual(forward.p2(), reverse.p1())
                self.assertAlmostEqual(paths[key].total_mm, 2 * forward.length())
                p.store_beam(replace(p.beams[key], exit_port="auto"))
                self.assertEqual(view.beam_line(p.beams[key]).p1(), view.beam_line(p.beams[key + "back"]).p2())

    def test_layout_and_3d(self):
        for yaw in (0, 90, 180, -90, 45):
            p = self.diagram("roof_mirror")
            for k in p.components:
                p.place(k, Placement(254, 254, yaw, OPTICAL_REFERENCE))
            view = self.w.layout_workspace.view
            self.w.layout_workspace.set_project(p)
            incoming = view.beam_line(p.beams["in"]).p2()
            outgoing = view.beam_line(p.beams["out"]).p1()
            self.assertAlmostEqual(dist(incoming.toTuple(), outgoing.toTuple()), 25.4)
            scene = SimpleNamespace(geometries=view.geometries, placements=p.placements,
                                    optical_heights={"b": 60})
            for port, expected in (("input", incoming), ("auto", outgoing), ("reflected", outgoing)):
                x, y, z = TableScene.beam_contact(scene, "b", port)
                self.assertAlmostEqual(x, expected.x())
                self.assertAlmostEqual(y, p.board_height_mm - expected.y())
                self.assertAlmostEqual(z, 60)
