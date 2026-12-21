"""Layout inspector for creating and using optical centre guides."""

from dataclasses import replace
from math import atan2, degrees
from uuid import uuid4

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import (QCheckBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
                               QListWidget, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from catalog_ui import heading
from layout_history import LayoutEdit
from table_guides import TableGuide
from ui_language import ui_text


class GuidesPanel(QScrollArea):
    def __init__(self, workspace):
        super().__init__()
        self.workspace = workspace
        self.view = workspace.view
        self.setWidgetResizable(True)
        body = QWidget()
        self.setWidget(body)
        layout = QVBoxLayout(body)
        row = QHBoxLayout()
        row.addWidget(heading("Guides"))
        row.addStretch()
        done = QPushButton(ui_text("Done"))
        done.clicked.connect(workspace.show_selection_panel)
        row.addWidget(done)
        layout.addLayout(row)
        self.visible_box = QCheckBox(ui_text("Show Guides"))
        self.visible_box.setChecked(self.view.show_guides)
        self.visible_box.toggled.connect(self.view.set_show_guides)
        self.view.guidesVisibilityChanged.connect(self.visible_box.setChecked)
        layout.addWidget(self.visible_box)
        help_text = QLabel(ui_text("Select one component for an angled guide, two for a line through both, or none for a fixed guide."))
        help_text.setWordWrap(True)
        layout.addWidget(help_text)
        self.add_button = QPushButton()
        self.add_button.clicked.connect(self.add)
        layout.addWidget(self.add_button)
        self.list = QListWidget()
        self.list.setProperty("userItems", True)
        self.list.setMinimumHeight(76)
        self.list.setMaximumHeight(156)
        self.list.currentRowChanged.connect(self.select)
        layout.addWidget(self.list)
        form = QFormLayout()
        self.angle, self.x, self.y = QDoubleSpinBox(), QDoubleSpinBox(), QDoubleSpinBox()
        for field, label in ((self.angle, "Angle (°)"), (self.x, "X (mm)"), (self.y, "Y (mm)")):
            if field is self.angle:
                field.setRange(-360, 360)
            else:
                field.setRange(0, 10000)
            field.setKeyboardTracking(False)
            field.valueChanged.connect(self.edit)
            form.addRow(ui_text(label), field)
        layout.addLayout(form)
        self.align_button = QPushButton(ui_text("Align Selection to Guide"))
        self.align_button.clicked.connect(self.align)
        layout.addWidget(self.align_button)
        self.remove_button = QPushButton(ui_text("Remove Guide"))
        self.remove_button.clicked.connect(self.remove)
        layout.addWidget(self.remove_button)
        hint = QLabel(ui_text("Drag near a guide to snap optical centers. Hold Alt to bypass snapping."))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch()
        self.current = None
        self.view.selectionChanged.connect(self.update_actions)
        self.view.guidesVisibilityChanged.connect(self.update_actions)

    def update_actions(self):
        if self.view.project is None:
            return
        selected = self.view.selected_placements()
        count = len(selected)
        self.add_button.setText(ui_text("Guide Through Two Components" if count == 2 else "Add Angled Guide"))
        self.add_button.setEnabled(count <= 2)
        guide = self.view.project.guides.get(self.current)
        self.remove_button.setEnabled(guide is not None)
        self.align_button.setEnabled(bool(guide and self.view.show_guides and self.view.guide_line(guide)
                                          and selected.keys() - set(guide.anchors)))

    def refresh(self):
        guides = self.view.project.guides
        with QSignalBlocker(self.list):
            self.list.clear()
            for index, guide in enumerate(guides.values(), 1):
                labels = [self.view.project.components[k].display_label for k in guide.anchors]
                caption = " ↔ ".join(labels)
                if not guide.second:
                    caption += f"  {guide.angle_deg:g}°"
                if not self.view.guide_line(guide):
                    caption += " · " + ui_text("Inactive")
                self.list.addItem(f"{index}   {caption}")
            keys = list(guides)
            self.list.setCurrentRow(keys.index(self.current) if self.current in guides else len(keys) - 1)
        self.select(self.list.currentRow())

    def select(self, row):
        guides = list(self.view.project.guides.values())
        guide = guides[row] if 0 <= row < len(guides) else None
        self.current = guide.id if guide else None
        self.view.active_guide = self.current
        self.view.sync_guides()
        line = self.view.guide_line(guide) if guide else None
        angle = guide.angle_deg if guide else 0
        if line and guide.second:
            angle = degrees(atan2(line.dy, line.dx))
        for field, value in ((self.angle, angle), (self.x, line.x if line else 0), (self.y, line.y if line else 0)):
            with QSignalBlocker(field):
                field.setEnabled(bool(guide and not (guide.second if field is self.angle else guide.first)))
                field.setValue(value)
        self.update_actions()

    def commit(self, description, guides):
        self.workspace.history.push(LayoutEdit(self.view.project, description, {}, self.view.selected_ids,
                                               self.workspace.refresh_edit, guides=guides))

    def add(self):
        project = self.view.project
        keys = list(self.view.selected_placements())
        if keys:
            guide = TableGuide(uuid4().hex, first=keys[0], second=keys[1] if len(keys) == 2 else None)
        else:
            guide = TableGuide(uuid4().hex, x_mm=project.board_width_mm / 2, y_mm=project.board_height_mm / 2)
        if not self.view.guide_line(guide):
            self.workspace.statusMessage.emit(ui_text("Choose two distinct optical centers."))
            return
        self.current = guide.id
        self.view.set_show_guides(True)
        self.commit("Add Guide", {**project.guides, guide.id: guide})

    def edit(self):
        guides = self.view.project.guides
        guide = guides[self.current]
        updated = replace(guide, angle_deg=self.angle.value())
        if not guide.first:
            updated = replace(updated, x_mm=self.x.value(), y_mm=self.y.value())
        if updated != guide:
            self.commit("Edit Guide", {**guides, guide.id: updated})

    def remove(self):
        self.commit("Remove Guide", {k: g for k, g in self.view.project.guides.items() if k != self.current})

    def align(self):
        guide = self.view.project.guides[self.current]
        line = self.view.guide_line(guide)
        updates = {}
        for key, pose in self.view.selected_placements().items():
            if key in guide.anchors:
                continue
            x, y = line.project(pose.x_mm, pose.y_mm)
            updates[key] = replace(pose, x_mm=x, y_mm=y)
        self.workspace.commit_placements(updates, "Align Selection to Guide")
