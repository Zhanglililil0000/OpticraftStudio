"""Read-only automatic branch profiles and edge-bound Maintenance probes."""
from math import isclose
from uuid import uuid4
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QLabel, QLineEdit, QTextBrowser, QVBoxLayout, QTableWidget, QTableWidgetItem, QAbstractItemView)
from .beam_profile import BeamProfile
from .network import propagate, saved_probes
from .gaussian_beam import diameter, locate, number, reading
from schematic_symbols import component_symbol
from .dispersion import optical_value
from .wavelength_ui import WavelengthPicker
from .beam_spectrum import spectral_edges

MAX_SAMPLES = 7
INK = ("#d05717","#128167","#ac3672","#4966ba","#827112","#956441")


def sample_points(band, current, probes):
    values = [current,band.low,band.ref,band.high]
    for probe in probes:
        if probe.get("origin")==band.origin:
            seed = probe.get("seed_nm",probe.get("nm"))
            if isinstance(seed,(int,float)) and seed>band.pump:
                values.append(band.paired(seed))
    return list(dict.fromkeys(n for n in values if isinstance(n,(int,float)) and band.contains(n)))[:MAX_SAMPLES]


def reset_routes(dialog,origin,nm,key):
    overlay = dialog.view.envelope
    original = dialog.routes[dialog.route.currentIndex()].spans
    overlay.choose(origin,nm)
    dialog.routes = overlay.routes
    with QSignalBlocker(dialog.route):
        dialog.route.clear()
        dialog.route.addItems([r.name for r in dialog.routes])
        if dialog.routes:
            keys = {s.key for s in original}
            def score(i):
                other = {s.key for s in dialog.routes[i].spans}
                return key in other,len(keys & other)
            dialog.route.setCurrentIndex(max(range(len(dialog.routes)),key=score))



def info():
    label = QLabel()
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    label.setStyleSheet("background:#eef5fa;color:#174565;padding:10px")
    return label


def missing_sample(issues):
    return next((v for v in issues if "dispersion range" in v),next(iter(issues),"Path unavailable"))


def measured_plane(s,x):
    axes = (s.q,s.sagittal)
    def pair(func):
        return " / ".join(f"{func(q+x):.5g}" for q in axes)
    return [f"{s.nm:.7g}",f"{s.n:.6g}",pair(lambda q:1000*diameter(q,s.nm/s.n)),
            pair(lambda q:-q.real),pair(lambda q:q.imag),pair(lambda q:1000*(1/q).real)]


