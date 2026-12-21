"""Manage an explicitly installed and verified user-local feature."""
from ui_language import ui_text
import logging
from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtWidgets import QMessageBox

import feature_loader

FEATURE = "beam-propagation"
SCALES = ("1×", "2×", "5×", "10×", "20×", "Auto")


class BeamPreferences(QObject):
    changed = Signal()

    def __init__(self, directory):
        super().__init__()
        self.store = QSettings(str(directory / "preferences.ini"), QSettings.Format.IniFormat)
        self.simulating = False
        self.installed = directory / "features" / "BeamPropagation.opticraft-dlc"
        self.local_version = self.release(self.installed)
        self.module = None
        if self.local_version and self.store.value("features/beamEnabled", False, type=bool):
            try:
                self.module = feature_loader.load(self.installed, FEATURE)
            except Exception:
                logging.exception("Feature startup failed, continuing without simulation")

    @staticmethod
    def release(path):
        try:
            return feature_loader.verified(path, FEATURE)[0]["version"]
        except (OSError, ValueError):
            return None

    def install(self, parent, source):
        self.local_version = feature_loader.install(source, self.installed, FEATURE)
        return self.update(parent, {"features/beamEnabled": False})

    def change(self, parent, remove=False):
        if remove:
            self.installed.unlink(missing_ok=True)
            self.local_version = None
        elif not self.local_version:
            return False
        return self.update(parent, {"features/beamEnabled": not remove and self.state == "Disabled"})

    @property
    def scale(self):
        value = self.store.value("display/beamScale")
        return value if value in SCALES else SCALES[0]

    @property
    def state(self):
        if not self.local_version:
            return "Incompatible" if self.installed.is_file() else "Not installed"
        return "Enabled" if self.module else "Disabled"

    def update(self, parent, values):
        module = self.module
        if "features/beamEnabled" in values:
            module = feature_loader.load(self.installed, FEATURE) if values["features/beamEnabled"] else None
        previous = {key: self.store.value(key) for key in values}
        for key, value in values.items():
            self.store.setValue(key, value)
        self.store.sync()
        if self.store.status() != QSettings.Status.NoError:
            for key, value in previous.items():
                self.store.setValue(key, value)
            if "features/beamEnabled" in values and not values["features/beamEnabled"]:
                self.module = None
                self.simulating = False
                self.changed.emit()
            QMessageBox.warning(parent, ui_text("Preferences"), ui_text("Could not save user preferences."))
            return False
        self.module = module
        if not module:
            self.simulating = False
        self.changed.emit()
        return True
