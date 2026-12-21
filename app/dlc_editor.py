"""Edit and validate component packs in a separate desktop window."""

from ui_language import ui_message, ui_text, configure_language, add_language_menu
import argparse
import json
import sys
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from PySide6.QtCore import QItemSelectionModel, QLocale, QSignalBlocker, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox,
    QHeaderView, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton,
    QPlainTextEdit, QScrollArea, QSplitter, QTabWidget, QToolBar, QVBoxLayout, QWidget,
)

from appearance import apply_appearance
from startup import StartupScreen
from catalog_ui import USER_DATA, add_row, table
from component_pack import ARTWORK_FORMATS, GEOMETRY_FORMATS, invalid_number
from dlc_draft import PackDraft
from library_types import (CATEGORY_GROUPS, PART_TYPES, UNCLASSIFIED, category_path, check_component_type,
                           pack_categories, pack_component_types)
from mirror_assembly import geometry_parameters, validate_assembly_interfaces
from schematic_symbols import category_icon


PACKAGE_FIELDS = {"name": "DLC Name", "publisher": "Publisher", "pack_id": "Pack ID"}
PART_FIELDS = {
    "name": "Name",
    "part_id": "Model ID",
    "category_hint": "Supplier Category",
}
ASSET_LABELS = {"source": "Original CAD", "mesh": "Preview Mesh", "top_view": "Top View", "thumbnail": "Thumbnail"}
PACK_ERRORS = (OSError, ValueError, TypeError, KeyError, OverflowError, ImportError, RuntimeError, BadZipFile, ParseError)


def add_component_types(picker, custom):
    for key, definition in sorted(PART_TYPES.items(), key=lambda pair: pair[1].name):
        picker.addItem(category_icon(key, {}), definition.name, key)
    for key, definition in sorted(custom.items(), key=lambda pair: pair[1]["name"]):
        picker.addItem(category_icon(definition["base_type"], {}), definition["name"], key)


def display_text(value):
    return "" if value is None else str(value)


class DlcDefinitionsEditor(QDialog):
    def __init__(self, definitions, parts, parent, *, types=False):
        super().__init__(parent)
        field = "type_id" if types else "category_id"
        self.references = {key for part in parts if isinstance(key := part.get(field), str) and key in definitions}
        self.definitions = definitions
        self.types = types
        self.role_field = "base_type" if types else "group"
        self.setWindowTitle(ui_message("DLC Component Types" if types else "DLC Categories"))
        self.resize(615, 385)
        layout = QVBoxLayout(self)
        instructions = QLabel(
            "Choose an existing symbol and assembly role as the base for each new type." if types
            else "Define reusable categories for models in this DLC."
        )
        instructions.setWordWrap(True)
        layout.addWidget(instructions)
        self.entries = table(("Type ID", "Display Name", "Base Type") if types else
                             ("Category ID", "Display Name", "Group"))
        self.entries.setEditTriggers(self.entries.EditTrigger.DoubleClicked | self.entries.EditTrigger.EditKeyPressed |
                                     self.entries.EditTrigger.SelectedClicked)
        layout.addWidget(self.entries)
        for key, definition in definitions.items():
            fields = definition if isinstance(definition, dict) else {}
            self.add_definition(key, display_text(fields.get("name")), display_text(fields.get(self.role_field)))
        actions = QHBoxLayout()
        add = QPushButton("Add Type" if types else "Add Category")
        add.clicked.connect(lambda: self.add_definition())
        actions.addWidget(add)
        remove = QPushButton("Remove Type" if types else "Remove Category")
        remove.clicked.connect(self.remove_definition)
        actions.addWidget(remove)
        actions.addStretch()
        layout.addLayout(actions)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def add_definition(self, key="", name="", role=None):
        row = self.entries.rowCount()
        add_row(self.entries, (key, name, ""))
        choices = QComboBox()
        if self.types:
            for value, definition in sorted(PART_TYPES.items(), key=lambda pair: pair[1].name):
                if value != UNCLASSIFIED:
                    choices.addItem(category_icon(value, {}), definition.name, value)
            role = "general.component" if role is None else role
        else:
            for group in CATEGORY_GROUPS:
                choices.addItem(group, group)
            role = "DLC Categories" if role is None else role
        index = choices.findData(role)
        if index < 0:
            index = choices.count()
            choices.addItem(role, role)
        choices.setCurrentIndex(index)
        self.entries.setCellWidget(row, 2, choices)
        if not key:
            self.entries.setCurrentCell(row, 0)
            self.entries.editItem(self.entries.item(row, 0))

    def remove_definition(self):
        row = self.entries.currentRow()
        if row >= 0:
            self.entries.removeRow(row)

    def accept(self):
        definitions = {}
        try:
            for row in range(self.entries.rowCount()):
                key, name = (self.entries.item(row, column).text().strip() for column in (0, 1))
                if key in definitions:
                    raise ValueError(f"ID {key} is used more than once.")
                definitions[key] = {"name": name, self.role_field: self.entries.cellWidget(row, 2).currentData()}
            if self.types:
                pack_component_types({"component_types": definitions})
            else:
                pack_categories({"categories": definitions})
            missing = self.references - definitions.keys()
            if missing:
                names = ", ".join(sorted(missing))
                raise ValueError(f"Reassign models using {names} before removing or renaming those IDs.")
        except ValueError as error:
            QMessageBox.warning(self, ui_message(self.windowTitle()), ui_message(str(error)))
            return
        self.definitions = definitions
        super().accept()


