"""Optional optical parameter editor for the schematic inspector."""
from PySide6.QtWidgets import QComboBox, QLineEdit, QPushButton, QWidget, QVBoxLayout
from schematic_properties import property_card, property_form, property_title, selector, detail_text
from schematic_symbols import component_symbol
from .dispersion import KEYS, optical_value
from .dispersion_ui import DispersionDialog
from .beam_spectrum import OPA, OPA_INPUTS, OPA_OUTPUTS, opa_ports, FILTERS, SPECTRA, WLG, band_from, passband


class BeamFields(QWidget):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.failed = host.failed
        self.commit_changes = host.commit_changes
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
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
        self.filter_mode = QComboBox()
        self.filter_mode.addItems(FILTERS)
        self.beam_form.addRow("Filter",self.filter_mode)
        self.filter_mode.activated.connect(self.commit_beam)
        self.spectrum = QComboBox()
        self.spectrum.addItems(SPECTRA)
        self.beam_form.addRow("Spectrum",self.spectrum)
        self.spectrum.activated.connect(self.commit_beam)
        self.process = QComboBox()
        self.process.addItems(["Linear", "SHG", "SFG", "DFG", "Custom", "Crossed SHG", "WLG · White Light", "OPA / NOPA"])
        self.reference = QComboBox()
        self.reference.addItems(["Input A", "Input B"])
        self.manual = QComboBox()
        self.manual.addItems(["Inherit Ø and R", "Manual Ø and R"])
        for label, combo in (("Process", self.process), ("Reference", self.reference),
                             ("Generation", self.manual)):
            self.beam_form.addRow(label, combo)
            combo.activated.connect(self.commit_beam)
        self.ports = {}
        for role,title in (OPA_INPUTS | OPA_OUTPUTS).items():
            combo = selector()
            combo.setMinimumContentsLength(10)
            self.beam_form.addRow(title,combo)
            self.ports[role] = combo
            combo.activated.connect(self.commit_beam)
        for key, label, hint in (
            ("n_idler","n · Idler","At idler wavelength"),
            ("idler_diameter","Idler Ø (mm)","Optional 1/e² at generation"),
            ("idler_r","Idler R (mm)","Signed, blank = flat"),
            ("cut_on", "Lower cutoff (nm)", "Pass at and above"),
            ("cut_off", "Upper cutoff (nm)", "Pass at and below"),
            ("min_nm", "Minimum (nm)", "Lower spectral limit"),
            ("max_nm", "Maximum (nm)", "Upper spectral limit"),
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
            editor.setProperty("default_hint",hint)
            editor.setPlaceholderText(hint)
            editor.setToolTip(hint)
            self.beam_form.addRow(label, editor)
            self.beam_fields[key] = editor
        self.dispersion_button = QPushButton("Dispersion…")
        self.dispersion_button.clicked.connect(self.edit_dispersion)
        beam_layout.addWidget(self.dispersion_button)
        self.beam_hint = detail_text()
        beam_layout.addWidget(self.beam_hint)
        layout.addWidget(self.beam_card)
        self.beam_card.hide()

        for editor in self.beam_fields.values():
            editor.editingFinished.connect(self.commit_beam)

    @property
    def project(self):
        return self.host.project

    @property
    def part(self):
        return self.host.part

    def edit_dispersion(self):
        labels = {k:self.beam_form.labelForField(self.beam_fields[k]).text()
                  for k in self.beam_keys if k in KEYS}
        dialog = DispersionDialog(self.part,labels,self)
        if dialog.exec() and dialog.models!=self.part.dispersion:
            self.commit_changes(dispersion=dialog.models)

    def show_opa_ports(self,part):
        project = self.project
        beams = list(project.beams.values()) if project else []
        inputs = [e for e in beams if e.target==part.id]
        outputs = [e for e in beams if e.source==part.id]
        for role,combo in self.ports.items():
            incoming = role in OPA_INPUTS
            combo.clear()
            combo.addItem("Select beam…",None)
            for edge in inputs if incoming else outputs:
                neighbor = project.components[edge.source if incoming else edge.target]
                text = neighbor.display_label
                if edge.name:
                    text += " · "+edge.name
                combo.addItem(text+" · "+edge.id[:6],edge.id)
            bound = (part.opa_ports or {}).get(role)
            if bound and combo.findData(bound)<0:
                combo.addItem("Missing · "+bound[:6],bound)
            combo.setCurrentIndex(max(0,combo.findData(bound)))
        try:
            opa_ports(part,inputs,outputs)
        except ValueError as exc:
            return str(exc)
        return ("Signal inherits the seed. Set Idler Ø and n for its spot. "
                "Leave output wavelengths blank. Candidate wavelengths only, no gain or phase matching.")

    def show_beam_parameters(self, part):
        kind = component_symbol(part)
        self.beam_keys = {"source": ("nm", "diameter", "waist_mm"),
                          "beam_entry": ("nm", "diameter", "waist_mm"),
                          "lens": ("f", "aperture")}.get(kind, ())
        params = part.beam_parameters or {}
        self.beam_form.setRowVisible(self.filter_mode,kind=="filter")
        if kind=="filter":
            mode = params.get("filter_mode",0)
            self.filter_mode.setCurrentIndex(mode if mode in range(4) else 0)
            self.beam_keys = ((),("cut_on",),("cut_off",),("cut_on","cut_off"))[self.filter_mode.currentIndex()]
        source = kind in ("source","beam_entry")
        spectrum = int(params.get("spectrum",0)) if source else 0
        self.beam_form.setRowVisible(self.spectrum,source)
        self.spectrum.setCurrentIndex(spectrum if spectrum in range(3) else 0)
        self.beam_form.labelForField(self.beam_fields["nm"]).setText("Reference (nm)" if spectrum else "Wavelength (nm)")
        if source:
            if spectrum:
                self.beam_keys += ("min_nm","max_nm")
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
        wlg = medium and mode==WLG
        opa = medium and mode==OPA
        self.process.model().item(OPA).setEnabled(kind!="cuvette")
        for key,title in (("n_a","Pump"),("n_b","Seed"),("n_out","Signal")):
            usual = {"n_a":"A","n_b":"B","n_out":"output"}[key]
            self.beam_form.labelForField(self.beam_fields[key]).setText("n · "+(title if opa else usual))
        for combo in self.ports.values():
            self.beam_form.setRowVisible(combo,opa)
        if opa:
            opa_hint = self.show_opa_ports(part)
        self.process.model().item(WLG).setEnabled(kind!="cuvette")
        self.beam_form.labelForField(self.beam_fields["generated_nm"]).setText("Reference (nm)" if wlg else "Output (nm)")
        self.beam_form.labelForField(self.beam_fields["gen_diameter"]).setText("Waist Ø (mm)" if wlg else "Generated Ø (mm)")
        two = mode in (2,3)
        manual = params.get("manual",0)
        for combo, visible, index in ((self.process,medium,mode),
                                      (self.reference,medium and two and not manual,params.get("reference",0)),
                                      (self.manual,medium and bool(mode) and mode not in (5,WLG,OPA),manual)):
            self.beam_form.setRowVisible(combo,visible)
            combo.setCurrentIndex(int(index) if index in range(combo.count()) else 0)
        if medium:
            self.beam_keys = ("thickness","n_a")
            if mode:
                self.beam_keys += ("depth","n_out")
                if two or mode in (5,OPA):
                    self.beam_keys += ("n_b",)
                if mode == 4:
                    self.beam_keys += ("generated_nm",)
                if opa:
                    self.beam_keys += ("n_idler","idler_diameter","idler_r")
                elif wlg:
                    self.beam_keys += ("min_nm","max_nm","generated_nm","gen_diameter")
                elif manual:
                    self.beam_keys += ("gen_diameter","gen_curvature")
        self.beam_card.setVisible(bool(self.beam_keys) or kind=="filter")
        self.beam_title.setText("Thin Lens" if kind == "lens" else "Gaussian Beam")
        params = part.beam_parameters or {}
        models = part.dispersion or {}
        active = [k for k in self.beam_keys if k in models]
        self.dispersion_button.setVisible(any(k in KEYS for k in self.beam_keys))
        self.dispersion_button.setText("Dispersion · "+", ".join(active)+"…" if active else "Dispersion…")
        for key, editor in self.beam_fields.items():
            fixed = key not in models or (key=="f" and models[key]["mode"]!="table")
            editor.setEnabled(fixed)
            self.beam_form.setRowVisible(editor, key in self.beam_keys)
            editor.setPlaceholderText(editor.property("default_hint") if fixed else "From dispersion model")
            editor.setText(str(params.get(key, "")) if fixed else "")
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
        if kind=="filter":
            self.beam_title.setText("Spectral Filter")
            hint = "Ideal transmission including cutoffs. Leave outgoing wavelength blank."
            try:
                passband(params,None)
            except ValueError as exc:
                hint = str(exc)
        if opa:
            hint = opa_hint
        if wlg or spectrum:
            from math import pi
            hint = ("Equivalent waist at generation depth. " if wlg else "Reference wavelength only. ")
            try:
                band = band_from(params,wlg=wlg)
                size = params.get("gen_diameter" if wlg else "diameter")
                n = optical_value(part,"n_out",band.ref) if wlg else 1
                if size and n:
                    theta = 2*band.ref*1e-3/(pi*n*size)
                    hint += f"Gaussian half-angle {theta:.3g} mrad " + ("in medium. " if wlg else "in air (T). ")
                hint += "Leave outgoing wavelengths blank to inherit the band."
            except ValueError as exc:
                hint += str(exc)
        self.beam_hint.setText("Conflicting legacy values. Confirm parameters." if params.get("conflict") else hint)

    def commit_beam(self):
        if not self.part or (not self.beam_keys and component_symbol(self.part)!="filter"):
            return
        params = dict(self.part.beam_parameters or {})
        if component_symbol(self.part)=="filter":
            params["filter_mode"] = self.filter_mode.currentIndex()
        if component_symbol(self.part) in ("source","beam_entry"):
            if self.spectrum.currentIndex():
                params["spectrum"] = self.spectrum.currentIndex()
            else:
                params.pop("spectrum",None)
        if component_symbol(self.part) == "lens":
            if self.lens_path.currentIndex():
                params["shared_focus"] = 1
            else:
                params.pop("shared_focus", None)
        if component_symbol(self.part) == "cylindrical_lens":
            params["cylinder_axis"] = self.cylinder_axis.currentIndex()
        if component_symbol(self.part) in ("crystal","nonlinear_crystal","cuvette"):
            mode = self.process.currentIndex()
            params.update(process=mode, manual=0 if mode in (5,WLG,OPA) else self.manual.currentIndex(),
                          reference=self.reference.currentIndex() if mode in (2,3) else 0)
        for key in self.beam_keys:
            if not self.beam_fields[key].isEnabled():
                continue
            raw = self.beam_fields[key].text().strip()
            if not raw:
                params.pop(key, None)
                continue
            try:
                value = float(raw)
                if not abs(value) <= 1e9 or (key == "f" and abs(value)<1e-6) or (
                        key not in ("waist_mm","waist_s","f","gen_curvature","idler_r","depth","oaa") and value<1e-9):
                    raise ValueError
            except ValueError:
                self.failed.emit(f"Invalid {self.beam_form.labelForField(self.beam_fields[key]).text()}.")
                self.show_beam_parameters(self.part)
                return
            params[key] = value
        params.pop("conflict", None)
        ports = self.part.opa_ports
        if params.get("process")==OPA and (self.part.beam_parameters or {}).get("process")==OPA:
            ports = {role:c.currentData() for role,c in self.ports.items() if c.currentData()} or None
        if params != (self.part.beam_parameters or {}) or ports!=self.part.opa_ports:
            self.commit_changes(beam_parameters=params,opa_ports=ports)
