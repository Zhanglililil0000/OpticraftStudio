"""Read-only optical diagnostics on the same contact geometry as Layout."""
from collections import defaultdict
from copy import copy
from math import atan2, cos, degrees, sin, radians, remainder, dist, fsum

from beam_paths import path_contacts
from board_view import BoardView
from layout_orientation import mirror_placement, align_placement, ALIGNMENT_TOLERANCE_DEG
from library_types import MOUNTABLE_MIRRORS
from placement_geometry import rotate_xy, table_point
from project import BeamPath, LAYOUT_AIM_SYMBOLS
from schematic_symbols import component_symbol


def port_checks(project, geometries):
    """Compare each placed beam against outward port axes, including retraced splitter arms."""
    for beam in project.beams.values():
        endpoints = [(beam.source, "output" if beam.exit_port == "auto" else beam.exit_port),
                     (beam.target, project.beam_input_port(beam))]
        if any(k not in project.placements or k not in geometries or geometries[k].optical_point is None
               for k, _ in endpoints):
            continue
        points = [table_point(geometries[k].contact_point(role), project.placements[k],
                              geometries[k].optical_point)[:2] for k, role in endpoints]
        for i, (key, role) in enumerate(endpoints):
            if component_symbol(project.components[key]) in MOUNTABLE_MIRRORS:
                continue  # A reflecting surface normal is not a propagation axis.
            normals = geometries[key].port_normals
            axis = normals.get(role)
            if axis is None and role == "transmitted":
                axis = normals.get("output")
            if axis is None or abs(axis[2]) > 1e-3:
                continue
            dx, dy = (a-b for a, b in zip(points[1-i], points[i]))
            if abs(dx)+abs(dy) < 1e-8:
                continue
            x, y = rotate_xy(axis[0], axis[1], project.placements[key].yaw_deg)
            error = degrees(atan2(x*dy-y*dx, x*dx+y*dy))
            if abs(error) > ALIGNMENT_TOLERANCE_DEG:
                yield dict(kind="Check port direction", keys=[key, endpoints[1-i][0]], beam=beam.id,
                           port=role, error_deg=error, detail=f"{role} axis to neighbor: {error:+.2f}°")


def alignment_report(project, geometries):
    rows = []
    for key, pose in project.placements.items():
        part = project.components[key]
        symbol = component_symbol(part)
        if symbol not in LAYOUT_AIM_SYMBOLS:
            continue
        row = dict(component=key, yaw_deg=pose.yaw_deg)
        rows.append(row)
        try:
            if symbol in MOUNTABLE_MIRRORS:
                target, warning = mirror_placement(project, geometries, key, pose), ""
            else:
                target, warning = align_placement(project, geometries, key, pose)
        except ValueError as exc:
            row.update(status="unresolved", reason=str(exc))
            continue
        delta = remainder(target.yaw_deg - pose.yaw_deg, 360)
        row.update(target_yaw_deg=target.yaw_deg, correction_deg=delta, warning=warning,
                   status="review" if warning or abs(delta) > ALIGNMENT_TOLERANCE_DEG else "aligned")
        if (abs(delta) > ALIGNMENT_TOLERANCE_DEG and not warning and not project.movement_lock(key)
                and not project.stage_for(key) and key not in project.auto_aim_components):
            row["place"] = dict(component=key, yaw_deg=target.yaw_deg)
    return rows


def route(project, catalog, visits):
    if (not isinstance(visits, list) or not 2 <= len(visits) <= 256
            or any(not isinstance(k, str) or k not in project.components for k in visits)):
        raise ValueError("Supply 2–256 ordered component IDs, repeating visits on return passes.")
    temp = copy(project)
    temp.beam_paths = {"route": BeamPath("route", "route", tuple(visits))}
    points, anchors = path_contacts(temp, catalog)
    links = defaultdict(list)
    for b in project.beams.values():
        links[b.source, b.target].append(b)
    segments = []
    for start, end in zip(visits, visits[1:]):
        beams = links[start, end]
        ports = {(b.exit_port, project.beam_input_port(b)) for b in beams}
        issues = []
        if not beams:
            issues.append("missing_directed_beam")
        if len(ports) > 1:
            issues.append("ambiguous_ports")
        if start not in points or end not in points:
            issues.append("unplaced")
        if start in anchors or end in anchors:
            issues.append("uncalibrated_anchor")
        segment = dict(source=start, target=end, beam_ids=[b.id for b in beams], issues=issues)
        if not issues:
            out, entry = next(iter(ports))
            for key, port in ((start, out), (end, entry)):
                if port == "auto" and component_symbol(project.components[key]) in ("pbs", "splitter"):
                    issues.append("unspecified_splitter_exit")
            a, b = points[start][out], points[end][entry]
            segment.update(exit=out, entry=entry, start_mm=a, end_mm=b, length_mm=dist(a, b))
        segments.append(segment)
    valid = not any(s["issues"] for s in segments)
    total = fsum(s["length_mm"] for s in segments) if valid else None
    return dict(visits=visits, segments=segments, geometric_mm=total)


def compare(project, catalog, visits, reference=None):
    result = dict(path=route(project, catalog, visits),
                  basis="2D distances between ports. Excludes internal propagation, refractive index and group delay.")
    if reference is not None:
        other = result["reference"] = route(project, catalog, reference)
        if visits[0] != reference[0] or visits[-1] != reference[-1]:
            raise ValueError("Compare routes with matching first and last components.")
        a, b = result["path"]["geometric_mm"], other["geometric_mm"]
        result["difference_mm"] = a-b if a is not None and b is not None else None
    return result


