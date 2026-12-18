"""Trace directed components from each source. A failure stops only its own subtree."""
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, replace
from .dispersion import optical_value
from math import sin, cos, radians, isclose, isfinite, remainder
from schematic_symbols import component_symbol
from reflectors import RETROREFLECTORS
from .beam_spectrum import WLG, OPA, band_from, passband, opa_ports, OPA_OUTPUTS
from .media import MEDIA, convert, thickness, opa_output
from .gaussian_beam import Span, diameter, number, probes, source_q

SOURCES = {"source", "beam_entry"}
SPLITTERS = {"splitter", "pbs"}
CURVED = {"concave_mirror", "convex_mirror", "parabolic_mirror"}
INLINE = {"cylindrical_lens", "lens", "filter", "window", "hwp", "qwp", "plate", "aperture", "chopper"}
TERMINALS = {"detector", "beam_dump", "fiber"}


@dataclass
class Route:
    name: str
    nm: float
    spans: list


def saved_probes(project):
    data = project.feature_extensions.get("beam-propagation", {})
    if not isinstance(data, dict):
        return []
    if "probes" in data:
        return probes(data)
    paths = data.get("paths", {})
    if not isinstance(paths, dict):
        return []
    return [p for cfg in paths.values() if isinstance(cfg, dict) for p in probes(cfg)]


def mirror_foci(kind, params, turn):
    """Return signed tangential and sagittal effective focal lengths in mm."""
    incidence = (180-abs(turn))/2
    c = cos(radians(incidence))
    if c < 1e-5:
        raise ValueError("draw the reflected beam away from grazing incidence.")
    if kind == "parabolic_mirror":
        angle = number(params.get("oaa",0), "design off-axis angle")
        if not 0 <= angle < 180 or abs(2*incidence-angle)>1:
            raise ValueError(f"design OAA {angle:g}° requires a {180-angle:g}° turn (±1°).")
        f = number(params.get("rfl"), "reflected focal length (mm)", True)
        return f,f
    f = number(params.get("radius"), "radius magnitude (mm)", True)/2
    if kind == "convex_mirror":
        f = -f
    return f*c, f/c


def shared_hits(project, lines, planes):
    """Intersect unconnected shared lenses with the drawn axes to a common medium."""
    by_target = defaultdict(list)
    connected = set()
    for edge in project.beams.values():
        connected.update((edge.source,edge.target))
        if component_symbol(project.components[edge.target]) in MEDIA:
            by_target[edge.target].append(edge.id)
    hits, issues = {}, []
    pairs = [ids for ids in by_target.values() if len(ids)==2]
    # A single intended pair must not silently produce an unfocused output
    # when a shared optic moves off the beams.
    pending = set()
    for key, part in project.components.items():
        params = part.beam_parameters or {}
        if component_symbol(part)!="lens" or not params.get("shared_focus"):
            continue
        label = part.display_label
        if key not in connected and len(pairs)==1:
            pending.update(pairs[0])
        if key in connected or key not in planes:
            issues.append(f"{label}: place the shared lens without explicit beam connections.")
            continue
        try:
            radius = number(params.get("aperture"),"clear diameter",True)/2
            if not (part.dispersion or {}).get("f") and number(params.get("f"),"focal length",True)<1e-6:
                raise ValueError("Focal length is too small.")
        except ValueError as exc:
            issues.append(f"{label}: {exc} Check Shared focus in Properties.")
            continue
        x,y,yaw = planes[key]
        nx,ny = cos(radians(yaw)),-sin(radians(yaw))
        candidates = []
        for ids in pairs:
            pair = {}
            for eid in ids:
                ray = lines.get(eid)
                if ray is None:
                    continue
                denom = nx*ray.dx()+ny*ray.dy()
                if abs(denom)<1e-8:
                    continue
                u = ((x-ray.x1())*nx+(y-ray.y1())*ny)/denom
                hit = ray.pointAt(u)
                h = abs((hit.x()-x)*ny-(hit.y()-y)*nx)
                if 0<u<1 and h<radius:
                    pair[eid] = (key,u*ray.length(),h)
            if len(pair)==2:
                candidates.append(pair)
        if len(candidates)!=1:
            issues.append(f"{label}: align the clear aperture across one pair of beams to a common crystal.")
            continue
        for eid,hit in candidates[0].items():
            hits[eid] = None if eid in hits else hit
    for eid in pending:
        hits.setdefault(eid,False)
    return hits,issues


