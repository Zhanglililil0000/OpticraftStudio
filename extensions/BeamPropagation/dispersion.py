from bisect import bisect_left
from math import sqrt
from dispersion import KEYS, SILICA, validate

SOURCE = "I. H. Malitson (1965) · doi:10.1364/JOSA.55.001205"
CONDITIONS = "Fused silica · 20 °C · isotropic · 210–3710 nm · Sellmeier (µm)"


def lookup(spec,nm):
    rows = spec.get("rows")
    silica = spec["mode"]==SILICA
    low,high = (210,3710) if silica else (rows[0][0],rows[-1][0])
    if not low<=nm<=high:
        raise ValueError(f"{nm:.8g} nm outside dispersion range {low:g}–{high:g} nm.")
    if silica:
        u = (nm/1000)**2
        return sqrt(1+sum(b*u/(u-c*c) for b,c in (
            (.6961663,.0684043),(.4079426,.1162414),(.8974794,9.896161))))
    i = bisect_left(rows,nm,key=lambda row:row[0])
    b,y = rows[i]
    if b==nm:
        return y
    a,x = rows[i-1]
    return x+(y-x)*(nm-a)/(b-a)


def optical_value(part,key,nm,default=None):
    spec = (part.dispersion or {}).get(key)
    base = (part.beam_parameters or {}).get(key,default)
    if not spec:
        return base
    try:
        value = lookup(spec,nm)
        if key=="f" and spec["mode"]!="table":
            if not base:
                raise ValueError("Set reference focal length in Properties.")
            value = base*(lookup(spec,spec["ref"])-1)/(value-1)
        return value
    except ValueError as exc:
        raise ValueError(f"{key} · {exc}") from exc
