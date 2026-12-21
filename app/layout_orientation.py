"""Orient calibrated optics to their neighbors in the table plane."""

from dataclasses import dataclass, replace
from math import atan2, cos, degrees, pi, radians, remainder, sin, sqrt

import numpy as np

from cad_assets import Alignment
from mirror_assembly import source_frame
from placement_geometry import rotate_xy, table_point
from project import LAYOUT_INLINE_SYMBOLS, LAYOUT_SPLITTER_SYMBOLS, OPTICAL_REFERENCE
from schematic_symbols import component_symbol


ALIGNMENT_TOLERANCE_DEG = 1.0


def neighboring_point(geometries, placements, neighbor, port):
    adjacent = geometries.get(neighbor)
    contact = adjacent.contact_point(port) if adjacent is not None else None
    if contact is None:
        raise ValueError("The neighboring components need calibrated optical points.")
    return np.asarray(table_point(contact, placements[neighbor], adjacent.optical_point)[:2])


def reflected_target(origin, upstream, targets):
    """Identify a fold when the other branch is a clear forward continuation."""
    incoming = np.asarray(origin) - upstream
    length = np.linalg.norm(incoming)
    if length <= 1e-6:
        return None
    turns = {}
    for key, target in targets.items():
        outgoing = np.asarray(target) - origin
        distance = np.linalg.norm(outgoing)
        if distance <= 1e-6:
            return None
        turns[key] = float(incoming @ outgoing / (length * distance))
    folded = [key for key, cosine in turns.items() if cosine <= cos(radians(40))]
    if len(folded) == 1 and all(cosine >= cos(radians(25)) for key, cosine in turns.items() if key != folded[0]):
        return folded[0]
    return None


def mirror_placement(project, geometries, key, pose, *, placements=None):
    if placements is None:
        placements = project.placements
    incoming = [beam for beam in project.beams.values() if beam.target == key]
    outputs = [beam for beam in project.beams.values() if beam.source == key]
    reflected = [beam for beam in outputs if beam.exit_port == "reflected"]
    outgoing = reflected or [beam for beam in outputs if beam.exit_port == "auto"]
    sources = {beam.source for beam in incoming}
    targets = {beam.target for beam in outgoing}
    if reflected and len(targets) > 1:
        raise ValueError("Mark the desired beam's Source Exit as Reflected in Schematic Properties.")
    if len(sources) != 1 or not targets or not (sources | targets) <= placements.keys():
        raise ValueError("Place an incoming neighbor and a reflected neighbor before aiming the mirror.")

    geometry = geometries.get(key)
    if geometry is None or geometry.optical_point is None:
        raise ValueError("The mirror needs a calibrated reflecting surface and optical point.")
    part = project.components[key]
    optic = next((piece for piece in geometry.pieces if piece.model is part), None)
    face = source_frame(optic.asset, "reflecting_surface") if optic is not None else None
    if face is None:
        raise ValueError("The mirror needs a calibrated reflecting surface and optical point.")
    face_point, face_normal, _ = face
    normal = optic.basis @ np.asarray(face_normal)
    normal /= np.linalg.norm(normal)
    pivot = np.asarray(geometry.optical_point)
    horizontal = np.linalg.norm(normal[:2])
    if horizontal <= 1e-9 or abs((pivot - optic.transform(face_point)) @ normal) > 0.1:
        raise ValueError("The mirror needs an in-plane normal and an optical point on its reflecting surface.")

    upstream = [neighboring_point(geometries, placements, beam.source, beam.exit_port) for beam in incoming]
    if not np.allclose(upstream, upstream[0], rtol=0, atol=0.01):
        raise ValueError("Choose a single incident optical position before aiming the mirror.")
    downstream = {beam.target: neighboring_point(geometries, placements, beam.target, project.beam_input_port(beam))
                  for beam in outgoing}
    target = next(iter(targets)) if len(targets) == 1 else None
    if target is None:
        schematic = {part_id: np.asarray((project.components[part_id].x, project.components[part_id].y))
                     for part_id in targets | sources | {key}}
        target = reflected_target(schematic[key], schematic[incoming[0].source],
                                  {neighbor: schematic[neighbor] for neighbor in targets})
        if target is None:
            origin = table_point(geometry.optical_point, pose, geometry.optical_point)[:2]
            target = reflected_target(origin, upstream[0], downstream)
        if target is None:
            raise ValueError("Mark the desired beam's Source Exit as Reflected in Schematic Properties.")
    endpoints = np.asarray((upstream[0], downstream[target]))

    # For a planar reflection, incoming and reflected rays meet on the same face.
    branch = next(beam for beam in outgoing if beam.target == target)
    reflection = np.asarray(geometry.contact_point(branch.exit_port))
    if (abs((reflection - optic.transform(face_point)) @ normal) > 0.1
            or np.linalg.norm(reflection - geometry.contact_point("input")) > 0.1):
        raise ValueError("The incoming and reflected ports must meet at the calibrated mirror surface.")

    anchor = np.array((pose.x_mm, pose.y_mm))
    offset = (reflection - pivot)[:2] if pose.reference == OPTICAL_REFERENCE else reflection[:2]
    solved = reflection_yaw(anchor, offset, normal[:2] / horizontal, endpoints, radians(pose.yaw_deg))
    if solved is None:
        raise ValueError("No front-facing reflection fits these positions in the table plane.")
    return replace(pose, yaw_deg=round(degrees(solved), 2))


