"""The fixed schematic inspector for component instances and directed beams."""

from collections import Counter
from dataclasses import replace
from textwrap import shorten

from PySide6.QtCore import QEvent, QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from beam_ui import parse_wavelength
from cad_assignment_ui import cad_status
from catalog_ui import heading
from dlc_support import BUILTIN_PACK_ID, preferred_builtin_mount, preferred_dlc_model
from library_types import (MOUNT_TYPES_BY_SYMBOL, TYPES_BY_SYMBOL, DlcComponentType, has_model, model_key,
                           optic_type_matches_symbol)
from mirror_assembly import MountModel, assembly_fit
from project import BEAM_EXIT_PORTS, identity
from purchase_part import PurchasePart
from purchase_ui import PropertyText, PurchaseFields
from schematic_symbols import SYMBOLS, catalog_model_matches_symbol, category_icon, component_symbol


def field_form(widget):
    form = QFormLayout(widget)
    form.setContentsMargins(2, 2, 4, 2)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
    return form


def property_form():
    form = QFormLayout()
    form.setContentsMargins(0, 0, 0, 0)
    form.setHorizontalSpacing(7)
    form.setVerticalSpacing(5)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return form


def property_card():
    card = QFrame()
    card.setProperty("role", "propertyGroup")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(9, 7, 9, 7)
    layout.setSpacing(5)
    return card, layout


def property_title(text):
    label = QLabel(text)
    label.setProperty("role", "propertyTitle")
    return label


def detail_text():
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def selector():
    field = QComboBox()
    field.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    field.setMinimumContentsLength(14)
    return field


class PropertyDisclosure(QWidget):
    def __init__(self, title):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        header = QHBoxLayout()
        header.setSpacing(5)
        self.toggle = QToolButton()
        self.toggle.setProperty("role", "propertyDisclosure")
        self.toggle.setText(title)
        self.toggle.setCheckable(True)
        self.toggle.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        header.addWidget(self.toggle)
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.summary.setProperty("role", "secondary")
        self.summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.summary.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.summary.setCursor(Qt.CursorShape.PointingHandCursor)
        self.summary.installEventFilter(self)
        header.addWidget(self.summary, 1)
        layout.addLayout(header)

        self.body = QWidget()
        self.form = property_form()
        self.body.setLayout(self.form)
        layout.addWidget(self.body)
        self.toggle.toggled.connect(self.show_body)
        self.show_body(False)

    def show_body(self, expanded):
        self.toggle.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        self.body.setVisible(expanded)

    def set_summary(self, text, tooltip=""):
        self.summary.setText(text)
        self.summary.setToolTip(tooltip or text)

    def eventFilter(self, watched, event):
        if (watched is self.summary and event.type() == QEvent.Type.MouseButtonRelease
                and event.button() == Qt.MouseButton.LeftButton):
            self.toggle.click()
            return True
        return super().eventFilter(watched, event)


