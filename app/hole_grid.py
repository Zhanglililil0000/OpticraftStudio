"""Hole coordinates and bounded snapping in table millimeters."""

from dataclasses import dataclass
from math import ceil, floor, isfinite


HOLE_PITCHES_MM = (25.0, 25.4)
SNAP_STEPS_MM = (12.5, 12.7, 25.0, 25.4)
GRID_TOLERANCE_MM = 0.000001


def axis_indices(lower, upper, origin, spacing):
    if lower > upper:
        return range(0)
    return range(ceil((lower - origin - GRID_TOLERANCE_MM) / spacing),
                 floor((upper - origin + GRID_TOLERANCE_MM) / spacing) + 1)


def nearest_axis_position(value, lower, upper, origin, spacing):
    indices = axis_indices(lower, upper, origin, spacing)
    if not indices:
        return None
    closest = min(max(round((value - origin) / spacing), indices.start), indices.stop - 1)
    return round(origin + closest * spacing, 9)


@dataclass(frozen=True)
class HoleGrid:
    pitch_mm: float = HOLE_PITCHES_MM[0]
    origin_x_mm: float = 0.0
    origin_y_mm: float = 0.0
    edge_margin_mm: float = 0.0

    def __post_init__(self):
        if type(self.pitch_mm) not in (float, int) or self.pitch_mm not in HOLE_PITCHES_MM:
            raise ValueError("Choose a hole pitch of 25 or 25.4 mm.")
        if not all(type(value) in (float, int) and isfinite(value) and 0 <= value <= 10000
                   for value in (self.origin_x_mm, self.origin_y_mm, self.edge_margin_mm)):
            raise ValueError("Hole origin and edge margin must be between 0 and 10,000 mm.")

    @classmethod
    def from_data(cls, data):
        if isinstance(data, dict):
            try:
                return cls(**data)
            except TypeError:
                pass
        raise ValueError("The project contains invalid hole-grid fields.")

    def center_limits(self, length):
        margin = max(self.edge_margin_mm, 2 * GRID_TOLERANCE_MM)
        return margin, length - margin

    def hole_axes(self, width, height):
        def centers(length, origin):
            indices = axis_indices(*self.center_limits(length), origin, self.pitch_mm)
            return tuple(round(origin + index * self.pitch_mm, 9) for index in indices)

        return centers(width, self.origin_x_mm), centers(height, self.origin_y_mm)

    def nearest_hole(self, x, y, width, height):
        hx = nearest_axis_position(x, *self.center_limits(width), self.origin_x_mm, self.pitch_mm)
        hy = nearest_axis_position(y, *self.center_limits(height), self.origin_y_mm, self.pitch_mm)
        return (hx, hy) if hx is not None and hy is not None else None