def propagate(project, lines, overrides=None, planes=None, samples=None):
    # The two uncoupled principal planes traverse identical edges and media.
    hits, diagnostics = shared_hits(project, lines, planes or {})
    routes, issues = trace_axis(project, lines, overrides, 0, hits, samples or {})
    issues = diagnostics + issues
    if not any(component_symbol(p) in CURVED | {"cylindrical_lens"}
               or (p.beam_parameters or {}).get("diameter_s") is not None
               or (p.beam_parameters or {}).get("waist_s") is not None
               for p in project.components.values()):
        return routes, issues
    other, warnings = trace_axis(project, lines, overrides, 1, hits, samples or {})
    for route, second in zip(routes,other,strict=True):
        route.spans = [replace(t,q_s=s.q) for t,s in zip(route.spans,second.spans,strict=True)]
    return routes, list(dict.fromkeys(issues+warnings))


def pass_exits(kind, arrival, inputs, outputs, lines):
    """Match a visit to its drawn exit without mixing counterpropagating beams."""
    if kind == "cvbg":
        matches = [e for e in outputs if e.target == arrival.source]
        if len(matches) != 1 or sum(e.source == arrival.source for e in inputs) != 1:
            raise ValueError("draw one CVBG return to each incident optic.")
        return matches
    if len(inputs) == 1:
        return outputs
    if kind in INLINE and len(inputs) == len(outputs):
        # Require a unique straight continuation in both directions, even for
        # independent rays sharing a lens. Never pair by insertion order.
        def aligned(a,b):
            return a.id in lines and b.id in lines and abs(remainder(
                lines[a.id].angle()-lines[b.id].angle(),360)) <= 1
        matches = [e for e in outputs if aligned(arrival,e)]
        if len(matches)==1 and sum(aligned(i,matches[0]) for i in inputs)==1:
            return matches
        raise ValueError("draw one distinct straight exit per input (±1°).")
    if kind in SPLITTERS and len(inputs)==2 and len(outputs)==2:
        # Only the arm drawn in both directions can be the round trip.
        common = {e.source for e in inputs} & {e.target for e in outputs}
        if len(common)==1:
            arm = common.pop()
            returning = arrival.source == arm
            matches = [e for e in outputs if (e.target != arm) == returning]
            if len(matches)==1:
                edge = matches[0]
                expected = "reflected" if returning else "transmitted"
                if edge.exit_port not in ("auto", expected):
                    raise ValueError(f"set Source Exit to {expected} for this pass.")
                if edge.id in lines:
                    turn = abs(remainder(lines[edge.id].angle()-lines[arrival.id].angle(),360))
                    if abs(turn-(90 if returning else 0)) > 1:
                        raise ValueError("draw a straight outbound arm and a 90° return exit.")
                return matches
    raise ValueError("ambiguous inputs. Separate the beams before continuing.")


