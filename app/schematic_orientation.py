"""Align schematic symbols to edited beam connections in screen coordinates."""

from dataclasses import replace
from math import atan2, cos, degrees, hypot, radians, sin, sqrt

from reflectors import RETROREFLECTORS, RETURN_PITCH_MM
from schematic_symbols import component_symbol


INLINE_SYMBOLS = {
    "filter", "window", "mask", "cylindrical_lens",
    "lens", "plate", "hwp", "qwp", "aperture", "crystal", "nonlinear_crystal",
    "cuvette", "cvbg", "aom", "chopper", "shutter",
}
SOURCE_SYMBOLS = {"source", "beam_entry"}
MIRROR_SYMBOLS = {"mirror", "convex_mirror", "concave_mirror", "parabolic_mirror"}
RECEIVER_SYMBOLS = RETROREFLECTORS | {"detector", "beam_dump", "grating"}
SPLITTER_SYMBOLS = {"splitter", "pbs"}


def _travel_direction(source, target):
    dx, dy = target.x - source.x, target.y - source.y
    if component_symbol(source) in RETROREFLECTORS:
        angle = radians(source.schematic_angle_deg)
        dx += RETURN_PITCH_MM * sin(angle)
        dy -= RETURN_PITCH_MM * cos(angle)
    length = hypot(dx, dy)
    return (dx / length, dy / length) if length > 1e-9 else None


def _opposite(direction):
    return -direction[0], -direction[1]


def _common_direction(directions, *, axial=False):
    if not directions:
        return None
    dx, dy = directions[0]
    for vx, vy in directions[1:]:
        dot = dx * vx + dy * vy
        if (abs(dot) if axial else dot) < 1 - 1e-9:
            return None
    return dx, dy


def _angle(direction):
    # Qt rotates clockwise on the schematic, with positive y down.
    return degrees(atan2(direction[1], direction[0]))


def _mirror_angle(incoming, outgoing):
    incident = _common_direction(incoming)
    reflected = _common_direction(outgoing)
    if (incoming and incident is None) or (outgoing and reflected is None):
        return None
    if incident is None:
        front = reflected
    elif reflected is None:
        front = _opposite(incident)
    else:
        front = reflected[0] - incident[0], reflected[1] - incident[1]
        if hypot(*front) <= 1e-9:
            return None
    # The unrotated mirror glyph is a slash with its reflective face up and left.
    return _angle(front) + 135, 360


def _splitter_angle(incoming, outgoing):
    axis = _common_direction(incoming or outgoing)
    if axis is None:
        return None
    turn_sides = set()
    if incoming:
        for vx, vy in outgoing:
            cross = axis[0] * vy - axis[1] * vx
            if abs(cross) > sqrt(0.5):
                turn_sides.add(cross > 0)
    if len(turn_sides) > 1:
        return None
    if turn_sides:
        # The unrotated slash sends a rightward ray up. A quarter-turn sends it down.
        return _angle(axis) + (90 if True in turn_sides else 0), 180
    return _angle(axis), 90


def _symbol_angle(symbol, incoming, outgoing):
    if not (incoming or outgoing):
        return None
    if symbol in MIRROR_SYMBOLS:
        return _mirror_angle(incoming, outgoing)
    if symbol in SPLITTER_SYMBOLS:
        return _splitter_angle(incoming, outgoing)
    if symbol in INLINE_SYMBOLS:
        direction = _common_direction(incoming or outgoing, axial=True)
        return (_angle(direction), 180) if direction is not None else None
    if symbol in SOURCE_SYMBOLS:
        direction = _common_direction(outgoing or [_opposite(ray) for ray in incoming])
    elif symbol in RECEIVER_SYMBOLS:
        direction = _common_direction(incoming or [_opposite(ray) for ray in outgoing])
    elif symbol == "fiber":
        direction = _common_direction(incoming or outgoing)
    else:
        return None
    return (_angle(direction), 360) if direction is not None else None