class ComponentFields(QWidget):
    applied = Signal(object)
    failed = Signal(str)

    def __init__(self, catalog):
        super().__init__()
        self.catalog = catalog
        self.part = None
        self.mount_type = None
        self.dlc_models = ()
        self.type_models = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 3, 0)
        layout.setSpacing(6)
        summary_card, summary_layout = property_card()
        summary_form = property_form()
        summary_layout.addLayout(summary_form)
        layout.addWidget(summary_card)
        self.label = QLineEdit()
        self.label.setPlaceholderText("Use the specification name")
        summary_form.addRow("Label", self.label)
        self.symbol = selector()
        self.symbol.setMinimumContentsLength(11)
        summary_form.addRow("Component Type", self.symbol)

        self.beam_card, beam_layout = property_card()
        self.beam_title = property_title("Beam")
        beam_layout.addWidget(self.beam_title)
        self.beam_form = property_form()
        beam_layout.addLayout(self.beam_form)
        self.beam_fields = {}
        self.cylinder_axis = QComboBox()
        self.cylinder_axis.addItems(["T · table plane", "S · vertical"])
        self.beam_form.addRow("Focus axis",self.cylinder_axis)
        self.cylinder_axis.activated.connect(self.commit_beam)
        self.lens_path = QComboBox()
        self.lens_path.addItems(["Connected beams", "Shared focus"])
        self.beam_form.addRow("Lens path", self.lens_path)
        self.lens_path.activated.connect(self.commit_beam)
        self.process = QComboBox()
        self.process.addItems(["Linear", "SHG", "SFG", "DFG", "Custom", "Crossed SHG"])
        self.reference = QComboBox()
        self.reference.addItems(["Input A", "Input B"])
        self.manual = QComboBox()
        self.manual.addItems(["Inherit Ø and R", "Manual Ø and R"])
        for label, combo in (("Process", self.process), ("Reference", self.reference),
                             ("Generation", self.manual)):
            self.beam_form.addRow(label, combo)
            combo.activated.connect(self.commit_beam)
        for key, label, hint in (
            ("nm", "Wavelength (nm)", "Required"),
            ("diameter", "Waist Ø 1/e² (mm)", "Required"),
            ("waist_mm", "Waist z (mm)", "0 at output, + downstream"),
            ("diameter_s", "S waist Ø (mm)", "Same as T if blank"),
            ("waist_s", "S waist z (mm)", "Same as T if blank"),
            ("radius", "Radius |R| (mm)", "Positive magnitude"),
            ("rfl", "Reflected f (mm)", "Distance to focus"),
            ("oaa", "Off-axis angle (°)", "0 for on-axis"),
            ("f", "Focal length (mm)", "Signed, nonzero"),
            ("aperture", "Clear Ø (mm)", "Optional"),
            ("thickness", "Thickness (mm)", "Physical path through medium"),
            ("depth", "Depth (mm)", "0 = entrance"),
            ("n_a", "n · A", "At input wavelength"),
            ("n_b", "n · B", "At second wavelength"),
            ("generated_nm", "Output (nm)", "Generated wavelength"),
            ("n_out", "n · output", "At generated wavelength"),
            ("gen_diameter", "Generated Ø (mm)", "1/e² at generation"),
            ("gen_curvature", "Generated R (mm)", "Signed, blank = flat"),
        ):
            editor = QLineEdit()
            editor.setPlaceholderText(hint)
            editor.setToolTip(hint)
            self.beam_form.addRow(label, editor)
            self.beam_fields[key] = editor
        self.beam_hint = detail_text()
        beam_layout.addWidget(self.beam_hint)
        layout.addWidget(self.beam_card)
        self.beam_card.hide()

        optic_card, optic_layout = property_card()
        self.optic_title = property_title("Optic")
        optic_layout.addWidget(self.optic_title)
        layout.addWidget(optic_card)
        self.optic_purchase = PurchaseFields(schematic=True)
        optic_layout.addWidget(self.optic_purchase)

        self.optic_cad = PropertyDisclosure("CAD")
        optic_layout.addWidget(self.optic_cad)
        self.model = selector()
        self.model.setAccessibleName("Optic CAD")
        self.model.setPlaceholderText("Select a DLC model")
        self.optic_cad.form.addRow("Model", self.model)
        self.cad = detail_text()
        self.cad.setProperty("role", "secondary")
        self.optic_cad.form.addRow(self.cad)

        self.mount_card, mount_layout = property_card()
        self.mount_section = PropertyDisclosure("Mount")
        mount_layout.addWidget(self.mount_section)
        layout.addWidget(self.mount_card)
        self.mount_purchase = PurchaseFields()
        self.mount_section.form.addRow(self.mount_purchase)
        self.mount = selector()
        self.mount.setAccessibleName("Mount CAD")
        self.mount_section.form.addRow("CAD Model", self.mount)
        self.mount_fit = detail_text()
        self.mount_fit.setProperty("role", "secondary")
        self.mount_section.form.addRow(self.mount_fit)

        schematic_card, schematic_layout = property_card()
        schematic_header = QHBoxLayout()
        schematic_header.addWidget(property_title("Schematic"), 1)
        schematic_layout.addLayout(schematic_header)
        self.rotation_form = property_form()
        schematic_layout.addLayout(self.rotation_form)
        layout.addWidget(schematic_card)
        self.rotation = QDoubleSpinBox()
        self.rotation.setRange(-360, 360)
        self.rotation.setSingleStep(45)
        self.rotation.setDecimals(2)
        self.rotation.setSuffix("°")
        self.rotation.setKeyboardTracking(False)
        self.rotation.setDisabled(True)
        self.auto_orient = QCheckBox("Auto Orient")
        self.auto_orient.setToolTip("Follow connected beams. Clear to set a manual symbol rotation.")
        self.auto_orient.setChecked(True)
        schematic_header.addWidget(self.auto_orient)
        self.rotation_form.addRow("Symbol rotation", self.rotation)

        self.notes = PropertyText()
        self.notes.setPlaceholderText("Optional component notes")
        self.notes.setFixedHeight(68)
        self.notes_section = PropertyDisclosure("Notes")
        self.notes_section.form.addRow(self.notes)
        schematic_layout.addWidget(self.notes_section)
        layout.addStretch()
        self.text_editors = {
            **dict.fromkeys(self.beam_fields.values(), self.commit_beam),
            self.label: self.commit_label,
            self.notes: self.commit_notes,
            **dict.fromkeys(self.optic_purchase.editors, self.commit_optic_purchase),
            **dict.fromkeys(self.mount_purchase.editors, self.commit_mount_purchase),
        }
        for editor, submit in self.text_editors.items():
            editor.editingFinished.connect(submit)
        self.symbol.currentIndexChanged.connect(self.commit_symbol)
        self.auto_orient.toggled.connect(self.commit_auto_orient)
        self.rotation.valueChanged.connect(self.commit_rotation)
        self.model.activated.connect(self.commit_cad)
        self.mount.activated.connect(self.commit_cad)

    def set_part(self, part):
        previous = self.part
        self.part = part
        if part is None:
            return
        same_component = previous is not None and previous.id == part.id
        with (
            QSignalBlocker(self), QSignalBlocker(self.symbol),
            QSignalBlocker(self.auto_orient), QSignalBlocker(self.rotation),
        ):
            if not same_component or self.label.text() != part.label:
                self.label.setText(part.label)
            self.auto_orient.setChecked(part.auto_orient)
            self.rotation.setDisabled(part.auto_orient)
            self.rotation_form.setRowVisible(self.rotation, not part.auto_orient)
            self.rotation.setValue(part.schematic_angle_deg)
            self.show_beam_parameters(part)
            self.optic_purchase.set_part(part.optic_purchase)
            self.mount_purchase.set_part(part.mount_purchase)
            if not same_component or self.notes.toPlainText() != part.notes:
                self.notes.setPlainText(part.notes)
            self.notes_section.set_summary(shorten(part.notes, width=28, placeholder="…"), part.notes)
            if not same_component:
                for section in (self.optic_cad, self.mount_section, self.notes_section):
                    section.toggle.setChecked(False)
            self.refresh_models()

    def finish_focused_edit(self):
        if self.part is None:
            return
        focus = self.focusWidget()
        submit = self.text_editors.get(focus)
        if submit is not None:
            submit()
        elif focus is not None and (focus is self.rotation or self.rotation.isAncestorOf(focus)):
            self.rotation.interpretText()

    def commit_changes(self, **changes):
        if self.part is not None and not self.signalsBlocked():
            self.applied.emit(replace(self.part, **changes))

    def show_beam_parameters(self, part):
        kind = component_symbol(part)
        self.beam_keys = {"source": ("nm", "diameter", "waist_mm"),
                          "beam_entry": ("nm", "diameter", "waist_mm"),
                          "lens": ("f", "aperture")}.get(kind, ())
        params = part.beam_parameters or {}
        if kind in ("source","beam_entry"):
            self.beam_keys += ("diameter_s","waist_s")
        if kind in ("concave_mirror","convex_mirror"):
            self.beam_keys = ("radius","aperture")
        if kind == "parabolic_mirror":
            self.beam_keys = ("rfl","oaa","aperture")
        if kind == "cylindrical_lens":
            self.beam_keys = ("f","aperture")
            self.cylinder_axis.setCurrentIndex(int(params.get("cylinder_axis")==1))
        self.beam_form.setRowVisible(self.lens_path,kind=="lens")
        self.lens_path.setCurrentIndex(int(params.get("shared_focus")==1))
        self.beam_form.setRowVisible(self.cylinder_axis,kind=="cylindrical_lens")
        medium = kind in ("crystal","nonlinear_crystal","cuvette")
        mode = params.get("process",0)
        two = mode in (2,3)
        manual = params.get("manual",0)
        for combo, visible, index in ((self.process,medium,mode),
                                      (self.reference,medium and two and not manual,params.get("reference",0)),
                                      (self.manual,medium and bool(mode) and mode!=5,manual)):
            self.beam_form.setRowVisible(combo,visible)
            combo.setCurrentIndex(int(index) if index in range(combo.count()) else 0)
        if medium:
            self.beam_keys = ("thickness","n_a")
            if mode:
                self.beam_keys += ("depth","n_out")
                if two or mode == 5:
                    self.beam_keys += ("n_b",)
                if mode == 4:
                    self.beam_keys += ("generated_nm",)
                if manual:
                    self.beam_keys += ("gen_diameter","gen_curvature")
        self.beam_card.setVisible(bool(self.beam_keys))
        self.beam_title.setText("Thin Lens" if kind == "lens" else "Gaussian Beam")
        params = part.beam_parameters or {}
        for key, editor in self.beam_fields.items():
            self.beam_form.setRowVisible(editor, key in self.beam_keys)
            editor.setText(str(params.get(key, "")))
        hint = ("Positive f focuses, negative f diverges." if kind == "lens" else
                "Waist z is relative to the output. Use 0 for a plane wavefront.")
        if kind == "lens" and params.get("shared_focus"):
            hint = ("Enter f and Clear Ø. Place this unconnected lens across two beams "
                    "drawn directly to one crystal. Draw their axes through the aperture.")
        if kind in ("source","beam_entry"):
            hint = "T is in the table plane. S defaults to T. Positive z is downstream of the output."
        if kind in ("concave_mirror","convex_mirror"):
            self.beam_title.setText("Spherical Mirror")
            hint = "Enter |R|. Mirror type sets the sign. Incidence follows the drawn beam directions."
        if kind == "parabolic_mirror":
            self.beam_title.setText("Parabolic Mirror")
            hint = "Use reflected focal length at the design angle. The beam turns by 180° minus the off-axis angle."
        if kind == "cylindrical_lens":
            self.beam_title.setText("Cylindrical Lens")
            hint = "Signed focal length applies to the selected axis only."
        if medium:
            self.beam_title.setText("Optical Medium")
            hint = "Planar medium. Depth is measured from the entrance."
            if mode:
                hint += " Blank output beam wavelength selects conversion. Match an input to transmit it."
                if two:
                    hint += " A = shorter wavelength, B = longer."
                if mode == 5:
                    hint = ("Equal wavelengths. B defaults to n A. Set depth and output index. "
                            "Leave the output blank for λ/2. A/B sorted by upstream label. "
                            "Small-angle Gaussian overlap at the generation plane.")
                elif not manual:
                    hint += " Approximate inheritance."
        self.beam_hint.setText("Conflicting legacy values. Confirm parameters." if params.get("conflict") else hint)

    def commit_beam(self):
        if not self.part or not self.beam_keys:
            return
        params = dict(self.part.beam_parameters or {})
        if component_symbol(self.part) == "lens":
            if self.lens_path.currentIndex():
                params["shared_focus"] = 1
            else:
                params.pop("shared_focus", None)
        if component_symbol(self.part) == "cylindrical_lens":
            params["cylinder_axis"] = self.cylinder_axis.currentIndex()
        if component_symbol(self.part) in ("crystal","nonlinear_crystal","cuvette"):
            mode = self.process.currentIndex()
            params.update(process=mode, manual=0 if mode==5 else self.manual.currentIndex(),
                          reference=self.reference.currentIndex() if mode in (2,3) else 0)
        for key in self.beam_keys:
            raw = self.beam_fields[key].text().strip()
            if not raw:
                params.pop(key, None)
                continue
            try:
                value = float(raw)
                if not abs(value) <= 1e9 or (key == "f" and abs(value)<1e-6) or (
                        key not in ("waist_mm","waist_s","f","gen_curvature","depth","oaa") and value<1e-9):
                    raise ValueError
            except ValueError:
                self.failed.emit(f"Invalid {self.beam_form.labelForField(self.beam_fields[key]).text()}.")
                self.show_beam_parameters(self.part)
                return
            params[key] = value
        params.pop("conflict", None)
        if params != (self.part.beam_parameters or {}):
            self.commit_changes(beam_parameters=params)

    def commit_label(self):
        self.commit_changes(label=self.label.text().strip())

    def commit_notes(self):
        self.commit_changes(notes=self.notes.toPlainText().strip())

    def commit_auto_orient(self, enabled):
        self.commit_changes(auto_orient=enabled)

    def commit_rotation(self, angle):
        if self.part is not None and not self.part.auto_orient:
            self.commit_changes(schematic_angle_deg=angle)

    def refresh_symbol_icons(self):
        overrides = self.catalog.category_icons()
        for index in range(self.symbol.count()):
            value = self.symbol.itemData(index)
            type_id = value.base_type if isinstance(value, DlcComponentType) else TYPES_BY_SYMBOL.get(value)
            if type_id is not None:
                self.symbol.setItemIcon(index, category_icon(type_id, overrides))

    def shown_symbol(self):
        selected = self.symbol.currentData()
        if isinstance(selected, DlcComponentType):
            return selected.symbol
        return component_symbol(self.part) if selected in (None, "auto") else selected

    def commit_symbol(self):
        if self.part is None:
            return
        selected = self.symbol.currentData()
        kind = selected if isinstance(selected, DlcComponentType) else None
        shown = self.shown_symbol()
        choice = self.type_models.get(selected)
        if choice is None:
            self.refresh_models()
            return
        changes = {"symbol": shown if kind is not None else selected, "component_kind": kind}
        current = self.catalog.model_record(self.part)
        if (kind != self.part.component_kind or current is None or not current["pack_id"] or not current["digest"]
                or not optic_type_matches_symbol(current["type_id"], shown)):
            changes.update(choice.snapshot())
        if self.mount_type != MOUNT_TYPES_BY_SYMBOL.get(shown):
            changes.update(mount=None, mount_purchase=None)
        self.commit_changes(**changes)

    def refresh_component_types(self, part):
        self.symbol.clear()
        self.type_models.clear()
        defaults = tuple(model for model in self.dlc_models if model.component_kind is None)
        saved = part.component_kind
        standard = {}
        for symbol, (name, _) in SYMBOLS.items():
            model = preferred_dlc_model(defaults, symbol) if symbol in TYPES_BY_SYMBOL else None
            if model is not None or (saved is None and symbol == part.symbol):
                standard[symbol] = name
                self.type_models[symbol] = model

        custom = {}
        for model in self.dlc_models:
            kind = model.component_kind
            if kind is not None and kind.symbol is not None:
                custom.setdefault(kind, model)
        if saved is not None and not any((kind.pack_id, kind.type_id) == (saved.pack_id, saved.type_id) for kind in custom):
            custom[saved] = None
        names = Counter(identity(name) for name in (*standard.values(), *(kind.name for kind in custom)))
        packages = {(model.pack_id, identity(model.pack_name)) for model in custom.values() if model is not None}
        package_names = Counter(name for _, name in packages)

        selected = -1
        for symbol, name in standard.items():
            if saved is None and symbol == part.symbol:
                selected = self.symbol.count()
            self.symbol.addItem(name, symbol)
        for kind, model in sorted(custom.items(), key=lambda entry: identity(entry[0].name)):
            if saved is not None and (kind.pack_id, kind.type_id) == (saved.pack_id, saved.type_id):
                selected = self.symbol.count()
            name = kind.name
            if names[identity(name)] > 1:
                package = model.pack_name if model is not None else kind.pack_id
                if package_names[identity(package)] > 1:
                    package = f"{package} · {kind.pack_id}"
                name = f"{name} ({package})"
            self.type_models[kind] = model
            self.symbol.addItem(name, kind)
        self.symbol.setCurrentIndex(selected)
        self.refresh_symbol_icons()

    def refresh_models(self):
        if self.part is None:
            return
        part = self.part
        symbol = component_symbol(part)
        mount_type = MOUNT_TYPES_BY_SYMBOL.get(symbol)
        self.mount_type = mount_type
        records = self.catalog.model_records_for_parts((part, part.mount) if part.mount else (part,))
        optic_record = records.get(model_key(part))
        mount_record = records.get(model_key(part.mount)) if part.mount else None
        self.dlc_models = tuple(sorted(self.catalog.drawing_models(),
                                       key=lambda model: identity(model.label)))
        with QSignalBlocker(self.symbol), QSignalBlocker(self.model), QSignalBlocker(self.mount):
            self.refresh_component_types(part)

            self.model.clear()
            model_index = -1
            for model in self.dlc_models:
                if optic_type_matches_symbol(model.type_id, symbol):
                    if optic_record is not None and model.model_id == optic_record["model_id"]:
                        model_index = self.model.count()
                    self.model.addItem(model.label, model)
            if model_index < 0 and has_model(part):
                model_index = self.model.count()
                self.model.addItem(part.model_label, None)
            self.model.setCurrentIndex(model_index)
            self.saved_model_index = model_index

            self.mount.clear()
            self.mount.addItem("No mount", None)
            mount_index = -1 if part.mount is not None else 0
            for model in self.dlc_models:
                if model.type_id == mount_type:
                    if mount_record is not None and model.model_id == mount_record["model_id"]:
                        mount_index = self.mount.count()
                    self.mount.addItem(model.label, MountModel("", "", model.model_revision, model.spec_label))
            if mount_index < 0:
                mount_index = self.mount.count()
                self.mount.addItem(part.mount.label, part.mount)
            self.mount.setCurrentIndex(mount_index)
            self.saved_mount_index = mount_index

        self.optic_title.setText("Optic" if TYPES_BY_SYMBOL[symbol].startswith("optics.") else "Part")
        self.mount_card.setVisible(mount_type is not None)
        self.refresh_cad_status()

    def part_with_model(self):
        part = self.part
        selected = self.model.currentData()
        if selected is not None and self.model.currentIndex() != self.saved_model_index:
            return replace(part, **selected.snapshot())
        return part

    def mount_with_model(self):
        if self.mount_type is None:
            return None
        return self.part.mount if self.mount.currentIndex() == self.saved_mount_index else self.mount.currentData()

    def commit_optic_purchase(self):
        purchase = self.optic_purchase.value()
        self.commit_changes(optic_purchase=purchase if purchase != PurchasePart() else None)

    def commit_mount_purchase(self):
        if self.mount_type is not None:
            purchase = self.mount_purchase.value()
            self.commit_changes(mount_purchase=purchase if purchase != PurchasePart() else None)

    def fit_summary(self, optic, mount, records):
        mount_record = records.get(model_key(mount))
        if mount_record is None and mount.model_revision is not None:
            return None, cad_status(mount, mount_record)
        if not has_model(optic):
            return None, "Select optic CAD to check the fit."
        return assembly_fit(self.shown_symbol(), records.get(model_key(optic)), mount_record)

    def edited_model(self):
        part = self.part_with_model()
        symbol = part.symbol if part is self.part else self.shown_symbol()
        mount = self.mount_with_model()
        return replace(part, symbol=symbol, mount=mount)

    def refresh_cad_status(self):
        if self.part is None:
            return
        part = self.edited_model()
        mount = part.mount
        symbol = self.shown_symbol()
        records = self.catalog.model_records_for_parts((part, mount) if mount is not None else (part,))
        record = records.get(model_key(part))
        wrong_type = record is not None and not catalog_model_matches_symbol(
            replace(part, symbol="auto"), symbol, record["type_id"],
        )
        if wrong_type:
            self.cad.setText(f"Check the saved model type for {SYMBOLS[symbol][0]}.")
            summary = "Check model type"
        else:
            self.cad.setText(cad_status(part, record))
            if not has_model(part):
                summary = "No model"
            elif record is None and part.model_revision is not None:
                summary = "DLC model unavailable"
            else:
                summary = self.model.currentText() if record is not None and record["source_name"] else "CAD unavailable"
        self.optic_cad.set_summary(summary, f"{self.model.currentText()}\n{self.cad.text()}" if has_model(part) else self.cad.text())
        self.optic_cad.form.setRowVisible(self.cad, has_model(part))
        self.mount_section.form.setRowVisible(self.mount_fit, mount is not None)
        mount_summary = "Add mount"
        if part.mount_purchase is not None:
            mount_summary = part.mount_purchase.number or part.mount_purchase.label
        elif mount is not None:
            mount_summary = mount.label
        fit_message = ""
        if mount is not None:
            compatible, fit_message = self.fit_summary(part, mount, records)
            self.mount_fit.setText(fit_message)
            if mount.model_revision is not None and records.get(model_key(mount)) is None:
                mount_summary = "DLC model unavailable"
            elif compatible is False:
                mount_summary = "Check fit"
        self.mount_section.set_summary(mount_summary, fit_message)

    def commit_cad(self):
        if self.part is None or self.signalsBlocked():
            return
        self.refresh_cad_status()
        part = self.edited_model()
        mount = part.mount
        model_changed = model_key(part) != model_key(self.part)
        if model_changed or (mount is not None and mount != self.part.mount):
            records = self.catalog.model_records_for_parts((part, mount) if mount is not None else (part,))
            record = records.get(model_key(part))
            symbol = self.shown_symbol()
            if (model_changed and (record is None or not record["pack_id"] or not record["digest"]
                                   or not optic_type_matches_symbol(record["type_id"], symbol))):
                self.failed.emit(f"Choose a DLC model for {SYMBOLS[symbol][0]}.")
                self.refresh_models()
                return
            if mount is not None:
                mount_record = records.get(model_key(mount))
                if mount != self.part.mount and (mount_record is None or not mount_record["pack_id"] or not mount_record["digest"]):
                    self.failed.emit("Choose a mount with a CAD model from an enabled DLC.")
                    self.refresh_models()
                    return
                compatible, message = self.fit_summary(part, mount, records)
                if (compatible is False and model_changed and mount == self.part.mount
                        and mount.model_revision and mount.model_revision.pack_id == BUILTIN_PACK_ID
                        and not self.part.mount_purchase):
                    replacement = preferred_builtin_mount(self.catalog, part)
                    if replacement is not None:
                        self.applied.emit(replace(part, mount=replacement))
                        return
                if compatible is False:
                    self.failed.emit(message)
                    self.refresh_models()
                    return
        self.applied.emit(part)


