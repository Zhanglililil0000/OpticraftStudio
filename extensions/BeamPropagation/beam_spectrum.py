"""Spectral metadata shared by the editor, visualizations and optional propagation."""
from collections import defaultdict, deque
from dataclasses import dataclass, replace
from math import isclose, isfinite

from schematic_symbols import component_symbol

FILTERS = ("Transparent", "Long Pass", "Short Pass", "Band Pass")
WLG = 6
OPA = 7
OPA_INPUTS = {"pump":"Pump","seed":"Seed"}
OPA_OUTPUTS = {"signal":"Signal","idler":"Idler","residual":"Residual pump"}


def opa_ports(part, inputs, outputs):
    ports = part.opa_ports or {}
    for roles,edges in ((OPA_INPUTS,inputs),(OPA_OUTPUTS,outputs)):
        ids = {e.id for e in edges}
        assigned = set()
        for role,title in roles.items():
            key = ports.get(role)
            if key not in ids:
                raise ValueError(f"Assign {title} to a connected beam in OPA Properties.")
            if key in assigned:
                raise ValueError(f"Duplicate OPA binding for {title}. Choose distinct beams.")
            assigned.add(key)
        if assigned!=ids:
            raise ValueError("OPA requires exactly two inputs and three outputs.")
    return ports


def conjugate_nm(pump,wave):
    if wave<=pump:
        raise ValueError(f"Seed must be longer than pump ({pump:g} nm).")
    return pump*wave/(wave-pump)

SPECTRA = ("Monochromatic", "Broadband", "White Light")
WHITE = ("#7137c8","#2563da","#00a9bd","#18a05c","#e3b11b","#ed7028","#c52b54")
BROAD = ("#2454a3","#00a4a4","#2454a3")


@dataclass(frozen=True)
class Band:
    kind: int
    low: float
    high: float
    ref: float
    origin: str = ""
    pump: float = 0
    role: str = ""

    def paired(self,nm):
        # Signal ↔ idler is its own inverse. Selections are stored at the seed.
        return conjugate_nm(self.pump,nm) if self.pump else nm

    @property
    def title(self):
        return self.role+" candidate" if self.role else SPECTRA[self.kind]

    def contains(self, nm):
        return (isinstance(nm,(int,float)) and isfinite(nm)
                and (self.low<=nm or isclose(nm,self.low,rel_tol=1e-12))
                and (nm<=self.high or isclose(nm,self.high,rel_tol=1e-12)))

    @property
    def limits(self):
        if not isfinite(self.high):
            return f"≥ {self.low:g} nm"
        return f"{self.low:g}–{self.high:g} nm" if self.low != self.high else f"{self.low:g} nm"

    @property
    def default_nm(self):
        return min(self.high,max(self.low,self.ref))

    def caption(self, nm):
        if not self.contains(self.ref) and nm==self.default_nm:
            return f"{self.label} (ref {self.ref:g} nm blocked)"
        return self.label if nm == self.ref else f"{self.title} {self.limits} · viewing {nm:g} nm"

    @property
    def colors(self):
        return WHITE if self.kind == 2 else BROAD

    @property
    def label(self):
        if not isfinite(self.ref):
            return f"{self.title} {self.limits} · invalid ref"
        if not self.contains(self.ref):
            return f"{self.title} {self.limits} · auto {self.default_nm:g} nm"
        return f"{self.title} {self.limits} · ref {self.ref:g} nm"


def band_from(params, *, wlg=False):
    kind = 2 if wlg else params.get("spectrum",0)
    if not kind:
        return None
    if type(kind) is not int or kind not in (1,2):
        raise ValueError("Choose a spectrum type.")
    low,high,ref = (params.get(k) for k in ("min_nm","max_nm","generated_nm" if wlg else "nm"))
    if not all(type(v) in (int,float) and isfinite(v) and v>0 for v in (low,high,ref)):
        raise ValueError("Set positive spectral limits and reference wavelength.")
    if low>=high or not low<=ref<=high:
        raise ValueError("Require min < max and a reference inside the band.")
    return Band(kind,low,high,ref)


