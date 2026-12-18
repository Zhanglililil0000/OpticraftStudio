"""A session-only wavelength selection shared by inspection and collimation."""
from PySide6.QtCore import QEvent, QSignalBlocker, Signal, Qt
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QWidget


class WavelengthPicker(QWidget):
    chosen = Signal(str, float)

    def __init__(self):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        self.range = QLabel()
        self.range.setWordWrap(True)
        self.combo = QComboBox()
        self.combo.setEditable(True)
        self.combo.setInsertPolicy(QComboBox.NoInsert)
        self.combo.setMaximumWidth(110)
        self.combo.setToolTip("Select or type a wavelength in nm. Fixed f and n, no dispersion.")
        layout.addWidget(self.range,1)
        layout.addWidget(self.combo)
        self.combo.lineEdit().installEventFilter(self)
        self.combo.activated.connect(self.apply)
        self.combo.lineEdit().editingFinished.connect(self.apply)
        self.band = None
        self.hide()

    def eventFilter(self,obj,event):
        if event.type()==QEvent.KeyPress and event.key() in (Qt.Key_Return,Qt.Key_Enter):
            self.apply()
            return True
        return super().eventFilter(obj,event)

    def show_band(self,band,samples,points=(),current=None):
        self.band = band
        self.setVisible(bool(band))
        if not band:
            return
        value = samples.get(band.origin)
        self.active = (current if current is not None else band.default_nm if value is None else
                       band.paired(value) if value>band.pump else float("inf"))
        self.range.setText("λ · "+band.limits)
        with QSignalBlocker(self.combo):
            self.combo.clear()
            for nm in dict.fromkeys((band.low,band.ref,band.high,self.active,*points)):
                if band.contains(nm):
                    self.combo.addItem(f"{nm:.12g}",nm)
            self.combo.setEditText(f"{self.active:.12g}" if band.contains(self.active) else "Blocked")
        self.combo.setStyleSheet("")

    def apply(self):
        if not self.band:
            return
        try:
            value = float(self.combo.currentText())
        except ValueError:
            value = -1
        if not self.band.contains(value):
            self.combo.setEditText(f"{self.active:.12g}" if self.band.contains(self.active) else "Blocked")
            self.range.setText("Use "+self.band.limits)
            self.combo.setStyleSheet("color:#b42f23")
            return
        self.range.setText("λ · "+self.band.limits)
        self.combo.setStyleSheet("")
        if self.active!=value:
            self.active = value
            self.chosen.emit(self.band.origin,self.band.paired(value))