class BeamFields(QWidget):
    applied = Signal(object)
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.original = None
        self.parts = ()
        form = field_form(self)
        self.source = selector()
        self.target = selector()
        form.addRow("From", self.source)
        form.addRow("To", self.target)
        self.exit_port = selector()
        for key, caption in BEAM_EXIT_PORTS.items():
            self.exit_port.addItem(caption, key)
        self.exit_port.setToolTip("Auto infers straight and 90° splitter exits in Beam Simulation. Set the exit explicitly for port alignment.")
        self.source.currentIndexChanged.connect(lambda: self.exit_port.setCurrentIndex(0))
        form.addRow("Source Exit", self.exit_port)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Optional beam name")
        form.addRow("Name", self.name)
        self.wavelength = QLineEdit()
        self.wavelength.setPlaceholderText("e.g. 532 nm or 3.4 µm")
        form.addRow("Wavelength", self.wavelength)
        self.apply = QPushButton("Apply Beam")
        self.apply.setObjectName("primary")
        self.apply.clicked.connect(self.apply_edits)
        self.name.returnPressed.connect(self.apply_edits)
        self.wavelength.returnPressed.connect(self.apply_edits)

    def set_beam(self, beam, parts, *, reset=False):
        new_parts = tuple((part.id, part.caption) for part in parts)
        if not reset and self.original is beam and self.parts == new_parts:
            return
        self.original, self.parts = beam, new_parts
        for picker, selected in ((self.source, beam.source), (self.target, beam.target)):
            picker.clear()
            for key, caption in self.parts:
                picker.addItem(caption, key)
            picker.setCurrentIndex(picker.findData(selected))
        self.name.setText(beam.name)
        self.wavelength.setText(f"{beam.wavelength_nm:g} nm" if beam.wavelength_nm is not None else "")
        self.exit_port.setCurrentIndex(self.exit_port.findData(beam.exit_port))

    def apply_edits(self):
        try:
            wavelength = parse_wavelength(self.wavelength.text())
        except ValueError as error:
            self.failed.emit(str(error))
            self.wavelength.setFocus()
            return
        self.applied.emit(replace(self.original, source=self.source.currentData(), target=self.target.currentData(),
                                  name=self.name.text().strip(), wavelength_nm=wavelength,
                                  exit_port=self.exit_port.currentData()))


