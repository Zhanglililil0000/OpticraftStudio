"""Construction lines in the optical table's Cartesian millimetre frame."""

from dataclasses import dataclass
from math import cos, hypot, isfinite, radians, sin


@dataclass(frozen=True)
class GuideLine:
    x: float
    y: float
    dx: float
    dy: float

    def project(self, x, y):
        along = (x - self.x) * self.dx + (y - self.y) * self.dy
        return self.x + along * self.dx, self.y + along * self.dy

    def clipped(self, width, height):
        low, high = -float("inf"), float("inf")
        for origin, direction, limit in ((self.x, self.dx, width), (self.y, self.dy, height)):
            if abs(direction) < 1e-12:
                if not 0 <= origin <= limit:
                    return None
                continue
            a, b = -origin / direction, (limit - origin) / direction
            low, high = max(low, min(a, b)), min(high, max(a, b))
        if low >= high:
            return None
        return tuple((self.x + t * self.dx, self.y + t * self.dy) for t in (low, high))


@dataclass(frozen=True)
class TableGuide:
    id: str
    angle_deg: float = 0
    x_mm: float = 0
    y_mm: float = 0
    first: str | None = None
    second: str | None = None

    @property
    def anchors(self):
        return tuple(key for key in (self.first, self.second) if key is not None)

    def resolve(self, point):
        origin = point(self.first) if self.first else (self.x_mm, self.y_mm)
        if origin is None:
            return None
        if self.second:
            end = point(self.second)
            if end is None:
                return None
            dx, dy = end[0] - origin[0], end[1] - origin[1]
            length = hypot(dx, dy)
            if length < 1e-8:
                return None
            return GuideLine(*origin, dx / length, dy / length)
        angle = radians(self.angle_deg)
        dx, dy = cos(angle), sin(angle)
        return GuideLine(*origin, 0 if abs(dx) < 1e-12 else dx, 0 if abs(dy) < 1e-12 else dy)

    @classmethod
    def from_data(cls, data, components):
        try:
            guide = cls(**data)
            if (not isinstance(guide.id, str) or not guide.id.strip()
                    or any(type(v) not in (int, float) or not isfinite(v)
                           for v in (guide.angle_deg, guide.x_mm, guide.y_mm))
                    or not -360 <= guide.angle_deg <= 360
                    or not 0 <= guide.x_mm <= 10000 or not 0 <= guide.y_mm <= 10000
                    or any(not isinstance(k, str) or k not in components for k in guide.anchors)
                    or guide.second is not None and guide.first in (None, guide.second)):
                raise ValueError
            return guide
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError("Invalid table guide.") from error
