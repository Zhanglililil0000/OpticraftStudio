"""Stable component types and references shared by the catalog and projects."""

import re
from dataclasses import dataclass
from typing import NamedTuple

from asset_library import identity


MAX_REVISION = 2 ** 63 - 1
UNCLASSIFIED = "general.unclassified"


@dataclass(frozen=True)
class ModelRevision:
    """A package model reference, with an optional revision from an older project."""

    part_id: str | None
    revision: int | None = None
    pack_id: str | None = None

    @property
    def scoped(self):
        return self.pack_id is not None and self.part_id is not None

    def to_data(self):
        data = {}
        if self.part_id is not None:
            data["part_id"] = self.part_id
        if self.pack_id is not None:
            data["pack_id"] = self.pack_id
        if self.revision is not None:
            data["revision"] = self.revision
        return data

    @classmethod
    def from_data(cls, record):
        if not isinstance(record, dict) or record.keys() - {"part_id", "revision", "pack_id"}:
            raise ValueError("Invalid model reference.")
        part_id, revision, pack_id = record.get("part_id"), record.get("revision"), record.get("pack_id")
        if ((part_id is None and (pack_id is None or revision is not None))
                or (part_id is not None and (not isinstance(part_id, str) or not part_id or part_id.strip() != part_id))
                or (pack_id is None and revision is None)
                or (revision is not None and (type(revision) is not int or not 1 <= revision <= MAX_REVISION))
                or (pack_id is not None and (not isinstance(pack_id, str) or not pack_id or pack_id.strip() != pack_id))):
            raise ValueError("Invalid model reference.")
        return cls(identity(part_id) if part_id is not None else None, revision,
                   identity(pack_id) if pack_id is not None else None)


def model_key(model):
    """Use the package reference for modern models and the original SKU for legacy links."""
    revision = getattr(model, "model_revision", None)
    key = ("", "") if revision is not None and revision.scoped else (model.maker, model.number)
    return (*key, revision) if revision is not None else key


def has_model(model):
    key = model_key(model)
    return bool(key[0] and key[1]) or (len(key) == 3 and key[2].scoped)


class PartType(NamedTuple):
    name: str
    category: str
    symbol: str | None


