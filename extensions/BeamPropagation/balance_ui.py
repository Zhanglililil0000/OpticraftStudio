"""Collimation tools embedded in the native distance editor."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel,
    QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from schematic_symbols import component_symbol
from .beam_overlay import collimation_move, compromise
from .beam_spectrum import spectral_edges
from .wavelength_ui import WavelengthPicker


class CollimationControls(QWidget):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.wave = WavelengthPicker()
        self.wave.chosen.connect(lambda origin,nm: host.workspace.view.envelope.choose(origin,nm))
        box.addWidget(self.wave)
        self.axis = QComboBox()
        self.axis.addItems(["T","S"])
        self.axis.setToolTip("Principal plane to collimate for astigmatic optics.")
        self.collimate = QPushButton("Collimate")
        self.collimate.setToolTip("Move along the incoming ray for a flat output wavefront. Uses the larger waist solution.")
        row = QHBoxLayout()
        row.addWidget(self.axis)
        row.addWidget(self.collimate,1)
        box.addLayout(row)
        self.balance = QPushButton("Multi-wavelength…")
        self.balance.clicked.connect(self.balance_waves)
        box.addWidget(self.balance)
        self.collimate.clicked.connect(self.align)

    def refresh(self, p, key):
        single = not (p.components[key].beam_parameters or {}).get("shared_focus")
        band = None
        if single:
            bands = spectral_edges(p)
            band = next((bands[e.id] for e in p.beams.values() if e.target==key and e.id in bands),None)
        actual = None
        if band and band.origin not in self.host.samples:
            actual = next((s.nm for s in self.host.workspace.view.envelope.spans
                           if s.visit==1 and s.band and p.beams[s.edge].target==key),None)
        self.wave.show_band(band,self.host.samples,current=actual)
        self.balance.setVisible(bool(band))
        self.axis.setVisible(single)
        self.collimate.setVisible(single)
        if component_symbol(p.components[key])=="cylindrical_lens":
            self.axis.setCurrentIndex(int((p.components[key].beam_parameters or {}).get("cylinder_axis")==1))
            self.axis.setEnabled(False)
        else:
            self.axis.setEnabled(True)

    def balance_waves(self):
        dialog = BalanceDialog(self)
        if dialog.exec():
            self.host.move_optic(*dialog.move_by,"Multi-wavelength collimation")

    def check_balance(self,dx,dy):
        ws = self.host.workspace
        p,view,key = ws.project,ws.view,self.host.key
        if p.movement_lock(key) or p.stage_for(key) is not None:
            raise ValueError("Unlock the optic or detach it from the stage first.")
        item = view.part_items[key]
        shape = item.mapToScene(item.shape()).translated(dx,-dy)
        if not view.scene().board.adjusted(-.001,-.001,.001,.001).contains(shape.boundingRect()):
            raise ValueError("Target footprint extends beyond the table.")
        for other in p.placements:
            if other==key or component_symbol(p.components[other])=="beam_entry":
                continue
            obj = view.part_items[other]
            if shape.intersects(obj.mapToScene(obj.shape())):
                raise ValueError(f"Target overlaps {p.components[other].display_label}. Check Table Check.")
        for ref in self.host.refs:
            if ref.distance==ref.leg and abs(ref.dx*dy-ref.dy*dx)<1e-6 and ref.leg+ref.dx*dx+ref.dy*dy<=1e-6:
                raise ValueError("Target crosses an adjacent optic.")

    def align(self):
        try:
            samples = self.host.samples.copy()
            band = self.wave.band
            if band and band.contains(self.wave.active):
                samples[band.origin] = band.paired(self.wave.active)
            dx,dy = collimation_move(
                self.host.workspace.view,self.host.key,self.axis.currentIndex(),samples)
        except ValueError as exc:
            self.host.note.setText(str(exc))
            return
        self.host.move_optic(dx,dy,"Collimate optic")


class BalanceDialog(QDialog):
    def __init__(self,panel):
        super().__init__(panel)
        self.panel = panel
        self.setWindowTitle("Multi-wavelength collimation · "+panel.axis.currentText())
        self.resize(610,440)
        box = QVBoxLayout(self)
        band = panel.wave.band
        box.addWidget(QLabel(f"{band.limits}   ·   Wavelength (nm) and weight, one pair per line"))
        self.entries = QPlainTextEdit()
        self.entries.setMaximumHeight(100)
        points = (band.low,band.ref,panel.wave.active,band.high)
        self.entries.setPlainText("\n".join(f"{nm:.12g}   1" for nm in sorted(set(points)) if band.contains(nm)))
        box.addWidget(self.entries)
        hint = QLabel("Minimize weighted squared exit curvature between individual positions. "
                      "Positive travel follows the incoming beam. Residual curvature may remain.")
        hint.setWordWrap(True)
        box.addWidget(hint)
        self.table = QTableWidget(0,4)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.setHorizontalHeaderLabels(["λ (nm)","Weight","Single Δ (mm)","Residual 1/R (m⁻¹)"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(2,150)
        box.addWidget(self.table)
        self.status = QLabel()
        self.status.setStyleSheet("color:#174565;background:#eef5fa;padding:8px")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        box.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        preview = buttons.addButton("Preview",QDialogButtonBox.ActionRole)
        self.apply = buttons.addButton("Apply move",QDialogButtonBox.AcceptRole)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        preview.setDefault(True)
        preview.clicked.connect(self.preview)
        self.entries.textChanged.connect(self.invalidate)
        box.addWidget(buttons)
        self.preview()

    def invalidate(self):
        self.table.setRowCount(0)
        self.apply.setEnabled(False)
        self.status.setText("Preview the updated weights before moving.")

    def preview(self):
        self.invalidate()
        panel = self.panel
        try:
            weights = []
            for line in self.entries.toPlainText().splitlines():
                if line.strip():
                    nm,w = map(float,line.replace(","," ").split())
                    weights.append((nm,w))
        except ValueError:
            self.status.setText("Enter two numbers per line.")
            return
        try:
            dx,dy,delta,rows = compromise(
                panel.host.workspace.view,panel.host.key,panel.axis.currentIndex(),panel.wave.band,weights)
            self.table.setRowCount(len(rows))
            for i,(nm,w,individual,residual) in enumerate(rows):
                for j,text in enumerate((f"{nm:g}",f"{w:g}",f"{individual:+.5f}",f"{residual:+.6g}")):
                    self.table.setItem(i,j,QTableWidgetItem(text))
            panel.check_balance(dx,dy)
            dx,dy = (0. if abs(v)<1e-10 else v for v in (dx,dy))
            self.move_by = dx,dy
            self.status.setText(f"Travel {delta:+.5f} mm    ·    ΔX {dx:+.5f} mm    ·    ΔY {dy:+.5f} mm")
            self.apply.setEnabled(abs(dx)+abs(dy)>=1e-7)
        except ValueError as exc:
            self.status.setText(str(exc))