class ProfileDialog(QDialog):
    def __init__(self, view, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Beam Profile")
        self.resize(710, 625)
        self.view = view
        self.routes = view.envelope.routes
        box = QVBoxLayout(self)
        self.route = QComboBox()
        self.route.addItems([r.name for r in self.routes])
        self.profile = BeamProfile()
        self.summary = info()
        self.lens = QComboBox()
        self.trial = QLineEdit()
        self.trial.setPlaceholderText("Optional preview only · edit Properties to apply")
        if self.routes:
            box.addWidget(self.route)
            self.wave = WavelengthPicker()
            self.wave.chosen.connect(self.choose)
            box.addWidget(self.wave)
            self.legend = QLabel()
            self.legend.setWordWrap(True)
            box.addWidget(self.legend)
            box.addWidget(self.profile, 1)
            box.addWidget(self.summary)
            self.form = QFormLayout()
            self.form.addRow("Thin lens", self.lens)
            self.form.addRow("Trial f (mm)", self.trial)
            box.addLayout(self.form)
            self.focus = info()
            self.focus.hide()
            box.addWidget(self.focus)
            self.route.currentIndexChanged.connect(self.select)
            self.lens.currentIndexChanged.connect(self.preview)
            self.trial.textChanged.connect(self.preview)
            self.profile.picked.connect(self.inspect)
            self.profile.selected.connect(self.inspect_probe)
            self.select()
        else:
            self.profile.hide()
        if self.routes or view.envelope.issues:

            self.errors = errors = QTextBrowser()
            errors.setVisible(bool(view.envelope.issues))
            errors.setPlainText("\n".join(view.envelope.issues))
            if self.routes:
                errors.setMaximumHeight(110)
            box.addWidget(errors)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        if self.routes:
            self.restore = buttons.addButton("Reference wavelengths",QDialogButtonBox.ActionRole)
            self.restore.clicked.connect(self.restore_reference)
            self.restore.setVisible(bool(view.envelope.samples))
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)

    def restore_reference(self):
        self.choose(None,None)

    def choose(self,origin,nm):
        reset_routes(self,origin,nm,self.current.spans[-1].key)
        self.restore.setVisible(bool(self.view.envelope.samples))
        self.errors.setPlainText("\n".join(self.view.envelope.issues))
        self.errors.setVisible(bool(self.view.envelope.issues))
        if self.routes:
            self.select()

    def select(self):
        self.current = self.routes[self.route.currentIndex()]
        span = next((s for s in reversed(self.current.spans) if s.band),None)
        self.points = sample_points(span.band,span.nm,saved_probes(self.view.project)) if span else []
        available = span.band if span else None
        last = self.current.spans[-1]
        target = self.view.project.beams[last.edge].target
        if last.band and component_symbol(self.view.project.components[target])=="filter":
            # An excluded reference stops at the filter. Offer the surviving range.
            bands = spectral_edges(self.view.project)
            available = next((bands[b.id] for b in self.view.project.beams.values()
                              if b.source==target and b.id in bands),available)
        self.wave.show_band(available,self.view.envelope.samples,self.points,current=span.nm if span else None)
        self.legend.setVisible(bool(span))
        with QSignalBlocker(self.lens), QSignalBlocker(self.trial):
            self.lens.clear()
            self.trial.clear()
            for span in self.current.spans:
                part = self.view.project.components[span.lens_id or self.view.project.beams[span.edge].source]
                if component_symbol(part) in ("lens", "cylindrical_lens") and span.visit==1:
                    f = optical_value(part,"f",span.nm)
                    self.lens.addItem(f"{part.display_label} · {f:.6g} mm at {span.nm:g} nm",part.id)
                    if span.band and (part.dispersion or {}).get("f"):
                        self.lens.setCurrentIndex(self.lens.count()-1)
        for field in (self.lens,self.trial):
            self.form.setRowVisible(field, bool(self.lens.count()))
        self.preview()

    def preview(self):
        current = self.current
        self.focus.hide()
        self.spans = current.spans
        baseline = ()
        if self.trial.text().strip() and self.lens.count():
            try:
                f = number(self.trial.text(), "trial focal length")
                if abs(f)<1e-6:
                    raise ValueError("Trial focal length cannot be zero.")
                routes, _ = propagate(self.view.project,self.view.envelope.lines,
                                      {self.lens.currentData():f},self.view.envelope.planes,self.view.envelope.samples)
                if len(routes)!=len(self.routes):
                    raise ValueError("Trial changed available paths. Check the lens settings.")
                baseline = current.spans
                self.spans = routes[self.route.currentIndex()].spans
            except ValueError as exc:
                self.profile.display(self.view.project, {}, ())
                self.summary.setText(str(exc))
                return
        cfg = dict(nm=current.nm,probes=saved_probes(self.view.project))
        if self.points:
            overlay = self.view.envelope
            band = self.wave.band
            comparisons = []
            groups = [self.spans]
            failures = []
            def caption(value):
                if band.pump:
                    return f"Seed {band.paired(value):.6g} → Idler {value:.6g} nm"
                return f"{value:g} nm"
            labels = [f"<b>Viewing {caption(self.points[0])}</b>"]
            keys = [s.key for s in self.spans]
            for color,nm in zip(INK,self.points[1:]):
                samples = {**overlay.samples,band.origin:band.paired(nm)}
                routes,warnings = propagate(self.view.project,overlay.lines,
                                     {self.lens.currentData():f} if baseline else None,overlay.planes,samples)
                other = next((r for r in routes if [s.key for s in r.spans][:len(keys)]==keys),None)
                if not other:
                    failures.append(f"{nm:g} nm · "+missing_sample(warnings))
                else:
                    groups.append(other.spans[:len(keys)])
                    comparisons.append((color,[s for s in other.spans[:len(keys)]
                                               if s.band and s.band.origin==band.origin]))
                    labels.append(f'<span style="color:{color}"><b>— {caption(nm)}</b></span>')
            cfg["comparisons"] = comparisons
            if band.role:
                labels.append("<br>Candidate only · no gain calculation")
            active = any(self.view.project.components[k].dispersion for s in self.spans
                         for k in (s.lens_id or self.view.project.beams[s.edge].source,))
            labels.append("Dispersion enabled" if active else "Fixed f and n")
            self.legend.setText(" &nbsp; ".join(labels))
            self.show_focus(groups,failures)
        self.profile.display(self.view.project,cfg,self.spans,baseline)
        self.inspect(len(self.spans)-1,self.spans[-1].length)

    def show_focus(self,groups,failures):
        key = self.lens.currentData()
        rows = {}
        for group in groups:
            for s in group:
                if s.visit!=1 or not key or (s.lens_id or self.view.project.beams[s.edge].source)!=key:
                    continue
                if s.band:
                    rows[s.nm] = f"{s.nm:g} nm   {(-s.q.real):+.4f} / {(-s.sagittal.real):+.4f}"
                break
        lines = []
        if rows:
            lines = ["Waist from selected lens · T / S (mm) · free propagation, + downstream",
                     "     ".join(rows[nm] for nm in sorted(rows))]
        lines.extend(dict.fromkeys(failures))
        self.focus.setText("\n".join(lines))
        self.focus.setVisible(bool(lines))

    def inspect_probe(self, index):
        span,x = locate(self.spans,saved_probes(self.view.project)[index])
        self.inspect(self.spans.index(span),x)

    def inspect(self,i,x):
        text = reading(self.spans[i],x,self.current.nm)
        if self.spans is not self.current.spans:
            text += f"\nSaved lens · Ø {self.current.spans[i].sizes(x)} µm"
        self.summary.setText(text)