class DlcEditor(QMainWindow):
    def __init__(self):
        super().__init__()
        self.draft = None
        self.active = None
        self.rows = {}
        self.setWindowTitle(ui_text("DLC Editor[*] · OpticraftStudio"))
        self.resize(1190, 810)
        self.setMinimumSize(855, 660)

        toolbar = QToolBar(self)
        toolbar.setObjectName("workspaceToolbar")
        toolbar.setMovable(False)
        toolbar.addAction(ui_text("New DLC"), QKeySequence.StandardKey.New, self.new_dlc)
        toolbar.addAction(ui_text("Open DLC…"), QKeySequence.StandardKey.Open, self.open_dlc)
        toolbar.addAction(ui_text("Open Folder…"), self.open_folder)
        toolbar.addSeparator()
        self.categories_action = toolbar.addAction(ui_text("DLC Categories…"), lambda: self.edit_definitions("categories"))
        self.types_action = toolbar.addAction(ui_text("DLC Component Types…"), lambda: self.edit_definitions("component_types"))
        self.validate_action = toolbar.addAction(ui_text("Validate"), self.validate_draft)
        self.save_action = toolbar.addAction(ui_text("Save As…"), QKeySequence.StandardKey.SaveAs, self.save_as)
        self.addToolBar(toolbar)

        central = QWidget()
        self.setCentralWidget(central)
        body = QVBoxLayout(central)
        body.setContentsMargins(16, 14, 16, 10)
        self.source = QLabel(ui_text("Create a DLC or open a package or draft folder."))
        self.source.setProperty("role", "secondary")
        self.source.setTextFormat(Qt.TextFormat.PlainText)
        self.source.setWordWrap(True)
        body.addWidget(self.source)
        self.package_panel = QGroupBox(ui_text("Package"))
        package_form = QGridLayout(self.package_panel)
        self.package_fields = {}
        for column, (key, label) in enumerate(PACKAGE_FIELDS.items()):
            edit = QLineEdit()
            edit.setAccessibleName(ui_text(label))
            edit.textEdited.connect(lambda value, k=key: self.edit_package(k, value))
            self.package_fields[key] = edit
            package_form.addWidget(QLabel(ui_text(label)), 0, column)
            package_form.addWidget(edit, 1, column)
            package_form.setColumnStretch(column, 2 if key == "pack_id" else 1)
        self.package_fields["name"].setPlaceholderText(ui_text("Use publisher name"))
        body.addWidget(self.package_panel)

        self.workspace = QSplitter()
        self.workspace.setChildrenCollapsible(False)
        body.addWidget(self.workspace, 1)
        self.build_browser()
        self.build_details()
        self.workspace.setSizes([650, 440])
        self.set_draft(None)

    def build_browser(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 8, 0)
        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(ui_text("Search model, type or category"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh_rows)
        filters.addWidget(self.search, 1)
        self.unclassified = QCheckBox(ui_text("Unclassified"))
        self.unclassified.setToolTip(ui_text("Show models without a built-in or DLC category."))
        self.unclassified.toggled.connect(self.refresh_rows)
        filters.addWidget(self.unclassified)
        layout.addLayout(filters)

        self.parts_table = table(("Model", "Component Type", "Category"))
        self.parts_table.setSelectionMode(self.parts_table.SelectionMode.ExtendedSelection)
        self.parts_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.parts_table.itemSelectionChanged.connect(self.refresh_selection)
        layout.addWidget(self.parts_table, 1)

        model_actions = QHBoxLayout()
        self.add_model = QPushButton(ui_text("Add Model"))
        self.add_model.clicked.connect(self.add_draft_model)
        self.remove_models = QPushButton(ui_text("Remove Selected…"))
        self.remove_models.clicked.connect(self.remove_selected_models)
        model_actions.addWidget(self.add_model)
        model_actions.addWidget(self.remove_models)
        model_actions.addStretch()
        layout.addLayout(model_actions)

        actions = QHBoxLayout()
        self.batch_field = QComboBox()
        self.batch_field.setAccessibleName(ui_text("Field for selected models"))
        self.batch_field.addItem(ui_text("Category"), "category_id")
        self.batch_field.addItem(ui_text("Component Type"), "type_id")
        self.batch_field.currentIndexChanged.connect(self.refresh_batch_choices)
        self.batch_choice = QComboBox()
        self.batch_choice.setAccessibleName(ui_text("Value for selected models"))
        self.batch_choice.currentIndexChanged.connect(self.update_actions)
        self.apply_batch = QPushButton(ui_text("Apply to Selected"))
        self.apply_batch.clicked.connect(self.batch_edit)
        actions.addWidget(self.batch_field)
        actions.addWidget(self.batch_choice, 1)
        actions.addWidget(self.apply_batch)
        layout.addLayout(actions)
        self.refresh_hashes = QPushButton(ui_text("Refresh Selected Checksums"))
        self.refresh_hashes.clicked.connect(self.refresh_checksums)
        layout.addWidget(self.refresh_hashes, 0, Qt.AlignmentFlag.AlignLeft)

        self.selection = QLabel()
        self.selection.setProperty("role", "secondary")
        layout.addWidget(self.selection)
        self.workspace.addWidget(panel)

    def build_details(self):
        self.details = QGroupBox(ui_text("Model"))
        panel = QVBoxLayout(self.details)
        form = QFormLayout()
        self.part_fields = {}
        for key, label in PART_FIELDS.items():
            edit = QLineEdit()
            edit.setAccessibleName(ui_text(label))
            edit.textEdited.connect(lambda value, k=key: self.edit_part(k, value))
            self.part_fields[key] = edit
            form.addRow(ui_text(label), edit)
        self.part_type = QComboBox()
        self.part_type.setAccessibleName(ui_text("Component Type"))
        self.part_type.setToolTip(ui_text("Controls the schematic symbol and assembly role. Unclassified types can be previewed."))
        self.part_type.activated.connect(self.edit_type)
        form.addRow(ui_text("Component Type"), self.part_type)
        self.part_category = QComboBox()
        self.part_category.setAccessibleName(ui_text("Model Category"))
        self.part_category.setToolTip(ui_text("Choose a category defined in DLC Categories, or use the default for this component type."))
        self.part_category.activated.connect(self.edit_model_category)
        form.addRow(ui_text("Category"), self.part_category)
        panel.addLayout(form)

        self.edit_metadata = QPushButton(ui_text("Geometry / Interfaces…"))
        self.edit_metadata.clicked.connect(self.edit_model_metadata)
        panel.addWidget(self.edit_metadata, 0, Qt.AlignmentFlag.AlignLeft)

        asset_group = QGroupBox(ui_text("Asset Paths"))
        assets = QFormLayout(asset_group)
        self.asset_fields = {}
        for role in GEOMETRY_FORMATS | ARTWORK_FORMATS:
            edit = QLineEdit()
            edit.setAccessibleName(ASSET_LABELS[role])
            edit.setPlaceholderText(ui_text("Path relative to the draft"))
            edit.textEdited.connect(lambda value, k=role: self.edit_asset_path(k, value))
            self.asset_fields[role] = edit
            assets.addRow(ui_text(ASSET_LABELS[role]), edit)
        panel.addWidget(asset_group)
        self.edit_cad = QPushButton(ui_text("Import / Align CAD…"))
        self.edit_cad.clicked.connect(self.edit_model_cad)
        panel.addWidget(self.edit_cad, 0, Qt.AlignmentFlag.AlignLeft)
        artwork = QHBoxLayout()
        self.choose_top_view = QPushButton(ui_text("Choose Top View…"))
        self.choose_top_view.clicked.connect(lambda: self.choose_artwork("top_view"))
        self.choose_thumbnail = QPushButton(ui_text("Choose Thumbnail…"))
        self.choose_thumbnail.clicked.connect(lambda: self.choose_artwork("thumbnail"))
        artwork.addWidget(self.choose_top_view)
        artwork.addWidget(self.choose_thumbnail)
        panel.addLayout(artwork)
        panel.addStretch()
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.details)
        self.workspace.addWidget(scroll)

    def set_draft(self, draft):
        self.draft = draft
        self.active = None
        self.rows.clear()
        with QSignalBlocker(self.search), QSignalBlocker(self.unclassified), QSignalBlocker(self.parts_table):
            self.search.clear()
            self.unclassified.setChecked(False)
            self.parts_table.setRowCount(0)
        self.package_panel.setEnabled(draft is not None)
        self.search.setEnabled(draft is not None)
        self.unclassified.setEnabled(draft is not None)
        self.categories_action.setEnabled(draft is not None)
        self.types_action.setEnabled(draft is not None)
        self.validate_action.setEnabled(draft is not None)
        self.save_action.setEnabled(draft is not None)
        self.add_model.setEnabled(draft is not None)
        for key, field in self.package_fields.items():
            field.setText(display_text(draft.manifest.get(key)) if draft else "")
        if draft is not None and draft.path is not None:
            self.source.setText(str(draft.path))
            self.setWindowTitle(ui_message(f"{draft.path.name}[*] · OpticraftStudio DLC Editor"))
        elif draft is not None:
            self.source.setText(ui_text("New DLC draft"))
            self.setWindowTitle(ui_text("Untitled DLC[*] · OpticraftStudio DLC Editor"))
        self.setWindowModified(False)
        self.refresh_batch_choices()
        self.refresh_rows()

    def selected_indices(self):
        return [self.parts_table.item(index.row(), 0).data(USER_DATA)
                for index in self.parts_table.selectionModel().selectedRows()]

    def draft_categories(self):
        categories = self.draft.manifest.get("categories", {}) if self.draft else {}
        return categories if isinstance(categories, dict) else {}

    def draft_types(self):
        definitions = self.draft.manifest.get("component_types", {}) if self.draft else {}
        types = {}
        for key, definition in definitions.items() if isinstance(definitions, dict) else ():
            try:
                check_component_type(key, definition)
            except ValueError:
                continue
            types[key] = definition
        return types

    def model_category(self, part):
        key = part.get("category_id")
        custom = self.draft_categories().get(key) if isinstance(key, str) else None
        type_id = part.get("type_id")
        definition = self.draft_types().get(type_id) if isinstance(type_id, str) else None
        return category_path(definition["base_type"] if definition else type_id, custom, part.get("category_hint"),
                             type_name=definition["name"] if definition else None)

    def columns(self, part):
        declared = display_text(part.get("type_id"))
        component_type = self.draft_types().get(declared, {}).get("name")
        if component_type is None:
            component_type = PART_TYPES.get(declared, PART_TYPES[UNCLASSIFIED]).name
        return display_text(part.get("name")) or "Unnamed model", component_type, " / ".join(self.model_category(part))

    def refresh_rows(self):
        selected = set(self.selected_indices())
        words = self.search.text().casefold().split()
        self.rows.clear()
        with QSignalBlocker(self.parts_table):
            self.parts_table.setRowCount(0)
            for index, part in enumerate(self.draft.parts if self.draft else ()):
                columns = self.columns(part)
                search_text = (" ".join(columns) + " " + " ".join(display_text(part.get(key)) for key in (
                    "part_id", "type_id", "category_id", "category_hint"
                ))).casefold()
                if ((self.unclassified.isChecked() and self.model_category(part)[0] != "Unclassified")
                        or not all(word in search_text for word in words)):
                    continue
                self.rows[index] = self.parts_table.rowCount()
                add_row(self.parts_table, columns, index)
            if self.rows:
                chosen = selected.intersection(self.rows) or {next(iter(self.rows))}
                for index in chosen:
                    row = self.parts_table.model().index(self.rows[index], 0)
                    self.parts_table.selectionModel().select(
                        row, QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
                    )
        self.refresh_selection()

    def refresh_selection(self):
        selected = self.selected_indices()
        self.active = selected[0] if len(selected) == 1 else None
        self.details.setEnabled(self.active is not None)
        part = self.draft.parts[self.active] if self.active is not None else {}
        for key, field in self.part_fields.items():
            field.setText(display_text(part.get(key)))
        self.part_type.clear()
        declared = part.get("type_id")
        custom = self.draft_types()
        if not isinstance(declared, str) or (declared not in PART_TYPES and declared not in custom):
            text = f"Unmapped type · {declared}" if declared else ui_text("Choose a component type")
            self.part_type.addItem(text, declared)
        add_component_types(self.part_type, custom)
        self.part_type.setCurrentIndex(max(0, self.part_type.findData(declared)))
        key = part.get("category_id", "")
        self.part_category.clear()
        self.fill_category_choices(self.part_category)
        if isinstance(key, str) and key and self.part_category.findData(key) < 0:
            self.part_category.addItem(ui_message(f"Unknown category · {key}"), key)
        self.part_category.setCurrentIndex(max(0, self.part_category.findData(key)))
        metadata = part.get("assets", {})
        for role, field in self.asset_fields.items():
            asset = metadata.get(role, {}) if isinstance(metadata, dict) else {}
            field.setText(display_text(asset.get("path")) if isinstance(asset, dict) else "")
            digest = asset.get("sha256") if isinstance(asset, dict) else None
            field.setToolTip(f"SHA-256 {digest}" if digest else "")
        self.update_actions()

    def update_actions(self):
        count = len(self.selected_indices())
        self.apply_batch.setEnabled(count > 0 and self.batch_choice.currentData() is not None)
        self.batch_field.setEnabled(count > 0)
        self.batch_choice.setEnabled(count > 0)
        self.refresh_hashes.setEnabled(count > 0)
        self.remove_models.setEnabled(count > 0)
        total = len(self.draft.parts) if self.draft else 0
        self.selection.setText(ui_message(ui_text("{shown} of {total} models · {count} selected").format(
            shown=len(self.rows), total=total, count=count)))

    def edit_package(self, key, value):
        if key == "name" and not value.strip():
            self.draft.manifest.pop(key, None)
        else:
            self.draft.manifest[key] = value
        self.setWindowModified(True)

    def edit_part(self, key, value):
        if self.active is None:
            return
        part = self.draft.parts[self.active]
        if key in ("category_id", "category_hint") and not value:
            part.pop(key, None)
        else:
            part[key] = value
        for column, display in enumerate(self.columns(part)):
            self.parts_table.item(self.rows[self.active], column).setText(display)
        self.setWindowModified(True)

    def edit_asset_path(self, role, path):
        if self.active is None:
            return
        part = self.draft.parts[self.active]
        if not isinstance(part.get("assets"), dict):
            part["assets"] = {}
        if not path and role in ARTWORK_FORMATS:
            part["assets"].pop(role, None)
            self.asset_fields[role].setToolTip("")
            self.setWindowModified(True)
            return
        if not isinstance(part["assets"].get(role), dict):
            part["assets"][role] = {}
        part["assets"][role]["path"] = path
        self.setWindowModified(True)

    def edit_type(self):
        type_id = self.part_type.currentData()
        if self.active is not None and (type_id in PART_TYPES or type_id in self.draft_types()):
            self.edit_part("type_id", type_id)
            self.refresh_rows()

    def fill_category_choices(self, picker):
        picker.addItem(ui_text("Use component type"), "")
        for key, category in sorted(self.draft_categories().items()):
            if isinstance(category, dict) and isinstance(category.get("name"), str) and category.get("group") in CATEGORY_GROUPS:
                picker.addItem(f"{category['group']} / {category['name']}", key)

    def refresh_batch_choices(self):
        with QSignalBlocker(self.batch_choice):
            self.batch_choice.clear()
            if self.batch_field.currentData() == "category_id":
                self.batch_choice.addItem(ui_text("Choose a category"), None)
                self.fill_category_choices(self.batch_choice)
            else:
                self.batch_choice.addItem(ui_text("Choose a component type"), None)
                add_component_types(self.batch_choice, self.draft_types())
        self.update_actions()

    def edit_definitions(self, key):
        previous = self.draft.manifest.get(key, {})
        dialog = DlcDefinitionsEditor(previous if isinstance(previous, dict) else {}, self.draft.parts, self,
                                      types=key == "component_types")
        if dialog.exec() and dialog.definitions != previous:
            if dialog.definitions:
                self.draft.manifest[key] = dialog.definitions
            else:
                self.draft.manifest.pop(key, None)
            self.setWindowModified(True)
            self.refresh_batch_choices()
            self.refresh_rows()

    def edit_model_category(self):
        self.edit_part("category_id", self.part_category.currentData())
        self.refresh_rows()

    def batch_edit(self):
        field = self.batch_field.currentData()
        value = self.batch_choice.currentData()
        indices = self.selected_indices()
        for index in indices:
            if value:
                self.draft.parts[index][field] = value
            else:
                self.draft.parts[index].pop(field, None)
        self.setWindowModified(True)
        self.refresh_rows()
        self.statusBar().showMessage(ui_message(f"Updated {self.batch_field.currentText().lower()} for {len(indices)} models."), 6000)

    def refresh_checksums(self):
        indices = self.selected_indices()
        try:
            self.draft.refresh_checksums(indices)
        except PACK_ERRORS as error:
            QMessageBox.warning(self, ui_text("Could Not Refresh Checksums"), ui_message(str(error)))
            return
        self.setWindowModified(True)
        self.refresh_selection()
        self.statusBar().showMessage(ui_message(f"Updated SHA-256 checksums for {len(indices)} models."), 6000)

    def new_dlc(self):
        if self.confirm_leave():
            self.set_draft(PackDraft.create())

    def add_draft_model(self):
        index = self.draft.add_model()
        self.search.clear()
        self.unclassified.setChecked(False)
        self.refresh_rows()
        self.parts_table.selectRow(self.rows[index])
        self.part_fields["name"].setFocus()
        self.setWindowModified(True)

    def remove_selected_models(self):
        indices = self.selected_indices()
        if not indices:
            return
        buttons = QMessageBox.StandardButton
        if QMessageBox.question(self, ui_text("Remove Models From Draft"), ui_message(f"Remove {len(indices)} selected models from this draft?"),
                                buttons.Yes | buttons.Cancel, buttons.Cancel) != buttons.Yes:
            return
        with QSignalBlocker(self.parts_table):
            self.parts_table.clearSelection()
            for index in sorted(indices, reverse=True):
                del self.draft.parts[index]
        self.refresh_rows()
        self.setWindowModified(True)

    def edit_model_cad(self):
        if self.active is None:
            return
        try:
            from cad_import_ui import CadModelDialog

            dialog = CadModelDialog(self.draft, self.active, self)
            if not dialog.exec():
                return
        except PACK_ERRORS as error:
            QMessageBox.warning(self, ui_text("Could Not Open the CAD Model"), ui_message(str(error)))
            return
        self.refresh_selection()
        self.setWindowModified(True)

    def choose_artwork(self, role):
        if self.active is None:
            return
        filters = "SVG top view (*.svg)" if role == "top_view" else "Image (*.png *.jpg *.jpeg *.webp)"
        path, _ = QFileDialog.getOpenFileName(self, ui_message(f"Choose {ASSET_LABELS[role]}"), "", ui_message(filters))
        if not path:
            return
        try:
            self.draft.attach_artwork(self.active, role, path)
        except PACK_ERRORS as error:
            QMessageBox.warning(self, ui_text("Could Not Attach Artwork"), ui_message(str(error)))
            return
        self.refresh_selection()
        self.setWindowModified(True)

    def edit_model_metadata(self):
        if self.active is None:
            return
        part = self.draft.parts[self.active]
        dialog = QDialog(self)
        dialog.setWindowTitle(ui_text("Model Geometry and Interfaces"))
        dialog.resize(560, 420)
        layout = QVBoxLayout(dialog)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        fields = {}
        for key, name in (("geometry_parameters", "Geometry and Fit"), ("interfaces", "Interfaces"),
                          ("provenance", "Source")):
            data = geometry_parameters(part) if key == "geometry_parameters" else part.get(key, {})
            edit = QPlainTextEdit(json.dumps(data, ensure_ascii=False, indent=2))
            tabs.addTab(edit, ui_message(name))
            fields[key] = edit
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        layout.addWidget(buttons)

        def save():
            try:
                changed = {key: json.loads(field.toPlainText(), parse_constant=invalid_number)
                           for key, field in fields.items()}
                if not all(isinstance(value, dict) for value in changed.values()):
                    raise ValueError("Use a JSON object for each tab.")
                declared = part.get("type_id", UNCLASSIFIED)
                base_type = self.draft_types().get(declared, {}).get("base_type", declared)
                validate_assembly_interfaces({**part, **changed, "type_id": base_type})
            except PACK_ERRORS as error:
                QMessageBox.warning(dialog, ui_text("Invalid Model Metadata"), ui_message(str(error)))
                return
            part.update(changed)
            dialog.accept()

        buttons.accepted.connect(save)
        buttons.rejected.connect(dialog.reject)
        if dialog.exec():
            self.setWindowModified(True)

    def load_path(self, filename):
        try:
            self.set_draft(PackDraft.open(filename))
        except PACK_ERRORS as error:
            QMessageBox.warning(self, ui_text("Could Not Open Draft"), ui_message(str(error)))

    def open_dlc(self):
        if not self.confirm_leave():
            return
        filename, _ = QFileDialog.getOpenFileName(self, ui_text("Open Component DLC"), "", ui_message("Opticraft DLC (*.opticraft-dlc)"))
        if filename:
            self.load_path(filename)

    def open_folder(self):
        if not self.confirm_leave():
            return
        folder = QFileDialog.getExistingDirectory(self, ui_text("Open DLC Draft Folder"))
        if folder:
            self.load_path(folder)

    def validate_draft(self):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            pack = self.draft.validate()
        except PACK_ERRORS as error:
            QMessageBox.warning(self, ui_text("DLC Validation Failed"), ui_message(str(error)))
        else:
            self.statusBar().showMessage(ui_message(f"Validated {len(pack.parts)} models and their assets."), 10000)
        finally:
            QApplication.restoreOverrideCursor()

    def save_as(self):
        source = self.draft.path
        suggested = source.with_name(f"{source.stem}-release.opticraft-dlc") if source else Path("new.opticraft-dlc")
        filename, _ = QFileDialog.getSaveFileName(
            self, ui_text("Save New Component DLC"), str(suggested), ui_message("Opticraft DLC (*.opticraft-dlc)"),
            options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if not filename:
            return False
        destination = Path(filename)
        if not destination.suffix:
            destination = destination.with_suffix(".opticraft-dlc")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            pack = self.draft.export(destination)
        except PACK_ERRORS as error:
            QMessageBox.warning(self, ui_text("Could Not Save New DLC"), ui_message(str(error)))
            return False
        finally:
            QApplication.restoreOverrideCursor()
        self.load_path(destination)
        self.statusBar().showMessage(ui_message(f"Saved {destination.name} · {len(pack.parts)} models."), 10000)
        return True

    def confirm_leave(self):
        if not self.isWindowModified():
            return True
        options = QMessageBox.StandardButton
        result = QMessageBox.question(self, ui_text("Unsaved DLC Changes"), ui_text("Save changes as a new DLC?"),
                                      options.Save | options.Discard | options.Cancel, options.Save)
        return result == options.Discard or (result == options.Save and self.save_as())

    def closeEvent(self, event):
        event.setAccepted(self.confirm_leave())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", nargs="?", type=Path, help="Component DLC archive or draft folder")
    arguments = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("OpticraftStudio DLC Editor")
    QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
    configure_language(app)
    apply_appearance(app)
    startup = StartupScreen(editor=True)
    startup.advance(0, "Loading CAD tools…")
    # Initialize VTK before Windows enters a modal dialog for the first time.
    try:
        import cad_assets
    except (ImportError, OSError):
        # Validate and Import report unavailable CAD dependencies when used.
        pass
    startup.advance(1, "Preparing the workspace…")
    editor = DlcEditor()
    add_language_menu(editor, app)
    editor.show()
    startup.advance(2, "Ready")
    startup.finish(editor)
    if arguments.draft is not None:
        editor.load_path(arguments.draft)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
