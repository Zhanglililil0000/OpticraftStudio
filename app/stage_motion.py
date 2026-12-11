"""DLC calibration for a carriage that travels along its aligned local X axis."""

from dataclasses import dataclass
from math import isfinite


STAGE_TYPE = "optomechanics.translation_stage"
STAGE_GROUP = "StageMoving"


@dataclass(frozen=True)
class StageTravel:
    min_mm: float
    max_mm: float

    @classmethod
    def from_metadata(cls, part):
        parameters = part.get("geometry_parameters", {})
        if "stage_travel" not in parameters:
            return None
        travel = parameters["stage_travel"]
        if part.get("_base_type", part.get("type_id")) != STAGE_TYPE or not isinstance(travel, dict):
            raise ValueError("Specify stage_travel as an object on a translation stage.")
        lower = travel.get("min_mm")
        upper = travel.get("max_mm")
        if (any(type(value) not in (int, float) or not isfinite(value) for value in (lower, upper))
                or not lower <= 0 <= upper or lower == upper):
            raise ValueError("Specify finite min_mm and max_mm travel limits that enclose the CAD zero.")
        return cls(lower, upper)

    def contains(self, position_mm):
        return self.min_mm <= position_mm <= self.max_mm

    def validate_mesh(self, mesh):
        labels = mesh.cell_data.get(STAGE_GROUP)
        if (not mesh.is_all_triangles or labels is None or labels.shape != (mesh.n_cells,)
                or labels.dtype.kind not in "iu" or not ((labels == 0) | (labels == 1)).all()
                or not (labels == 0).any() or not (labels == 1).any()):
            raise ValueError("Stage travel needs triangle cell data StageMoving with fixed (0) and moving (1) bodies.")


def stage_body(mesh, group):
    if group is None:
        return mesh
    return mesh.extract_cells(mesh.cell_data[STAGE_GROUP] == group).extract_surface(
        pass_pointid=False, pass_cellid=False, algorithm="geometry",
    )