def solve_travel(project, catalog, visits, stage, delta_mm, aim):
    """Minimize the convex sum of translated segment lengths, then bisect each side."""
    from project_api import prepare, number
    delta = number(delta_mm)
    if not isinstance(stage, str) or not project.stage_payloads.get(stage) or project.movement_lock(stage):
        raise ValueError("Choose an unlocked stage with mounted optics.")
    data = route(project, catalog, visits)
    if data["geometric_mm"] is None or abs(delta) < 1e-6:
        raise ValueError("Use a fully placed and calibrated directed path and a nonzero distance change.")
    payloads = set(project.stage_payloads[stage])
    if stage in visits or not payloads.intersection(visits):
        raise ValueError("Use optical payload IDs on the route, not the mechanical stage.")
    view = BoardView(catalog=catalog)
    try:
        view.refresh_footprints(project)
        travel = getattr(view.geometries.get(stage), "stage_travel", None)
    finally:
        view.deleteLater()
    if not travel:
        raise ValueError("Stage travel is not calibrated.")
    pose = project.placements[stage]
    angle = radians(pose.yaw_deg)
    axis = cos(angle), sin(angle)
    target = data["geometric_mm"] + delta
    current = pose.stage_position_mm

    def length(position):
        dx, dy = (v*(position-current) for v in axis)

        def shifted(key, xy):
            return (xy[0]+dx, xy[1]+dy) if key in payloads else xy

        return fsum(dist(shifted(s["source"], s["start_mm"]), shifted(s["target"], s["end_mm"]))
                    for s in data["segments"])

    lo, hi = travel.min_mm, travel.max_mm
    for _ in range(55):
        a, b = (2*lo+hi)/3, (lo+2*hi)/3
        if length(a) <= length(b):
            hi = b
        else:
            lo = a
    middle = (lo+hi)/2
    roots = []
    for end in (travel.min_mm, travel.max_mm):
        if length(middle)-1e-8 <= target <= length(end)+1e-8:
            a, b = middle, end
            for _ in range(50):
                x = (a+b)/2
                if length(x) < target:
                    a = x
                else:
                    b = x
            roots.append((a+b)/2)
    for x in sorted(roots, key=lambda value: abs(value-current)):
        x = round(x, 9)
        placement = dict(component=stage, stage_position_mm=x)
        try:
            draft, _ = prepare(project, catalog, {"place": [placement]}, aim)
        except ValueError:
            continue
        achieved = route(draft, catalog, visits)["geometric_mm"]
        if achieved is not None and abs(achieved-target) < 1e-5:
            return dict(place=placement, previous_mm=current, movement_mm=x-current,
                        geometric_before_mm=data["geometric_mm"], geometric_after_mm=achieved,
                        warning="Geometric length only. Review alignment and collisions before applying.")
    raise ValueError("No verified solution within travel and board limits for this geometry.")


def propagate(window):
    module = window.preferences.module
    if module is None:
        raise ValueError("Install and enable BeamPropagation in Manage DLCs first.")
    view = BoardView(catalog=window.catalog)
    try:
        view.refresh_footprints(window.project)
        view.render_project(window.project, None)
        overlay = module.beam_overlay
        routes, issues = overlay.propagate(window.project, overlay.propagation_lines(view),
                                           planes=overlay.lens_planes(view), samples=dict(window.samples))
        results = []
        for r in routes:
            spans = []
            for s in r.spans:
                waists = {}
                for index, q in enumerate((s.q, s.sagittal)):
                    if 0 <= -q.real <= s.length:
                        waists[("tangential", "sagittal")[index]] = dict(
                            from_span_start_mm=-q.real, diameter_mm=s.widths(-q.real)[index])
                spans.append(dict(beam=s.edge, visit=s.visit, length_mm=s.length, wavelength_nm=s.nm,
                                  refractive_index=s.n, return_from=s.return_from,
                                  offset_mm=s.offset_mm, start_diameter_mm=s.widths(0),
                                  end_diameter_mm=s.widths(s.length), waists=waists))
            results.append(spans)
        return dict(routes=results, issues=issues, diameter_axes=["tangential", "sagittal"])
    finally:
        view.annotations.stop()
        view.deleteLater()


def diagram(window, view):
    """Use the desktop export renderers without exposing filesystem paths."""
    import base64
    from tempfile import TemporaryDirectory
    from pathlib import Path
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    from PySide6.QtGui import QImage
    from schematic_export import export_schematic
    from layout_export import export_layout

    with TemporaryDirectory() as folder:
        path = Path(folder) / "diagram.png"
        if view == "schematic":
            export_schematic(window.schematic.scene, path)
        elif view == "layout":
            board = BoardView(catalog=window.catalog)
            try:
                board.refresh_footprints(window.project)
                board.render_project(window.project, None)
                export_layout(board, path)
            finally:
                board.annotations.stop()
                board.deleteLater()
        else:
            raise ValueError("Choose schematic or layout.")
        image = QImage(str(path))
        if max(image.width(), image.height()) > 1800:
            image = image.scaled(1800, 1800, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        output = QBuffer()
        output.open(QIODevice.WriteOnly)
        if not image.save(output, "PNG"):
            raise ValueError("Diagram rendering failed.")
        return dict(png=base64.b64encode(bytes(output.data())).decode("ascii"))
