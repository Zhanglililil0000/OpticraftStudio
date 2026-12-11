"""Initial board placements for schematic instances without a table position."""

from statistics import fmean

from PySide6.QtCore import QPointF, QRectF

from hole_grid import axis_indices
from placement_geometry import POST_RADIUS_MM, mounting_origin, optical_placement, rotate_xy
from project import LAYOUT_AIM_SYMBOLS, OPTICAL_REFERENCE, PLACEHOLDER_XY_BOUNDS, Placement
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


def nearby_grid(bounds, desired, width, height, grid):
    spacing = grid.pitch_mm
    origin_x, origin_y = grid.origin_x_mm, grid.origin_y_mm
    columns = axis_indices(max(0, -bounds.left()), min(width, width - bounds.right()), origin_x, spacing)
    rows = axis_indices(max(0, -bounds.top()), min(height, height - bounds.bottom()), origin_y, spacing)
    if not columns or not rows:
        return
    left, right = columns.start, columns.stop - 1
    bottom, top = rows.start, rows.stop - 1
    x, y = desired
    x, y = (x - origin_x) / spacing, (y - origin_y) / spacing
    column = min(max(round(x), left), right)
    row = min(max(round(y), bottom), top)
    yield round(origin_x + column * spacing, 9), round(origin_y + row * spacing, 9)
    radius = max(column - left, right - column, row - bottom, top - row)
    for distance in range(1, radius + 1):
        ring = []
        for xx in range(max(left, column - distance), min(right, column + distance) + 1):
            ring.extend((xx, yy) for yy in (row - distance, row + distance) if bottom <= yy <= top)
        for yy in range(max(bottom, row - distance + 1), min(top, row + distance - 1) + 1):
            ring.extend((xx, yy) for xx in (column - distance, column + distance) if left <= xx <= right)
        ring.sort(key=lambda cell: (cell[0] - x) ** 2 + (cell[1] - y) ** 2)
        for xx, yy in ring:
            yield round(origin_x + xx * spacing, 9), round(origin_y + yy * spacing, 9)


def arrange_unplaced(project, footprints, optical_points=None, posts=(), yaws=None):
    pending = [part for part in project.components.values() if part.id not in project.placements]
    if not pending:
        return {}
    width, height = project.board_width_mm, project.board_height_mm
    margin = min(50, min(width, height) / 10)
    parts = project.components
    points = optical_points or {}
    yaws = yaws or {}
    xlo, xhi = min(part.x for part in parts.values()), max(part.x for part in parts.values())
    ylo, yhi = min(part.y for part in parts.values()), max(part.y for part in parts.values())
    scales = [available / span for available, span in
              ((width - 2 * margin, xhi - xlo), (height - 2 * margin, yhi - ylo)) if span]
    scale = min(scales, default=1)
    sketch = {part.id: ((part.x - (xlo + xhi) / 2) * scale, ((ylo + yhi) / 2 - part.y) * scale)
              for part in parts.values()}
    center_x, center_y = width / 2, height / 2
    if project.placements:
        placed = {key: optical_placement(pose, points.get(key)) for key, pose in project.placements.items()}
        center_x = fmean(pose.x_mm - sketch[key][0] for key, pose in placed.items())
        center_y = fmean(pose.y_mm - sketch[key][1] for key, pose in placed.items())

    def bounds(key, pose):
        x, y, _ = mounting_origin(pose, points.get(key))
        outline = placement_bounds(footprints.get(key, ()), pose.yaw_deg).translated(x, y)
        if key in posts:
            radius = POST_RADIUS_MM
            outline = outline.united(QRectF(x - radius, y - radius, 2 * radius, 2 * radius))
        return outline

    def clearance(rect, x, y):
        return rect.translated(x, y).adjusted(-2.5, -2.5, 2.5, 2.5)

    occupied = [clearance(bounds(key, pose), 0, 0)
                for key, pose in project.placements.items()]
    proposals = {}
    for part in pending:
        dx, dy = sketch[part.id]
        yaw = yaws.get(part.id, 0)
        local = bounds(part.id, Placement(0, 0, yaw, OPTICAL_REFERENCE))
        for x, y in nearby_grid(local, (center_x + dx, center_y + dy), width, height, project.hole_grid):
            area = clearance(local, x, y)
            if any(area.intersects(other) for other in occupied):
                continue
            proposals[part.id] = Placement(x, y, yaw, OPTICAL_REFERENCE)
            occupied.append(area)
            break
    return proposals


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
                if symbols[key] == "mirror":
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
                                             if component_symbol(project.components[key]) == "mirror"}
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
