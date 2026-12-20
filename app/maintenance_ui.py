"""Read-only layout inspection with component measurements and notes."""

from ui_language import ui_message, ui_text
from collections import defaultdict
from datetime import datetime
from math import hypot

from PySide6.QtCore import QEvent, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QComboBox, QCompleter, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QFrame,
    QGraphicsEllipseItem, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPlainTextEdit,
    QPushButton, QScrollArea, QSizePolicy, QSplitter, QVBoxLayout, QWidget,
)

from board_view import BoardView, stroke
from catalog_ui import USER_DATA, add_row, heading, table
from maintenance_trend import MeasurementTrend
from placement_geometry import optical_placement
from project import MEASUREMENT_UNITS, Measurement


def record_time(record):
    return datetime.fromisoformat(record.timestamp)


def local_time(record):
    return record_time(record).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def detail_text(text=""):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return label


class MeasurementDialog(QDialog):
    def __init__(self, project, component_id, parent):
        super().__init__(parent)
        self.setWindowTitle(ui_text("Record Measurement"))
        self.resize(450, 220)
        self.project, self.component_id = project, component_id
        form = QFormLayout(self)
        form.addRow(ui_text("Component"), heading(project.components[component_id].caption))
        self.point = QLineEdit()
        self.point.setPlaceholderText(ui_text("e.g. Before sample"))
        previous = sorted(
            (entry for entry in reversed(project.measurements) if entry.component_id == component_id),
            key=record_time, reverse=True,
        )
        self.point.setText(previous[0].point if previous else "Default")
        if previous:
            completer = QCompleter(list(dict.fromkeys(entry.point for entry in previous)), self.point)
            completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            self.point.setCompleter(completer)
        self.quantity = QComboBox()
        self.quantity.setProperty("localizedChoices", True)
        for quantity in MEASUREMENT_UNITS:
            self.quantity.addItem(ui_text(quantity), quantity)
        self.value = QDoubleSpinBox()
        self.value.setRange(0, 1e9)
        self.value.setDecimals(6)
        self.unit = QComboBox()
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText(ui_text("Optional adjustment or observation"))
        self.note.setMaximumHeight(92)
        form.addRow(ui_text("Measurement point"), self.point)
        form.addRow(ui_text("Quantity"), self.quantity)
        form.addRow(ui_text("Value"), self.value)
        form.addRow(ui_text("Unit"), self.unit)
        form.addRow(ui_text("Note"), self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.quantity.currentIndexChanged.connect(lambda: self.update_units(self.quantity.currentData()))
        if previous:
            self.quantity.setCurrentIndex(self.quantity.findData(previous[0].quantity))
        self.update_units(self.quantity.currentData())
        if previous:
            self.unit.setCurrentText(previous[0].unit)

    def update_units(self, quantity):
        self.unit.clear()
        self.unit.addItems(MEASUREMENT_UNITS[quantity])
        self.unit.setCurrentIndex(1)

    def accept(self):
        try:
            self.project.record_measurement(
                self.component_id, self.point.text().strip(), self.quantity.currentData(),
                self.value.value(), self.unit.currentText(), self.note.toPlainText().strip(),
            )
        except ValueError as error:
            QMessageBox.warning(self, ui_text("Could Not Record Measurement"), ui_message(str(error)))
            return
        super().accept()


class MaintenanceWorkspace(QWidget):
    changed = Signal()

    def __init__(self, catalog=None):
        super().__init__()
        self.project = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        self.outer_split = QSplitter(Qt.Orientation.Vertical)
        self.outer_split.setChildrenCollapsible(False)
        layout.addWidget(self.outer_split)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        self.top_split = split
        self.outer_split.addWidget(split)
        self._compact_layout = False

        left_card = QFrame()
        left_card.setObjectName("sidebarCard")
        left_card.setMinimumWidth(196)
        left_card_box = QVBoxLayout(left_card)
        left_card_box.setContentsMargins(0, 0, 0, 10)
        left_card_box.setSpacing(8)
        left_head = QFrame(left_card)
        left_head.setObjectName("cardHeader")
        left_head_row = QHBoxLayout(left_head)
        left_head_row.setContentsMargins(12, 9, 10, 9)
        left_title = QLabel(ui_text("Components"))
        left_title.setObjectName("cardTitle")
        left_head_row.addWidget(left_title, 1)
        left_card_box.addWidget(left_head)

        controls = QVBoxLayout()
        controls.setContentsMargins(10, 0, 10, 0)
        controls.setSpacing(8)
        left_card_box.addLayout(controls, 1)
        self.search = QLineEdit()
        self.search.setPlaceholderText(ui_text("Search components"))
        self.search.setToolTip(ui_text("Search by name, brand or part number."))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.reload_parts)
        controls.addWidget(self.search)
        self.parts = QListWidget()
        self.parts.currentItemChanged.connect(self.select_part)
        self.parts.viewport().installEventFilter(self)
        controls.addWidget(self.parts, 1)
        self.locate = QPushButton(ui_text("Locate on Table"))
        self.locate.setCheckable(True)
        self.locate.setEnabled(False)
        self.locate.toggled.connect(self.toggle_location)
        controls.addWidget(self.locate)
        self.probe = QPushButton(ui_text("Beam Probe…"))
        self.probe.setToolTip(ui_text("Start Layout → Beam Simulation, then click a beam or choose a segment here."))
        self.probe.setEnabled(False)
        controls.addWidget(self.probe)
        self.located_id = None
        self.record_action = QAction(ui_text("Record Measurement…"), self)
        self.record_action.setEnabled(False)
        self.record_action.triggered.connect(self.record_measurement)
        self.note_action = QAction(ui_text("Add Note…"), self)
        self.note_action.setEnabled(False)
        self.note_action.triggered.connect(self.add_note)
        self.history_action = QAction(ui_text("Maintenance History…"), self)
        self.history_action.triggered.connect(self.show_history)
        split.addWidget(left_card)

        self.view = BoardView(catalog=catalog, keep_table_fit=True)
        self.view.markerPicked.connect(self.pick_marker)
        self.view.backgroundPicked.connect(self.clear_location)
        self.location_ring = QGraphicsEllipseItem()
        self.location_ring.setPen(stroke("#d32c30", 2.8))
        self.location_ring.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.location_ring.setZValue(12)
        self.view.scene().addItem(self.location_ring)
        self.location_ring.hide()
        split.addWidget(self.view)

        right_card = QFrame()
        right_card.setObjectName("sidebarCard")
        right_card.setMinimumWidth(260)
        self.right_card = right_card
        right_card_box = QVBoxLayout(right_card)
        right_card_box.setContentsMargins(0, 0, 0, 10)
        right_card_box.setSpacing(0)
        right_head = QFrame(right_card)
        right_head.setObjectName("cardHeader")
        right_head_row = QHBoxLayout(right_head)
        right_head_row.setContentsMargins(12, 9, 10, 9)
        right_title = QLabel(ui_text("Details"))
        right_title.setObjectName("cardTitle")
        right_head_row.addWidget(right_title, 1)
        right_card_box.addWidget(right_head)

        details = QScrollArea()
        details.setWidgetResizable(True)
        details.setFrameShape(QFrame.Shape.NoFrame)
        details.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        details.setWidget(self.create_details())
        right_card_box.addWidget(details, 1)
        split.addWidget(right_card)
        split.setSizes([236, 724, 320])
        split.setStretchFactor(1, 1)

        self.components_action = QAction(ui_text("Components"), self)
        self.components_action.setCheckable(True)
        self.components_action.setChecked(True)
        self.components_action.toggled.connect(left_card.setVisible)
        self.details_action = QAction(ui_text("Details"), self)
        self.details_action.setCheckable(True)
        self.details_action.setChecked(True)
        self.details_action.toggled.connect(right_card.setVisible)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = event.size().width()
        if not self._compact_layout and w < 980:
            self._set_compact_layout(True)
        elif self._compact_layout and w > 1040:
            self._set_compact_layout(False)

    def _set_compact_layout(self, compact):
        self._compact_layout = compact
        if compact:
            self.outer_split.addWidget(self.right_card)
            self.right_card.setMinimumHeight(180)
            self.outer_split.setStretchFactor(0, 3)
            self.outer_split.setStretchFactor(1, 1)
            h = max(480, self.height())
            self.outer_split.setSizes([int(h * 0.66), int(h * 0.34)])
            self.top_split.setSizes([220, max(320, self.width() - 240)])
        else:
            self.right_card.setMinimumHeight(0)
            self.top_split.addWidget(self.right_card)
            self.top_split.setStretchFactor(1, 1)
            w = max(1040, self.width())
            self.top_split.setSizes([236, max(440, w - 576), 320])

    def create_details(self):
        panel = QWidget()
        controls = QVBoxLayout(panel)
        controls.setContentsMargins(10, 8, 10, 0)
        controls.setSpacing(10)

        self.title = heading("Component Details")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        controls.addWidget(self.title)
        self.summary = detail_text(ui_text("Select a component on the table or in the list."))
        self.summary.setProperty("role", "secondary")
        controls.addWidget(self.summary)

        self.activity = QWidget()
        activity = QVBoxLayout(self.activity)
        activity.setContentsMargins(0, 6, 0, 0)
        activity.addWidget(heading("Measurement Trend"))
        self.series = QComboBox()
        self.series.setProperty("userItems", True)
        self.series.setAccessibleName(ui_text("Measurement quantity and point"))
        self.series.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.series.setMinimumContentsLength(14)
        self.series.currentIndexChanged.connect(self.show_series)
        activity.addWidget(self.series)
        self.trend_status = detail_text()
        self.trend_status.setProperty("role", "secondary")
        activity.addWidget(self.trend_status)
        self.trend = MeasurementTrend()
        activity.addWidget(self.trend)
        notes_heading = heading("Notes")
        activity.addSpacing(8)
        activity.addWidget(notes_heading)
        self.notes = detail_text()
        activity.addWidget(self.notes)
        controls.addWidget(self.activity)
        controls.addStretch()
        self.activity.hide()
        self.readings = {}
        return panel

    def set_project(self, project):
        if project is not self.project:
            self.clear_location()
            with QSignalBlocker(self.search), QSignalBlocker(self.parts):
                self.search.clear()
                self.parts.setCurrentRow(-1)
        self.project = project
        self.view.refresh_footprints(project)
        self.view.render_project(project, self.current_id())
        self.reload_parts()

    def current_id(self):
        current = self.parts.currentItem()
        return current.data(USER_DATA) if current else None

    def reload_parts(self):
        if self.project is None:
            return
        previous = self.current_id()
        query = self.search.text().strip().casefold()
        self.parts.blockSignals(True)
        self.parts.clear()
        selected = None
        for part in self.project.components.values():
            search_text = f"{part.caption} {part.maker} {part.number} {part.model_description}"
            if query and query not in search_text.casefold():
                continue
            state = "" if part.id in self.project.placements else " · Unplaced"
            item = QListWidgetItem(part.caption + state)
            item.setData(USER_DATA, part.id)
            item.setToolTip(part.model_description)
            self.parts.addItem(item)
            if part.id == previous:
                selected = item
        if selected is not None:
            self.parts.setCurrentItem(selected)
        self.parts.blockSignals(False)
        self.select_part()

    def select_part(self):
        component_id = self.current_id()
        if component_id != self.located_id:
            self.clear_location()
        self.locate.setEnabled(component_id in self.view.part_items)
        self.record_action.setEnabled(component_id is not None)
        self.note_action.setEnabled(component_id is not None)
        self.view.set_selection(component_id)
        if component_id in self.view.part_items:
            self.view.ensureVisible(self.view.part_items[component_id], 18, 18)
        if self.locate.isChecked():
            self.toggle_location(True)
        self.refresh_details()

    def eventFilter(self, watched, event):
        if (watched is self.parts.viewport() and event.type() == QEvent.Type.MouseButtonPress
                and event.button() == Qt.MouseButton.LeftButton
                and self.parts.itemAt(event.position().toPoint()) is None):
            self.clear_location()
        return super().eventFilter(watched, event)

    def clear_location(self):
        self.locate.setChecked(False)

    def toggle_location(self, enabled):
        key = self.current_id() if enabled else None
        item = self.view.part_items.get(key)
        self.located_id = key if item is not None else None
        self.location_ring.setVisible(item is not None)
        if item is not None:
            bounds = item.ink_bounds()
            center = bounds.center()
            scale = max(abs(self.view.transform().m11()), 1e-6)
            radius = max(18 / scale, hypot(bounds.width(), bounds.height()) / 2 + 5 / scale)
            self.location_ring.setRect(QRectF(center.x() - radius, center.y() - radius, 2 * radius, 2 * radius))
            self.view.ensureVisible(self.location_ring, 12, 12)

    def refresh_details(self):
        component_id = self.current_id()
        part = self.project.components.get(component_id)
        self.activity.setVisible(part is not None)
        if part is None:
            self.title.setProperty("userText", False)
            self.title.setText(ui_text("Component Details"))
            self.summary.setText(ui_text("Select a component on the table or in the list."))
            return

        self.title.setProperty("userText", True)
        self.title.setText(part.caption)
        lines = [ui_text(part.component_type)]
        lines.extend(line for line in part.model_description.splitlines() if line not in (part.spec_label, part.caption))
        pose = self.project.placements.get(component_id)
        if pose is None:
            lines.append("Unplaced")
        else:
            pose = optical_placement(pose, self.view.optical_point(component_id))
            lines.append(f"Optical X {pose.x_mm:.2f} mm · Y {pose.y_mm:.2f} mm · Yaw {pose.yaw_deg:g}°")
        if part.notes:
            lines.append(ui_text("Schematic note\n{}").format(part.notes))
        self.summary.setText(ui_message("\n".join(lines)))

        readings = [entry for entry in self.project.measurements if entry.component_id == component_id]
        self.readings = defaultdict(list)
        for entry in readings:
            self.readings[entry.quantity, entry.point].append(entry)
        previous = self.series.currentData()
        with QSignalBlocker(self.series):
            self.series.clear()
            for key in sorted(self.readings, key=lambda key: (key[0] != "Pulse Energy", key[1].casefold())):
                self.series.addItem(f"{ui_text(key[0])} · {key[1]}", key)
            index = next((row for row in range(self.series.count()) if self.series.itemData(row) == previous), 0)
            self.series.setCurrentIndex(index)
        self.show_series()

        notes = [entry for entry in self.project.maintenance_notes if entry.component_id == component_id]
        notes.extend(entry for entry in readings if entry.note.strip())
        text = []
        for entry in sorted(reversed(notes), key=record_time, reverse=True):
            heading_text = local_time(entry)
            if isinstance(entry, Measurement):
                heading_text += f" · {entry.point}"
            text.append(f"{heading_text}\n{entry.note}")
        self.notes.setProperty("userText", bool(text))
        self.notes.setText("\n\n".join(text) if text else ui_text("No notes recorded."))

    def show_series(self):
        key = self.series.currentData()
        readings = self.readings.get(key)
        self.series.setVisible(bool(self.readings))
        self.trend.setVisible(bool(readings))
        if readings:
            last_value = self.trend.plot(readings)
            self.trend_status.setText(ui_message(f"Latest {last_value} · {len(readings)} "
                                      f"{'reading' if len(readings) == 1 else 'readings'}"))
        else:
            self.trend_status.setText(ui_text("No measurements recorded."))

    def pick_marker(self, component_id):
        for row in range(self.parts.count()):
            item = self.parts.item(row)
            if item.data(USER_DATA) == component_id:
                self.parts.setCurrentItem(item)
                return
        if self.search.text():
            self.search.clear()
            self.pick_marker(component_id)

    def record_measurement(self):
        component_id = self.current_id()
        if component_id is not None and MeasurementDialog(self.project, component_id, self).exec():
            self.refresh_details()
            self.changed.emit()

    def add_note(self):
        component_id = self.current_id()
        if component_id is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(ui_text("Add Maintenance Note"))
        dialog.resize(450, 240)
        layout = QVBoxLayout(dialog)
        layout.addWidget(detail_text(self.project.components[component_id].caption))
        note = QPlainTextEdit()
        note.setPlaceholderText(ui_text("Enter an observation or adjustment"))
        note.setAccessibleName(ui_text("Maintenance note"))
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        save = buttons.button(QDialogButtonBox.StandardButton.Save)
        save.setEnabled(False)
        note.textChanged.connect(lambda: save.setEnabled(bool(note.toPlainText().strip())))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec():
            self.project.record_note(component_id, note.toPlainText())
            self.refresh_details()
            self.changed.emit()

    def show_history(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(ui_text("Maintenance History"))
        dialog.resize(960, 470)
        layout = QVBoxLayout(dialog)
        entries = table(("Recorded", "Component", "Point", "Quantity", "Value", "Unit", "Note"))
        entries.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        records = self.project.measurements + self.project.maintenance_notes
        for record in sorted(reversed(records), key=record_time, reverse=True):
            values = ((record.point, ui_text(record.quantity), f"{record.value:g}", record.unit)
                      if isinstance(record, Measurement) else ("", ui_text("Note"), "", ""))
            add_row(entries, (local_time(record), record.component_label, *values, record.note))
        layout.addWidget(entries)
        close = QPushButton(ui_text("Close"))
        close.clicked.connect(dialog.accept)
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        dialog.exec()

