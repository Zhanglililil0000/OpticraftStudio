"""Persistent table dimension endpoints and their measured values in millimeters."""

from dataclasses import dataclass
from math import hypot, isfinite


DIMENSION_POINTS = {"hole": "Hole Center", "mount": "Mount Anchor", "optical": "Optical Point"}


@dataclass(frozen=True)
class DimensionPoint:
    kind: str
    component_id: str | None = None
    x_mm: float | None = None
    y_mm: float | None = None

    def __post_init__(self):
        if self.kind == "hole":
            valid = self.component_id is None and all(
                type(value) in (int, float) and isfinite(value) and 0 <= value <= 10000
                for value in (self.x_mm, self.y_mm)
            )
        else:
            valid = (self.kind in ("mount", "optical")
                     and isinstance(self.component_id, str) and bool(self.component_id.strip())
                     and self.x_mm is None and self.y_mm is None)
        if not valid:
            raise ValueError("Choose a table hole or a component reference for the dimension.")


@dataclass(frozen=True)
class TableDimension:
    id: str
    start: DimensionPoint
    end: DimensionPoint

    def __post_init__(self):
        if (not isinstance(self.id, str) or not self.id.strip()
                or not isinstance(self.start, DimensionPoint) or not isinstance(self.end, DimensionPoint)
                or self.start == self.end):
            raise ValueError("A table dimension requires an ID and two different references.")

    @classmethod
    def from_data(cls, data):
        try:
            return cls(data["id"], DimensionPoint(**data["start"]), DimensionPoint(**data["end"]))
        except (TypeError, KeyError) as error:
            raise ValueError("The project contains an invalid table dimension.") from error


@dataclass(frozen=True)
class DimensionReading:
    start: tuple[float, float]
    end: tuple[float, float]

    @property
    def dx(self):
        return self.end[0] - self.start[0]

    @property
    def dy(self):
        return self.end[1] - self.start[1]

    @property
    def distance(self):
        return hypot(self.dx, self.dy)


def dimension_value(value):
    return f"{round(value, 2) or 0:.2f}"
