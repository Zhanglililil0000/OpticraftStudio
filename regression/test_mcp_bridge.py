"""Exercise opt-in local automation against an isolated, unsaved desktop project."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from PySide6.QtCore import QProcess, QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from catalog import Catalog
from dlc_support import install_builtin_file
from main import MainWindow
from project import Project
from project_api import available_models


class DesktopMCPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.catalog = Catalog(Path(folder.name) / "test.db")
        install_builtin_file(cls.catalog)
        cls.models = {m.symbol: m.model_id for m in available_models(cls.catalog).values()}

    def setUp(self):
        self.window = MainWindow(self.catalog)
        self.bridge = self.window.mcp_bridge
        self.addCleanup(self.window.close)
        self.addCleanup(self.window.project_history.setClean)
        self.addCleanup(self.bridge.stop)
        self.assertFalse(self.bridge.server.isListening())
        self.session = uuid4().hex
        self.bridge.endpoint += '-' + self.session
        self.assertTrue(self.bridge.start())

    def propose(self, **changes):
        return self.bridge.dispatch(dict(method="propose_changes",
                                         params=dict(revision=self.bridge.revision(), changes=changes)))

    def test_review_and_history(self):
        add = [dict(model_id=self.models["source"], label="L", x=0, y=0),
               dict(model_id=self.models["pbs"], label="BS", x=200, y=0),
               dict(model_id=self.models["mirror"], label="M", x=200, y=-150)]
        changes = dict(add=add, connect=[dict(source="L", target="BS"),
                                         dict(source="BS", target="M", exit_port="reflected")],
                       place=[dict(component="M", x_mm=100, y_mm=150)])
        project = self.window.project
        rejected = self.propose(**changes)
        self.assertFalse(project.components)
        self.bridge.dialog.reject()
        self.assertEqual(self.bridge.results[rejected["proposal_id"]], "rejected")
        self.assertFalse(project.components)
        preview = self.propose(**changes)
        self.bridge.dialog.accept()
        self.assertEqual(self.bridge.results[preview["proposal_id"]], "applied")
        self.assertEqual(len(project.beams), 2)
        self.assertEqual(self.window.project_history.count(), 1)
        self.assertTrue(self.window.isWindowModified())
        self.window.step_history()
        self.assertFalse(project.components or project.placements or project.beams)
        self.window.step_history(redo=True)
        self.assertEqual(len(project.placements), 1)
        self.assertIsNone(self.window.path)
        self.window.set_project(Project())
        self.assertFalse(self.bridge.server.isListening())

    def test_rollback_and_stale_review(self):
        add = [dict(model_id=self.models["source"], label="L", x=0, y=0)]
        for bad in [dict(connect=[dict(source="L", target="L")]),
                    dict(place=[dict(component="L", x_mm=-1, y_mm=10)]),
                    dict(delete=["L"]), dict(add=add*2)]:
            with self.assertRaises(ValueError):
                self.propose(**{"add": add, **bad})
            self.assertIsNone(self.bridge.dialog)
            self.assertFalse(self.window.project.components)
        proposal = self.propose(add=add)
        self.window.project.board_width_mm += 25
        self.bridge.dialog.accept()
        self.assertEqual(self.bridge.results[proposal["proposal_id"]], "stale")
        self.assertFalse(self.window.project.components)
        self.bridge.stop()
        with self.assertRaises(ValueError):
            self.bridge.dispatch(dict(method="get_project"))

    def test_splitter_review_and_method_boundary(self):
        add = [dict(model_id=self.models[symbol], label=label, x=x, y=y)
               for symbol, label, x, y in (("pbs", "BS", 0, 0), ("detector", "A", 100, 0),
                                            ("detector", "B", 0, -100))]
        proposal = self.propose(add=add, connect=[dict(source="BS", target=target) for target in ("A", "B")])
        self.assertIn("Check splitter exits", {i["kind"] for i in proposal["issues"]})
        self.bridge.dialog.reject()
        for method in ("apply", "save", "delete", "execute"):
            with self.assertRaises(ValueError):
                self.bridge.dispatch(dict(method=method))
        self.assertEqual(self.window.project_history.count(), 0)

    def test_optical_delay_and_failed_paths(self):
        project = Project.load(ROOT / "regression/fixtures/AI_NOPA.opticraft")
        self.window.set_project(project)
        self.assertTrue(self.bridge.start())
        stage, payloads = next((k, vs) for k, vs in project.stage_payloads.items()
                               if project.components[vs[0]].display_label == "RR")
        key = payloads[0]
        upstream = next(b.source for b in project.beams.values() if b.target == key)
        downstream = next(b.target for b in project.beams.values() if b.source == key)
        visits = [upstream, key, downstream]

        def call(method, **params):
            return self.bridge.dispatch(dict(method=method, params=params))

        old = project.placements.copy()
        solution = call("solve_stage", stage=stage, visits=visits, delta_mm=10)
        self.assertAlmostEqual(solution["movement_mm"], -5)
        self.assertEqual(project.placements, old)
        with self.assertRaises(ValueError):
            call("solve_stage", stage=stage, visits=visits, delta_mm=1000)
        baseline = call("compare_paths", visits=visits, reference=visits)
        self.assertEqual(baseline["difference_mm"], 0)
        self.propose(place=[solution["place"]])
        self.bridge.dialog.accept()
        new = call("compare_paths", visits=visits)["path"]
        self.assertAlmostEqual(new["geometric_mm"] - baseline["path"]["geometric_mm"], 10)
        self.window.step_history()
        self.assertEqual(project.placements, old)
        broken = call("compare_paths", visits=[upstream, stage])["path"]
        self.assertIsNone(broken["geometric_mm"])
        self.assertIn("missing_directed_beam", broken["segments"][0]["issues"])

    def test_simulation_alignment_and_image_permission(self):
        import feature_loader
        from dataclasses import replace
        project = Project.load(ROOT / "Test/BeamFocus_P1.opticraft")
        self.window.set_project(project)
        self.assertTrue(self.bridge.start())
        with self.assertRaises(ValueError):
            self.bridge.dispatch(dict(method="get_diagram", params={"view": "layout"}))
        with self.assertRaises(ValueError):
            self.bridge.dispatch(dict(method="simulate_beam"))
        self.window.preferences.module = feature_loader.load(ROOT / "dlc/BeamPropagation.opticraft-dlc",
                                                             "beam-propagation")
        result = self.bridge.dispatch(dict(method="simulate_beam"))
        waist = result["routes"][0][1]["waists"]["tangential"]
        self.assertAlmostEqual(waist["from_span_start_mm"], 100.013, places=3)
        self.assertAlmostEqual(waist["diameter_mm"], .050929, places=6)
        lens = self.bridge.dispatch(dict(method="check_alignment"))["optics"][0]
        self.assertEqual(lens["status"], "aligned")
        key = lens["component"]
        project.placements[key] = replace(project.placements[key], yaw_deg=20)
        report = self.bridge.dispatch(dict(method="check_alignment"))["optics"][0]
        self.assertAlmostEqual(report["correction_deg"], -20)
        issues = self.bridge.dispatch(dict(method="check_project"))["issues"]
        self.assertTrue(any(i["kind"] == "Check port direction" and i["keys"][0] == key
                            and abs(i["error_deg"]) > 10 for i in issues))
        self.assertEqual(project.placements[key].yaw_deg, 20)
        self.bridge.images.setChecked(True)
        self.bridge.stop()
        self.assertFalse(self.bridge.images.isChecked())

    def test_stage_motion(self):
        project = Project.load(ROOT / "regression/fixtures/AI_NOPA.opticraft")
        self.window.set_project(project)
        self.assertTrue(self.bridge.start())
        stage = next(iter(project.stage_payloads))
        payload = project.stage_payloads[stage][0]
        old = project.placements.copy()
        with self.assertRaises(ValueError):
            self.propose(place=[dict(component=stage, stage_position_mm=13)])
        project.position_locks.add(payload)
        with self.assertRaises(ValueError):
            self.propose(place=[dict(component=stage, stage_position_mm=5)])
        project.position_locks.clear()
        self.propose(place=[dict(component=stage, stage_position_mm=5)])
        self.bridge.dialog.accept()
        self.assertNotEqual(old[payload], project.placements[payload])
        self.window.step_history()
        self.assertEqual(project.placements, old)

    @unittest.skipUnless(os.environ.get("OPTICRAFT_MCP_PYTHON"), "Optional MCP SDK environment")
    def test_stdio_sdk(self):
        self.bridge.images.setChecked(True)
        process = QProcess()
        loop = QEventLoop()
        process.finished.connect(loop.quit)
        timer = QTimer()
        timer.setInterval(50)
        timer.timeout.connect(lambda: self.bridge.dialog and self.bridge.dialog.accept())
        timer.start()
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)
        timeout.start(45000)
        process.start(os.environ["OPTICRAFT_MCP_PYTHON"], [str(ROOT/"integrations/mcp/smoke_client.py"), self.session])
        loop.exec()
        timer.stop()
        if process.state() != QProcess.NotRunning:
            process.kill()
            process.waitForFinished()
            self.fail("SDK request timed out")
        self.assertEqual(process.exitCode(), 0, bytes(process.readAllStandardError()).decode(errors="replace"))
        self.assertEqual(len(self.window.project.beams), 1)
