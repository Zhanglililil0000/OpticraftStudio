"""P0 acceptance tests with an isolated user profile."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from PySide6.QtWidgets import QApplication, QDialogButtonBox
from beam_preferences import BeamPreferences, PreferencesDialog, SCALES, FEATURE
from catalog import Catalog
from dlc_ui import DlcManager
from main import MainWindow
from project import Project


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
        manager.listing.selectRow(manager.listing.rowCount() - 1)
        self.assertEqual(manager.listing.item(0, 2).text(), "Model")
        self.assertEqual(manager.listing.item(manager.listing.currentRow(), 2).text(), "Feature")
        self.assertEqual(prefs.state, "Not installed")
        project = Project()
        path = self.root / "copy.opticraft"
        project.save(path)
        self.assertNotIn("feature_extensions", json.loads(path.read_text(encoding="utf-8")))
        project.feature_extensions = {FEATURE: {"inputs": [800], "probes": [{"name": "A"}]},
                                      "future": {"unknown": True}}
        window.set_project(project)
        self.assertIn("preserved", window.statusBar().currentMessage())
        window.write_project(path)
        for state in ("Disabled", "Enabled"):
            manager.toggle.click()
            self.assertEqual(prefs.state, state)
        restarted = BeamPreferences(self.root)
        self.assertEqual(restarted.state, "Enabled")
        self.assertFalse(restarted.simulating)
        self.assertEqual(Project.load(path).feature_extensions, project.feature_extensions)
        prefs.simulating = True
        manager.toggle.click()
        self.assertFalse(prefs.simulating)
        manager.remove.click()
        self.assertEqual(prefs.state, "Not installed")
        self.assertFalse(window.isWindowModified())
        self.assertEqual(BeamPreferences(self.root, self.root / "absent").state, "Unavailable")
        window.close()

    def test_package_verification_and_local_install(self):
        bad = self.root / "bad.opticraft-dlc"
        bad.write_bytes(self.prefs.bundle.read_bytes() + b"changed")
        with self.assertRaises(ValueError):
            self.prefs.install(None, bad)
        self.assertFalse(self.prefs.installed.exists())
        self.prefs.install(None, self.prefs.bundle)
        self.prefs.change(None)
        local = BeamPreferences(self.root, self.root / "missing")
        self.assertEqual(local.state, "Enabled")
        self.assertIsNotNone(local.module)
        local.change(None, remove=True)
        self.assertEqual(local.state, "Unavailable")
