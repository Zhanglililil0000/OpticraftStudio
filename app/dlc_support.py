"""The shipped DLC slot and the package sources recorded in projects."""

from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from pathlib import Path
import sys

from asset_library import identity
from component_pack import load_pack
from library_types import (MOUNTABLE_MIRRORS, MOUNT_TYPES_BY_SYMBOL, PART_TYPES, TYPES_BY_SYMBOL, DlcComponentType, ModelRevision,
                           has_model, model_key, optic_type_matches_symbol)
from mirror_assembly import MountModel, assembly_fit, source_frame
from schematic_symbols import component_symbol


BUILTIN_PACK_ID = "opticraftstudio.defaults"
BUILTIN_PACK_NAME = "OpticraftStudio Defaults"
BUILTIN_PACK_PATH = (
    Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
) / "dlc" / "builtin" / "OpticraftStudio-Defaults.opticraft-dlc"


STAGE_SUCCESSORS = {
    "thorlabs.xr25p-m-left": "opticraftstudio.defaults.ocs-ts25-l",
    "thorlabs.xr25p-m-right": "opticraftstudio.defaults.ocs-ts25-r",
}


def stage_successor(ref):
    # Only floating references follow the new design. Keep explicit CAD pins.
    if ref and ref.pack_id in (BUILTIN_PACK_ID, "opticraftstudio.thorlabs-models") and ref.revision is None:
        return STAGE_SUCCESSORS.get(ref.part_id)
    return None


def migrated_stage(ref):
    return (ref is not None and ref.pack_id == "opticraftstudio.thorlabs-models"
            and ref.part_id in STAGE_SUCCESSORS
            and ref.revision in (None, 1))


def dlc_name(pack_id, name, publisher):
    return BUILTIN_PACK_NAME if pack_id == BUILTIN_PACK_ID else name or publisher


@dataclass(frozen=True)
class DlcModel:
    model_id: int
    category: str
    spec_label: str
    part_id: str
    geometry_revision: int
    type_id: str
    pack_id: str
    pack_name: str
    declared_type: str
    category_path: tuple[str, ...]
    is_default: bool
    component_kind: DlcComponentType | None = None
    suffix: str = ""

    @property
    def label(self):
        return self.display_name

    @property
    def symbol(self):
        return self.component_kind.symbol if self.component_kind else PART_TYPES[self.type_id].symbol

    @property
    def display_name(self):
        return self.spec_label + self.suffix

    @property
    def model_revision(self):
        return ModelRevision(self.part_id, pack_id=self.pack_id)

    def snapshot(self):
        return dict(category=self.category, spec_label=self.spec_label, maker="",
                    number="", model_revision=self.model_revision)


def distinguish_dlc_models(models):
    names, packages = defaultdict(set), defaultdict(set)
    for model in models:
        names[identity(model.spec_label.strip())].add(model.pack_id)
        packages[identity(model.pack_name)].add(model.pack_id)
    result = []
    for model in models:
        name = identity(model.spec_label.strip())
        if len(names[name]) > 1:
            label = model.pack_name
            if len(packages[identity(label)]) > 1:
                label = f"{label} · {model.pack_id}"
            model = replace(model, suffix=f" ({label})")
        result.append(model)
    return tuple(result)


def preferred_dlc_model(models, symbol):
    return min(
        (model for model in models if optic_type_matches_symbol(model.type_id, symbol)),
        key=lambda model: (model.type_id != TYPES_BY_SYMBOL[symbol], model.pack_id != BUILTIN_PACK_ID,
                           not model.is_default, model.part_id == "opticraftstudio.defaults.cylindrical-lens-horizontal",
                           identity(model.spec_label), model.pack_id),
        default=None,
    )


