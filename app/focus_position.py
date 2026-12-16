"""Position one optic along a drawn leg using optical reference distances."""
from collections import defaultdict, deque
from dataclasses import dataclass, replace
from math import cos, radians, sin

from PySide6.QtCore import QLineF, QSignalBlocker, Qt
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout, QWidget)
from reflectors import RETROREFLECTORS
from schematic_symbols import component_symbol


FOCUS = {"lens", "cylindrical_lens", "concave_mirror", "convex_mirror", "parabolic_mirror"}


@dataclass(frozen=True)
class Reference:
    upstream: bool
    key: str
    edge: str
    distance: float
    leg: float
    dx: float
    dy: float


def optical_lines(view):
    p = view.project
    def point(key, port):
        kind = component_symbol(p.components[key])
        if kind not in RETROREFLECTORS | {"source","beam_entry","beam_dump","detector","fiber"}:
            port = "reference"
        return view.optical_board_position(key,p.placements[key],port)
    return {e.id: QLineF(point(e.source,e.exit_port),point(e.target,"input"))
            for e in p.beams.values() if e.source in p.placements and e.target in p.placements}


def references(view, key, pose=None):
    """Accumulate fixed upstream/downstream legs, varying only the nearest one."""
    p = view.project
    lines = optical_lines(view)
    if (p.components[key].beam_parameters or {}).get("shared_focus"):
        pose = pose or p.placements[key]
        center = view.optical_board_position(key,pose,"reference")
        nx,ny = cos(radians(pose.yaw_deg)), -sin(radians(pose.yaw_deg))
        aperture = p.components[key].beam_parameters.get("aperture",0)
        pairs = defaultdict(list)
        for eid,line in lines.items():
            e = p.beams[eid]
            if component_symbol(p.components[e.target]) not in ("crystal","nonlinear_crystal","cuvette"):
                continue
            den = line.dx()*nx + line.dy()*ny
            if abs(den)<1e-8:
                continue
            t = ((center.x()-line.x1())*nx + (center.y()-line.y1())*ny)/den
            if 0<t<1 and QLineF(center,line.pointAt(t)).length()<aperture/2:
                pairs[e.target].append((eid,e,t,line.length(),den))
        if len(pairs)==1 and len(next(iter(pairs.values())))==2:
            for eid,e,t,ray_length,den in next(iter(pairs.values())):
                for up,k,fraction in ((True,e.source,t),(False,e.target,1-t)):
                    length = ray_length*fraction
                    step = den/ray_length * (1 if up else -1)
                    yield Reference(up,k,eid,length,length,nx*step,-ny*step)
        return
    for up in (True,False):
        links = defaultdict(list)
        for eid in lines:
            e = p.beams[eid]
            a,b = (e.target,e.source) if up else (e.source,e.target)
            links[a].append((eid,b))
        # Do not infer a path through a return arm from graph reachability:
        # a PBS can be visited twice with different exits.
        reciprocal = {a for a,edges in links.items() for _,b in edges
                      if any(other==a for _,other in links.get(b,()))}
        todo = deque([(key,None,None)])
        seen = {key}
        while todo:
            node,ref,last = todo.popleft()
            for eid,other in links[node]:
                if other in seen:
                    continue
                line = lines[eid]
                length = line.length()
                if length<1e-7:
                    continue
                near,far = (line.p2(),line.p1()) if up else (line.p1(),line.p2())
                if ref is None:
                    target = Reference(up,other,eid,length,length,
                                       (near.x()-far.x())/length,(far.y()-near.y())/length)
                else:
                    gap = QLineF(last,near).length()
                    target = replace(ref,key=other,distance=ref.distance+gap+length)
                seen.add(other)
                yield target
                if other not in reciprocal:
                    todo.append((other,target,far))


