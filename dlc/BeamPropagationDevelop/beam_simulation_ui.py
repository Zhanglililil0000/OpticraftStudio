"""Read-only automatic branch profiles and edge-bound Maintenance probes."""
from uuid import uuid4
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QLabel, QLineEdit, QTextBrowser, QVBoxLayout)
from .beam_profile import BeamProfile
from .network import propagate, saved_probes
from .gaussian_beam import diameter, locate, number, reading
from schematic_symbols import component_symbol


def info():
    label = QLabel()
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    label.setStyleSheet("background:#eef5fa;color:#174565;padding:10px")
    return label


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
            box.addWidget(self.profile, 1)
            box.addWidget(self.summary)
            self.form = QFormLayout()
            self.form.addRow("Thin lens", self.lens)
            self.form.addRow("Trial f (mm)", self.trial)
            box.addLayout(self.form)
            self.route.currentIndexChanged.connect(self.select)
            self.lens.currentIndexChanged.connect(self.preview)
            self.trial.textChanged.connect(self.preview)
            self.profile.picked.connect(self.inspect)
            self.profile.selected.connect(self.inspect_probe)
            self.select()
        else:
            self.profile.hide()
        if view.envelope.issues:
            box.addWidget(QLabel("Simulation issues · Check Schematic → Properties and Layout"))
            errors = QTextBrowser()
            errors.setPlainText("\n".join(view.envelope.issues))
            if self.routes:
                errors.setMaximumHeight(110)
            box.addWidget(errors)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)

    def select(self):
        self.current = self.routes[self.route.currentIndex()]
        with QSignalBlocker(self.lens), QSignalBlocker(self.trial):
            self.lens.clear()
            self.trial.clear()
            for span in self.current.spans:
                part = self.view.project.components[span.lens_id or self.view.project.beams[span.edge].source]
                if component_symbol(part) in ("lens", "cylindrical_lens") and span.visit==1:
                    self.lens.addItem(f"{part.display_label} · {part.beam_parameters['f']:g} mm",part.id)
        for field in (self.lens,self.trial):
            self.form.setRowVisible(field, bool(self.lens.count()))
        self.preview()

    def preview(self):
        current = self.current
        self.spans = current.spans
        baseline = ()
        if self.trial.text().strip() and self.lens.count():
            try:
                f = number(self.trial.text(), "trial focal length")
                if abs(f)<1e-6:
                    raise ValueError("Trial focal length cannot be zero.")
                routes, _ = propagate(self.view.project,self.view.envelope.lines,
                                      {self.lens.currentData():f},self.view.envelope.planes)
                if len(routes)!=len(self.routes):
                    raise ValueError("Trial changed available paths. Check the lens settings.")
                baseline = current.spans
                self.spans = routes[self.route.currentIndex()].spans
            except ValueError as exc:
                self.profile.display(self.view.project, {}, ())
                self.summary.setText(str(exc))
                return
        cfg = dict(nm=current.nm,probes=saved_probes(self.view.project))
        self.profile.display(self.view.project,cfg,self.spans,baseline)
        self.inspect(len(self.spans)-1,self.spans[-1].length)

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

    def select(self,index):
        entry = self.saved[index] if index<len(self.saved) else {}
        self.uid = entry.get("id") or uuid4().hex
        self.delete.setEnabled(bool(entry))
        self.name.setText(str(entry.get("name",f"Probe {index+1}")))
        self.anchor.setCurrentIndex(0 if entry.get("anchor")=="offset" else 1)
        self.distance.setText(str(entry.get("mm",0)))
        self.switch((entry["edge"],entry.get("visit",1)) if "edge" in entry else None)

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
                self.segment.addItem(f"{i+1}. {s.nm:g} nm · {s.length:.4f} mm · {title}",s.key)
            self.segment.setCurrentIndex(next((i for i,s in enumerate(self.spans) if s.key==edge),-1) if isinstance(edge,tuple) else 0)
        self.preview()

    def place(self,index,x):
        self.segment.setCurrentIndex(index)
        self.anchor.setCurrentIndex(0)
        self.distance.setText(str(min(round(x,6),self.spans[index].length)))

    def remove(self):
        self.result_probes = [v for i,v in enumerate(self.saved) if i!=self.selector.currentIndex()]
        self.accept()

    def preview(self):
        if not hasattr(self,"spans"):
            return
        end = self.anchor.currentIndex()==1
        self.distance.setEnabled(not end)
        self.save.setEnabled(False)
        self.result_probes = self.saved.copy()
        try:
            if self.segment.currentIndex()<0:
                raise ValueError("Missing or ambiguous segment. Select a branch and segment.")
            span = self.spans[self.segment.currentIndex()]
            probe = dict(id=self.uid,name=self.name.text().strip(),edge=span.edge,visit=span.visit,
                         anchor="end" if end else "offset",mm=0 if end else number(self.distance.text(),"offset"))
            _,x = locate(self.spans,probe)
            index = self.selector.currentIndex()
            if any(i!=index and v.get("name")==probe["name"] and (v.get("edge"),v.get("visit",1))==span.key
                   for i,v in enumerate(self.saved)):
                raise ValueError("Choose a unique name on this segment.")
            self.result_probes[index:index+1] = [probe]
            self.summary.setText(reading(span,x,self.nm))
            self.save.setEnabled(bool(probe["name"]))
        except ValueError as error:
            self.summary.setText(str(error))
        self.profile.display(self.view.project,dict(nm=self.nm,probes=self.result_probes),self.spans)
