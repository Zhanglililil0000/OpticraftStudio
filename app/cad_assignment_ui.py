"""Bind a schematic instance to a physical catalog model and its CAD geometry."""

from ui_language import ui_message, ui_text
from dataclasses import replace

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPushButton, QVBoxLayout

from asset_library import aligned_top_view
from catalog_ui import CatalogPicker
from library_types import has_model, model_key
from mirror_assembly import assembly_fit
from schematic_symbols import component_symbol


def cad_status(part, record):
    if not has_model(part):
        return "Choose a CAD model from the component library."
    if record is None:
        if part.model_revision is not None:
            return "This model is unavailable. Install or enable its DLC."
        return "This model is missing from the component library."
    if not record["source_name"]:
        return "No CAD file is attached to this model."
    return f"CAD file: {record['source_name']}"


def component_cad_status(part, records):
    optic = cad_status(part, records.get(model_key(part)))
    if part.mount is None:
        return optic
    mount = part.mount
    attached = cad_status(mount, records.get(model_key(mount)))
    return f"Optic · {optic}\nMount · {attached}"


class CadAssignment(QDialog):
    def __init__(self, part, catalog, parent):
        super().__init__(parent)
        self.part = replace(part, symbol=component_symbol(part))
        self.original_model = model_key(part)
        self.catalog = catalog
        self.setWindowTitle(ui_text("Assign CAD Model"))
        self.setMinimumWidth(490)
        panel = QVBoxLayout(self)
        self.selection = QLabel()
        self.selection.setTextFormat(Qt.TextFormat.PlainText)
        self.selection.setWordWrap(True)
        panel.addWidget(self.selection)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setProperty("role", "secondary")
        panel.addWidget(self.status)
        self.top_view = QSvgWidget()
        self.top_view.setAccessibleName(ui_text("Component top view"))
        self.top_view.setFixedHeight(155)
        panel.addWidget(self.top_view)
        choose = QPushButton(ui_text("Choose Catalog Model…"))
        choose.clicked.connect(self.choose_model)
        panel.addWidget(choose)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.apply_button = buttons.addButton(ui_text("Apply Model"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.apply_button.setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        panel.addWidget(buttons)
        self.refresh_model()

    def refresh_model(self):
        part = self.part
        self.record = self.catalog.model_record(part, include_top_view=True)
        model = (next((model for model in self.catalog.library_models() if model.model_id == self.record["model_id"]),
                      None) if self.record is not None else None)
        self.selection.setProperty("userText", True)
        self.selection.setText(f"{part.caption}\n{model.label if model else part.model_label}")
        self.status.setText(ui_message(cad_status(part, self.record)))
        drawing = aligned_top_view(self.record)
        if drawing is not None:
            self.top_view.load(QByteArray(drawing) if isinstance(drawing, bytes) else str(drawing))
            self.top_view.renderer().setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
            self.top_view.setVisible(self.top_view.renderer().isValid())
        else:
            self.top_view.hide()
        self.apply_button.setEnabled(self.record is not None)

    def choose_model(self):
        dialog = CatalogPicker(self.catalog, self.part, self)
        if dialog.exec():
            self.assign_model(dialog.snapshot)

    def assign_model(self, snapshot):
        self.part = replace(self.part, **snapshot)
        self.refresh_model()

    def accept(self):
        part, mount = self.part, self.part.mount
        if mount is not None and model_key(part) != self.original_model:
            records = self.catalog.model_records_for_parts((part, mount))
            compatible, message = assembly_fit(part.symbol, records.get(model_key(part)), records.get(model_key(mount)))
            if compatible is False:
                self.status.setText(ui_message(message))
                return
        super().accept()