@dataclass(frozen=True)
class PortRay:
    role: str
    offset: np.ndarray
    direction: np.ndarray
    target: np.ndarray

    def candidate_yaws(self):
        """Find rotations that put the target on the outward ray from this port."""
        side = np.array((-self.direction[1], self.direction[0]))
        cross_offset = float(self.offset @ side)
        along_offset = self.offset @ self.direction
        # In the rotated optic frame the target is on both the ray and a circle
        # around the saved placement reference.
        distance_squared = float(self.target @ self.target)
        squared = distance_squared - cross_offset**2
        if distance_squared <= 1e-12 or squared < -1e-12 * max(1, distance_squared):
            return ()
        parallel = sqrt(max(0, squared))
        bearing = atan2(self.target[1], self.target[0])
        yaws = []
        for along in (parallel, -parallel):
            if along - along_offset > 1e-6:
                point = along * self.direction + cross_offset * side
                yaws.append(round(remainder(degrees(bearing - atan2(point[1], point[0])), 360), 2))
        return yaws

    def error_degrees(self, yaw):
        dx, dy = np.asarray(rotate_xy(*self.target, -yaw)) - self.offset
        if dx * dx + dy * dy <= 1e-12:
            return 180.0
        ax, ay = self.direction
        return abs(degrees(atan2(ax * dy - ay * dx, ax * dx + ay * dy)))


def alignment_axis(part, geometry, role):
    normal = geometry.port_normals.get(role)
    if normal is None and role == "transmitted":
        normal = geometry.port_normals.get("output")
    if normal is None and component_symbol(part) in LAYOUT_INLINE_SYMBOLS and role != "reflected":
        opposite = ("output", "transmitted") if role == "input" else ("input",)
        for name in opposite:
            if name in geometry.port_normals:
                normal = -np.asarray(geometry.port_normals[name])
                break
        if normal is None:
            optic = next((piece for piece in geometry.pieces if piece.model is part), None)
            if optic is not None:
                back = source_frame(optic.asset, "back_face")
                forward = (-np.asarray(back[1]) if back is not None else
                           Alignment.from_json(optic.asset["alignment"]).rotation()[0])
                normal = optic.basis @ (forward if role != "input" else -forward)
    if normal is None:
        raise ValueError(f"The model needs a calibrated {role} direction.")
    direction = np.asarray(normal, dtype=float)
    length = np.linalg.norm(direction[:2])
    if length <= 1e-9 or abs(direction[2]) > 1e-3 * length:
        raise ValueError(f"The {role} port points outside the table plane.")
    return direction[:2] / length