def trace_axis(project, lines, overrides, axis, hits, samples, replay=None):
    incoming, outgoing = defaultdict(list), defaultdict(list)
    for edge in project.beams.values():
        incoming[edge.target].append(edge)
        outgoing[edge.source].append(edge)
    parts = project.components
    issues, routes, visited = [], [], set()
    queue = deque()
    for k, part in parts.items():
        if component_symbol(part) not in SOURCES:
            continue
        label = part.display_label
        params = part.beam_parameters or {}
        if incoming[k]:
            issues.append(f"{label}: reverse or remove incoming beams at this source.")
        if not outgoing[k]:
            issues.append(f"{label}: connect an outgoing beam.")
            continue
        try:
            if params.get("conflict"):
                raise ValueError("conflicting legacy values")
            band = band_from(params)
            if band:
                nm = samples.get(k,band.ref)
                if not band.contains(nm):
                    raise ValueError(f"Select a wavelength in {band.limits}.")
                params = dict(params,nm=nm)
                label += ' · ' + band.caption(nm)
            t = source_q(params)
            s = source_q(dict(params, diameter=params.get("diameter_s",params.get("diameter")),
                              waist_mm=params.get("waist_s",params.get("waist_mm",0))))
            q = (t,s)[axis]
        except ValueError as exc:
            issues.append(f"{label}: {exc} Set wavelength and waist Ø in Properties.")
            continue
        queue.append((k, params["nm"], q, [], label))

    waiting = defaultdict(list)
    # A replacement wavelength needs its own upstream q, including dispersion.
    # Reuse matching arrivals across branches. Replay never triggers another replay.
    cache = {}

    def launch(edge, nm, q, path, branch, output_band=None):
        line = lines[edge.id]
        src, dst = parts[edge.source], parts[edge.target]
        kind = component_symbol(src)
        band = path[-1].band if path else None
        if kind in SOURCES:
            band = band_from(src.beam_parameters or {})
            if band:
                band = replace(band,origin=edge.source)
        elif kind=="filter":
            cfg = src.beam_parameters or {}
            if replay is not None:
                replay[path[-1].edge] = (nm,q,path,branch)
            band = passband(cfg,band)
            auto = band and not band.contains(nm) and band.origin not in samples and replay is None
            if auto:
                selected = band.default_nm
                seed = band.paired(selected)
                key = (band.origin,seed)
                if key not in cache:
                    arrivals = {}
                    _,errors = trace_axis(project,lines,overrides,axis,hits,
                                          {**samples,band.origin:seed},arrivals)
                    cache[key] = arrivals,errors
                arrivals,errors = cache[key]
                arrival = arrivals.get(path[-1].edge)
                if not arrival or not isclose(arrival[0],selected,abs_tol=1e-6):
                    reason = next((msg for msg in errors if "dispersion range" in msg),"Check upstream optics.")
                    raise ValueError(f"Cannot trace {selected:g} nm. {reason}")
                nm,q,path,branch = arrival
            if not band or not band.contains(nm):
                passband(cfg,band,nm)
            if band:
                branch += f" / {src.display_label} {band.limits}"
                if auto:
                    branch += f" (auto {nm:g} nm)"
        elif kind in MEDIA and (src.beam_parameters or {}).get("process"):
            if src.beam_parameters["process"]==OPA:
                band = output_band
            elif src.beam_parameters["process"]==WLG:
                band = replace(band_from(src.beam_parameters,wlg=True),origin=edge.source)
                if path[-1].visit==3:
                    path = path[:-1]+[replace(path[-1],band=band)]
            elif path[-1].visit!=4:
                band = None
        left = thickness(src)/2 if component_symbol(src) in MEDIA else 0
        right = thickness(dst)/2 if component_symbol(dst) in MEDIA else 0
        length = line.length()-left-right
        if length <= 1e-6:
            raise ValueError("Medium extends beyond the adjacent segment.")
        start = path[-1].start+path[-1].length if path else 0
        lens_id = ""
        if edge.id in hits:
            if hits[edge.id] is False:
                raise ValueError("Check shared lens position, focal length and aperture.")
            if hits[edge.id] is None:
                raise ValueError("Multiple shared lenses on this pair. Use one shared lens.")
            lens_id, position, height = hits[edge.id]
            lens = parts[lens_id]
            cfg = lens.beam_parameters
            first = position-left
            if min(first,length-first)<=1e-6:
                raise ValueError("Move the shared lens outside the medium.")
            f = number(overrides[lens_id] if overrides and lens_id in overrides else optical_value(lens,"f",nm),"shared focal length",True)
            if abs(f)<1e-6:
                raise ValueError("Set a nonzero shared focal length.")
            path = path+[Span(edge.id,6,first,start,q,nm,1,left,lens_id=lens_id,band=band)]
            q += first
            if 2*height+diameter(q,nm)>float(cfg["aperture"]):
                issues.append(f"{lens.display_label} ({src.display_label}): beam exceeds clear Ø. Profile ignores clipping.")
            q = 1/(1/q-1/f)
            length -= first
            start += first
            left = position
        span = Span(edge.id,1,length,start,q,nm,1,left,lens_id=lens_id,band=band)
        visited.add(edge.id)
        queue.append((edge.target,nm,q+length,path+[span],branch))

    while queue:
        k, nm, q, path, name = queue.popleft()
        part = parts[k]
        label = part.display_label
        kind = component_symbol(part)
        edges = outgoing[k]
        opa = kind in MEDIA and (part.beam_parameters or {}).get("process")==OPA
        if opa:
            try:
                ports = opa_ports(part,incoming[k],edges)
            except ValueError as exc:
                message = f"{label}: {exc}"
                if message not in issues:
                    issues.append(message)
                routes.append(Route(f"{name} → {label} input",nm,path))
                continue
            # Residual pump transmission is independent of seed availability.
            if path[-1].edge==ports["pump"]:
                edge = project.beams[ports["residual"]]
                try:
                    if edge.id in visited or any(project.beams[s.edge].source==edge.target for s in path):
                        raise ValueError("Break the conversion loop.")
                    if edge.id not in lines or component_symbol(parts[edge.target]) in SOURCES:
                        raise ValueError("Connect a placed output optic.")
                    out,exit_q,history,branch,band = opa_output(part,[(nm,q,path,name),None],"residual",edge)
                    launch(edge,out,exit_q,history,branch,band)
                except ValueError as exc:
                    issues.append(f"{label} → {parts[edge.target].display_label}: {exc}")
            edges = [edge for edge in edges if edge.id!=ports["residual"]]
        if kind in MEDIA and edges:
            waiting[k].append((nm,q,path,name))
            if len(waiting[k]) < len(incoming[k]):
                continue
            parents = waiting.pop(k)
            if (part.beam_parameters or {}).get("process")==5:
                parents.sort(key=lambda item: (parts[project.beams[item[2][-1].edge].source].display_label,
                                               item[2][-1].edge))
            if opa:
                by_id = {p[2][-1].edge:p for p in parents}
                parents = [by_id[ports[role]] for role in ("pump","seed")]
                roles = {ports[role]:role for role in OPA_OUTPUTS}
            represented = {ports["pump"]} if opa and ports["residual"] in visited else set()
            extra = {}
            for edge in edges:
                try:
                    if edge.id in visited or any(project.beams[s.edge].source == edge.target
                                                  for parent in parents for s in parent[2]):
                        raise ValueError("Break the conversion loop.")
                    if edge.id not in lines or component_symbol(parts[edge.target]) in SOURCES:
                        raise ValueError("Connect a placed output optic.")
                    if opa:
                        role = roles[edge.id]
                        out,exit_q,history,branch,band = opa_output(part,parents,role,edge)
                        launch(edge,out,exit_q,history,branch,band)
                        represented.add(ports["seed"])
                        continue
                    out, exit_q, history, branch, other_inputs = convert(part,parents,edge,samples.get(k))
                    launch(edge,out,exit_q,history,branch)
                    for other in other_inputs:
                        extra[other[2][-1].edge] = other
                    represented.add(history[-1].edge if history[-1].visit != 3 else history[-2].edge)
                except ValueError as exc:
                    issues.append(f"{label} → {parts[edge.target].display_label}: {exc}")
            for wave,_,spans,title in parents:
                if spans[-1].edge in extra:
                    _,_,extended,_ = extra[spans[-1].edge]
                    routes.append(Route(f"{title} → {label} generation ({wave:g} nm)",wave,extended))
                elif spans[-1].edge not in represented:
                    routes.append(Route(f"{title} → {label} input ({wave:g} nm)",wave,spans))
            continue
        reason = None
        if path and edges:
            try:
                edges = pass_exits(kind, project.beams[path[-1].edge], incoming[k], edges, lines)
            except ValueError as exc:
                issues.append(f"{label}: {exc}")
                routes.append(Route(f"{name} → {label}", nm, path))
                continue
        if kind in TERMINALS and edges:
            reason = "remove outgoing beams from this terminal."
        elif edges and kind not in SOURCES | SPLITTERS | INLINE | CURVED | RETROREFLECTORS | {"mirror", "cvbg"}:
            reason = f"{kind} propagation is unsupported. End the beam here or start a Beam Entry."
        elif len(edges)>1 and kind not in SPLITTERS:
            reason = "multiple outputs. Use a beam splitter with explicit exits."
        elif kind in ("lens","cylindrical_lens") and path:
            params = part.beam_parameters or {}
            try:
                f = number(overrides[k] if overrides and k in overrides else optical_value(part,"f",nm), "focal length")
                if abs(f)<1e-6 or params.get("conflict"):
                    raise ValueError
                aperture = params.get("aperture")
                if aperture and diameter(q,nm)>aperture:
                    issues.append(f"{label}: beam exceeds clear Ø. Profile ignores clipping.")
                if kind == "lens" or axis == params.get("cylinder_axis",0):
                    q = 1 / (1/q - 1/f)
            except ValueError as exc:
                reason = str(exc) or "set a nonzero focal length in Properties."
        if reason:
            issues.append(f"{label}: {reason}")
        exits = {}
        for edge in edges:
            port = edge.exit_port
            if kind in SPLITTERS and port == "auto" and path and edge.id in lines:
                turn = abs(remainder(lines[edge.id].angle()-lines[path[-1].edge].angle(),360))
                if turn <= 1:
                    port = "transmitted"
                elif abs(turn-90) <= 1:
                    port = "reflected"
            exits[edge.id] = port
        counts = Counter(exits.values())
        advanced = False
        for edge in ([] if reason else edges):
            target = parts[edge.target]
            line = lines.get(edge.id)
            port = exits[edge.id]
            message = None
            expected = nm
            if path and path[-1].band:
                expected = path[-1].band.ref
            elif kind in SOURCES:
                expected = (part.beam_parameters or {}).get("nm",nm)
            if edge.id in visited:
                message = "loop detected. Break the return connection."
            elif line is None or not isfinite(line.length()) or line.length()<1e-6:
                message = "place both components at distinct Layout positions."
            elif kind in SPLITTERS and (port not in ("reflected","transmitted") or counts[port]>1):
                message = "check Source Exit and alignment. Use one straight and one 90° output."
            elif edge.wavelength_nm and not isclose(expected,edge.wavelength_nm,abs_tol=1e-6):
                message = f"beam is {edge.wavelength_nm:g} nm. Set {expected:g} nm or leave it blank."
                if component_symbol(target) in MEDIA:
                    message += " Set the generated wavelength on the crystal output."
            elif component_symbol(target) in SOURCES:
                message = "a source cannot be a target."
            elif path:
                turn = abs(remainder(line.angle()-lines[path[-1].edge].angle(),360))
                if (kind in INLINE or port=="transmitted" and kind in SPLITTERS) and turn>1:
                    message = "align the transmitted beam within 1° of the incoming axis."
                elif kind in SPLITTERS and port=="reflected" and abs(turn-90)>1:
                    message = "draw a 90° reflected cube exit (±1°)."
                elif kind in RETROREFLECTORS | {"cvbg"} and abs(180-turn)>1:
                    message = "align the return antiparallel to the input (±1°)."
                elif kind=="mirror" and turn<1e-6:
                    message = "draw the reflected direction."
            if not message and kind in CURVED and path:
                params = part.beam_parameters or {}
                try:
                    f = mirror_foci(kind,params,turn)[axis]
                    if params.get("aperture") and diameter(q,nm) > params["aperture"] * (
                            1 if axis else cos(radians((180-turn)/2))):
                        issues.append(f"{label}: projected footprint exceeds clear aperture.")
                    q = 1 / (1/q - 1/f)
                except ValueError as exc:
                    message = f"{exc} Check Properties."
            if message:
                issues.append(f"{label} → {target.display_label}: {message}")
                continue
            branch = name + (f" / {label} {port}" if kind in SPLITTERS else "")
            try:
                if kind in RETROREFLECTORS:
                    previous = path[-1]
                    gap = line.p1() - lines[previous.edge].p2()
                    length = (gap.x()**2+gap.y()**2)**0.5
                    if not isfinite(length) or length < 1e-6:
                        raise ValueError("use separate input and return ports on the reflector.")
                    internal = Span(edge.id,5,length,previous.start+previous.length,q,nm,
                                    return_from=previous.edge,band=previous.band)
                    launch(edge,nm,q+length,path+[internal],branch)
                else:
                    launch(edge,nm,q,path,branch)
                advanced = True
            except ValueError as exc:
                issues.append(f"{label} → {target.display_label}: {exc}")
        if not advanced and path:
            routes.append(Route(f"{name} → {label}", nm, path))
    for k, parents in waiting.items():
        part = parts[k]
        ports = part.opa_ports if (part.beam_parameters or {}).get("process")==OPA else None
        missing = ""
        if ports:
            missing = "Seed " if parents[0][2][-1].edge==ports["pump"] else "Pump "
        issues.append(f"{part.display_label}: missing upstream {missing}parent beam. Check each source.")
        for wave,_,spans,title in parents:
            if ports and ports["residual"] in visited and spans[-1].edge==ports["pump"]:
                continue
            routes.append(Route(f"{title} → {parts[k].display_label} input",wave,spans))
    reachable = {k for k,v in parts.items() if component_symbol(v) in SOURCES}
    todo = list(reachable)
    while todo:
        for edge in outgoing[todo.pop()]:
            if edge.target not in reachable:
                reachable.add(edge.target)
                todo.append(edge.target)
    for k in outgoing:
        if outgoing[k] and k not in reachable:
            issues.append(f"{parts[k].display_label}: no upstream source. Check direction, gaps or cycles.")
    if not routes and not issues:
        issues.append("Add a Light Source or Beam Entry and connect a beam.")
    return routes, issues
