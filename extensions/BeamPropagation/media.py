"""Normal-incidence slab and local wavelength conversion. Vacuum nm, geometric mm."""
from .dispersion import optical_value
from math import isclose, pi
from .beam_spectrum import WLG, band_from, OPA_OUTPUTS, conjugate_nm, opa_band
from .gaussian_beam import Span, number

MEDIA = {"crystal", "nonlinear_crystal", "cuvette"}
MODES = ("Linear", "SHG", "SFG", "DFG", "Custom", "Crossed SHG", "WLG")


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
    if mode == WLG:
        return band_from(cfg,wlg=True).ref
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
                         incoming.offset_mm+incoming.length,band=incoming.band))
    return nm, q+depth, path, name



def opa_output(part, parents, role, edge):
    """Candidate output for a single pump and one selected seed frequency."""
    cfg = part.beam_parameters
    label = part.display_label
    pump,seed = parents
    if pump[2][-1].band:
        raise ValueError("Choose a monochromatic Pump input.")
    t = thickness(part)
    pump_index = number(optical_value(part,"n_a",pump[0]),"Pump index",True)
    band = None
    if role=="residual":
        out,q,history,_ = pump
        n = pump_index
        incoming = history[-1]
        path = history+[Span(incoming.edge,4,t,incoming.start+incoming.length,q*n,out,n,
                             incoming.offset_mm+incoming.length)]
        exit_q = q+t/n
        title = f"{label} · Residual pump {out:g} nm"
    else:
        depth = number(cfg.get("depth"),"generation depth")
        if not 0 <= depth <= t:
            raise ValueError("Generation depth must lie between entrance and exit.")
        ns = number(optical_value(part,"n_b",seed[0]),"Seed index",True)
        idler = conjugate_nm(pump[0],seed[0])
        band = opa_band(seed[2][-1].band,pump[0],role)
        out = seed[0] if role=="signal" else idler
        title = (f"{label} · {OPA_OUTPUTS[role]} {out:.7g} nm · Pump {pump[0]:g} nm · "
                 f"Seed {seed[0]:.7g} nm")
        if role=="signal":
            title += f" · Idler {idler:.7g} nm"
        _,q,path,_ = parent_at_depth(seed,ns,depth)
        if role=="signal":
            n = number(optical_value(part,"n_out",out),"Signal index",True)
            # Same wavelength, preserve seed radius and wavefront curvature at generation.
            inv = 1/q
            q = 1/complex(inv.real,inv.imag*ns/n)
        else:
            if not cfg.get("idler_diameter"):
                raise ValueError(f"Idler {out:.7g} nm for Seed {seed[0]:.7g} nm. Spot unavailable. Set Idler Ø and n.")
            n = number(optical_value(part,"n_idler",out),"Idler index",True)
            radius = number(cfg["idler_diameter"],"Idler diameter",True)/2
            r = number(cfg.get("idler_r",0),"Idler curvature")
            q = 1/complex(1/r if r else 0,-out*1e-6/(pi*n*radius**2))
        if depth<t:
            start = path[-1].start+path[-1].length
            path.append(Span(edge.id,3,t-depth,start,q,out,n,depth-t/2,band=band))
        exit_q = (q+t-depth)/n
    expected = band.ref if band else out
    if edge.wavelength_nm and not isclose(edge.wavelength_nm,expected,abs_tol=.01):
        raise ValueError(f"{OPA_OUTPUTS[role]} expects {expected:.7g} nm. Correct the label or leave it blank.")
    return out,exit_q,path,title,band


def convert(part, arrivals, edge, sample=None):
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
    generated = mode == WLG or bool(mode and not matched)
    depth = number(cfg.get("depth"), "generation depth") if generated else t
    if not 0 <= depth <= t:
        raise ValueError("Generation depth must lie between entrance and exit.")
    if generated:
        out = wavelength(mode,waves,cfg)
        index = 0 if mode in (5,WLG) or cfg.get("manual") else int(cfg.get("reference",0))
        if index not in range(len(parents)):
            raise ValueError("Select an available reference input.")
        keys = ("n_a","n_b")
        indices = []
        for i,wave in enumerate(waves):
            key = keys[i]
            if mode==5 and i and key not in cfg and key not in (part.dispersion or {}):
                key = "n_a"
            indices.append(number(optical_value(part,key,wave),f"index n for input {'AB'[i]}",True))
        at_depth = [parent_at_depth(p, ni, depth) for p,ni in zip(parents,indices)]
        n = indices[index]
    else:
        if len(matched)>1 or (not mode and len(parents)!=1):
            raise ValueError("Ambiguous input for transmission.")
        index = matched[0] if matched else 0
        out = waves[index]
        n = number(optical_value(part,"n_a" if index==0 else "n_b",out),"input refractive index",True)
    if mode==WLG and sample is not None:
        band = band_from(cfg,wlg=True)
        if not band.contains(sample):
            raise ValueError(f"Select a wavelength in {band.limits}.")
        out = sample
    expected = cfg["generated_nm"] if mode==WLG else out
    if edge.wavelength_nm and not isclose(edge.wavelength_nm,expected,abs_tol=1e-6 if mode==WLG else .01):
        raise ValueError(f"Expected {expected:.6g} nm. Correct the output or leave wavelength blank.")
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
        path.append(Span(incoming.edge,4,t,s,q,nm,n,incoming.offset_mm+incoming.length,band=incoming.band))
        q += t
    if generated:
        n_out = number(optical_value(part,"n_out",out),"generated refractive index",True)
        # Reconstruct from curvature and 1/e² radius at generation.
        inv = 1/q
        if mode == WLG:
            radius = number(cfg.get("gen_diameter"),"equivalent white-light waist Ø (mm)",True)/2
            inv = complex(0,-out*1e-6/(pi*n_out*radius**2))
            method = band_from(cfg,wlg=True).caption(out)
        elif mode == 5:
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
        name += f" / {part.display_label} {MODES[mode]} {method}"
        if mode != WLG:
            name += f" → {out:.6g} nm"
        if depth<t:
            path.append(Span(edge.id,3,t-depth,s+depth,q,out,n,depth-t/2))
        q += t-depth
    else:
        name += f" / {part.display_label} transmitted {nm:g} nm"
    return out, q/n, path, name, other_inputs
