"""Optional bundled feature registration and user-local display preferences."""

import feature_loader
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Signal, Qt, QRectF
from PySide6.QtGui import QPainter, QColor
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QLabel, QListWidget, QMessageBox, QVBoxLayout, QWidget,
)


FEATURE = "beam-propagation"
BUNDLE = Path(__file__).resolve().parents[1] / "dlc" / "BeamPropagation.opticraft-dlc"
SCALES = ("1×", "2×", "5×", "10×", "20×", "Auto")


class BeamPreferences(QObject):
    changed = Signal()

    def __init__(self, directory, bundle=BUNDLE):
        super().__init__()
        self.store = QSettings(str(directory / "preferences.ini"), QSettings.Format.IniFormat)
        self.simulating = False
        self.bundle = bundle
        self.installed = directory / "features" / "BeamPropagation.opticraft-dlc"
        self.version = self.release(bundle)
        self.local_version = self.release(self.installed)
        self.module = None
        if self.local_version and self.state == "Enabled":
            self.module = feature_loader.load(self.installed, FEATURE)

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
            return self.install(parent, self.bundle)
        return self.update(parent, {"features/beamEnabled": not remove and self.state == "Disabled"})

    @property
    def scale(self):
        value = self.store.value("display/beamScale")
        return value if value in SCALES else SCALES[0]

    @property
    def state(self):
        if not self.local_version:
            return "Not installed" if self.version else "Unavailable"
        return "Enabled" if self.store.value("features/beamEnabled", False, type=bool) else "Disabled"

    def update(self, parent, values):
        if values.get("features/beamEnabled"):
            self.module = feature_loader.load(self.installed, FEATURE)
        previous = {key: self.store.value(key) for key in values}
        for key, value in values.items():
            self.store.setValue(key, value)
        self.store.sync()
        if self.store.status() != QSettings.Status.NoError:
            for key, value in previous.items():
                self.store.setValue(key, value)
            QMessageBox.warning(parent, "Preferences", "Could not save user preferences.")
            return False
        if self.state != "Enabled":
            self.simulating = False
            self.module = None
        self.changed.emit()
        return True


class BeamSample(QWidget):
    """Fixed physical sample, independent of the open project."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(340, 144)
        self.scale = SCALES[0]

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#f2f6fb"))
        # Match the sample width to roughly 15% of the preview height.
        factor = (min((1, 2, 5, 10, 20), key=lambda n: abs(4 * n - self.height() * .15))
                  if self.scale == "Auto" else int(self.scale[:-1]))
        mid = self.height() / 2
        painter.fillRect(QRectF(16, mid - 2 * factor, self.width() - 32, 4 * factor),
                         QColor("#95c9f4"))
        painter.setPen(QColor("#185988"))
        painter.drawLine(16, int(mid), self.width() - 16, int(mid))
        painter.drawText(16, 21, f"Sample  ·  Ø 2.00 mm  ·  {factor}×")
        painter.end()


class PreferencesDialog(QDialog):
    def __init__(self, prefs, parent=None):
        super().__init__(parent)
        self.prefs = prefs
        self.setWindowTitle("Preferences")
        self.resize(610, 360)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row, 1)
        groups = QListWidget()
        groups.addItem("Display")
        groups.setCurrentRow(0)
        groups.setFixedWidth(132)
        row.addWidget(groups)
        panel = QVBoxLayout()
        row.addLayout(panel, 1)
        form = QFormLayout()
        self.scale = QComboBox()
        self.scale.addItems(SCALES)
        self.scale.setCurrentText(prefs.scale)
        form.addRow("Beam Display Scale", self.scale)
        panel.addLayout(form)
        self.sample = BeamSample()
        panel.addWidget(self.sample)
        hint = QLabel("Default: 1×. Only the drawn width changes. Auto fits the preview. "
                      "Enable Beam Propagation and toggle Layout → Beam Simulation to see the envelope.")
        hint.setWordWrap(True)
        panel.addWidget(hint)
        panel.addStretch()
        panel.addWidget(QLabel(f"Beam Propagation: {prefs.state}  ·  Settings → Manage DLCs"))
        button = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(button.Ok | button.Cancel | button.Apply | button.RestoreDefaults)
        buttons.button(button.RestoreDefaults).clicked.connect(lambda: self.scale.setCurrentIndex(0))
        buttons.button(button.Apply).clicked.connect(self.apply)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.scale.currentTextChanged.connect(self.preview)
        self.preview(self.scale.currentText())

    def preview(self, scale):
        self.sample.scale = scale
        self.sample.update()

    def apply(self):
        return self.prefs.update(self, {"display/beamScale": self.scale.currentText()})

    def accept(self):
        if self.apply():
            super().accept()
