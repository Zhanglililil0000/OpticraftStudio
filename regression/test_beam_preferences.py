"""P0 acceptance tests with an isolated user profile."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QMessageBox
from beam_preferences import BeamPreferences, SCALES, FEATURE
from catalog import Catalog
from dlc_ui import DlcManager
from main import MainWindow
from project import Project


BUNDLE = Path(__file__).resolve().parents[1] / "dlc" / "BeamPropagation.opticraft-dlc"


class BeamPreferencesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.prefs = BeamPreferences(self.root)

    def test_preview_and_persistence(self):
        self.prefs.install(None, BUNDLE)
        self.prefs.change(None)
        PreferencesDialog = self.prefs.module.preferences_ui.PreferencesDialog
        dialog = PreferencesDialog(self.prefs)
        for scale in SCALES:
            dialog.scale.setCurrentText(scale)
            self.assertEqual(dialog.sample.scale, scale)
            self.assertFalse(dialog.grab().isNull())
        dialog.reject()
        self.assertEqual(self.prefs.scale, "1×")
        dialog = PreferencesDialog(self.prefs)
        dialog.scale.setCurrentText("10×")
        dialog.apply()
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.RestoreDefaults).click()
        self.assertEqual(dialog.sample.scale, "1×")
        dialog.reject()
        self.assertEqual(BeamPreferences(self.root).scale, "10×")

    def test_manager_and_project_round_trip(self):
        catalog = Catalog(self.root / "catalog.sqlite3")
        window = MainWindow(catalog)
        prefs = window.preferences
        manager = DlcManager(catalog, window, prefs)
        self.assertEqual(prefs.state, "Not installed")
        self.assertEqual(manager.listing.rowCount(), 1)
        self.assertEqual(manager.listing.item(0, 2).text(), "Model")

        project = Project()
        path = self.root / "copy.opticraft"
        project.save(path)
        self.assertNotIn("feature_extensions", json.loads(path.read_text(encoding="utf-8")))
        project.feature_extensions = {FEATURE: {"inputs": [800], "probes": [{"name": "A"}]},
                                      "future": {"unknown": True}}
        window.set_project(project)
        self.assertNotIn("Beam", window.statusBar().currentMessage())
        window.write_project(path)
        portable = self.root / "renamed.opticraft-dlc"
        portable.write_bytes(BUNDLE.read_bytes())
        with patch("dlc_ui.QFileDialog.getOpenFileName", return_value=(str(portable), "")):
            manager.install_feature()
        portable.unlink()
        self.assertEqual(manager.listing.item(manager.listing.currentRow(), 2).text(), "Feature")
        self.assertEqual(prefs.state, "Disabled")
        manager.toggle.click()
        self.assertEqual(prefs.state, "Enabled")
        restarted = BeamPreferences(self.root)
        self.assertEqual(restarted.state, "Enabled")
        self.assertFalse(restarted.simulating)
        self.assertEqual(Project.load(path).feature_extensions, project.feature_extensions)
        prefs.simulating = True
        manager.toggle.click()
        self.assertFalse(prefs.simulating)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            manager.remove.click()
        self.assertEqual(manager.listing.rowCount(), 1)
        self.assertEqual(prefs.state, "Not installed")
        self.assertFalse(window.isWindowModified())
        self.assertEqual(BeamPreferences(self.root).state, "Not installed")
        window.close()

    def test_package_verification_and_local_install(self):
        bad = self.root / "bad.opticraft-dlc"
        bad.write_bytes(BUNDLE.read_bytes() + b"changed")
        with self.assertRaises(ValueError):
            self.prefs.install(None, bad)
        self.assertFalse(self.prefs.installed.exists())
        self.prefs.install(None, BUNDLE)
        self.prefs.change(None)
        local = BeamPreferences(self.root)
        self.assertEqual(local.state, "Enabled")
        self.assertIsNotNone(local.module)
        local.change(None, remove=True)
        self.assertEqual(local.state, "Not installed")

    def test_ui_lifecycle_and_data(self):
        w = MainWindow(Catalog(self.root / "catalog.sqlite3"))
        self.addCleanup(w.close)
        p = Project.load(BUNDLE.parents[1] / "regression" / "fixtures" / "NOPA_P10.opticraft")
        w.set_project(p)
        prefs = w.preferences
        w.tabs.setCurrentWidget(w.layout_workspace)
        fields = w.schematic.inspector.component

        def check(active):
            for action in (w.sim_action, w.profile_action, w.preferences_action):
                self.assertEqual(action.isVisible(), active)
            self.assertEqual(not w.maintenance_workspace.probe.isHidden(), active)
            self.assertEqual(fields.beam_editor is not None, active)
            self.assertEqual(bool(p.spectral_edges()), active)
            if not active:
                self.assertFalse(w.sim_action.isChecked())
                self.assertTrue(w.beam_details.isHidden())
                self.assertFalse(w.layout_workspace.view.envelope.spans)
                self.assertIsNone(w.layout_workspace.focus_position.controls)
                self.assertIsNone(prefs.module)

        check(False)
        prefs.install(w, BUNDLE)
        check(False)
        prefs.change(w)
        check(True)
        w.sim_action.trigger()
        self.assertTrue(prefs.simulating)
        prefs.change(w)
        check(False)
        path = self.root / "disabled.opticraft"
        w.write_project(path)
        restored = Project.load(path)
        self.assertEqual(restored.components, p.components)
        self.assertEqual(restored.feature_extensions, p.feature_extensions)
        prefs.change(w)
        check(True)
        prefs.change(w, remove=True)
        check(False)
        self.assertFalse(w.isWindowModified())

    def test_incompatible_copy_is_inert(self):
        self.prefs.install(None, BUNDLE)
        self.prefs.change(None)
        self.prefs.installed.write_bytes(b"damaged")
        with patch("feature_loader.load", side_effect=AssertionError("unexpected code load")):
            w = MainWindow(Catalog(self.root / "catalog.sqlite3"))
            self.addCleanup(w.close)
            self.assertEqual(w.preferences.state, "Incompatible")
            self.assertIsNone(w.preferences.module)
            self.assertFalse(w.profile_action.isVisible())
