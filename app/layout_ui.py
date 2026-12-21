"""True-scale layout canvas and its selection inspector."""

from ui_language import ui_message, ui_text
from dataclasses import replace

from PySide6.QtCore import QPointF, QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QFrame,
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QSizePolicy, QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from board_view import BoardView
from focus_position import FocusPosition
from cad_assignment_ui import component_cad_status
from catalog_ui import USER_DATA, heading
from hole_grid import HOLE_PITCHES_MM, HoleGrid
from layout_arrange import aim_optics, placement_bounds, plan_schematic_layout, stage_slot
from layout_history import LayoutEdit
from mirror_assembly import assembly_models
from library_types import MOUNTABLE_MIRRORS
from placement_geometry import carriage_center, carry_stage_payloads, mounting_origin, optical_placement, rotate_xy
from project import LAYOUT_AIM_SYMBOLS, OPTICAL_REFERENCE, Placement, can_mount_on_stage, placed_stage_payloads
from schematic_symbols import component_symbol
from table_check import TableCheckDialog, TableIssue, table_issues
from table_dimensions_ui import TableDimensionsPanel
from table_guides_ui import GuidesPanel


def number_field(minimum, maximum, step):
    field = QDoubleSpinBox()
    field.setRange(minimum, maximum)
    field.setDecimals(2)
    field.setSingleStep(step)
    return field


