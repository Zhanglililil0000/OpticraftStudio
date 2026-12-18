"""Circular paraxial beam in air. All lengths except wavelength_nm are mm."""

from dataclasses import dataclass
from .beam_spectrum import Band
from math import isclose, hypot, isfinite, pi, sqrt



def number(value, label, positive=False):
    try:
        x = float(value)
        if isfinite(x) and abs(x) <= 1e9 and (not positive or x >= 1e-9):
            return x
    except (TypeError, ValueError, OverflowError):
        pass
    raise ValueError(f"Invalid {label}.")


def source_q(config):
    wavelength = number(config.get("nm"), "wavelength", True) * 1e-6
    radius = number(config.get("diameter"), "diameter", True) / 2
    z = number(config.get("waist_mm", 0), "waist position")
    return complex(-z, pi * radius**2 / wavelength)


def diameter(q, nm):
    return 2 * hypot(q.real, q.imag) * sqrt(nm * 1e-6 / (pi * q.imag))


@dataclass(frozen=True)
class Span:
    edge: str
    visit: int
    length: float
    start: float
    q: complex
    nm: float = 0
    n: float = 1
    offset_mm: float = 0
    q_s: complex | None = None
    return_from: str = ""
    lens_id: str = ""
    band: Band | None = None

    @property
    def sagittal(self):
        return self.q if self.q_s is None else self.q_s

    @property
    def split(self):
        return abs(self.q-self.sagittal)>1e-10*max(1,abs(self.q),abs(self.sagittal))

    def widths(self, x):
        return self.width(x), diameter(self.sagittal+x,self.nm/self.n)

    def sizes(self, x):
        t,s = self.widths(x)
        return f"{t*1000:.2f} × {s*1000:.2f}" if self.split else f"{t*1000:.2f}"

    @property
    def key(self):
        return self.edge, self.visit

    def width(self, x):
        return diameter(self.q+x,self.nm/self.n)

    def offset(self, probe):
        if "nm" in probe and not isclose(probe["nm"],self.nm):
            if not self.band or not self.band.contains(probe["nm"]):
                raise ValueError(f"{probe['nm']:g} nm outside the current band.")
            raise ValueError(f"Select {probe['nm']:g} nm to view this probe.")
        if probe.get("anchor") == "end":
            return self.length
        x = number(probe.get("mm"), "probe distance")
        if not 0 <= x <= self.length:
            raise ValueError("Probe outside segment. Adjust distance or restore the layout.")
        return x


def locate(spans, probe):
    for span in spans:
        if (span.edge, span.visit) == (probe.get("edge"), probe.get("visit")):
            return span, span.offset(probe)
    raise ValueError("Probe segment missing. Select a new segment.")


def reading(span, x, nm):
    nm = span.nm or nm
    wavelength = span.band.caption(nm) if span.band else f'{nm:g} nm'
    medium = "Air" if span.visit in (1,5,6) else f"Medium n = {span.n:g}"
    if span.split:
        lines = [f"{wavelength}   ·   {medium}   ·   s = {span.start+x:.4f} mm   ·   Ø 1/e²"]
        for axis, initial in (("T", span.q), ("S", span.sagittal)):
            q = initial+x
            r = "∞" if abs(q.real)<1e-6 else f"{abs(q)**2/q.real:+.5g} mm"
            waist = diameter(complex(0,q.imag),nm/span.n)*1000
            distance = 0.0 if abs(q.real)<1e-6 else -q.real
            lines.append(f"{axis}   Ø {diameter(q,nm/span.n)*1000:.3f} µm   ·   R {r}")
            lines.append(f"     Waist Ø {waist:.3f} µm at {distance:+.4g} mm   ·   zR {q.imag:.4g} mm")
        return "\n".join(lines)
    q = span.q + x
    curvature = "∞" if abs(q.real) < 1e-9 else f"{abs(q)**2 / q.real:+.4g} mm"
    state = "Waist" if abs(q.real) < 1e-9 else "Converging" if q.real < 0 else "Diverging"
    distance = "0" if state == "Waist" else f"{-q.real:+.5g}"
    return (f"{wavelength}   ·   {medium}   ·   {state}   ·   s = {span.start+x:.4f} mm\n"
            f"Ø 1/e² (T = S)   {diameter(q, nm/span.n)*1000:.3f} µm   ·   R = {curvature}\n"
            f"Waist Ø {diameter(complex(0, q.imag), nm/span.n)*1000:.3f} µm   ·   "
            f"zR {q.imag:.5g} mm\nDistance to waist {distance} mm (free propagation)")


def probes(cfg):
    saved = cfg.get("probes", [cfg.get("probe")])
    return [v for v in saved if isinstance(v, dict)] if isinstance(saved, list) else []