class FocusPosition(QWidget):
    def __init__(self, workspace):
        super().__init__()
        self.workspace = workspace
        self.plugin = None
        self.key = None
        self.refs = []
        box = QVBoxLayout(self)
        box.setContentsMargins(0,3,0,0)
        box.addWidget(QLabel("Beam path distance (mm)"))
        self.reference = QComboBox()
        self.reference.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.reference.setMinimumContentsLength(8)
        self.reference.setToolTip("Position the selected optic after an upstream reference or before a downstream reference. Distance follows the beam path.")
        box.addWidget(self.reference)
        self.distance = QDoubleSpinBox()
        self.distance.setDecimals(4)
        self.distance.setRange(0,1e9)
        self.distance.setKeyboardTracking(False)
        self.apply = QPushButton("Set distance")
        row = QHBoxLayout()
        row.addWidget(self.distance,1)
        row.addWidget(self.apply)
        box.addLayout(row)
        self.axis = QComboBox()
        self.axis.addItems(["T","S"])
        self.axis.setToolTip("Principal plane to collimate for astigmatic optics.")
        self.collimate = QPushButton("Collimate")
        self.collimate.setToolTip("Move along the incoming ray for a flat output wavefront. Uses the larger waist solution.")
        row = QHBoxLayout()
        row.addWidget(self.axis)
        row.addWidget(self.collimate,1)
        box.addLayout(row)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.PlainText)
        box.addWidget(self.note)
        self.reference.currentIndexChanged.connect(self.select)
        self.apply.clicked.connect(self.set_distance)
        self.collimate.clicked.connect(self.align)

    def refresh(self, key):
        p = self.workspace.project
        if not p or key not in p.placements or component_symbol(p.components[key]) not in FOCUS:
            self.key = None
            self.hide()
            return
        self.show()
        old = self.reference.currentData() if key==self.key else None
        if key!=self.key:
            self.axis.setCurrentIndex(0)
        self.key = key
        self.refs = list(references(self.workspace.view,key))
        with QSignalBlocker(self.reference):
            self.reference.clear()
            for ref in self.refs:
                side = "After" if ref.upstream else "Before"
                label = p.components[ref.key].display_label
                if not ref.upstream and (p.components[key].beam_parameters or {}).get("shared_focus"):
                    label += " via " + p.components[p.beams[ref.edge].source].display_label
                self.reference.addItem(f"{side} {label}", (ref.upstream,ref.key,ref.edge))
            self.reference.setCurrentIndex(next((i for i in range(len(self.refs))
                if self.reference.itemData(i)==old),0))
        self.select()
        single = not (p.components[key].beam_parameters or {}).get("shared_focus")
        self.axis.setVisible(self.plugin is not None and single)
        self.collimate.setVisible(self.plugin is not None and single)
        if component_symbol(p.components[key])=="cylindrical_lens":
            self.axis.setCurrentIndex(int((p.components[key].beam_parameters or {}).get("cylinder_axis")==1))
            self.axis.setEnabled(False)
        else:
            self.axis.setEnabled(True)

    def select(self):
        i = self.reference.currentIndex()
        self.apply.setEnabled(i>=0)
        self.distance.setEnabled(i>=0)
        self.distance.setValue(self.refs[i].distance if i>=0 else 0)
        self.note.setText("" if i>=0 else "Place and connect the adjacent optics.")

    def set_distance(self):
        ref = self.refs[self.reference.currentIndex()]
        delta = self.distance.value()-ref.distance
        if ref.leg+delta<=1e-6:
            self.note.setText(f"Distance must exceed {ref.distance-ref.leg:.4f} mm.")
            return
        self.move_optic(delta*ref.dx,delta*ref.dy,"Set beam distance")

    def move_optic(self, dx, dy, title):
        ws = self.workspace
        pose = ws.inspector_pose(self.key)
        if ws.project.stage_for(self.key) is not None:
            self.note.setText("Adjust the stage or detach the optic first.")
            return
        if abs(dx)+abs(dy)<1e-7:
            self.note.setText("Already at target.")
            return
        if not (ws.project.components[self.key].beam_parameters or {}).get("shared_focus"):
            for r in self.refs:
                if (r.distance==r.leg and abs(r.dx*dy-r.dy*dx)<1e-6
                        and r.leg+r.dx*dx+r.dy*dy<=1e-6):
                    self.note.setText("Target would cross an adjacent optic.")
                    return
        target = replace(pose,x_mm=pose.x_mm+dx,y_mm=pose.y_mm+dy)
        if (ws.project.components[self.key].beam_parameters or {}).get("shared_focus"):
            trial = list(references(ws.view,self.key,target))
            if {r.edge for r in trial}!={r.edge for r in self.refs}:
                self.note.setText("Both beams must stay inside the shared lens.")
                return
        if not ws.commit_placements({self.key:target},title):
            self.note.setText("Cannot move there. Check table limits.")
            return
        message = f"Moved {(dx*dx+dy*dy)**.5:.4f} mm"
        overlaps = sorted(ws.project.components[k].display_label for pair in ws.view.clash_pairs
                          if self.key in pair for k in pair if k!=self.key)
        if overlaps:
            message += " · Overlap: " + ", ".join(overlaps)
        if self.key in ws.view.outside:
            message += " · Beyond table edge"
        self.note.setText(message)

    def align(self):
        try:
            dx,dy = self.plugin.beam_overlay.collimation_move(
                self.workspace.view,self.key,self.axis.currentIndex())
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        self.move_optic(dx,dy,"Collimate optic")