class SchematicInspector(QWidget):
    def __init__(self, catalog):
        super().__init__()
        panel = QVBoxLayout(self)
        panel.setContentsMargins(8, 0, 0, 0)
        panel.addWidget(heading("Properties"))
        self.title = detail_text()
        self.title.setProperty("role", "secondary")
        panel.addWidget(self.title)

        self.stack = QStackedWidget()
        self.blank = QWidget()
        self.component = ComponentFields(catalog)
        self.beam = BeamFields()
        self.component.failed.connect(self.set_error)
        self.beam.failed.connect(self.set_error)
        self.stack.addWidget(self.blank)
        self.stack.addWidget(self.scroll_page(self.component))
        self.stack.addWidget(self.scroll_page(self.beam))
        panel.addWidget(self.stack, 1)
        self.error = detail_text()
        self.error.setStyleSheet("color: #9e2531")
        panel.addWidget(self.error)
        panel.addWidget(self.beam.apply)
        self.beam.apply.hide()
        self.set_error("")

    def scroll_page(self, widget):
        scroll = QScrollArea(self)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(widget)
        return scroll

    def set_error(self, message):
        self.error.setText(message)
        self.error.setVisible(bool(message))

    def show_selection(self, part, beam, parts, selection_count):
        self.beam.apply.setVisible(beam is not None)
        self.title.setVisible(part is None)
        if part is None:
            self.component.set_part(None)
        if part is not None:
            if self.stack.currentIndex() != 1 or self.component.part is not part:
                original = self.component.part
                if self.stack.currentIndex() != 1 or original is None or original.id != part.id:
                    self.stack.widget(1).verticalScrollBar().setValue(0)
                self.set_error("")
                self.component.set_part(part)
            self.stack.setCurrentIndex(1)
        elif beam is not None:
            switched = self.stack.currentIndex() != 2
            if switched or self.beam.original is not beam:
                self.set_error("")
            self.beam.set_beam(beam, parts, reset=switched)
            self.title.setText(beam.label or "Beam")
            self.stack.setCurrentIndex(2)
        else:
            self.set_error("")
            self.title.setText(f"{selection_count} items selected" if selection_count else "Select a component or beam")
            self.stack.setCurrentIndex(0)