def preferred_builtin_mount(catalog, part):
    """Pick a calibrated built-in mount with a verified size match."""
    symbol = component_symbol(part)
    mount_type = MOUNT_TYPES_BY_SYMBOL.get(symbol)
    if mount_type is None or not has_model(part):
        return None
    models = sorted(
        (model for model in catalog.drawing_models()
         if model.pack_id == BUILTIN_PACK_ID and model.type_id == mount_type),
        key=lambda model: (symbol == "filter" and model.part_id != BUILTIN_PACK_ID + ".fixed-lens-mount-1inch",
                           not model.is_default, model.part_id),
    )
    mounts = tuple(MountModel("", "", model.model_revision, model.spec_label) for model in models)
    if not mounts:
        return None
    records = catalog.model_records_for_parts((part, *mounts))
    optic = records.get(model_key(part))
    if (source_frame(optic, "back_face") is None
            or (symbol in MOUNTABLE_MIRRORS and source_frame(optic, "reflecting_surface") is None)):
        return None
    for mount in mounts:
        record = records.get(model_key(mount))
        if source_frame(record, "optic_seat") is not None and assembly_fit(symbol, optic, record)[0] is True:
            return mount
    return None


def install_builtin_file(catalog, path=None):
    path = BUILTIN_PACK_PATH if path is None else Path(path)
    if not path.is_file():
        return
    pack = load_pack(path)
    if identity(pack.manifest["pack_id"]) != BUILTIN_PACK_ID:
        raise ValueError(f"{path.name} must use the built-in pack ID {BUILTIN_PACK_ID}.")
    catalog.install_pack(pack, bundled=True)


@dataclass(frozen=True)
class DlcRequirement:
    maker: str
    number: str
    pack_id: str
    version: str | None
    publisher: str
    part_id: str | None = None
    revision: int | None = None

    @property
    def model_key(self):
        reference = ModelRevision(self.part_id, self.revision, self.pack_id)
        sku = ("", "") if reference.scoped else (self.maker, self.number)
        return (*sku, reference)

    @property
    def label(self):
        return BUILTIN_PACK_NAME if self.pack_id == BUILTIN_PACK_ID else self.publisher

    def to_data(self):
        data = {key: value for key, value in asdict(self).items() if value not in (None, "")}
        if self.revision is None:
            data.pop("version", None)
        return data

    @classmethod
    def from_data(cls, record):
        if not isinstance(record, dict):
            raise ValueError("The project contains an invalid DLC requirement.")
        try:
            requirement = cls(**{"version": None, "maker": "", "number": "", **record})
            values = (requirement.pack_id, requirement.publisher)
            if requirement.part_id is None:
                values += (requirement.maker, requirement.number)
            elif not isinstance(requirement.maker, str) or not isinstance(requirement.number, str):
                raise ValueError
            if requirement.version is not None:
                values += (requirement.version,)
            if not all(isinstance(value, str) and value.strip() == value and value for value in values):
                raise ValueError
            reference = {}
            if requirement.part_id is not None or requirement.revision is not None:
                revision = ModelRevision.from_data({
                    "part_id": requirement.part_id,
                    "revision": requirement.revision,
                    "pack_id": requirement.pack_id,
                })
                reference = {"part_id": revision.part_id, "revision": revision.revision}
            return replace(requirement, pack_id=identity(requirement.pack_id), **reference)
        except (TypeError, ValueError) as error:
            raise ValueError("The project contains an invalid DLC requirement.") from error


def missing_dlc(catalog, models, saved):
    models = tuple(model for model in models if has_model(model))
    available = catalog.model_records_for_parts(models)
    unavailable = [model for model in models if model_key(model) not in available]
    if not unavailable:
        return ()
    current_sources = catalog.dlc_requirements(unavailable)
    installed = {entry["pack_id"]: entry for entry in catalog.installed_packs()}
    groups = defaultdict(set)
    for model in unavailable:
        key = model_key(model)
        current = current_sources.get(key)
        requirement = saved.get(key, current)
        ref = model.model_revision
        label = getattr(model, "spec_label", None) or model.label
        if requirement is not None:
            package = installed.get(requirement.pack_id)
            label_dlc = dlc_name(requirement.pack_id, package["name"], package["publisher"]) if package else requirement.label
            name = f"{label_dlc} ({requirement.pack_id})"
            status = "Disabled" if package and not package["enabled"] else "Missing"
            groups[name, status].add(label)
        elif ref is not None:
            groups[ref.pack_id or "Unrecorded DLC", "Missing"].add(label)
    return tuple((name, status, tuple(sorted(parts))) for (name, status), parts in sorted(groups.items()))
