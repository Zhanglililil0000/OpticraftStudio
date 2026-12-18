"""Versioned dispersion data. Vacuum wavelengths in nm, signed focal lengths in mm."""
from math import isfinite

KEYS = ("f", "n_a", "n_b", "n_out", "n_idler")
SILICA = "silica-malitson-1965-v1"


def finite(x):
    return type(x) in (int,float) and isfinite(x) and abs(x)<=1e9


def validate(models):
    if models is None:
        return
    if not isinstance(models,dict):
        raise ValueError("Invalid dispersion settings.")
    for key,spec in models.items():
        if key not in KEYS or not isinstance(spec,dict):
            raise ValueError("Unknown dispersion parameter.")
        mode = spec.get("mode")
        if mode not in ("table",SILICA,"index_table") or (key!="f" and mode=="index_table"):
            raise ValueError("Unknown dispersion model.")
        if mode==SILICA:
            low,high = 210,3710
        else:
            rows = spec.get("rows")
            if not isinstance(rows,list) or not 2<=len(rows)<=4096:
                raise ValueError("Enter 2–4096 wavelength and value pairs.")
            last = 0
            focal = mode=="table" and key=="f"
            for row in rows:
                if not isinstance(row,list) or len(row)!=2 or not all(map(finite,row)):
                    raise ValueError("Expected numeric wavelength and value pairs.")
                nm,v = row
                if nm<=last:
                    raise ValueError("Use positive wavelengths in strictly increasing order.")
                if focal and (abs(v)<1e-6 or rows[0][1]*v<=0):
                    raise ValueError("Focal lengths must be nonzero and have the same sign.")
                if not focal and v<=(1 if key=="f" else 0):
                    raise ValueError("Use n > 1 for a lens in air and positive n for a medium.")
                last = nm
            low,high = rows[0][0],rows[-1][0]
            for field in ("source","temperature","polarization"):
                if not isinstance(spec.get(field),str) or not spec[field].strip():
                    raise ValueError(f"Specify {field} or enter unknown.")
        if key=="f" and mode!="table":
            ref = spec.get("ref")
            if not finite(ref) or not low<=ref<=high:
                raise ValueError(f"Reference must be within {low:g}–{high:g} nm.")