def passband(params, band, nm=None):
    """Intersect an ideal inclusive passband. nm=None requests display metadata."""
    mode = params.get("filter_mode",0)
    if not mode:
        return band
    if type(mode) is not int or mode not in (1,2,3):
        raise ValueError("Select a filter type.")
    lo = params.get("cut_on") if mode in (1,3) else 0
    hi = params.get("cut_off") if mode in (2,3) else float("inf")
    for cutoff in (lo,hi) if mode == 3 else (lo if mode == 1 else hi,):
        if type(cutoff) not in (float,int) or not isfinite(cutoff) or cutoff <= 0:
            raise ValueError("Set positive filter cutoffs in nm.")
    if lo > hi:
        raise ValueError("Lower cutoff exceeds upper cutoff.")
    if band:
        lo,hi = max(lo,band.low),min(hi,band.high)
        if lo > hi:
            raise ValueError(f"No overlap with {band.limits}. Branch blocked.")
        band = replace(band,low=lo,high=hi)
    if nm is not None and not lo <= nm <= hi:
        hint = f" Select {band.limits} in Beam Profile." if band else ""
        raise ValueError(f"{nm:g} nm blocked by {FILTERS[mode]}." + hint)
    return band


def opa_band(seed,pump,role):
    if not seed or role=="residual":
        return None
    if seed.pump:
        raise ValueError("Cascaded idler seeding requires a new Beam Entry.")
    if seed.high<=pump:
        raise ValueError("No seed above the pump wavelength.")
    # Retain the admissible portion. An open edge at the pump has no finite
    # idler upper bound, so do not invent a selectable endpoint.
    from math import nextafter
    lo = max(seed.low,nextafter(pump,float("inf")))
    if role=="signal":
        return replace(seed,low=lo,role="Signal")
    high = conjugate_nm(pump,lo) if seed.low>pump else float("inf")
    ref = conjugate_nm(pump,seed.ref) if seed.ref>pump else float("inf")
    return Band(1,conjugate_nm(pump,seed.high),high,ref,seed.origin,pump,"Idler")


def pump_wavelength(project,edge,inputs):
    seen = set()
    while edge.id not in seen:
        seen.add(edge.id)
        if edge.wavelength_nm:
            return edge.wavelength_nm
        part = project.components[edge.source]
        if component_symbol(part) in ("source","beam_entry"):
            return (part.beam_parameters or {}).get("nm")
        if (part.beam_parameters or {}).get("process") or len(inputs[edge.source])!=1:
            break
        edge = inputs[edge.source][0]


def spectral_edges(project):
    """Color uniquely connected paths even when the simulation is switched off."""
    outgoing,parents = defaultdict(list),defaultdict(list)
    inputs = defaultdict(list)
    for e in project.beams.values():
        inputs[e.target].append(e)
        outgoing[e.source].append(e)
        parents[e.target].append(e.source)
    queue = deque()
    for key,part in project.components.items():
        cfg = part.beam_parameters or {}
        symbol = component_symbol(part)
        wlg = symbol in ("crystal","nonlinear_crystal") and cfg.get("process")==WLG
        if not wlg and symbol not in ("source","beam_entry"):
            continue
        try:
            band = band_from(cfg,wlg=wlg)
        except ValueError:
            continue
        if band:
            queue.extend((e,replace(band,origin=key)) for e in outgoing[key])
    bands = {}
    while queue:
        edge,band = queue.popleft()
        if edge.id in bands or (edge.wavelength_nm and not isclose(edge.wavelength_nm,band.ref,abs_tol=1e-6)):
            continue
        bands[edge.id] = band
        key = edge.target
        part = project.components[key]
        kind = component_symbol(part)
        if kind in ("source","beam_entry","detector","beam_dump","fiber"):
            continue
        if kind in ("crystal","nonlinear_crystal","cuvette") and (part.beam_parameters or {}).get("process"):
            if part.beam_parameters["process"]==OPA:
                try:
                    ports = opa_ports(part,inputs[key],outgoing[key])
                    if edge.id==ports["seed"]:
                        pump = pump_wavelength(project,project.beams[ports["pump"]],inputs)
                        if pump and pump>0:
                            for role in ("signal","idler"):
                                queue.append((project.beams[ports[role]],opa_band(band,pump,role)))
                except ValueError:
                    pass
            continue
        if kind=="filter":
            try:
                band = passband(part.beam_parameters or {},band)
            except ValueError:
                continue
        exits = outgoing[key]
        if kind=="cvbg":
            exits = [e for e in exits if e.target==edge.source]
        elif len(parents[key])>1:
            if kind in ("pbs","splitter"):
                arms = set(parents[key]) & {e.target for e in exits}
                if len(arms)!=1:
                    continue
                exits = [e for e in exits if (e.target in arms)!=(edge.source in arms)]
            elif edge.source in {e.target for e in exits}:
                exits = [e for e in exits if e.target!=edge.source]
            else:
                continue
            if len(exits)!=1:
                continue
        queue.extend((e,band) for e in exits)
    return bands
