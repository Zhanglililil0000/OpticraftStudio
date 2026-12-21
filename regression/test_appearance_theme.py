"""Regression tests for the Westlake Photonics theme switcher and Phosphor Duotone icons."""

import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "app") not in sys.path:
    sys.path.insert(0, str(ROOT / "app"))

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

import appearance
import catalog
import main


class ThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        prefs = QSettings(str(Path(folder.name) / "appearance.ini"), QSettings.IniFormat)
        self.enterContext(patch.object(appearance, "_settings", return_value=prefs))

    def tearDown(self):
        appearance.set_toolbar_labels(False, persist=False)
        appearance.set_dynamic_enabled(False, persist=False)
        appearance.set_symbol_pack(appearance.DEFAULT_SYMBOL_PACK, persist=False)
        appearance.apply_appearance(self.app, appearance.DEFAULT_THEME, persist=False)

    def test_three_theme_icon_switcher(self):
        appearance.apply_appearance(self.app, "aurora_light", persist=False)
        with tempfile.TemporaryDirectory() as tmp:
            cat = catalog.Catalog(Path(tmp) / "test.sqlite3")
            win = main.MainWindow(cat)
            try:
                self.assertEqual(tuple(win.theme_switcher.buttons.keys()), appearance.THEME_ORDER)
                for key in ("aurora_light", "darkroom", "titanium", "aurora_light"):
                    btn = win.theme_switcher.buttons[key][0]
                    btn.click()
                    self.assertEqual(appearance.current_theme_name(), key)
                    self.assertTrue(btn.isChecked())
                    self.assertFalse(btn.icon().isNull())
                qss = self.app.styleSheet()
                self.assertIn("#004990", qss)
                self.assertIn("#f18d00", qss)
                # Verify switchable symbol icon packs (Modern Westlake <-> Classic Original)
                self.assertEqual(appearance.current_symbol_pack(), "westlake")
                win.symbol_pack_actions["classic"].trigger()
                self.assertEqual(appearance.current_symbol_pack(), "classic")
                win.symbol_pack_actions["westlake"].trigger()
                self.assertEqual(appearance.current_symbol_pack(), "westlake")
                # Verify Dynamic animation toggle
                win.dynamic_action.setChecked(True)
                self.assertTrue(appearance.is_dynamic_enabled())
                self.assertTrue(win._dynamic_timer.isActive())
                win.dynamic_action.setChecked(False)
                self.assertFalse(appearance.is_dynamic_enabled())
                self.assertFalse(win._dynamic_timer.isActive())
            finally:
                win.close()


if __name__ == "__main__":
    unittest.main()
