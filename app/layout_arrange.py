"""Initial board placements for schematic instances without a table position."""

from statistics import fmean

from PySide6.QtCore import QPointF, QRectF

from hole_grid import nearest_axis_position
from library_types import MOUNTABLE_MIRRORS
from placement_geometry import POST_RADIUS_MM, mounting_origin, optical_placement, rotate_xy
from project import LAYOUT_AIM_SYMBOLS, OPTICAL_REFERENCE, PLACEHOLDER_XY_BOUNDS, Placement
from reflectors import RETROREFLECTORS
from schematic_symbols import component_symbol


def placement_bounds(outline, yaw):
    if len(outline) < 3:
        left, right, bottom, top = PLACEHOLDER_XY_BOUNDS
        outline = ((left, bottom), (left, top), (right, top), (right, bottom))
    x, y = zip(*(rotate_xy(x, y, yaw) for x, y in outline))
    return QRectF(min(x), min(y), max(x) - min(x), max(y) - min(y))


def stage_slot(deck, footprint, occupied):
    def axis_limits(deck_min, deck_max, part_min, part_max):
        first = max(deck_min, deck_min - part_min)
        last = min(deck_max, deck_max - part_max)
        return (first, last) if first <= last else (deck_min, deck_max)

    left, right = axis_limits(deck.left(), deck.right(), footprint.left(), footprint.right())
    bottom, top = axis_limits(deck.top(), deck.bottom(), footprint.top(), footprint.bottom())
    xs = {left, right, min(max(0, left), right)}
    ys = {bottom, top, min(max(0, bottom), top)}
    for other in occupied:
        xs.update((other.left() - footprint.right(), other.right() - footprint.left()))
        ys.update((other.top() - footprint.bottom(), other.bottom() - footprint.top()))

    def score(point):
        x, y = point
        placed = footprint.translated(x, y)
        overlap = 0.0
        for other in occupied:
            shared = placed.intersected(other)
            overlap += shared.width() * shared.height()
        return overlap, x * x + y * y, x, y

    x, y = min(((x, y) for x in xs if left <= x <= right for y in ys if bottom <= y <= top), key=score)
    return QPointF(x, y)


def arrange_unplaced(project, footprints, optical_points=None, posts=(), yaws=None):
    """Translate the sketch as one rigid group. Leave conflicts to Table Check."""
    pending = [p for p in project.components.values() if p.id not in project.placements]
    if not pending:
        return {}
    width, height = project.board_width_mm, project.board_height_mm
    points, yaws = optical_points or {}, yaws or {}
    poses, bounds = {}, {}
    for part in pending:
        key = part.id
        # Schematic Y increases downwards. The table uses millimetres and Y up.
        initial = -part.schematic_angle_deg if component_symbol(part) in RETROREFLECTORS else 0
        pose = Placement(part.x, -part.y, yaws.get(key, initial), OPTICAL_REFERENCE)
        x, y, _ = mounting_origin(pose, points.get(key))
        area = placement_bounds(footprints.get(key, ()), pose.yaw_deg).translated(x, y)
        if key in posts:
            r = POST_RADIUS_MM
            area = area.united(QRectF(x-r, y-r, 2*r, 2*r))
        poses[key], bounds[key] = pose, area

    if project.placements:
        # Estimate one translation from the existing optical references, never move them.
        fixed = {k: optical_placement(p, points.get(k)) for k, p in project.placements.items()}
        dx = fmean(p.x_mm - project.components[k].x for k, p in fixed.items())
        dy = fmean(p.y_mm + project.components[k].y for k, p in fixed.items())
    else:
        grid = project.hole_grid

        def shift(values, low, high, size, origin):
            start, end = min(values), max(values)
            low, high = min(start, low), max(end, high)
            # An oversized sketch starts at the low edge. Never shrink distances.
            if high - low > size:
                return -low
            center = (size - start - end) / 2
            first = values[0]
            snap = nearest_axis_position(center + first, first - low, first + size - high,
                                         origin, grid.pitch_mm)
            return snap - first if snap is not None else max(-low, min(center, size - high))

        dx = shift([p.x_mm for p in poses.values()], min(b.left() for b in bounds.values()),
                   max(b.right() for b in bounds.values()), width, grid.origin_x_mm)
        dy = shift([p.y_mm for p in poses.values()], min(b.top() for b in bounds.values()),
                   max(b.bottom() for b in bounds.values()), height, grid.origin_y_mm)

    board = QRectF(-1e-7, -1e-7, width + 2e-7, height + 2e-7)
    return {k: Placement(round(p.x_mm + dx, 9), round(p.y_mm + dy, 9), p.yaw_deg, OPTICAL_REFERENCE)
            for k, p in poses.items() if board.contains(bounds[k].translated(dx, dy))
            and 0 <= round(p.x_mm + dx, 9) <= width and 0 <= round(p.y_mm + dy, 9) <= height}


def aim_optics(project, geometries, placements, keys):
    """Orient selected optics about their saved optical or mounting references."""
    symbols = {key: component_symbol(project.components[key]) for key in placements if key in keys}
    optics = [key for key in symbols if symbols[key] in LAYOUT_AIM_SYMBOLS]
    if not optics:
        return {}, {}
    try:
        from layout_orientation import align_placement, mirror_placement
    except ImportError:
        return {}, dict.fromkeys(optics, "Load the CAD preview dependencies for automatic alignment.")

    placed = placements.copy()
    # A noncentral contact can move when a connected optic rotates.
    for _ in range(8):
        aimed, pending = {}, {}
        changed = False
        for key in optics:
            previous = placed[key]
            try:
                if symbols[key] in MOUNTABLE_MIRRORS:
                    aimed[key] = mirror_placement(project, geometries, key, previous, placements=placed)
                else:
                    aimed[key], warning = align_placement(project, geometries, key, previous, placements=placed)
                    if warning:
                        pending[key] = warning
            except ValueError as error:
                pending[key] = str(error)
            placed[key] = aimed.get(key, placements[key])
            changed |= placed[key] != previous
        if not changed:
            return aimed, pending
    return {}, {**pending, **dict.fromkeys(aimed, "The connected optic angles could not settle.")}


def plan_schematic_layout(project, footprints, geometries, posts):
    points = {key: geometry.optical_point for key, geometry in geometries.items()}
    proposals = arrange_unplaced(project, footprints, points, posts)
    tracked = project.auto_aim_components | {key for key in proposals
                                             if component_symbol(project.components[key]) in MOUNTABLE_MIRRORS}
    keys = tracked & proposals.keys()
    aimed, pending = aim_optics(project, geometries, {**project.placements, **proposals}, keys)
    if aimed:
        # Allocate space for the angled optic bodies before recomputing the final yaw.
        angles = {key: pose.yaw_deg for key, pose in aimed.items()}
        rotated = arrange_unplaced(project, footprints, points, posts, angles)
        if proposals.keys() <= rotated.keys():
            corrected, unresolved = aim_optics(project, geometries, {**project.placements, **rotated},
                                               tracked & rotated.keys())
            if aimed.keys() <= corrected.keys():
                proposals, aimed, pending = rotated, corrected, unresolved
    return {**proposals, **aimed}, len(aimed), pending