class LayoutWorkspace(QWidget):
    changed = Signal()
    schematicRequested = Signal(str)
    statusMessage = Signal(str)

    def __init__(self, catalog=None, *, history):
        super().__init__()
        self.project = None
        self.catalog = catalog
        self.history = history
        self.model_records = {}
        self.check_dialog = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        self.layout_split = QSplitter(Qt.Orientation.Horizontal)
        self.layout_split.setChildrenCollapsible(False)
        layout.addWidget(self.layout_split)
        self.view = BoardView(editable=True, catalog=catalog, aim_preview=self.poses_with_aim)
        self.view.placementsRequested.connect(self.commit_placements)
        self.view.markerActivated.connect(self.schematicRequested)
        self.view.rotateRequested.connect(self.rotate_marker)
        self.view.unplaceRequested.connect(self.unplace)
        self.layout_split.addWidget(self.view)

        panel = QFrame()
        panel.setObjectName("layoutInspector")
        panel.setProperty("role", "propertyGroup")
        controls = QVBoxLayout(panel)
        self.title = heading("Selection")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        controls.addWidget(self.title)
        self.details = QLabel(ui_text("Select a component on the table."))
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        self.details.setProperty("role", "secondary")
        self.details.setWordWrap(True)
        self.details.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        controls.addWidget(self.details)

        self.lock_position = QCheckBox(ui_text("Lock position"))
        self.lock_position.setToolTip(ui_text("Freeze Layout coordinates, yaw and stage travel. Unlock to move or unplace."))
        self.lock_position.clicked.connect(self.set_position_lock)
        controls.addWidget(self.lock_position)
        self.coordinates = QWidget()
        self.fields = QFormLayout(self.coordinates)
        self.fields.setContentsMargins(0, 5, 0, 3)
        self.fields.setVerticalSpacing(5)
        self.fields.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.fields.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.x = number_field(0, 10000, 1)
        self.y = number_field(0, 10000, 1)
        self.yaw = number_field(-360, 360, 1)
        self.stage_position = number_field(0, 0, 0.1)
        self.stage_position.setToolTip(ui_text("Offset from the CAD zero along the stage's local X axis."))
        self.fields.addRow(ui_text("Optical X (mm)"), self.x)
        self.fields.addRow(ui_text("Optical Y (mm)"), self.y)
        self.fields.addRow(ui_text("Yaw (°)"), self.yaw)
        self.fields.addRow(ui_text("Stage position (mm)"), self.stage_position)
        for name, field in (("x_mm", self.x), ("y_mm", self.y), ("yaw_deg", self.yaw),
                            ("stage_position_mm", self.stage_position)):
            field.setKeyboardTracking(False)
            field.valueChanged.connect(lambda value, name=name: self.edit_placement(name, value))
        controls.addWidget(self.coordinates)

        self.stage_mounts = QWidget()
        mounts = QVBoxLayout(self.stage_mounts)
        mounts.setContentsMargins(0, 2, 0, 0)
        mounts.addWidget(heading("Mounted components"))
        self.stage_members = QListWidget()
        self.stage_members.setAccessibleName(ui_text("Mounted components"))
        self.stage_members.setMinimumHeight(54)
        self.stage_members.setMaximumHeight(106)
        mounts.addWidget(self.stage_members)
        attach_row = QHBoxLayout()
        self.payload_choices = QComboBox()
        self.payload_choices.setProperty("userItems",True)
        self.payload_choices.setProperty("firstCaption","Select component…")
        self.payload_choices.setAccessibleName(ui_text("Component to attach"))
        self.payload_choices.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.payload_choices.setMinimumContentsLength(9)
        self.attach_button = QPushButton(ui_text("Attach"))
        self.attach_button.clicked.connect(self.attach_stage_component)
        attach_row.addWidget(self.payload_choices, 1)
        attach_row.addWidget(self.attach_button)
        mounts.addLayout(attach_row)
        self.detach_button = QPushButton(ui_text("Detach"))
        self.detach_button.clicked.connect(self.detach_stage_component)
        self.stage_members.currentItemChanged.connect(self.update_stage_actions)
        self.payload_choices.currentIndexChanged.connect(self.update_stage_actions)
        mounts.addWidget(self.detach_button, 0, Qt.AlignmentFlag.AlignRight)
        controls.addWidget(self.stage_mounts)

        self.auto_aim = QCheckBox(ui_text("Auto Aim from Beams"))
        self.auto_aim.setToolTip(ui_text("Update the yaw when the connected beams move."))
        self.auto_aim.clicked.connect(self.set_auto_aim)
        controls.addWidget(self.auto_aim)
        self.focus_position = FocusPosition(self)
        controls.addWidget(self.focus_position)
        controls.addStretch()
        self.inspector = QStackedWidget()
        self.inspector.setMinimumWidth(252)
        self.inspector.setMaximumWidth(276)
        self.inspector.addWidget(panel)
        self.dimensions_panel = TableDimensionsPanel(self.view)
        self.dimensions_panel.createRequested.connect(self.add_dimension)
        self.dimensions_panel.removeRequested.connect(self.remove_dimension)
        self.dimensions_panel.done.connect(self.show_selection_panel)
        self.inspector.addWidget(self.dimensions_panel)
        self.guides_panel = GuidesPanel(self)
        self.inspector.addWidget(self.guides_panel)
        self.layout_split.addWidget(self.inspector)
        self.layout_split.setStretchFactor(0, 1)
        self._compact_layout = False

        self.view.selectionChanged.connect(self.update_inspector)
        self.update_inspector()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = event.size().width()
        if not self._compact_layout and w < 980:
            self._compact_layout = True
            self.layout_split.setOrientation(Qt.Orientation.Vertical)
            self.inspector.setMaximumWidth(16777215)
            self.inspector.setMinimumHeight(200)
            self.layout_split.setSizes([int(self.height() * 0.66), int(self.height() * 0.34)])
        elif self._compact_layout and w > 1040:
            self._compact_layout = False
            self.layout_split.setOrientation(Qt.Orientation.Horizontal)
            self.inspector.setMinimumHeight(0)
            self.inspector.setMaximumWidth(276)
            self.layout_split.setSizes([max(500, w - 280), 260])

    def set_project(self, project):
        selection = self.view.selected_ids if project is self.project else ()
        if self.project is not project:
            self.dimensions_panel.cancel_capture()
        self.project = project
        self.model_records = (self.catalog.model_records_for_parts(assembly_models(project.components.values()))
                              if self.catalog is not None else {})
        self.view.refresh_footprints(project, include_unplaced=True)
        self.refresh_board(selection)

    def refresh_board(self, selection=None):
        keys = self.view.selected_ids if selection is None else selection
        self.view.render_project(self.project, keys)
        self.update_inspector()
        self.refresh_table_check()
        self.refresh_inspector_panel()

    def current_id(self):
        keys = self.view.selected_ids
        return keys[0] if len(keys) == 1 else None

    def selected_optics(self):
        keys = self.view.selected_ids
        return keys if keys and all(component_symbol(self.project.components[key]) in LAYOUT_AIM_SYMBOLS
                                    for key in keys) else ()

    def set_position_lock(self, enabled):
        keys = set(self.view.selected_ids).intersection(self.project.placements)
        if not keys:
            return
        self.view.cancel_drag()
        previous = self.project.position_locks
        locks = previous | keys if enabled else previous - keys
        if locks != previous:
            self.history.push(LayoutEdit(self.project, "Lock Position" if enabled else "Unlock Position",
                                         {}, self.view.selected_ids, self.refresh_edit, locks=locks))
        self.view.setFocus()

    def update_inspector(self):
        keys = self.view.selected_ids
        key = self.current_id()
        part = self.project.components.get(key) if self.project is not None else None
        pose = self.project.placements.get(key) if part is not None else None
        geometry = self.view.geometries.get(key)
        travel = geometry.stage_travel if geometry is not None and pose is not None else None
        can_carry = travel is not None and geometry.stage_deck_mm is not None
        has_payload = pose is not None and key in self.project.stage_payloads
        mounted_stage = self.project.stage_for(key) if part is not None else None
        placed = set(keys).intersection(self.project.placements) if self.project else set()
        locked = placed.intersection(self.project.position_locks) if placed else set()
        blocked = [self.project.movement_lock(k) for k in placed if self.project.movement_lock(k)]
        self.lock_position.setVisible(bool(placed))
        with QSignalBlocker(self.lock_position):
            mixed = bool(locked and locked != placed)
            self.lock_position.setTristate(mixed)
            self.lock_position.setCheckState(Qt.CheckState.PartiallyChecked if mixed else
                                             Qt.CheckState.Checked if locked else Qt.CheckState.Unchecked)
        self.coordinates.setEnabled(not blocked)
        self.auto_aim.setEnabled(not blocked)
        self.focus_position.setEnabled(not blocked)
        self.focus_position.refresh(key)
        self.coordinates.setVisible(part is not None)
        self.fields.setRowVisible(self.stage_position, travel is not None)
        self.stage_mounts.setVisible(can_carry or has_payload)
        optics = self.selected_optics()
        self.auto_aim.setVisible(bool(optics))
        tracked = self.project.auto_aim_components.intersection(optics) if optics else set()
        with QSignalBlocker(self.auto_aim):
            mixed = bool(tracked) and len(tracked) < len(optics)
            mirrors_only = optics and all(component_symbol(self.project.components[member]) in MOUNTABLE_MIRRORS
                                          for member in optics)
            self.auto_aim.setText(ui_text("Auto Aim from Beams" if mirrors_only else "Auto Align from Beams"))
            self.auto_aim.setTristate(mixed)
            self.auto_aim.setCheckState(Qt.CheckState.PartiallyChecked if mixed else
                                        Qt.CheckState.Checked if tracked else Qt.CheckState.Unchecked)
        self.yaw.setReadOnly(bool(tracked))

        self.title.setProperty("userText", part is not None)
        if part is None:
            self.title.setText(ui_text("{count} components selected").format(count=len(keys)) if keys else ui_text("Selection"))
            if keys:
                names = [self.project.components[key].display_label for key in keys[:6]]
                if len(keys) > len(names):
                    names.append(f"+ {len(keys) - len(names)} more")
                self.details.setText(", ".join(names))
            else:
                self.details.setText(ui_text("Select a component on the table."))
            return

        self.title.setText(part.caption)
        stage = component_symbol(part) == "translation_stage"
        x_label, y_label = ("Base X (mm)", "Base Y (mm)") if stage else ("Optical X (mm)", "Optical Y (mm)")
        self.fields.labelForField(self.x).setText(ui_text(x_label))
        self.fields.labelForField(self.y).setText(ui_text(y_label))
        status = component_cad_status(part, self.model_records)
        details = ["On table" if pose is not None else "Unplaced", part.model_description, status]
        if geometry is not None and geometry.status:
            details.append(geometry.status)
        if blocked and key not in locked:
            details.append(f"Movement locked by {self.project.components[blocked[0]].display_label}")
        if mounted_stage is not None:
            details.append(f"Mounted on {self.project.components[mounted_stage].display_label}")
        if (pose is not None and self.view.optical_point(key) is not None
                and component_symbol(part) not in {"beam_entry", "translation_stage"}):
            mx, my, _ = mounting_origin(pose, self.view.optical_point(key))
            details.append(f"Mount X {mx:.2f} mm · Y {my:.2f} mm")
        if key in tracked and pose is not None:
            _, pending = aim_optics(self.project, self.view.geometries, self.project.placements, (key,))
            if key in pending:
                details.append(pending[key])
        self.details.setText(ui_message("\n".join(details)))

        pose = self.inspector_pose(key)
        with QSignalBlocker(self.x), QSignalBlocker(self.y), QSignalBlocker(self.yaw):
            self.x.setRange(min(0, pose.x_mm), max(pose.x_mm, self.project.board_width_mm))
            self.y.setRange(min(0, pose.y_mm), max(pose.y_mm, self.project.board_height_mm))
            self.x.setValue(pose.x_mm)
            self.y.setValue(pose.y_mm)
            self.yaw.setValue(pose.yaw_deg)
        if travel is not None:
            with QSignalBlocker(self.stage_position):
                self.stage_position.setRange(travel.min_mm, travel.max_mm)
                self.stage_position.setValue(pose.stage_position_mm)
        if can_carry or has_payload:
            self.refresh_stage_mounts(key, can_carry)

    def refresh_stage_mounts(self, stage, can_carry):
        current = self.stage_members.currentItem()
        selected = current.data(USER_DATA) if current is not None else None
        pending = self.payload_choices.currentData()
        assigned = self.project.stages_by_payload()
        with QSignalBlocker(self.stage_members), QSignalBlocker(self.payload_choices):
            self.stage_members.clear()
            for key in self.project.stage_payloads.get(stage, ()):
                row = QListWidgetItem(self.project.components[key].caption)
                row.setData(USER_DATA, key)
                self.stage_members.addItem(row)
                if key == selected:
                    self.stage_members.setCurrentItem(row)
            self.payload_choices.clear()
            self.payload_choices.addItem(ui_message("Select component…"))
            if can_carry:
                for part in self.project.components.values():
                    if part.id not in assigned and part.id not in self.project.position_locks and can_mount_on_stage(part):
                        self.payload_choices.addItem(part.caption, part.id)
            self.payload_choices.setCurrentIndex(max(0, self.payload_choices.findData(pending)))
        self.update_stage_actions()

    def update_stage_actions(self):
        self.attach_button.setEnabled(self.payload_choices.currentData() is not None)
        self.detach_button.setEnabled(self.stage_members.currentItem() is not None)

    def initial_payload_placement(self, stage, payload):
        placements = self.project.placements
        base = placements[stage]
        center_x, center_y = carriage_center(base)
        outline = next((outline for outline, _, _, moving in self.view.shapes.get(stage, ()) if moving), ())
        previous = placements.get(payload)
        if not outline:
            return previous or Placement(center_x, center_y, base.yaw_deg)
        deck = placement_bounds(outline, 0)

        def local_anchor(key, pose):
            x, y, _ = mounting_origin(pose, self.view.optical_point(key))
            return rotate_xy(x - center_x, y - center_y, -base.yaw_deg)

        if previous is not None and deck.contains(QPointF(*local_anchor(payload, previous))):
            return previous
        yaw = previous.yaw_deg if previous is not None else base.yaw_deg
        footprint = placement_bounds(self.view.footprints.get(payload, ()), yaw - base.yaw_deg)
        occupied = []
        for key in self.project.stage_payloads.get(stage, ()):
            pose = placements[key]
            bounds = placement_bounds(self.view.footprints.get(key, ()), pose.yaw_deg - base.yaw_deg)
            occupied.append(bounds.translated(*local_anchor(key, pose)).adjusted(-0.5, -0.5, 0.5, 0.5))
        slot = stage_slot(deck, footprint, occupied)
        dx, dy = rotate_xy(slot.x(), slot.y(), base.yaw_deg)
        return Placement(center_x + dx, center_y + dy, yaw)

    def attach_stage_component(self):
        stage = self.current_id()
        payload = self.payload_choices.currentData()
        if (self.project is None or stage not in self.project.placements or payload is None
                or self.project.stage_for(payload) is not None):
            return
        links = self.project.stage_payloads.copy()
        links[stage] = (*links.get(stage, ()), payload)
        pose = self.initial_payload_placement(stage, payload)
        self.commit_placements({payload: pose}, "Mount Component on Stage", stage_payloads=links)

    def detach_stage_component(self):
        stage = self.current_id()
        item = self.stage_members.currentItem()
        if self.project is None or item is None or stage not in self.project.stage_payloads:
            return
        payload = item.data(USER_DATA)
        links = self.project.stage_payloads.copy()
        remaining = tuple(key for key in links.pop(stage) if key != payload)
        if remaining:
            links[stage] = remaining
        self.commit_placements({}, "Detach Stage Component", stage_payloads=links)

    def configure_snap(self, enabled, spacing, reference):
        self.view.snap_to_grid = enabled
        self.view.snap_step_mm = spacing
        self.view.snap_reference = reference
        self.view.update_optical_marker()

    def pick_marker(self, component_id):
        self.view.set_selection(component_id)

    def inspector_pose(self, key):
        pose = self.project.placements.get(key)
        if pose is not None:
            return optical_placement(pose, self.view.optical_point(key))
        return Placement(self.project.board_width_mm / 2, self.project.board_height_mm / 2, 0, OPTICAL_REFERENCE)

    def edit_placement(self, name, value):
        key = self.current_id()
        if key is None or (name == "yaw_deg" and key in self.project.auto_aim_components):
            return
        adjusting_stage = name == "stage_position_mm"
        pose = self.project.placements.get(key) if adjusting_stage else self.inspector_pose(key)
        if pose is None:
            return
        if abs(getattr(pose, name) - value) < 0.005:
            return
        description = "Set Stage Position" if adjusting_stage else "Set Placement"
        self.commit_placements({key: replace(pose, **{name: value})}, description)

    def finish_focused_edit(self):
        focus = QApplication.focusWidget()
        if focus is not None:
            for field in (self.x, self.y, self.yaw, self.stage_position,
                          self.guides_panel.angle, self.guides_panel.x, self.guides_panel.y):
                if focus is field or field.isAncestorOf(focus):
                    field.interpretText()
                    break

    def poses_with_aim(self, updates, auto_aim=None, *, stage_payloads=None):
        links = self.project.stage_payloads if stage_payloads is None else stage_payloads
        updates = carry_stage_payloads(self.project.placements, links, updates)
        keys = self.project.auto_aim_components if auto_aim is None else auto_aim
        keys = keys - self.project.position_locks
        if not keys:
            return updates
        placements = {key: pose for key, pose in {**self.project.placements, **updates}.items() if pose is not None}
        aimed, _ = aim_optics(self.project, self.view.geometries, placements, keys)
        return {**updates, **{key: pose for key, pose in aimed.items()
                              if key in updates or pose != self.project.placements[key]}}

    def aim_project(self, project):
        tracked = (project.auto_aim_components & project.placements.keys()) - project.position_locks
        if not tracked or self.catalog is None:
            return {}
        try:
            from component_geometry import resolve_geometry
        except ImportError:
            return {}
        neighbors = {key for beam in project.beams.values() if {beam.source, beam.target} & tracked
                     for key in (beam.source, beam.target)}
        parts = [project.components[key] for key in (tracked | neighbors) & project.placements.keys()]
        assets = self.catalog.cad_assets_for_parts(assembly_models(parts), include_mesh=False)
        geometries = {part.id: resolve_geometry(part, assets) for part in parts}
        aimed, _ = aim_optics(project, geometries, project.placements, tracked)
        return {key: pose for key, pose in aimed.items() if pose != project.placements[key]}

    def commit_placements(self, updates, description=None, *, auto_aim=None, stage_payloads=None):
        previous = self.project.placements
        try:
            posed = self.poses_with_aim(updates, auto_aim, stage_payloads=stage_payloads)
            changes = {key: pose for key, pose in posed.items() if previous.get(key) != pose}
            for key, pose in changes.items():
                blocker = self.project.movement_lock(key)
                if blocker is not None:
                    label = self.project.components[blocker].display_label
                    raise ValueError(f"Unlock {label} before moving or unplacing it.")
                if pose is not None:
                    self.project.validate_placement(key, pose)
                    before = previous.get(key)
                    if pose.stage_position_mm != (before.stage_position_mm if before is not None else 0.0):
                        geometry = self.view.geometries.get(key)
                        travel = geometry.stage_travel if geometry is not None else None
                        if travel is None or not travel.contains(pose.stage_position_mm):
                            raise ValueError("Set the carriage position within the installed model's travel range.")
            placements = {key: pose for key, pose in {**previous, **changes}.items() if pose is not None}
            links = self.project.stage_payloads if stage_payloads is None else stage_payloads
            links = placed_stage_payloads(links, placements)
            self.project.validate_stage_payloads(links, placements)
        except ValueError as error:
            self.refresh_board()
            self.statusMessage.emit(str(error))
            return False
        links_changed = links != self.project.stage_payloads
        if not changes and not links_changed and (auto_aim is None or auto_aim == self.project.auto_aim_components):
            return True
        if description is None:
            if any(key not in previous for key in changes):
                description = "Place Component"
            else:
                description = "Move Component" if len(changes) == 1 else "Move Components"
        self.push_edit(description, changes, auto_aim=auto_aim, stage_payloads=links if links_changed else None)
        return True

    def push_edit(self, description, placements, *, table=None, auto_aim=None, stage_payloads=None):
        self.history.push(LayoutEdit(self.project, description, placements, self.view.selected_ids,
                                     self.refresh_edit, table=table, auto_aim=auto_aim, stage_payloads=stage_payloads))

    def refresh_edit(self, placements, selection, *, rebuild, fit):
        if rebuild:
            self.refresh_board(selection)
        else:
            self.view.apply_poses(placements)
            self.view.set_selection(selection)
            self.update_inspector()
            self.refresh_table_check()
            self.refresh_inspector_panel()
        if fit:
            self.view.fit_board()
        self.changed.emit()

    def unplace(self):
        keys = tuple(key for key in self.view.selected_ids if key in self.project.placements)
        if not keys:
            return
        self.commit_placements(dict.fromkeys(keys), "Unplace Component" if len(keys) == 1 else "Unplace Components")

    def set_auto_aim(self, enabled):
        keys = set(self.selected_optics())
        tracked = self.project.auto_aim_components
        updated = tracked | keys if enabled else tracked - keys
        self.commit_placements({}, "Change Automatic Alignment", auto_aim=updated)
        self.view.setFocus()

    def arrange_from_schematic(self):
        remaining = len(self.project.components) - len(self.project.placements)
        first_layout = not self.project.placements
        posts = {key for key in self.project.components if self.view.post_on_board(key)}
        proposed, aimed, pending = plan_schematic_layout(self.project, self.view.footprints,
                                                         self.view.geometries, posts)
        if proposed:
            if not self.commit_placements(proposed, "Sync from Schematic"):
                return
            if first_layout:
                self.view.fit_board()
        message = f"Placed {len(proposed)} components"
        if aimed:
            message += f" · Oriented {aimed} {'optic' if aimed == 1 else 'optics'}"
        if pending:
            labels = ", ".join(self.project.components[key].display_label for key in pending)
            message += f" · Check beam alignment for {labels}"
        if remaining > len(proposed):
            message += f" · {remaining - len(proposed)} remain unplaced"
        self.statusMessage.emit(message)

    def rotate_marker(self, component_id, delta):
        if component_id in self.project.auto_aim_components:
            self.statusMessage.emit(f"Clear {self.auto_aim.text()} to set a manual yaw.")
            return
        pose = optical_placement(self.project.placements[component_id], self.view.optical_point(component_id))
        yaw = (pose.yaw_deg + delta + 180) % 360 - 180
        self.commit_placements({component_id: replace(pose, yaw_deg=yaw)}, "Rotate Component")

    def show_guides(self):
        self.dimensions_panel.cancel_capture()
        self.inspector.setCurrentWidget(self.guides_panel)
        self.guides_panel.refresh()

    def show_dimensions(self):
        self.view.active_guide = None
        self.view.sync_guides()
        self.inspector.setCurrentWidget(self.dimensions_panel)
        self.refresh_inspector_panel()

    def show_selection_panel(self):
        self.dimensions_panel.cancel_capture()
        self.view.active_guide = None
        self.view.sync_guides()
        self.inspector.setCurrentIndex(0)

    def refresh_inspector_panel(self):
        if self.inspector.currentWidget() is self.guides_panel:
            self.guides_panel.refresh()
        if self.inspector.currentWidget() is self.dimensions_panel:
            self.dimensions_panel.refresh()

    def add_dimension(self, dimension):
        self.edit_dimensions("Add Table Dimension", {**self.project.dimensions, dimension.id: dimension})

    def remove_dimension(self, key):
        self.edit_dimensions("Remove Table Dimension",
                             {member: dimension for member, dimension in self.project.dimensions.items() if member != key})

    def edit_dimensions(self, description, dimensions):
        self.history.push(LayoutEdit(self.project, description, {}, self.view.selected_ids,
                                     self.refresh_dimension_edit, dimensions=dimensions))

    def refresh_dimension_edit(self, *_args, **_kwargs):
        self.view.sync_dimensions()
        self.refresh_inspector_panel()

    def show_table_check(self):
        self.view.cancel_drag()
        self.view.cancel_band()
        if self.check_dialog is None:
            self.check_dialog = TableCheckDialog(self)
            self.check_dialog.locateRequested.connect(self.locate_issue)
        self.check_dialog.show()
        self.refresh_table_check()
        self.check_dialog.raise_()
        self.check_dialog.activateWindow()

    def refresh_table_check(self):
        if self.check_dialog is not None and self.check_dialog.isVisible():
            issues = table_issues(self.project, self.view)
            _, pending = aim_optics(self.project, self.view.geometries, self.project.placements,
                                    self.project.auto_aim_components)
            issues.extend(TableIssue("Beam alignment", (key,), detail) for key, detail in pending.items())
            self.check_dialog.set_issues(self.project, issues)

    def hideEvent(self, event):
        self.dimensions_panel.cancel_capture()
        if self.check_dialog is not None:
            self.check_dialog.hide()
        super().hideEvent(event)

    def locate_issue(self, keys):
        self.view.set_selection(keys)
        bounds = self.view.part_items[keys[0]].ink_bounds()
        for key in keys[1:]:
            bounds = bounds.united(self.view.part_items[key].ink_bounds())
        self.view.ensureVisible(bounds)
        self.view.centerOn(bounds.center())

    def show_table_settings(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(ui_text("Optical Table Settings"))
        dialog.resize(405, 310)
        form = QFormLayout(dialog)
        width = number_field(1, 10000, 25)
        height = number_field(1, 10000, 25)
        beam_height = number_field(0, 10000, 1)
        width.setValue(self.project.board_width_mm)
        height.setValue(self.project.board_height_mm)
        beam_height.setValue(self.project.beam_height_mm or 0)
        beam_height.setSpecialValueText("CAD heights")
        beam_height.setToolTip(ui_text("Optical plane above the table. Use 0 for the CAD mounting heights."))
        for field in (width, height, beam_height):
            field.setSuffix(ui_text(" mm"))
        form.addRow(ui_text("Table Width"), width)
        form.addRow(ui_text("Table Depth"), height)
        form.addRow(ui_text("Beam Height"), beam_height)
        grid = self.project.hole_grid
        pitch = QComboBox()
        for value in HOLE_PITCHES_MM:
            pitch.addItem(f"{value:g} mm", value)
        pitch.setCurrentIndex(pitch.findData(grid.pitch_mm))
        form.addRow(ui_text("Hole Pitch"), pitch)
        origin_x, origin_y, margin = (number_field(0, 10000, 1) for _ in range(3))
        for field, value in ((origin_x, grid.origin_x_mm), (origin_y, grid.origin_y_mm),
                             (margin, grid.edge_margin_mm)):
            field.setValue(value)
            field.setSuffix(ui_text(" mm"))
        for field in (origin_x, origin_y):
            field.setToolTip(ui_text("Grid datum measured from the lower-left corner of the table."))
        margin.setToolTip(ui_text("Minimum distance from a hole center to the nearest table edge."))
        form.addRow(ui_text("Hole Origin X"), origin_x)
        form.addRow(ui_text("Hole Origin Y"), origin_y)
        form.addRow(ui_text("Hole Edge Margin"), margin)
        feedback = QLabel()
        feedback.setWordWrap(True)
        feedback.setProperty("role", "error")
        feedback.hide()
        form.addRow(feedback)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(ui_text("Apply"))
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)

        def apply():
            try:
                holes = HoleGrid(pitch.currentData(), origin_x.value(), origin_y.value(), margin.value())
                self.update_table(width.value(), height.value(), beam_height.value() or None, holes)
            except ValueError as error:
                feedback.setText(str(error))
                feedback.show()
            else:
                dialog.accept()

        buttons.accepted.connect(apply)
        dialog.exec()

    def update_table(self, width, height, beam_height, hole_grid=None):
        project = self.project
        holes = project.hole_grid if hole_grid is None else hole_grid
        size_changed = (width, height) != (project.board_width_mm, project.board_height_mm)
        level_changed = beam_height != project.beam_height_mm
        if not size_changed and not level_changed and holes == project.hole_grid:
            return
        if size_changed:
            project.validate_board_size(width, height)
        if level_changed and beam_height is not None:
            project.validate_beam_height(beam_height)
            minimum, key = max(((self.view.minimum_height(key), key) for key in project.placements),
                               default=(0.0, None))
            if beam_height + 0.005 < minimum:
                raise ValueError(f"{project.components[key].display_label} needs at least {minimum:.2f} mm to clear the table.")
        self.push_edit("Change Optical Table", {}, table=(width, height, beam_height, holes))
