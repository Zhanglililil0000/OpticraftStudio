from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter, QColor
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QLabel, QListWidget, QVBoxLayout, QWidget,
)
from beam_preferences import SCALES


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
