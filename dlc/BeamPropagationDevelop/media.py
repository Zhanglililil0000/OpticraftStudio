"""Normal-incidence slab and local wavelength conversion. Vacuum nm, geometric mm."""
from math import isclose, pi
from .gaussian_beam import Span, number

MEDIA = {"crystal", "nonlinear_crystal", "cuvette"}
MODES = ("Linear", "SHG", "SFG", "DFG", "Custom", "Crossed SHG")


def thickness(part):
    return number((part.beam_parameters or {}).get("thickness"), "medium thickness (mm)", True)


def wavelength(mode, wavelengths, cfg):
    if mode not in range(len(MODES)):
        raise ValueError("Unknown conversion.")
    required = 2 if mode in (2, 3, 5) else 1
    if len(wavelengths) != required:
        raise ValueError(f"{MODES[mode]} requires {required} input beam(s).")
    a = wavelengths[0]
    if mode == 0:
        return a
    if mode == 5:
        if not isclose(a,wavelengths[1],abs_tol=1e-6):
            raise ValueError("Crossed SHG needs equal wavelengths. Use SFG for unequal inputs.")
        return a/2
    if mode == 1:
        return a/2
    if mode in (2,3):
        b = wavelengths[1]
        inv = 1/a + 1/b if mode == 2 else abs(1/a - 1/b)
        if inv < 1e-9:
            raise ValueError("DFG requires two distinct frequencies.")
        return 1/inv
    return number(cfg.get("generated_nm"), "generated wavelength", True)


def parent_at_depth(parent, n, depth):
    nm, q_air, history, name = parent
    incoming = history[-1]
    s = incoming.start + incoming.length
    q = q_air*n
    path = list(history)
    if depth:
        path.append(Span(incoming.edge, 2, depth, s, q, nm, n,
                         incoming.offset_mm+incoming.length))
    return nm, q+depth, path, name


def convert(part, arrivals, edge):
    """Return the output in air and the reference path up to the exit plane."""
    cfg = part.beam_parameters or {}
    mode = cfg.get("process",0)
    if type(mode) is not int or mode not in range(len(MODES)):
        raise ValueError("Choose a supported process.")
    t = thickness(part)
    parents = sorted(arrivals,key=lambda item:item[0])
    waves = [item[0] for item in parents]
    matched = [i for i,nm in enumerate(waves) if edge.wavelength_nm and
               isclose(edge.wavelength_nm,nm,abs_tol=1e-6)]
    generated = bool(mode and not matched)
    depth = number(cfg.get("depth"), "generation depth") if generated else t
    if not 0 <= depth <= t:
        raise ValueError("Generation depth must lie between entrance and exit.")
    if generated:
        out = wavelength(mode,waves,cfg)
        index = 0 if mode == 5 or cfg.get("manual") else int(cfg.get("reference",0))
        if index not in range(len(parents)):
            raise ValueError("Select an available reference input.")
        keys = ("n_a","n_b")
        indices = [number(cfg.get(keys[i], cfg.get("n_a") if mode==5 else None),f"index n for input {'AB'[i]}",True)
                   for i in range(len(parents))]
        at_depth = [parent_at_depth(p, ni, depth) for p,ni in zip(parents,indices)]
        n = indices[index]
    else:
        if len(matched)>1 or (not mode and len(parents)!=1):
            raise ValueError("Ambiguous input for transmission.")
        index = matched[0] if matched else 0
        out = waves[index]
        n = number(cfg.get("n_a" if index==0 else "n_b"),"input refractive index",True)
    if edge.wavelength_nm and not isclose(edge.wavelength_nm,out,abs_tol=.01):
        raise ValueError(f"Expected {out:.6g} nm. Correct the output or leave wavelength blank.")
    nm, q_air, history, name = parents[index]
    incoming = history[-1]
    s = incoming.start+incoming.length
    path = list(history)
    # Flat entry: q scales with n. Internal distances are geometric.
    q = q_air*n
    other_inputs = []
    if generated:
        _,q,path,_ = at_depth[index]
        other_inputs = [state for i,state in enumerate(at_depth) if i!=index]
    else:
        path.append(Span(incoming.edge,4,t,s,q,nm,n,incoming.offset_mm+incoming.length))
        q += t
    if generated:
        n_out = number(cfg.get("n_out"),"generated refractive index",True)
        # Reconstruct from curvature and 1/e² radius at generation.
        inv = 1/q
        if mode == 5:
            # Local product E_A E_B. Add phase curvatures and inverse squared
            # radii in a common transverse plane, independently for T and S.
            inv = sum(ni / (state[0]*state[1]) for ni,state in zip(indices,at_depth))*out/n_out
            method = "Gaussian overlap"
        elif cfg.get("manual"):
            radius = number(cfg.get("gen_diameter"),"generated diameter",True)/2
            r = number(cfg.get("gen_curvature",0),"generated R")
            inv = complex(1/r if r else 0, -out*1e-6/(pi*n_out*radius**2))
            method = "manual"
        else:
            inv = complex(inv.real,inv.imag*(out/nm)*(n/n_out))
            method = f"approx. ref {'AB'[index]}"
        q = 1/inv
        n = n_out
        name = " + ".join(f"{v[3]} ({v[0]:g} nm)" for v in parents)
        name += f" / {part.display_label} {MODES[mode]} {method} → {out:.6g} nm"
        if depth<t:
            path.append(Span(edge.id,3,t-depth,s+depth,q,out,n,depth-t/2))
        q += t-depth
    else:
        name += f" / {part.display_label} transmitted {nm:g} nm"
    return out, q/n, path, name, other_inputs