PART_TYPES = {
    "optics.filter": PartType("Filter", "Filters", "filter"),
    "optics.convex_mirror": PartType("Convex Mirror", "Mirrors", "convex_mirror"),
    "optics.concave_mirror": PartType("Concave Mirror", "Mirrors", "concave_mirror"),
    "optics.roof_mirror": PartType("Hollow Roof Mirror", "Retroreflectors", "roof_mirror"),
    "optics.parabolic_mirror": PartType("Parabolic Mirror", "Mirrors", "parabolic_mirror"),
    "optics.right_angle_prism": PartType("Right-Angle Prism Reflector", "Retroreflectors", "right_angle_prism"),
    "optics.prism": PartType("Prism", "Prisms", "prism"),
    "optics.window": PartType("Optical Window", "Windows", "window"),
    "optics.cylindrical_lens": PartType("Cylindrical Lens", "Lenses", "cylindrical_lens"),
    "optics.mask": PartType("Mask", "Masks", "mask"),
    "optics.mirror": PartType("Mirror", "Mirrors", "mirror"),
    "optics.lens": PartType("Lens", "Lenses", "lens"),
    "optics.beam_splitter": PartType("Beam Splitter", "Beam Splitters", "splitter"),
    "optics.polarizing_beam_splitter": PartType("Polarizing Beam Splitter", "Beam Splitters", "pbs"),
    "optics.wave_plate": PartType("Wave Plate", "Polarization Optics", "plate"),
    "optics.half_wave_plate": PartType("Half-Wave Plate", "Polarization Optics", "hwp"),
    "optics.quarter_wave_plate": PartType("Quarter-Wave Plate", "Polarization Optics", "qwp"),
    "optics.aperture": PartType("Aperture", "Apertures", "aperture"),
    "optics.grating": PartType("Grating", "Gratings", "grating"),
    "optics.cvbg_module": PartType("CVBG Module", "Modules", "cvbg"),
    "optics.crystal": PartType("Crystal", "Crystals", "crystal"),
    "optics.nonlinear_crystal": PartType("Nonlinear Crystal", "Crystals", "nonlinear_crystal"),
    "optics.fiber_coupler": PartType("Fiber Coupler", "Fiber Couplers", "fiber"),
    "optics.beam_dump": PartType("Beam Dump", "Beam Dumps", "beam_dump"),
    "samples.cuvette": PartType("Cuvette", "Sample Holders", "cuvette"),
    "instruments.light_source": PartType("Light Source", "Light Sources", "source"),
    "instruments.detector": PartType("Detector", "Detectors", "detector"),
    "instruments.aom": PartType("Acousto-Optic Modulator", "Modulators", "aom"),
    "instruments.chopper": PartType("Optical Chopper", "Choppers", "chopper"),
    "instruments.shutter": PartType("Optical Shutter", "Shutters", "shutter"),
    "general.beam_entry": PartType("Beam Entry", "Beam Entries", "beam_entry"),
    "optomechanics.translation_stage": PartType("Translation Stage", "Translation Stages", "translation_stage"),
    "optomechanics.mirror_mount": PartType("Mirror Mount", "Mirror Mounts", None),
    "optomechanics.platform": PartType("Optical Platform", "Optical Platforms", None),
    "optomechanics.lens_mount": PartType("Lens Mount", "Lens Mounts", None),
    "optomechanics.rotation_mount": PartType("Rotation Mount", "Rotation Mounts", None),
    "optomechanics.component": PartType("Other Optomechanics", "Other Optomechanics", None),
    "general.component": PartType("General Component", "Optical Components", "generic"),
    UNCLASSIFIED: PartType("Unclassified", "Unclassified", None),
}

SCHEMATIC_GROUPS = {
    "Sources and Detection": ("source", "beam_entry", "detector", "beam_dump", "fiber"),
    "Mirrors and Retroreflectors": ("mirror", "convex_mirror", "concave_mirror", "parabolic_mirror",
                                    "roof_mirror", "right_angle_prism"),
    "Lenses, Filters and Windows": ("lens", "cylindrical_lens", "window", "filter"),
    "Prisms and Gratings": ("prism", "grating", "cvbg"),
    "Splitting and Polarization": ("splitter", "pbs", "hwp", "qwp", "plate"),
    "Beam Control": ("aperture", "mask", "aom", "shutter", "chopper"),
    "Samples and Stages": ("crystal", "nonlinear_crystal", "cuvette", "translation_stage", "generic"),
}
TYPES_BY_SYMBOL = {definition.symbol: key for key, definition in PART_TYPES.items() if definition.symbol is not None}
MOUNTABLE_MIRRORS = {"mirror", "convex_mirror", "concave_mirror"}
PLATFORM_OPTICS = {"prism", "splitter", "pbs", "roof_mirror", "right_angle_prism", "crystal", "nonlinear_crystal"}
MOUNT_TYPES_BY_SYMBOL = {
    **dict.fromkeys(PLATFORM_OPTICS, "optomechanics.platform"),
    "filter": "optomechanics.lens_mount",
    **dict.fromkeys(MOUNTABLE_MIRRORS, "optomechanics.mirror_mount"),
    "lens": "optomechanics.lens_mount",
    "plate": "optomechanics.rotation_mount",
    "hwp": "optomechanics.rotation_mount",
    "qwp": "optomechanics.rotation_mount",
}


def optic_type_matches_symbol(type_id, symbol):
    model_symbol = PART_TYPES[type_id].symbol if type_id in PART_TYPES else None
    return model_symbol == symbol or (model_symbol == "plate" and symbol in ("hwp", "qwp"))


