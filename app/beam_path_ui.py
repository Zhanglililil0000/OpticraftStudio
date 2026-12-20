"""Modeless editor and comparison table for the active project's beam paths."""

from ui_language import ui_message, ui_text
from dataclasses import replace
from uuid import uuid4

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QHBoxLayout, QInputDialog, QLabel,
    QMessageBox, QPushButton, QVBoxLayout,
)

from beam_paths import compare_paths
from catalog_ui import USER_DATA, add_row, table
from project import BeamPath


class BeamPathsDialog(QDialog):
    changed = Signal()

    def __init__(self, catalog, parent):
        super().__init__(parent)
        self.catalog = catalog
        self.project = None
        self.results = {}
        self.setWindowTitle(ui_text("Beam Path Comparison"))
        self.resize(760, 620)
        panel = QVBoxLayout(self)

        tools = QHBoxLayout()
        self.new_button = QPushButton(ui_text("New Path…"))
        self.new_button.clicked.connect(lambda: self.edit_name())
        tools.addWidget(self.new_button)
        self.rename_button = QPushButton(ui_text("Rename…"))
        self.rename_button.clicked.connect(lambda: self.edit_name(self.current_path()))
        tools.addWidget(self.rename_button)
        self.delete_button = QPushButton(ui_text("Delete Path"))
        self.delete_button.clicked.connect(self.delete_path)
        tools.addWidget(self.delete_button)
        tools.addStretch()
        tools.addWidget(QLabel(ui_text("Compare against")))
        self.reference = QComboBox()
        self.reference.setProperty("userItems",True)
        self.reference.setProperty("firstCaption","No reference")
        self.reference.currentIndexChanged.connect(self.set_reference)
        tools.addWidget(self.reference, 1)
        panel.addLayout(tools)

        self.paths = table(("Path", "Length (mm)", "Difference (mm)", "Status"))
        self.paths.itemSelectionChanged.connect(self.show_visits)
        panel.addWidget(self.paths, 1)

        options = QHBoxLayout()
        self.components = QComboBox()
        self.components.setAccessibleName(ui_text("Component to append"))
        self.components.currentIndexChanged.connect(self.update_buttons)
        options.addWidget(self.components, 1)
        self.append_button = QPushButton(ui_text("Append Visit"))
        self.append_button.clicked.connect(lambda: self.append_visit(self.components.currentData()))
        options.addWidget(self.append_button)
        self.record = QCheckBox(ui_text("Record board clicks"))
        self.finished.connect(lambda: self.record.setChecked(False))
        options.addWidget(self.record)
        panel.addLayout(options)

        self.visits = table(("Visit", "Component", "Segment (mm)", "Status"))
        self.visits.itemSelectionChanged.connect(self.update_buttons)
        panel.addWidget(self.visits, 2)
        order = QHBoxLayout()
        self.up = QPushButton(ui_text("Move Up"))
        self.up.clicked.connect(lambda: self.move_visit(-1))
        order.addWidget(self.up)
        self.down = QPushButton(ui_text("Move Down"))
        self.down.clicked.connect(lambda: self.move_visit(1))
        order.addWidget(self.down)
        self.remove = QPushButton(ui_text("Remove Visit"))
        self.remove.clicked.connect(self.remove_visit)
        order.addWidget(self.remove)
        order.addStretch()
        close = QPushButton(ui_text("Close"))
        close.clicked.connect(self.close)
        order.addWidget(close)
        panel.addLayout(order)
        description = QLabel(ui_text("Board-plane lengths from each exit to the next input. Uses the placement point when CAD is unavailable."))
        description.setWordWrap(True)
        panel.addWidget(description)

    def current_path(self):
        item = self.paths.item(self.paths.currentRow(), 0)
        return self.project.beam_paths.get(item.data(USER_DATA)) if item else None

    def refresh(self, project, path_id=None, visit=None):
        same_project = self.project is project
        current = self.current_path() if same_project else None
        path_id = path_id or (current.id if current else None)
        if visit is None:
            visit = self.visits.currentRow() if same_project else -1
        part_id = self.components.currentData() if same_project else None
        if not same_project:
            self.record.setChecked(False)
        self.project = project
        self.results = compare_paths(project, self.catalog)
        reference = self.results.get(project.beam_path_reference)
        reference_mm = reference.total_mm if reference else None
        with QSignalBlocker(self.reference), QSignalBlocker(self.paths), QSignalBlocker(self.components):
            self.reference.clear()
            self.reference.addItem(ui_message("No reference"), None)
            self.paths.setRowCount(0)
            for path in project.beam_paths.values():
                result = self.results[path.id]
                total = result.total_mm
                delta = f"{total - reference_mm:+.3f}" if total is not None and reference_mm is not None else "—"
                if len(path.component_ids) < 2:
                    status = "Add at least two visits"
                elif total is None:
                    status = "Missing placement or component"
                else:
                    notes = []
                    if result.missing_links:
                        notes.append(f"{result.missing_links} missing links")
                    if result.anchors:
                        notes.append(f"{result.anchors} estimated endpoints")
                    status = ", ".join(notes) or "Complete"
                add_row(self.paths, (path.name, f"{total:.3f}" if total is not None else "—", delta, status), path.id, translated=(3,))
                self.reference.addItem(path.name, path.id)
                if path.id == path_id:
                    self.paths.selectRow(self.paths.rowCount() - 1)
            if self.paths.currentRow() < 0 and self.paths.rowCount():
                self.paths.selectRow(0)
            self.reference.setCurrentIndex(self.reference.findData(project.beam_path_reference))
            self.components.clear()
            for index, part in enumerate(project.components.values(), 1):
                self.components.addItem(f"{index:02d}  {part.caption} · {part.model_label}", part.id)
            if part_id in project.components:
                self.components.setCurrentIndex(self.components.findData(part_id))
        self.show_visits(visit)

    def show_visits(self, selected=-1):
        path = self.current_path()
        with QSignalBlocker(self.visits):
            self.visits.setRowCount(0)
            if path:
                segments = self.results[path.id].segments
                indices = {key: index for index, key in enumerate(self.project.components, 1)}
                for index, key in enumerate(path.component_ids):
                    part = self.project.components.get(key)
                    title = f"{indices[key]:02d}  {part.caption}" if part else "Deleted component"
                    status = "Deleted component" if part is None else ("Unplaced" if key not in self.project.placements else "")
                    segment = segments[index - 1] if index else None
                    length = segment.length_mm if segment else None
                    if segment and not status:
                        if length is None:
                            status = "Previous component unavailable"
                        elif not segment.connected:
                            status = "No directed beam link"
                    add_row(self.visits, (index + 1, title, f"{length:.3f}" if length is not None else "—", status), translated=(3,))
                if selected >= 0 and self.visits.rowCount():
                    self.visits.selectRow(min(selected, self.visits.rowCount() - 1))
        self.update_buttons()

    def update_buttons(self):
        has_path = self.current_path() is not None
        selected = self.visits.currentRow()
        self.rename_button.setEnabled(has_path)
        self.delete_button.setEnabled(has_path)
        self.append_button.setEnabled(has_path and self.components.count() > 0)
        self.record.setEnabled(has_path and bool(self.project.placements))
        if not self.record.isEnabled():
            self.record.setChecked(False)
        self.remove.setEnabled(selected >= 0)
        self.up.setEnabled(selected > 0)
        self.down.setEnabled(0 <= selected < self.visits.rowCount() - 1)

    def edit_name(self, path=None):
        title = "Rename Beam Path" if path else "New Beam Path"
        name = path.name if path else ""
        while True:
            name, accepted = QInputDialog.getText(self, ui_message(title), ui_text("Path name"), text=name)
            if not accepted:
                return
            updated = replace(path, name=name.strip()) if path else BeamPath(uuid4().hex, name.strip())
            if updated == path:
                return
            try:
                self.project.store_beam_path(updated)
            except ValueError as error:
                QMessageBox.warning(self, ui_message(title), ui_message(str(error)))
            else:
                self.refresh(self.project, updated.id)
                self.changed.emit()
                return

    def delete_path(self):
        path = self.current_path()
        if path and QMessageBox.question(self, ui_text("Delete Beam Path"), ui_message(f"Delete '{path.name}'?")) == QMessageBox.StandardButton.Yes:
            self.project.remove_beam_path(path.id)
            self.refresh(self.project, visit=-1)
            self.changed.emit()

    def set_reference(self):
        self.project.beam_path_reference = self.reference.currentData()
        self.refresh(self.project)
        self.changed.emit()

    def record_pick(self, component_id):
        if self.isVisible() and self.record.isChecked():
            path = self.current_path()
            if path and path.component_ids[-1:] != (component_id,):
                self.append_visit(component_id)

    def append_visit(self, component_id):
        path = self.current_path()
        if path is not None and component_id in self.project.components:
            self.store_visits(path, path.component_ids + (component_id,), len(path.component_ids))

    def move_visit(self, step):
        path = self.current_path()
        current = self.visits.currentRow()
        target = current + step
        if path and current >= 0 and 0 <= target < len(path.component_ids):
            visits = list(path.component_ids)
            visits[current], visits[target] = visits[target], visits[current]
            self.store_visits(path, tuple(visits), target)

    def remove_visit(self):
        path = self.current_path()
        index = self.visits.currentRow()
        if path and index >= 0:
            self.store_visits(path, path.component_ids[:index] + path.component_ids[index + 1:], index)

    def store_visits(self, path, visits, selected):
        self.project.store_beam_path(replace(path, component_ids=visits))
        self.refresh(self.project, path.id, selected)
        self.changed.emit()