def _orient_components(components, beams, affected):
    # Orient a return optic from its input first, so downstream components
    # see the rotated exit instead of aiming at the entrance.
    affected = set(affected)
    return_targets = {}
    for beam in beams.values():
        if component_symbol(components[beam.source]) in RETROREFLECTORS:
            return_targets.setdefault(beam.source, set()).add(beam.target)
    # Follow changing return ports transitively, independent of beam insertion order.
    pending = list(affected)
    while pending:
        source = pending.pop()
        for target in return_targets.get(source, ()):
            if target not in affected:
                affected.add(target)
                pending.append(target)
    rays = {key: ([], []) for key in affected & components.keys() if components[key].auto_orient}
    if not rays:
        return components
    components = components.copy()
    inputs = {key: [] for key in rays if component_symbol(components[key]) in RETROREFLECTORS}
    for beam in beams.values():
        if beam.target in inputs:
            inputs[beam.target].append(beam.source)
    # In a chain of return optics, resolve upstream ports before using them for
    # downstream input directions. A cyclic or ambiguous return path has no
    # unambiguous input orientation; keep its previously stored angle.
    pending_returns = set(inputs)
    while pending_returns:
        ready = {key for key in pending_returns if pending_returns.isdisjoint(inputs[key])}
        if not ready:
            break
        for key in ready:
            directions = [_travel_direction(components[source], components[key])
                          for source in inputs[key]]
            direction = _common_direction([ray for ray in directions if ray is not None])
            if direction:
                components[key] = replace(components[key], schematic_angle_deg=round(_angle(direction), 2))
        pending_returns.difference_update(ready)
    mirrors = {key for key in rays if component_symbol(components[key]) in MIRROR_SYMBOLS}
    marked = {beam.source for beam in beams.values() if beam.exit_port == "reflected"}
    for beam in beams.values():
        if beam.source not in rays and beam.target not in rays:
            continue
        direction = _travel_direction(components[beam.source], components[beam.target])
        if direction is None:
            continue
        if (beam.source in rays and (beam.source not in mirrors or beam.exit_port == "reflected"
                                    or (beam.source not in marked and beam.exit_port != "transmitted"))):
            rays[beam.source][1].append(direction)
        if beam.target in rays:
            rays[beam.target][0].append(direction)

    result = components.copy()
    for key, (incoming, outgoing) in rays.items():
        if key in inputs:
            # Return angles were resolved from the input, not from their own
            # angle-dependent output ports. Do not invalidate downstream rays.
            continue
        part = components[key]
        target = _symbol_angle(component_symbol(part), incoming, outgoing)
        if target is None:
            continue
        angle, period = target
        current = part.schematic_angle_deg
        # Choose the closest equivalent angle for symbols with rotational symmetry.
        change = (angle - current + period / 2) % period - period / 2
        if abs(change) >= 0.005:
            angle = round((current + change + 180) % 360 - 180, 2)
            result[key] = replace(part, schematic_angle_deg=angle)
    return result


def orient_schematic_edit(project, components, beams):
    """Use new geometry for affected symbols only, before recording the edit."""
    moved, affected = set(), set()
    for key, part in components.items():
        previous = project.components.get(key)
        if previous is None or previous is part:
            continue
        if (part.x, part.y) != (previous.x, previous.y):
            moved.add(key)
        if part.auto_orient and (not previous.auto_orient or component_symbol(part) != component_symbol(previous)):
            affected.add(key)
    for key in project.beams.keys() | beams.keys():
        old = project.beams.get(key)
        new = beams.get(key)
        prior_endpoints = (old.source, old.target) if old is not None else ()
        endpoints = (new.source, new.target) if new is not None else ()
        if (prior_endpoints != endpoints or moved.intersection(endpoints)
                or (old is not None and new is not None and old.exit_port != new.exit_port)):
            affected.update(prior_endpoints)
            affected.update(endpoints)
    return _orient_components(components, beams, affected)


def orient_schematic_project(project):
    """Align all auto-oriented symbols in a loaded project to its connected beams."""
    return _orient_components(project.components, project.beams, set(project.components))
