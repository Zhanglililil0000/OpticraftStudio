"""Switch the actual Qt menu twice, keeping project and user data intact."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QEvent, QSettings
from PySide6.QtWidgets import QApplication, QLineEdit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import appearance
import ui_language as ui
from dlc_support import install_builtin_file
from main import MainWindow
from catalog import Catalog
from project import Project, Component
from maintenance_ui import MeasurementDialog

class LanguageTests(unittest.TestCase):
    def test_live_menu(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefs = QSettings(str(root / "prefs.ini"), QSettings.IniFormat)
            with patch.object(ui, "settings", return_value=prefs):
                ui.configure_language(app)
                errors = []
                with patch.object(sys, "excepthook", lambda *args: errors.append(args)):
                    self.exercise_window(app, root)
                app.removeEventFilter(app.languages)
                self.assertEqual(errors, [])

    def test_theme_and_symbol_pack_after_chinese_window_is_shown(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefs = QSettings(str(root / "prefs.ini"), QSettings.IniFormat)
            prefs.setValue("ui/language", "zh")
            errors = []
            with (patch.object(ui, "settings", return_value=prefs),
                  patch.object(appearance, "_settings", return_value=prefs),
                  patch.object(sys, "excepthook", lambda *args: errors.append(args))):
                ui.configure_language(app)
                appearance.apply_appearance(app, "aurora_light")
                catalog = Catalog(root / "catalog.sqlite3")
                install_builtin_file(catalog)
                window = MainWindow(catalog)
                try:
                    window.show()
                    app.processEvents()
                    browser = window.schematic.browser
                    browser.query.setText("透镜")
                    selected = browser.tree.currentItem()
                    self.assertIsNotNone(selected)
                    for theme, pack in (("darkroom", "classic"), ("titanium", "westlake"),
                                        ("aurora_light", "classic")):
                        window.theme_switcher.buttons[theme][0].click()
                        window.symbol_pack_actions[pack].trigger()
                        app.processEvents()
                        self.assertEqual(errors, [])
                        self.assertIs(browser.tree.currentItem(), selected)
                        self.assertEqual(browser.query.text(), "透镜")
                        self.assertFalse(browser._search_action.icon().isNull())
                    browser.query.clear()
                    self.assertGreater(browser.tree.topLevelItemCount(), 1)
                finally:
                    window.close()
                    window.deleteLater()
                    app.sendPostedEvents(window, QEvent.Type.DeferredDelete)
                    app.languages.apply("en")
                    app.removeEventFilter(app.languages)
                    appearance.set_symbol_pack(appearance.DEFAULT_SYMBOL_PACK, persist=False)

    def switch(self, app, window, code):
        menu = window.menuBar().actions()[-1].menu()
        choice = next(a for a in menu.actions() if a.data() == code)
        choice.trigger()
        app.processEvents()
        self.assertEqual(app.ui_language, code)
        self.assertEqual(ui.settings().value("ui/language"), code)
        self.assertTrue(choice.isChecked())

    def exercise_window(self, app, root):
        window = MainWindow(Catalog(root / "catalog.sqlite3"))
        ui.add_language_menu(window, app)
        project = Project()
        project.components["x"] = Component("x", "Fiber", "Fiber Coupler", "", "CAD",
                                              100, 120, symbol="fiber", label="Mirror")
        window.set_project(project)
        window.show()
        window.tabs.setCurrentWidget(window.layout_workspace)
        guide_button = window.workspace_toolbar.widgetForAction(window.guides_action)
        self.assertFalse(guide_button.icon().isNull())
        guide_button.click()
        self.assertIs(window.layout_workspace.inspector.currentWidget(), window.layout_workspace.guides_panel)
        snapshot = deepcopy(project.components)
        window.setWindowModified(True)
        item = window.items["x"]
        field = QLineEdit(window)
        field.setText("Mirror")
        try:
            for code in ("zh", "en", "zh", "en"):
                self.switch(app, window, code)
                self.assertEqual(window.tabs.tabText(0), "光路草图" if code == "zh" else "Schematic")
                self.assertIn("指定角度" if code == "zh" else "at an angle", guide_button.toolTip())
                self.assertIs(window.items["x"], item)
                self.assertEqual(project.components, snapshot)
                self.assertTrue(window.isWindowModified())
                self.assertEqual(field.text(), "Mirror")
                dialog = MeasurementDialog(project, "x", window)
                dialog.quantity.setCurrentIndex(1)
                self.assertEqual(dialog.quantity.currentData(), "Pulse Energy")
                self.assertEqual(dialog.quantity.currentText(), "单脉冲能量" if code == "zh" else "Pulse Energy")
                dialog.reject()
                if code == "zh":
                    self.assertEqual(ui.ui_text("Rayleigh range"), "瑞利长度")
                    self.assertEqual(ui.ui_text("Polarizing Beam Splitter"), "偏振分束镜")
        finally:
            window.setWindowModified(False)
            window.close()
            window.deleteLater()
            app.sendPostedEvents(window, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    unittest.main()