TYPE_GROUPS = {
    "Sources and Detection": tuple(TYPES_BY_SYMBOL[symbol] for symbol in SCHEMATIC_GROUPS["Sources and Detection"]),
    "Beam Optics": tuple(TYPES_BY_SYMBOL[symbol] for group, symbols in SCHEMATIC_GROUPS.items()
                         if group not in ("Sources and Detection", "Samples and Stages") for symbol in symbols),
    "Samples and General": tuple(TYPES_BY_SYMBOL[symbol] for symbol in SCHEMATIC_GROUPS["Samples and Stages"]
                                 if symbol != "translation_stage"),
    "Optomechanics": tuple(key for key in PART_TYPES if key.startswith("optomechanics.")),
}

CATEGORY_GROUPS = (*TYPE_GROUPS, "DLC Categories")
TYPE_ID_PATTERN = r"[a-z0-9]+(?:[._-][a-z0-9]+)*"


@dataclass(frozen=True)
class DlcComponentType:
    pack_id: str
    type_id: str
    name: str
    base_type: str

    @property
    def symbol(self):
        return PART_TYPES[self.base_type].symbol

    @classmethod
    def from_data(cls, data):
        if not isinstance(data, dict) or data.keys() != {"pack_id", "type_id", "name", "base_type"}:
            raise ValueError("Invalid DLC component type.")
        definition = cls(**data)
        if any(not isinstance(value, str) or not value.strip() or value != value.strip() for value in data.values()):
            raise ValueError("Invalid DLC component type.")
        check_component_type(definition.type_id, {"name": definition.name, "base_type": definition.base_type})
        return definition


def check_component_type(type_id, definition):
    if not isinstance(type_id, str) or not re.fullmatch(TYPE_ID_PATTERN, type_id) or type_id in PART_TYPES:
        raise ValueError(f"Choose a new lowercase component type ID. Found {type_id}.")
    if not isinstance(definition, dict) or definition.keys() != {"name", "base_type"}:
        raise ValueError(f"Component type {type_id} needs a name and a base type.")
    name, base = definition["name"], definition["base_type"]
    if not isinstance(name, str) or not name or name.strip() != name:
        raise ValueError(f"Enter a name for component type {type_id}.")
    if not isinstance(base, str) or base not in PART_TYPES or base == UNCLASSIFIED:
        raise ValueError(f"Choose a supported base type for {type_id}.")


def pack_component_types(manifest):
    types = manifest.get("component_types", {})
    if not isinstance(types, dict):
        raise ValueError("DLC component types must be an object keyed by type ID.")
    for type_id, definition in types.items():
        check_component_type(type_id, definition)
    return types


def pack_categories(manifest):
    """Read the shared category definitions for one DLC release."""
    categories = manifest.get("categories", {})
    if not isinstance(categories, dict):
        raise ValueError("DLC categories must be an object keyed by category ID.")
    for key, category in categories.items():
        if not isinstance(key, str) or not re.fullmatch(TYPE_ID_PATTERN, key):
            raise ValueError(f"Use a lowercase category ID, such as phase-shapers. Found {key}.")
        if not isinstance(category, dict) or category.keys() != {"name", "group"}:
            raise ValueError(f"Category {key} needs a name and a group.")
        name = category["name"]
        if not isinstance(name, str) or not name.strip() or name != name.strip():
            raise ValueError(f"Enter a name for category {key}.")
        if category["group"] not in CATEGORY_GROUPS:
            raise ValueError(f"Choose a supported group for category {key}.")
    return categories


def category_path(type_id, custom=None, legacy_hint=None, *, type_name=None):
    """Resolve the library location independently of the schematic type."""
    if (isinstance(custom, dict) and custom.get("group") in CATEGORY_GROUPS
            and isinstance(custom.get("name"), str) and custom["name"]):
        return custom["group"], custom["name"]
    for group, types in TYPE_GROUPS.items():
        if type_id in types:
            return group, type_name or PART_TYPES[type_id].name
    if isinstance(legacy_hint, str) and legacy_hint:
        return "Unclassified", legacy_hint
    return ("Unclassified",)
