"""Optic and mount references, fit checks and CAD interface definitions."""

import json
from dataclasses import dataclass
from math import dist, isclose, isfinite

from library_types import MOUNTABLE_MIRRORS, MOUNT_TYPES_BY_SYMBOL, PART_TYPES, TYPES_BY_SYMBOL, ModelRevision, optic_type_matches_symbol

MIRROR_TYPE = "optics.mirror"
OPTICAL_PORT_FRAMES = {
    "input": "optical_input",
    "output": "optical_output",
    "reflected": "reflected_output",
    "transmitted": "transmitted_output",
}
FRAMES = {
    **{TYPES_BY_SYMBOL[symbol]: ("back_face",) for symbol in MOUNT_TYPES_BY_SYMBOL},
    **{type_id: ("optic_seat",) for type_id in MOUNT_TYPES_BY_SYMBOL.values()},
    **{TYPES_BY_SYMBOL[s]: ("back_face", "reflecting_surface") for s in MOUNTABLE_MIRRORS},
}
PENDING_FRAME = {"status": "needs_calibration"}


@dataclass(frozen=True)
class MountModel:
    maker: str
    number: str
    model_revision: ModelRevision | None = None
    name: str = ""

    @property
    def label(self):
        return self.name or (f"{self.maker} / {self.number}" if self.maker else self.number)

    @classmethod
    def from_data(cls, record, *, revision=None):
        if (not isinstance(record, dict) or record.keys() - {"maker", "number", "name"}
                or any(not isinstance(value, str) for value in record.values())):
            raise ValueError("The project contains an invalid mount model.")
        maker, number = record.get("maker", ""), record.get("number", "")
        if not (revision is not None and revision.scoped) and (
            not number.strip() or (revision is not None and not maker.strip())
        ):
            raise ValueError("The project contains an invalid mount model.")
        return cls(maker, number, revision, record.get("name", ""))


def assembly_models(parts):
    for part in parts:
        yield part
        if part.mount is not None:
            yield part.mount


def metadata_for(record):
    return json.loads(record["metadata"] or "{}") if record is not None else {}


def geometry_parameters(metadata):
    if "geometry_parameters" in metadata:
        return metadata["geometry_parameters"]
    fields = {
        "shape", "optic_shape", "diameter_mm", "optic_diameter_mm", "thickness_mm",
        "min_optic_thickness_mm", "max_optic_thickness_mm", "nominal_path_length_mm",
        "width_mm", "height_mm", "length_mm",
    }
    legacy = metadata.get("parameters", {})
    return {key: value for key, value in legacy.items() if key in fields} if isinstance(legacy, dict) else {}


def positive_number(value):
    return type(value) in (int, float) and isfinite(value) and value > 0


def assembly_fit(symbol, optic, mount):
    """Return True for a known fit, False for a known mismatch, or None for incomplete specs."""
    optic_type = TYPES_BY_SYMBOL[symbol]
    mount_type = MOUNT_TYPES_BY_SYMBOL[symbol]
    if optic is not None and optic["type_id"] is not None and not optic_type_matches_symbol(optic["type_id"], symbol):
        return False, f"Choose an optic classified as {PART_TYPES[optic_type].name}."
    if mount is not None and mount["type_id"] not in (mount_type, None):
        return False, f"Choose a model classified as {PART_TYPES[mount_type].name}."
    optic = geometry_parameters(metadata_for(optic))
    mount = geometry_parameters(metadata_for(mount))
    if mount_type == "optomechanics.platform":
        width, depth = mount.get("platform_width_mm"), mount.get("platform_depth_mm")
        required = optic.get("platform_contact_mm")
        if not (positive_number(width) and positive_number(depth) and isinstance(required, list)
                and len(required) == 2 and all(positive_number(v) for v in required)):
            return None, "Verify the bottom face and platform dimensions."
        if required[0] > width or required[1] > depth:
            return False, "This optic requires a larger support area."
        span = optic.get("body_span_mm", 0)
        if positive_number(span) and span > depth:
            return True, f"Centered on the platform. Overhang: {(span-depth)/2:.2f} mm per side."
        return True, "The bottom face fits the platform."
    shape, seat_shape = optic.get("shape"), mount.get("optic_shape")
    if shape and seat_shape and shape != seat_shape:
        return False, f"This mount expects a {seat_shape} optic."
    diameter, seat_diameter = optic.get("diameter_mm"), mount.get("optic_diameter_mm")
    diameters_known = positive_number(diameter) and positive_number(seat_diameter)
    if diameters_known and not isclose(diameter, seat_diameter, rel_tol=0, abs_tol=0.05):
        return False, f"This mount expects a {seat_diameter:g} mm optic. Selected diameter is {diameter:g} mm."
    thickness = optic.get("thickness_mm")
    minimum, maximum = mount.get("min_optic_thickness_mm"), mount.get("max_optic_thickness_mm")
    if positive_number(thickness):
        if positive_number(minimum) and thickness < minimum:
            return False, f"This mount requires at least {minimum:g} mm optic thickness."
        if positive_number(maximum) and thickness > maximum:
            return False, f"This mount accepts at most {maximum:g} mm optic thickness."
        if shape == seat_shape == "round" and diameters_known and (positive_number(minimum) or positive_number(maximum)):
            return True, "The catalog dimensions match."
    if shape == seat_shape == "round" and diameters_known:
        return None, "The diameters match. Check axial clearance and retaining-ring fit."
    return None, "Fit unverified. The library needs the optic and mount dimensions."


def interface_frame(metadata, name):
    frame = metadata.get("interfaces", {}).get(name)
    if frame is None or frame == PENDING_FRAME:
        return None
    if not isinstance(frame, dict):
        raise ValueError(f"Invalid {name} interface.")
    vectors = (frame.get("point_mm"), frame.get("normal"), frame.get("up", (0, 0, 1)))
    if any(not isinstance(vector, (tuple, list)) or len(vector) != 3
           or any(type(value) not in (int, float) or not isfinite(value) for value in vector)
           for vector in vectors):
        raise ValueError(f"The {name} interface needs a finite 3D point, normal and up direction.")
    point, normal, up = (tuple(vector) for vector in vectors)
    cross = (normal[1] * up[2] - normal[2] * up[1], normal[2] * up[0] - normal[0] * up[2],
             normal[0] * up[1] - normal[1] * up[0])
    area = dist(cross, (0, 0, 0))
    if not isfinite(area) or not area:
        raise ValueError(f"The {name} normal and up direction must define a plane.")
    return point, normal, up


def source_frame(asset, name):
    if asset is not None:
        try:
            metadata = metadata_for(asset)
            if metadata.get("assets", {}).get("source", {}).get("sha256") == asset["digest"]:
                return interface_frame(metadata, name)
        except (AttributeError, KeyError, TypeError, ValueError):
            pass
    return None


def validate_assembly_interfaces(metadata):
    for name in (*FRAMES.get(metadata["type_id"], ()), *OPTICAL_PORT_FRAMES.values()):
        interface_frame(metadata, name)


def adds_interfaces(previous, updated):
    """Recognize a compatible catalog enrichment at the same model revision."""
    old = {key: value for key, value in previous.items() if key != "interfaces"}
    new = {key: value for key, value in updated.items() if key != "interfaces"}
    before, after = previous.get("interfaces", {}), updated.get("interfaces", {})
    return (old == new and all(
        value == after.get(name) or (
            value == PENDING_FRAME and (name in FRAMES.get(new["type_id"], ()) or name in OPTICAL_PORT_FRAMES.values())
            and interface_frame(updated, name) is not None
        ) for name, value in before.items()
    ) and before.keys() <= after.keys())
