"""DLC Editor dialog for importing and aligning a model in a draft."""

from ui_language import ui_message, ui_text
import json
from pathlib import Path

import numpy as np
import pyvista as pv
from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from cad_assets import AXES, Alignment, aligned_top_view_svg, decode_mesh, encode_mesh, import_cad
from component_pack import ASSET_LIMIT
from scene3d import make_plotter


class CadImport(QThread):
    imported = Signal(object)
    failed = Signal(str)

    def __init__(self, filename, parent):
        super().__init__(parent)
        self.filename = filename

    def run(self):
        try:
            if self.filename.stat().st_size > ASSET_LIMIT:
                raise ValueError(f"The CAD file is too large for a DLC: {self.filename.name}")
            original, mesh = import_cad(self.filename)
            self.imported.emit((original, mesh, encode_mesh(mesh)))
        except Exception as error:
            self.failed.emit(str(error))


class CadModelDialog(QDialog):
    def __init__(self, draft, index, parent):
        super().__init__(parent)
        self.part = draft.parts[index]
        name = self.part.get("name") or "DLC Model"
        self.setWindowTitle(ui_message(f"{name} · Import / Align CAD"))
        self.resize(1050, 670)
        self.draft, self.index = draft, index
        self.original = self.mesh = self.mesh_data = self.original_alignment = self.worker = None
        self.source_name = ""
        body = QHBoxLayout(self)
        form_panel = QWidget()
        controls = QVBoxLayout(form_panel)
        controls.setContentsMargins(0, 0, 0, 0)
        body.addWidget(form_panel)

        self.source_status = QLabel(ui_text("Choose a STEP, STL or PLY model."))
        self.source_status.setTextFormat(Qt.TextFormat.PlainText)
        self.source_status.setWordWrap(True)
        controls.addWidget(self.source_status)
        self.choose_file = QPushButton(ui_text("Import CAD File…"))
        self.choose_file.clicked.connect(self.browse)
        controls.addWidget(self.choose_file)
        geometry_form = QFormLayout()
        self.forward = QComboBox()
        self.up = QComboBox()
        self.forward.addItems(AXES)
        self.up.addItems(AXES)
        self.forward.setCurrentText("+X")
        self.up.setCurrentText("+Z")
        geometry_form.addRow(ui_text("File axis mapped to +X"), self.forward)
        geometry_form.addRow(ui_text("File axis mapped to +Z"), self.up)
        self.anchor = self.coordinate_row(geometry_form, "Mounting point X / Y / Z (mm)")
        self.optical = self.coordinate_row(geometry_form, "Optical point X / Y / Z (mm)")
        controls.addLayout(geometry_form)

        self.estimate = QPushButton(ui_text("Estimate Points from Bounds"))
        self.estimate.clicked.connect(self.estimate_points)
        controls.addWidget(self.estimate)
        self.preview = QPushButton(ui_text("Update Preview"))
        self.preview.clicked.connect(self.update_preview)
        controls.addWidget(self.preview)
        legend = QLabel(ui_text("Blue marker: mounting point\nGreen marker: optical point"))
        legend.setProperty("role", "secondary")
        controls.addWidget(legend)
        self.verified = QCheckBox(ui_text("Alignment checked"))
        self.verified.setToolTip(ui_text("Mark the mounting point, axes and optical point as checked."))
        controls.addWidget(self.verified)
        controls.addStretch()

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                        | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        controls.addWidget(self.buttons)
        self.plotter = make_plotter(self)
        self.plotter.set_background("#ffffff")
        body.addWidget(self.plotter.interactor, 1)

        try:
            if mesh_data := draft.read_asset(index, "mesh"):
                self.mesh = decode_mesh(mesh_data)
                alignment = Alignment.from_json(json.dumps(self.part["alignment"], allow_nan=False))
                self.original_alignment = alignment
                self.source_name = Path(self.part["assets"]["source"]["path"]).name
                self.set_fields(alignment)
                self.verified.setChecked(self.part.get("provenance", {}).get("alignment_status") != "estimated_from_bounds")
                self.show_source()
                self.update_preview()
        except (OSError, KeyError, AttributeError, TypeError, ValueError, RuntimeError) as error:
            self.mesh = None
            self.source_status.setText(ui_message(f"Could not open the preview. Import a CAD file.\n{error}"))
        self.update_actions()

    def coordinate_row(self, form, label):
        row = QHBoxLayout()
        fields = []
        for _ in range(3):
            field = QDoubleSpinBox()
            field.setRange(-1e9, 1e9)
            field.setDecimals(3)
            field.setSingleStep(0.1)
            row.addWidget(field)
            fields.append(field)
        form.addRow(label, row)
        return fields

    def settings(self):
        return Alignment(tuple(field.value() for field in self.anchor),
                         tuple(field.value() for field in self.optical),
                         self.forward.currentText(), self.up.currentText())

    def set_fields(self, alignment):
        self.forward.setCurrentText(alignment.forward)
        self.up.setCurrentText(alignment.up)
        for fields, values in ((self.anchor, alignment.anchor), (self.optical, alignment.optical_point)):
            for field, value in zip(fields, values):
                field.setValue(value)

    def update_actions(self):
        ready = self.mesh is not None and self.worker is None
        for widget in (self.forward, self.up, *self.anchor, *self.optical, self.preview, self.verified,
                       self.estimate, self.buttons.button(QDialogButtonBox.StandardButton.Save)):
            widget.setEnabled(ready)
        self.choose_file.setEnabled(self.worker is None)
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setEnabled(self.worker is None)

    def browse(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, ui_text("Choose Component Model"), "", ui_message("CAD and Mesh Files (*.step *.stp *.stl *.ply)"),
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if not filename:
            return
        self.source_status.setText(ui_text("Converting the CAD file to a preview mesh…"))
        self.worker = CadImport(Path(filename), self)
        self.worker.imported.connect(self.on_imported)
        self.worker.failed.connect(self.on_failed)
        self.worker.finished.connect(self.on_finished)
        self.update_actions()
        self.worker.start()

    def on_imported(self, result):
        self.original, self.mesh, self.mesh_data = result
        self.source_name = Path(self.worker.filename).name
        self.set_fields(Alignment.from_bounds(self.mesh.bounds, self.forward.currentText(),
                                              self.up.currentText()))
        self.verified.setChecked(False)
        self.show_source()
        self.update_preview()

    def on_failed(self, message):
        self.show_source()
        QMessageBox.warning(self, ui_text("Could Not Import CAD File"), ui_message(message))

    def on_finished(self):
        self.worker.deleteLater()
        self.worker = None
        self.update_actions()

    def show_source(self):
        self.source_status.setText(
            ui_message(f"{self.source_name}\n{self.mesh.n_faces:,} triangles"
            if self.mesh is not None else "Choose a STEP, STL or PLY model.")
        )

    def estimate_points(self):
        self.set_fields(Alignment.from_bounds(self.mesh.bounds, self.forward.currentText(),
                                              self.up.currentText()))
        self.verified.setChecked(False)
        self.update_preview()

    def update_preview(self):
        alignment = self.settings()
        try:
            points = alignment.transform(self.mesh.points)
        except ValueError as error:
            QMessageBox.warning(self, ui_text("Invalid Model Alignment"), ui_message(str(error)))
            return
        geometry = pv.PolyData(points, self.mesh.faces)
        optical = alignment.transform(alignment.optical_point)
        self.plotter.clear()
        self.plotter.add_mesh(geometry, color="#809ab3", smooth_shading=True)
        self.plotter.add_points(np.array([[0., 0., 0.]]), color="#174f9e",
                                point_size=15, render_points_as_spheres=True)
        self.plotter.add_points(np.array([optical]), color="#21845e",
                                point_size=13, render_points_as_spheres=True)
        self.plotter.add_axes()
        self.plotter.view_isometric()
        self.plotter.reset_camera()
        self.plotter.render()

    def accept(self):
        if self.mesh is None or self.worker is not None:
            return
        alignment = self.settings()
        try:
            alignment.rotation()
            files = {}
            if self.original is not None:
                files["source"] = self.source_name, self.original
                files["mesh"] = "preview.vtp", self.mesh_data
            if files or alignment != self.original_alignment or not self.part.get("assets", {}).get("top_view"):
                drawing = aligned_top_view_svg(self.part.get("name") or "Component", self.mesh, alignment)
                files["top_view"] = "top.svg", drawing.encode("utf-8")
            self.draft.set_geometry(self.index, alignment, files, verified=self.verified.isChecked())
        except (OSError, TypeError, ValueError, RuntimeError) as error:
            QMessageBox.warning(self, ui_text("Could Not Update the Draft Model"), ui_message(str(error)))
            return
        super().accept()

    def reject(self):
        if self.worker is None:
            super().reject()

    def closeEvent(self, event):
        if self.worker is None:
            super().closeEvent(event)
        else:
            event.ignore()

    def done(self, result):
        self.plotter.close()
        super().done(result)