class ProbeDialog(QDialog):
    def __init__(self, view, parent=None, picked=None):
        super().__init__(parent)
        self.setWindowTitle("Beam Probe")
        self.resize(600, 665)
        self.view = view
        self.saved = saved_probes(view.project)
        self.result_probes = self.saved.copy()
        self.routes = view.envelope.routes
        box = QVBoxLayout(self)
        self.route = QComboBox()
        self.route.addItems([r.name for r in self.routes])
        box.addWidget(self.route)
        self.wave = WavelengthPicker()
        self.wave.chosen.connect(self.choose)
        box.addWidget(self.wave)
        self.profile = BeamProfile()
        box.addWidget(self.profile,1)
        self.selector = QComboBox()
        self.selector.addItems([str(v.get("name","Probe")) for v in self.saved]+["+ New probe"])
        box.addWidget(self.selector)
        form = QFormLayout()
        box.addLayout(form)
        self.name = QLineEdit()
        self.name.setMaxLength(48)
        self.segment = QComboBox()
        self.anchor = QComboBox()
        self.anchor.addItems(["Distance from segment start","Follow segment end"])
        self.distance = QLineEdit()
        for title, field in (("Name",self.name),("Segment",self.segment),("Anchor",self.anchor),
                             ("Offset (mm)",self.distance)):
            form.addRow(title,field)
        self.summary = info()
        box.addWidget(self.summary)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.compare = buttons.addButton("Compare λ…",QDialogButtonBox.ActionRole)
        self.compare.clicked.connect(self.compare_samples)
        self.save = buttons.button(QDialogButtonBox.Save)
        self.delete = buttons.addButton("Remove",QDialogButtonBox.DestructiveRole)
        self.delete.clicked.connect(self.remove)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.selector.setCurrentIndex(len(self.saved) if picked else 0)
        self.select(self.selector.currentIndex())
        self.selector.currentIndexChanged.connect(self.select)
        self.route.currentIndexChanged.connect(self.switch)
        self.profile.picked.connect(self.place)
        self.profile.selected.connect(self.selector.setCurrentIndex)
        self.anchor.currentIndexChanged.connect(self.preview)
        self.segment.currentIndexChanged.connect(self.preview)
        self.name.textChanged.connect(self.preview)
        self.distance.textChanged.connect(self.preview)
        if picked:
            index,x = picked
            self.switch(view.envelope.spans[index].key if index>=0 else ("",0))
            self.anchor.setCurrentIndex(0)
            self.distance.setText(str(x))

    def choose(self,origin,nm):
        key = self.segment.currentData()
        reset_routes(self,origin,nm,key)
        self.switch(key)

    def select(self,index):
        entry = self.saved[index] if index<len(self.saved) else {}
        self.uid = entry.get("id") or uuid4().hex
        self.delete.setEnabled(bool(entry))
        self.name.setText(str(entry.get("name",f"Probe {index+1}")))
        self.anchor.setCurrentIndex(0 if entry.get("anchor")=="offset" else 1)
        self.distance.setText(str(entry.get("mm",0)))
        key = (entry["edge"],entry.get("visit",1)) if "edge" in entry else None
        band = spectral_edges(self.view.project).get(entry.get("edge"))
        if band and entry.get("origin")==band.origin and band.contains(entry.get("nm",0)):
            reset_routes(self,band.origin,band.paired(entry["nm"]),key)
        self.switch(key)
        if entry.get("nm") and (self.segment.currentIndex()<0 or
                                not isclose(self.spans[self.segment.currentIndex()].nm,entry["nm"])):
            self.save.setEnabled(False)
            self.result_probes = self.saved.copy()
            with QSignalBlocker(self.segment):
                self.segment.setCurrentIndex(-1)
            self.compare.setEnabled(False)
            self.wave.show_band(None,{})
            self.summary.setText(f"Saved {entry['nm']:g} nm unavailable. Check the band, filters and path.")

    def switch(self,edge=None):
        if isinstance(edge,tuple):
            with QSignalBlocker(self.route):
                self.route.setCurrentIndex(next((i for i,r in enumerate(self.routes)
                    if any(s.key==edge for s in r.spans)),0))
        route = self.routes[self.route.currentIndex()]
        self.spans,self.nm = route.spans,route.nm
        with QSignalBlocker(self.segment):
            self.segment.clear()
            for i,s in enumerate(self.spans):
                b = self.view.project.beams[s.edge]
                a,z = (self.view.project.components[k].display_label for k in (b.source,b.target))
                if s.lens_id:
                    label = self.view.project.components[s.lens_id].display_label
                    if s.visit == 6:
                        z = label
                    else:
                        a = label
                title = {6:f"{a} → {z}", 1:f"{a} → {z}", 2:f"{z} · entrance → generation",
                         3:f"{a} · generation → exit", 4:f"{z} · transmission",
                         5:f"{a} · internal return"}[s.visit]
                wave = f"λ {s.nm:g} nm" if s.band else f"{s.nm:g} nm"
                self.segment.addItem(f"{i+1}. {wave} · {s.length:.4f} mm · {title}",s.key)
            self.segment.setCurrentIndex(next((i for i,s in enumerate(self.spans) if s.key==edge),-1) if isinstance(edge,tuple) else 0)
        self.preview()

    def place(self,index,x):
        self.segment.setCurrentIndex(index)
        self.anchor.setCurrentIndex(0)
        self.distance.setText(str(min(round(x,6),self.spans[index].length)))

    def sample_rows(self):
        span = self.spans[self.segment.currentIndex()]
        offset = span.offset(self.result_probes[self.selector.currentIndex()])
        overlay = self.view.envelope
        band = span.band
        for nm in sorted(sample_points(band,span.nm,self.saved)):
            samples = {**overlay.samples,band.origin:band.paired(nm)}
            routes,issues = propagate(self.view.project,overlay.lines,planes=overlay.planes,samples=samples)
            other = next((s for r in routes for s in r.spans if s.key==span.key and isclose(s.nm,nm)),None)
            if other:
                yield measured_plane(other,offset)
            else:
                yield [f"{nm:g}",missing_sample(issues)]

    def compare_samples(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Beam Probe · "+self.name.text())
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(self.segment.currentText()))
        layout.addWidget(QLabel("T / S at the same section · positive waist distance is downstream"))
        rows = list(self.sample_rows())
        table = QTableWidget(len(rows),6)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setHorizontalHeaderLabels(["λ (nm)","n","Ø (µm)","Waist Δz (mm)","zR (mm)","1/R (m⁻¹)"])
        for i,row in enumerate(rows):
            if len(row)==2:
                table.setSpan(i,1,1,5)
            for j,value in enumerate(row):
                table.setItem(i,j,QTableWidgetItem(value))
        table.setAlternatingRowColors(True)
        table.verticalHeader().hide()
        from PySide6.QtWidgets import QHeaderView
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for col in (0,1):
            table.horizontalHeader().setSectionResizeMode(col,QHeaderView.ResizeToContents)
        layout.addWidget(table)
        dialog.resize(826,156+30*len(rows))
        dialog.exec()

    def remove(self):
        self.result_probes = [v for i,v in enumerate(self.saved) if i!=self.selector.currentIndex()]
        self.accept()

    def preview(self):
        if not hasattr(self,"spans"):
            return
        end = self.anchor.currentIndex()==1
        self.distance.setEnabled(not end)
        self.save.setEnabled(False)
        self.compare.setEnabled(False)
        self.result_probes = self.saved.copy()
        try:
            if self.segment.currentIndex()<0:
                self.wave.show_band(None,{})
                raise ValueError("Missing or ambiguous segment. Select a branch and segment.")
            span = self.spans[self.segment.currentIndex()]
            probe = dict(id=self.uid,name=self.name.text().strip(),edge=span.edge,visit=span.visit,
                         anchor="end" if end else "offset",mm=0 if end else number(self.distance.text(),"offset"))
            self.wave.show_band(span.band,self.view.envelope.samples,
                sample_points(span.band,span.nm,self.saved) if span.band else (),current=span.nm)
            probe["nm"] = span.nm
            if span.band:
                probe["origin"] = span.band.origin
                if span.band.pump:
                    probe["seed_nm"] = span.band.paired(span.nm)
            _,x = locate(self.spans,probe)
            index = self.selector.currentIndex()
            if any(i!=index and v.get("nm",span.nm)==span.nm and v.get("name")==probe["name"] and (v.get("edge"),v.get("visit",1))==span.key
                   for i,v in enumerate(self.saved)):
                raise ValueError("Choose a unique name on this segment.")
            self.result_probes[index:index+1] = [probe]
            self.summary.setText(reading(span,x,self.nm))
            self.compare.setEnabled(bool(span.band))
            self.save.setEnabled(bool(probe["name"]))
        except ValueError as error:
            self.summary.setText(str(error))
        self.profile.display(self.view.project,dict(nm=self.nm,probes=self.result_probes),self.spans)
