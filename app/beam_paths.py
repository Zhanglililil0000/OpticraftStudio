"""Geometric lengths along explicit, ordered visits in the board plane."""

from dataclasses import dataclass
from math import dist, fsum, isfinite

from mirror_assembly import assembly_models
from placement_geometry import table_point

@dataclass(frozen=True)
class Segment:
    length_mm: float | None
    connected: bool


@dataclass(frozen=True)
class PathLength:
    segments: tuple[Segment, ...]
    anchors: int

    @property
    def total_mm(self):
        if not self.segments or any(segment.length_mm is None for segment in self.segments):
            return None
        return fsum(segment.length_mm for segment in self.segments)

    @property
    def missing_links(self):
        return sum(not segment.connected for segment in self.segments if segment.length_mm is not None)


def path_contacts(project, catalog):
    used = {key for path in project.beam_paths.values() for key in path.component_ids}
    parts = [project.components[key] for key in used if key in project.placements]
    assets = catalog.cad_assets_for_parts(assembly_models(parts), include_mesh=False)
    if assets:
        try:
            from component_geometry import resolve_geometry
        except ImportError:
            assets = {}

    contacts = {}
    anchors = set()
    for part in parts:
        pose = project.placements[part.id]
        geometry = resolve_geometry(part, assets) if assets else None
        positions = {}
        for port in ("reference", "input", "auto", "reflected", "transmitted"):
            point = geometry.contact_point(port) if geometry is not None else None
            if point is not None:
                x, y, _ = table_point(point, pose, geometry.optical_point)
                if isfinite(x) and isfinite(y):
                    positions[port] = (x, y)
                    continue
            positions[port] = (pose.x_mm, pose.y_mm)
            anchors.add(part.id)
        contacts[part.id] = positions
    return contacts, anchors


def optical_points(project, catalog):
    contacts, anchors = path_contacts(project, catalog)
    return {key: points["reference"] for key, points in contacts.items()}, anchors


def compare_paths(project, catalog):
    points, anchors = path_contacts(project, catalog)
    connections = {}
    for beam in project.beams.values():
        connections.setdefault((beam.source, beam.target), set()).add(
            (beam.exit_port, project.beam_input_port(beam)))
    results = {}
    for path in project.beam_paths.values():
        segments = []
        for start, end in zip(path.component_ids, path.component_ids[1:]):
            length = None
            if start in points and end in points:
                ports = connections.get((start, end), ())
                port, entry = next(iter(ports)) if len(ports) == 1 else ("auto", "input")
                length = 0.0 if start == end else dist(points[start][port], points[end][entry])
            segments.append(Segment(length, start == end or (start, end) in connections))
        results[path.id] = PathLength(tuple(segments), len(anchors.intersection(path.component_ids)))
    return results