def align_placement(project, geometries, key, pose, *, placements=None):
    """Align the inlet or a known outlet, then check the remaining connections."""
    if placements is None:
        placements = project.placements
    part = project.components[key]
    geometry = geometries.get(key)
    if geometry is None or geometry.optical_point is None:
        raise ValueError("The component needs a calibrated optical point and direction.")
    splitter = component_symbol(part) in LAYOUT_SPLITTER_SYMBOLS
    incoming = [("input", beam.source, beam.exit_port) for beam in project.beams.values()
                if beam.target == key and beam.source in placements and project.beam_input_port(beam) == "input"]
    outgoing = [("output" if beam.exit_port == "auto" else beam.exit_port, beam.target, project.beam_input_port(beam))
                for beam in project.beams.values() if beam.source == key and beam.target in placements]
    center = np.asarray(geometry.optical_point[:2] if pose.reference == OPTICAL_REFERENCE else (0, 0))
    anchor = np.array((pose.x_mm, pose.y_mm))
    messages, rays = [], []
    for role, neighbor, neighbor_port in incoming + outgoing:
        if splitter and role == "output" and role not in geometry.port_normals:
            messages.append("Set each splitter beam’s Source Exit to Reflected or Transmitted to check that branch.")
            continue
        try:
            normal = alignment_axis(part, geometry, role)
            target = neighboring_point(geometries, placements, neighbor, neighbor_port) - anchor
        except ValueError as error:
            messages.append(str(error))
            continue
        offset = np.asarray(geometry.contact_point(role)[:2]) - center
        rays.append(PortRay(role, offset, normal, target))
    if not rays:
        raise ValueError(messages[0] if messages else "Place a connected component before aligning this optic.")

    primary = rays[0]
    candidates = primary.candidate_yaws()
    if not candidates:
        raise ValueError(f"No forward {primary.role} direction fits these positions.")
    same_port = [ray for ray in rays if ray.role == primary.role]
    viable = [yaw for yaw in candidates if all(ray.error_degrees(yaw) <= ALIGNMENT_TOLERANCE_DEG
                                               for ray in same_port)]
    if not viable:
        raise ValueError(f"The {primary.role} beams do not share an axis.")
    yaw = min(viable, key=lambda value: (round(sum(ray.error_degrees(value) for ray in rays), 2),
                                         abs(remainder(value - pose.yaw_deg, 360))))
    for ray in rays:
        error = ray.error_degrees(yaw)
        if error > ALIGNMENT_TOLERANCE_DEG:
            messages.append(f"{ray.role.capitalize()} beam is {error:.1f}° off the port axis.")
    return replace(pose, yaw_deg=yaw), " ".join(dict.fromkeys(messages))


def reflection_yaw(anchor, pivot, normal, endpoints, current):
    if np.linalg.norm(pivot) <= 1e-9:
        rays = endpoints - anchor
        lengths = np.linalg.norm(rays, axis=1)
        if np.any(lengths <= 1e-6):
            return None
        bx, by = (rays / lengths[:, None]).sum(axis=0)
        if np.hypot(bx, by) <= 1e-5:
            return None
        nx, ny = normal
        return atan2(nx * by - ny * bx, nx * bx + ny * by)

    def residual(angle):
        c, s = cos(angle), sin(angle)
        rotation = np.array(((c, -s), (s, c)))
        rays = endpoints - (anchor + rotation @ pivot)
        lengths = np.linalg.norm(rays, axis=1)
        if np.any(lengths <= 1e-6):
            return np.nan, 0.0
        to_source, to_target = rays / lengths[:, None]
        bisector = to_source + to_target
        nx, ny = rotation @ normal
        return nx * bisector[1] - ny * bisector[0], nx * bisector[0] + ny * bisector[1]

    # The offset optical point turns with the mount, so the ray bisector is a function of yaw.
    angles = np.linspace(-pi, pi, 181)
    crosses = [residual(angle)[0] for angle in angles]
    roots = [angle for angle, cross in zip(angles, crosses) if abs(cross) <= 1e-8]
    for lower, upper, left, right in zip(angles, angles[1:], crosses, crosses[1:]):
        if not (left < 0 < right or right < 0 < left):
            continue
        for _ in range(25):
            midpoint = (lower + upper) / 2
            cross, _ = residual(midpoint)
            if left * cross > 0:
                lower, left = midpoint, cross
            else:
                upper = midpoint
        roots.append((lower + upper) / 2)

    valid = []
    for angle in roots:
        cross, front = residual(angle)
        if front > 1e-5 and abs(cross) <= 1e-6 * front:
            valid.append(angle)
    if valid:
        return min(valid, key=lambda angle: abs(remainder(angle - current, 2 * pi)))
    return None
