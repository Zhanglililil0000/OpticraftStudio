"""Pick and manage layout dimensions without covering the table canvas."""

from ui_language import ui_message, ui_text
from uuid import uuid4

from PySide6.QtCore import Qt, QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
)

from catalog_ui import heading
from table_dimensions import DIMENSION_POINTS, TableDimension, dimension_value


class TableDimensionsPanel(QFrame):
    createRequested = Signal(object)
    removeRequested = Signal(str)
    done = Signal()

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.first = None
        self.setProperty("role", "propertyGroup")
        layout = QVBoxLayout(self)
        layout.addWidget(heading("Dimensions"))

        self.new_button = QPushButton(ui_text("New Dimension"))
        self.new_button.setObjectName("primary")
        self.new_button.clicked.connect(self.toggle_capture)
        layout.addWidget(self.new_button)
        self.point_type = QComboBox()
        self.point_type.setAccessibleName(ui_text("Dimension point type"))
        for kind, caption in DIMENSION_POINTS.items():
            self.point_type.addItem(ui_text(caption), kind)
        self.point_type.currentIndexChanged.connect(self.change_point_type)
        layout.addWidget(self.point_type)

        self.prompt = QLabel(ui_text("Choose a point type and start a dimension."))
        self.prompt.setWordWrap(True)
        self.prompt.setTextFormat(Qt.TextFormat.PlainText)
        self.prompt.setProperty("role", "secondary")
        layout.addWidget(self.prompt)

        self.items = QListWidget()
        self.items.setAccessibleName(ui_text("Saved dimensions"))
        self.items.currentItemChanged.connect(self.update_details)
        self.items.itemActivated.connect(lambda *_: self.locate())
        layout.addWidget(self.items, 1)
        self.details = QLabel()
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        self.details.setWordWrap(True)
        layout.addWidget(self.details)

        buttons = QHBoxLayout()
        self.locate_button = QPushButton(ui_text("Locate"))
        self.locate_button.clicked.connect(self.locate)
        buttons.addWidget(self.locate_button)
        self.remove_button = QPushButton(ui_text("Remove"))
        self.remove_button.clicked.connect(self.remove_selected)
        buttons.addWidget(self.remove_button)
        layout.addLayout(buttons)
        done = QPushButton(ui_text("Done"))
        done.clicked.connect(self.done)
        layout.addWidget(done)
        self.update_details()
        view.dimensionPointPicked.connect(self.pick)
        view.dimensionPickCancelled.connect(self.cancel_capture)

    def reference_name(self, point):
        if point.kind == "hole":
            return f"Hole ({dimension_value(point.x_mm)}, {dimension_value(point.y_mm)})"
        part = self.view.project.components.get(point.component_id)
        return f"{part.display_label if part else 'Removed component'} · {DIMENSION_POINTS[point.kind]}"

    def toggle_capture(self):
        if self.view.dimension_pick_kind is not None:
            self.cancel_capture()
            return
        self.new_button.setText(ui_text("Cancel Picking"))
        self.change_point_type(force=True)
        self.view.setFocus()

    def change_point_type(self, *_args, force=False):
        if force or self.view.dimension_pick_kind is not None:
            self.view.set_dimension_pick(self.point_type.currentData(), self.first)
            target = "first" if self.first is None else "second"
            self.prompt.setText(ui_message(ui_text("Pick the {} point on the table.").format(ui_text(target))))

    def cancel_capture(self):
        self.first = None
        self.view.set_dimension_pick(None)
        self.new_button.setText(ui_text("New Dimension"))
        self.prompt.setText(ui_text("Choose a point type and start a dimension."))

    def pick(self, point):
        if point is None:
            hint = {
                "hole": "Click close to a visible hole center.",
                "mount": "Click a placed component with a CAD mount reference.",
                "optical": "Click a placed component.",
            }
            self.prompt.setText(ui_text(hint[self.point_type.currentData()]))
            return
        if self.first is None:
            self.first = point
            self.change_point_type()
        elif point == self.first:
            self.prompt.setText(ui_text("Choose a different second reference."))
        else:
            dimension = TableDimension(uuid4().hex, self.first, point)
            self.cancel_capture()
            self.createRequested.emit(dimension)
            self.refresh(dimension.id)

    def selected_id(self):
        item = self.items.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def refresh(self, selected=None):
        if self.first is not None:
            if self.view.dimension_point(self.first) is None:
                self.cancel_capture()
            else:
                self.change_point_type()
        selected = self.selected_id() if selected is None else selected
        with QSignalBlocker(self.items):
            self.items.clear()
            for dimension in self.view.project.dimensions.values():
                reading = self.view.dimension_reading(dimension)
                value = f"{dimension_value(reading.distance)} mm" if reading is not None else "Reference unavailable"
                names = f"{self.reference_name(dimension.start)} → {self.reference_name(dimension.end)}"
                item = QListWidgetItem(f"{value}\n{names}")
                item.setData(Qt.ItemDataRole.UserRole, dimension.id)
                item.setToolTip(names)
                self.items.addItem(item)
                if dimension.id == selected:
                    self.items.setCurrentItem(item)
        self.update_details()

    def update_details(self, *_):
        dimension = self.current_dimension()
        reading = self.view.dimension_reading(dimension) if dimension is not None else None
        self.locate_button.setEnabled(reading is not None)
        self.remove_button.setEnabled(dimension is not None)
        if dimension is None:
            self.details.clear()
            return
        start, end = self.reference_name(dimension.start), self.reference_name(dimension.end)
        values = (f"ΔX {dimension_value(reading.dx)} mm   ΔY {dimension_value(reading.dy)} mm"
                  if reading is not None else "A hole or component reference is unavailable.")
        self.details.setText(ui_message(f"{start}\n{end}\n{values}"))

    def current_dimension(self):
        return self.view.project.dimensions.get(self.selected_id()) if self.view.project is not None else None

    def locate(self):
        dimension = self.current_dimension()
        if dimension is not None:
            self.view.fit_dimension(dimension)

    def remove_selected(self):
        if (key := self.selected_id()) is not None:
            self.removeRequested.emit(key)
