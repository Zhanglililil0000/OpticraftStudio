"""Project instances and the parts list derived from them."""

import json
import math
import unicodedata
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QIODevice, QSaveFile

from dispersion import validate as validate_dispersion
from dlc_support import BUILTIN_PACK_ID, BUILTIN_PACK_NAME, DlcRequirement, migrated_stage, stage_successor
from hole_grid import HoleGrid
from library_types import (MOUNTABLE_MIRRORS, MOUNT_TYPES_BY_SYMBOL, PART_TYPES, TYPES_BY_SYMBOL, DlcComponentType, ModelRevision,
                           has_model, model_key)
from mirror_assembly import MountModel, assembly_models
from optical_parameters import LEGACY_APERTURE_FIELD, legacy_parameter_text, validate_optical_parameters
from purchase_part import PurchasePart
from schematic_symbols import SYMBOLS, component_symbol
from table_dimensions import TableDimension
from table_guides import TableGuide


SCHEMATIC_CARD_SIZE = (156, 58)
PLACEHOLDER_XY_BOUNDS = (-14, 14, -12, 12)
DEFAULT_BEAM_HEIGHT_MM = 60.0
MOUNT_REFERENCE = "mount"
OPTICAL_REFERENCE = "optical"
BEAM_EXIT_PORTS = {"auto": "Default", "reflected": "Reflected", "transmitted": "Transmitted"}
LAYOUT_INLINE_SYMBOLS = {"lens", "cylindrical_lens", "hwp", "qwp", "aperture", "plate"}
LAYOUT_SPLITTER_SYMBOLS = {"splitter", "pbs"}
LAYOUT_AIM_FIELDS = {
    "auto_aim_mirrors": MOUNTABLE_MIRRORS,
    "auto_align_components": LAYOUT_INLINE_SYMBOLS | LAYOUT_SPLITTER_SYMBOLS,
}
LAYOUT_AIM_SYMBOLS = set.union(*LAYOUT_AIM_FIELDS.values())
ANNOTATION_DEFAULTS = {"label": "", "notes": "", "symbol": "auto", "schematic_angle_deg": 0}
BILL_SECTIONS = ("Optical Components", "Optomechanics", "Other Components")


@dataclass
class Component:
    id: str
    category: str
    spec_label: str
    maker: str
    number: str
    x: float
    y: float
    label: str = ""
    notes: str = ""
    symbol: str = "auto"
    schematic_angle_deg: float = 0
    mount: MountModel | None = None
    model_revision: ModelRevision | None = None
    auto_orient: bool = True
    optic_purchase: PurchasePart | None = None
    mount_purchase: PurchasePart | None = None
    component_kind: DlcComponentType | None = None
    beam_parameters: dict | None = None
    opa_ports: dict[str,str] | None = None
    dispersion: dict | None = None

    @property
    def display_label(self):
        return self.label or self.spec_label

    @property
    def caption(self):
        return f"{self.label} · {self.spec_label}" if self.label and self.label != self.spec_label else self.spec_label

    @property
    def model_label(self):
        if self.model_revision is not None and self.model_revision.scoped:
            return self.spec_label
        if not self.number:
            return "Unspecified"
        return f"{self.maker} / {self.number}" if self.maker else self.number

    @property
    def model_description(self):
        optic = self.model_label
        if self.optic_purchase is not None:
            optic = "\n".join(value for value in (f"Part: {self.optic_purchase.label}",
                                                   self.optic_purchase.parameters, f"CAD: {optic}") if value)
        if self.mount is not None:
            optic = f"{optic}\nMount CAD: {self.mount.label}"
        if self.mount_purchase is not None:
            optic = f"{optic}\nMount part: {self.mount_purchase.label}"
        return optic

    @property
    def component_type(self):
        return self.component_kind.name if self.component_kind is not None else SYMBOLS[component_symbol(self)][0]

    @property
    def schematic_parameters(self):
        return self.optic_purchase.parameters if self.optic_purchase is not None else ""


@dataclass(frozen=True)
class BillItem:
    component_id: str
    category: str
    maker: str
    number: str
    symbol: str | None = None
    specifications: str = ""
    section: str = "Other Components"

    @property
    def group_key(self):
        parameters = "" if self.number else self.specifications
        return (self.section, *(identity(" ".join(value.split())) for value in
                                (self.category, self.number, self.maker, parameters)))


def bill_section(type_id):
    if type_id.startswith("optics."):
        return "Optical Components"
    if type_id.startswith("optomechanics."):
        return "Optomechanics"
    return "Other Components"


def can_mount_on_stage(part):
    return component_symbol(part) not in {"translation_stage", "beam_entry"}


def placed_stage_payloads(links, placements):
    return {stage: placed for stage, payloads in links.items()
            if stage in placements and (placed := tuple(key for key in payloads if key in placements))}


@dataclass
class Beam:
    id: str
    source: str
    target: str
    name: str = ""
    wavelength_nm: float | None = None
    exit_port: str = "auto"

    @property
    def label(self):
        wavelength = f"{self.wavelength_nm:g} nm" if self.wavelength_nm is not None else ""
        return " · ".join(part for part in (self.name, wavelength) if part)


@dataclass(frozen=True)
class Placement:
    x_mm: float
    y_mm: float
    yaw_deg: float
    reference: str = MOUNT_REFERENCE
    stage_position_mm: float = 0.0


@dataclass(frozen=True)
class BeamPath:
    id: str
    name: str
    component_ids: tuple[str, ...] = ()


MEASUREMENT_UNITS = {
    "Average Power": ("µW", "mW", "W"),
    "Pulse Energy": ("nJ", "µJ", "mJ"),
}


@dataclass(frozen=True)
class Measurement:
    component_id: str
    component_label: str
    point: str
    quantity: str
    value: float
    unit: str
    note: str
    timestamp: str

    def validate(self):
        if (not all(isinstance(text, str) for text in
                    (self.component_id, self.component_label, self.point, self.quantity,
                     self.unit, self.note, self.timestamp))
                or not self.component_id or not self.component_label or not self.point.strip()
                or self.unit not in MEASUREMENT_UNITS.get(self.quantity, ())
                or type(self.value) not in (float, int) or not math.isfinite(self.value)
                or self.value < 0):
            raise ValueError("Enter a named measurement point, a valid unit and a nonnegative value.")
        validate_record_timestamp(self.timestamp)


@dataclass(frozen=True)
class MaintenanceNote:
    component_id: str
    component_label: str
    note: str
    timestamp: str

    def validate(self):
        if any(not isinstance(value, str) or not value.strip()
               for value in (self.component_id, self.component_label, self.note, self.timestamp)):
            raise ValueError("Enter a note for the selected component.")
        validate_record_timestamp(self.timestamp)


def validate_record_timestamp(value):
    try:
        timestamp = datetime.fromisoformat(value)
    except ValueError as error:
        raise ValueError("Invalid record timestamp.") from error
    if timestamp.tzinfo is None:
        raise ValueError("Record timestamps must include a time zone.")


def identity(text):
    return unicodedata.normalize("NFKC", text).casefold()


def validate_beam(beam, components, beams):
    if (not isinstance(beam.id, str) or not beam.id
            or not isinstance(beam.source, str) or not isinstance(beam.target, str)
            or beam.source == beam.target or beam.source not in components or beam.target not in components):
        raise ValueError("Choose two different components in the schematic.")
    if not isinstance(beam.name, str):
        raise ValueError("The beam name must be text.")
    if not isinstance(beam.exit_port, str) or beam.exit_port not in BEAM_EXIT_PORTS:
        raise ValueError("Choose a default, reflected or transmitted beam exit.")
    value = beam.wavelength_nm
    if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or value <= 0):
        raise ValueError("Enter a positive wavelength or leave it unspecified.")
    if any(other.id != beam.id
           and (other.source, other.target, identity(other.name), other.wavelength_nm)
           == (beam.source, beam.target, identity(beam.name), value)
           for other in beams.values()):
        raise ValueError("A beam with these endpoints, name and wavelength already exists.")


def restore_model_source(model, legacy_sources):
    ref = model.model_revision
    if ref is None or ref.pack_id is None:
        pack_id = legacy_sources.get((identity(model.maker), identity(model.number), ref))
        if pack_id is not None:
            ref = replace(ref, pack_id=pack_id) if ref is not None else ModelRevision(None, pack_id=pack_id)
    if successor := stage_successor(ref):
        return replace(ref, pack_id=BUILTIN_PACK_ID, part_id=successor)
    if migrated_stage(ref):
        ref = replace(ref, pack_id=BUILTIN_PACK_ID)
    return ref


def schematic_payload(components, beams):
    records, annotations, mounts, revisions = [], {}, {}, {}
    orientation = {}
    optic_mounts, purchases = {}, {}
    for part in components:
        record = asdict(part)
        if not part.dispersion:
            record.pop("dispersion")
        if not part.opa_ports:
            record.pop("opa_ports")
        if part.beam_parameters is None:
            record.pop("beam_parameters")
        purchase = {}
        for slot in ("optic", "mount"):
            name = f"{slot}_purchase"
            record.pop(name)
            if (detail := getattr(part, name)) is not None:
                purchase[slot] = detail.to_data()
        if "optic" not in purchase and part.model_revision is None and (part.maker or part.number):
            purchase["optic"] = PurchasePart().to_data()
        if "mount" not in purchase and part.mount is not None and part.mount.model_revision is None:
            purchase["mount"] = PurchasePart().to_data()
        if purchase:
            purchases[part.id] = purchase
        if not record.pop("auto_orient"):
            orientation[part.id] = False
        bindings = {}
        record.pop("model_revision")
        if part.model_revision is not None:
            bindings["model"] = part.model_revision.to_data()
        if mount := record.pop("mount"):
            mount.pop("model_revision")
            reference = part.mount.model_revision
            if component_symbol(part) in MOUNTABLE_MIRRORS:
                if reference is not None:
                    bindings["mount"] = reference.to_data()
                mounts[part.id] = mount
            else:
                if reference is not None:
                    mount["model_reference"] = reference.to_data()
                optic_mounts[part.id] = mount
        if bindings:
            revisions[part.id] = bindings
        if record["component_kind"] is None:
            record.pop("component_kind")
        annotation = {}
        for field, default in ANNOTATION_DEFAULTS.items():
            value = record.pop(field)
            if value != default:
                annotation[field] = value
        records.append(record)
        if annotation:
            annotations[part.id] = annotation
    data = {"components": records, "beams": [asdict(beam) for beam in beams]}
    if annotations:
        data["schematic_annotations"] = annotations
    if orientation:
        data["schematic_auto_orient"] = orientation
    if mounts:
        data["mirror_mounts"] = mounts
    if optic_mounts:
        data["optic_mounts"] = optic_mounts
    if purchases:
        data["purchase_parts"] = purchases
    if revisions:
        data["model_references"] = revisions
    return data


@dataclass(frozen=True)
class SchematicMark:
    id: str
    x: float
    y: float
    text: str = ""
    width: float = 120
    height: float = 80

    @classmethod
    def from_data(cls, data):
        try:
            mark = cls(**data)
        except TypeError as error:
            raise ValueError("Invalid schematic annotation.") from error
        if (not isinstance(mark.id, str) or not mark.id.strip() or not isinstance(mark.text, str)
                or any(type(v) not in (float, int) or not math.isfinite(v)
                       for v in (mark.x, mark.y, mark.width, mark.height))
                or min(mark.width, mark.height) <= 0):
            raise ValueError("Invalid schematic annotation.")
        return mark


class Project:
    # Runtime rendering hook only. Never serialized into a drawing.
    spectrum_provider = None

    def spectral_edges(self):
        return self.spectrum_provider(self) if self.spectrum_provider else {}

    def __init__(self):
        self.feature_extensions = {}
        self.marks = {}
        self.components = {}
        self.dlc_requirements = {}
        self.beams = {}
        self.beam_paths = {}
        self.beam_path_reference = None
        self.placements = {}
        self.stage_payloads = {}
        self.auto_aim_components = set()
        self.position_locks = set()
        self.dimensions = {}
        self.guides = {}
        self.measurements = []
        self.maintenance_notes = []
        self.board_width_mm = 1200
        self.board_height_mm = 900
        self.beam_height_mm = DEFAULT_BEAM_HEIGHT_MM
        self.hole_grid = HoleGrid()

    def make_component(self, snapshot, position=None):
        if position is None:
            index = 0
            while True:
                x, y = (index % 4) * 255, (index // 4) * 105
                if not any(abs(x - part.x) < 155 and abs(y - part.y) < 60
                           for part in self.components.values()):
                    break
                index += 1
        else:
            x, y = position
        return Component(**{"id": uuid4().hex, **snapshot}, x=x, y=y)

    def add(self, snapshot):
        part = self.make_component(snapshot)
        self.components[part.id] = part
        return part

    def beam_input_port(self, beam):
        """A retraced splitter arm re-enters through its original exit face."""
        if component_symbol(self.components[beam.target]) in LAYOUT_SPLITTER_SYMBOLS:
            exits = {other.exit_port for other in self.beams.values()
                     if other.source == beam.target and other.target == beam.source}
            if len(exits) == 1:
                return exits.pop()
        return "input"

    def store_beam(self, beam):
        validate_beam(beam, self.components, self.beams)
        self.beams[beam.id] = beam

    def store_beam_path(self, path):
        if (not isinstance(path.id, str) or not path.id.strip()
                or not isinstance(path.name, str) or not path.name.strip()
                or not isinstance(path.component_ids, tuple)
                or any(not isinstance(key, str) or not key.strip() for key in path.component_ids)):
            raise ValueError("The beam path must have a name and valid component IDs.")
        if any(other.id != path.id and identity(other.name.strip()) == identity(path.name.strip())
               for other in self.beam_paths.values()):
            raise ValueError("A beam path already has this name.")
        self.beam_paths[path.id] = path

    def remove_beam_path(self, path_id):
        del self.beam_paths[path_id]
        if self.beam_path_reference == path_id:
            self.beam_path_reference = None

    def remove_selection(self, component_ids, beam_ids):
        for beam_id, beam in tuple(self.beams.items()):
            if beam_id in beam_ids or beam.source in component_ids or beam.target in component_ids:
                del self.beams[beam_id]
        self.guides = {k: g for k, g in self.guides.items() if set(component_ids).isdisjoint(g.anchors)}
        for component_id in component_ids:
            del self.components[component_id]
            self.placements.pop(component_id, None)
            self.auto_aim_components.discard(component_id)
            self.position_locks.discard(component_id)
        self.stage_payloads = placed_stage_payloads(self.stage_payloads, self.placements)

    def movement_lock(self, key):
        """Return the component whose position would be disturbed by moving key."""
        if key in self.position_locks:
            return key
        return next((k for k in self.stage_payloads.get(key, ()) if k in self.position_locks), None)

    def stage_for(self, component_id):
        return next((stage for stage, payloads in self.stage_payloads.items() if component_id in payloads), None)

    def stages_by_payload(self):
        return {payload: stage for stage, payloads in self.stage_payloads.items() for payload in payloads}

    def validate_stage_payloads(self, links, placements):
        assigned = set()
        for stage, payloads in links.items():
            if (stage not in placements or component_symbol(self.components[stage]) != "translation_stage"
                    or not isinstance(payloads, tuple) or not payloads):
                raise ValueError("Mount components on a placed translation stage.")
            for payload in payloads:
                if (not isinstance(payload, str) or payload not in placements or payload in assigned
                        or not can_mount_on_stage(self.components[payload])):
                    raise ValueError("Each placed component can be mounted on only one translation stage.")
                assigned.add(payload)

    def place(self, component_id, placement):
        self.validate_placement(component_id, placement)
        self.placements[component_id] = placement

    def place_many(self, placements):
        for key, placement in placements.items():
            self.validate_placement(key, placement)
        self.placements.update(placements)

    def validate_placement(self, component_id, placement):
        if self.movement_lock(component_id) is not None and self.placements.get(component_id) != placement:
            raise ValueError("Unlock the component or its mounted optic before moving it.")
        if component_id not in self.components:
            raise ValueError("Choose a component in the project.")
        if (not all(type(value) in (int, float) and math.isfinite(value)
                    for value in (placement.x_mm, placement.y_mm, placement.yaw_deg))
                or not 0 <= placement.x_mm <= self.board_width_mm
                or not 0 <= placement.y_mm <= self.board_height_mm
                or not -360 <= placement.yaw_deg <= 360):
            raise ValueError("Coordinates must lie within the board and yaw within ±360°.")
        if placement.reference not in (MOUNT_REFERENCE, OPTICAL_REFERENCE):
            raise ValueError("Choose an optical or mounting reference for placement.")
        position = placement.stage_position_mm
        if (type(position) not in (int, float) or not math.isfinite(position)
                or (position and component_symbol(self.components[component_id]) != "translation_stage")):
            raise ValueError("Choose a finite carriage position for a placed translation stage.")

    def set_beam_height(self, height):
        self.validate_beam_height(height)
        self.beam_height_mm = height

    @staticmethod
    def validate_beam_height(height):
        if height is not None and (type(height) not in (int, float) or not math.isfinite(height)
                                   or not 0 < height <= 10000):
            raise ValueError("Enter a beam height greater than 0 and no more than 10,000 mm.")

    def resize_board(self, width, height):
        self.validate_board_size(width, height)
        self.board_width_mm, self.board_height_mm = width, height

    def validate_board_size(self, width, height):
        if not all(type(value) in (int, float) and math.isfinite(value) and 1 <= value <= 10000
                   for value in (width, height)):
            raise ValueError("Enter board dimensions from 1 to 10,000 mm.")
        if any(placement.x_mm > width or placement.y_mm > height
               for placement in self.placements.values()):
            raise ValueError("Move or unplace components that would fall outside the new board.")

    def record_measurement(self, component_id, point, quantity, value, unit, note):
        if component_id not in self.components:
            raise ValueError("Select a component before adding a measurement.")
        component = self.components[component_id]
        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        entry = Measurement(component_id, component.caption, point, quantity,
                            value, unit, note, timestamp)
        entry.validate()
        self.measurements.append(entry)

    def record_note(self, component_id, note):
        if component_id not in self.components:
            raise ValueError("Select a component before adding a note.")
        if not isinstance(note, str):
            raise ValueError("Enter a note for the selected component.")
        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        entry = MaintenanceNote(component_id, self.components[component_id].caption, note.strip(), timestamp)
        entry.validate()
        self.maintenance_notes.append(entry)

    def bill(self):
        groups = defaultdict(list)
        for part in self.components.values():
            symbol = component_symbol(part)
            type_id = part.component_kind.base_type if part.component_kind is not None else TYPES_BY_SYMBOL[symbol]
            purchase = part.optic_purchase or PurchasePart()
            optic = BillItem(part.id, part.component_type, purchase.maker.strip(), purchase.number.strip(),
                             symbol, purchase.parameters, bill_section(type_id))
            groups[optic.group_key].append(optic)
            if part.mount_purchase is not None or part.mount is not None:
                mount_type = MOUNT_TYPES_BY_SYMBOL[symbol]
                purchase = part.mount_purchase or PurchasePart()
                mount = BillItem(part.id, PART_TYPES[mount_type].name, purchase.maker.strip(),
                                 purchase.number.strip(), specifications=purchase.parameters,
                                 section=bill_section(mount_type))
                groups[mount.group_key].append(mount)
        ordered = sorted(groups, key=lambda key: (BILL_SECTIONS.index(key[0]), key[1], not key[2], *key[2:]))
        return [groups[key] for key in ordered]

    @classmethod
    def load(cls, path):
        # JSON normally keeps only the last occurrence, losing earlier placements on save.
        def unique_fields(pairs):
            fields = {}
            for key, value in pairs:
                if key in fields:
                    raise ValueError(f"Duplicate project field: {key!r}")
                fields[key] = value
            return fields

        content = Path(path).read_text(encoding="utf-8-sig")
        return cls.from_data(json.loads(content, object_pairs_hook=unique_fields))

    @classmethod
    def from_data(cls, data):
        if (not isinstance(data, dict) or type(data.get("version")) is not int
                or data["version"] not in (1, 2, 3)
                or not isinstance(data.get("components"), list)):
            raise ValueError("Unrecognized project file format.")
        annotations = data.get("schematic_annotations", {})
        if not isinstance(annotations, dict):
            raise ValueError("The project contains invalid schematic annotations.")
        orientation = data.get("schematic_auto_orient", {})
        if not isinstance(orientation, dict) or any(type(value) is not bool for value in orientation.values()):
            raise ValueError("The project contains invalid automatic orientation settings.")
        optical = data.get("optical_parameters", {})
        if not isinstance(optical, dict):
            raise ValueError("The project contains invalid optical parameters.")
        mounts = data.get("mirror_mounts", {})
        if not isinstance(mounts, dict):
            raise ValueError("The project contains invalid mirror mounts.")
        optic_mounts = data.get("optic_mounts", {})
        if not isinstance(optic_mounts, dict) or mounts.keys() & optic_mounts.keys():
            raise ValueError("The project contains invalid optic mounts.")
        purchases = data.get("purchase_parts", {})
        if not isinstance(purchases, dict):
            raise ValueError("The project contains invalid purchase details.")
        revisions = data.get("model_references", data.get("model_revisions", {}))
        if not isinstance(revisions, dict):
            raise ValueError("The project contains invalid model references.")
        project = cls()
        extensions = data.get("feature_extensions", {})
        if not isinstance(extensions, dict):
            raise ValueError("Invalid project feature extensions.")
        project.feature_extensions = extensions
        marks = data.get("schematic_marks", [])
        if not isinstance(marks, list):
            raise ValueError("Invalid schematic annotations.")
        for entry in marks:
            mark = SchematicMark.from_data(entry)
            if mark.id in project.marks:
                raise ValueError("Duplicate schematic annotation.")
            project.marks[mark.id] = mark
        dependencies = data.get("dlc_requirements", [])
        if not isinstance(dependencies, list):
            raise ValueError("The project contains invalid DLC requirements.")
        legacy_sources = {}
        for item in dependencies:
            dependency = DlcRequirement.from_data(item)
            if successor := stage_successor(dependency):
                dependency = replace(dependency, pack_id=BUILTIN_PACK_ID, publisher=BUILTIN_PACK_NAME,
                                     part_id=successor, version=None)
            elif migrated_stage(dependency):
                dependency = replace(dependency, pack_id=BUILTIN_PACK_ID, publisher=BUILTIN_PACK_NAME,
                                     version="1.9.0" if dependency.revision else None)
            project.dlc_requirements[dependency.model_key] = dependency
            if dependency.revision is not None or dependency.part_id is None:
                reference = ModelRevision(dependency.part_id, dependency.revision) if dependency.part_id else None
                sku = identity(dependency.maker), identity(dependency.number)
                legacy_sources[(*sku, reference)] = dependency.pack_id
        for entry in data["components"]:
            if not isinstance(entry, dict):
                raise ValueError("The project contains an invalid component record.")
            key = entry.get("id")
            annotation = annotations.get(key, {}) if isinstance(key, str) else {}
            if not isinstance(annotation, dict) or annotation.keys() - ANNOTATION_DEFAULTS.keys():
                raise ValueError("The project contains invalid schematic annotations.")
            parameters = optical.get(key, {}) if isinstance(key, str) else {}
            if isinstance(parameters, dict):
                parameters = {name: value for name, value in parameters.items() if name != LEGACY_APERTURE_FIELD}
            purchase = purchases.get(key, {}) if isinstance(key, str) else {}
            if not isinstance(purchase, dict) or purchase.keys() - {"optic", "mount"}:
                raise ValueError("The project contains invalid purchase details.")
            saved_revisions = revisions.get(key, {}) if isinstance(key, str) else {}
            if not isinstance(saved_revisions, dict) or saved_revisions.keys() - {"model", "mount"}:
                raise ValueError("The project contains invalid model references.")
            binding = ModelRevision.from_data(saved_revisions["model"]) if "model" in saved_revisions else None
            mount_rev = ModelRevision.from_data(saved_revisions["mount"]) if "mount" in saved_revisions else None
            mount = (MountModel.from_data(mounts[key], revision=mount_rev)
                     if isinstance(key, str) and key in mounts else None)
            if isinstance(key, str) and key in optic_mounts:
                record = optic_mounts[key]
                if not isinstance(record, dict) or mount_rev is not None:
                    raise ValueError("The project contains an invalid optic mount.")
                record = record.copy()
                reference = record.pop("model_reference", record.pop("model_revision", None))
                mount = MountModel.from_data(
                    record, revision=ModelRevision.from_data(reference) if reference is not None else None,
                )
            kind = entry.get("component_kind")
            try:
                part = Component(**{**entry, **annotation,
                                    "mount": mount, "model_revision": binding,
                                    "component_kind": DlcComponentType.from_data(kind) if kind is not None else None,
                                    "optic_purchase": PurchasePart.from_data(purchase["optic"]) if "optic" in purchase else None,
                                    "mount_purchase": PurchasePart.from_data(purchase["mount"]) if "mount" in purchase else None,
                                    "auto_orient": orientation.get(key, True) if isinstance(key, str) else True})
            except TypeError as error:
                raise ValueError("The project contains invalid component fields.") from error
            validate_dispersion(part.dispersion)
            if part.opa_ports is not None and (not isinstance(part.opa_ports,dict) or any(
                    not isinstance(value,str) or not value for value in part.opa_ports.values())):
                raise ValueError("Invalid OPA port bindings.")
            params = part.beam_parameters
            if params is not None and (not isinstance(params, dict) or any(
                    type(v) not in (float, int) or abs(v) > 1e9 or not math.isfinite(v)
                    for v in params.values())):
                raise ValueError("Invalid optical beam parameters.")
            if (any(not isinstance(value, str) for value in
                    (part.id, part.category, part.spec_label, part.maker, part.number,
                     part.label, part.notes, part.symbol))
                    or not part.id or not part.spec_label or part.id in project.components
                    or part.symbol not in SYMBOLS
                    or any(type(value) not in (float, int) or not math.isfinite(value)
                           for value in (part.x, part.y, part.schematic_angle_deg))
                    or not -360 <= part.schematic_angle_deg <= 360):
                raise ValueError("The project contains invalid component data.")
            validate_optical_parameters(parameters)
            if (binding is not None and not has_model(part)) or (
                mount_rev is not None and mount is None
            ):
                raise ValueError("The project contains an incomplete model reference.")
            if part.component_kind is not None and (
                part.component_kind.symbol is None or part.symbol not in ("auto", part.component_kind.symbol)
            ):
                raise ValueError("The component type and schematic symbol do not match.")
            if part.optic_purchase is None and binding is None and (part.maker or part.number):
                part.optic_purchase = PurchasePart(part.maker, part.number)
            if parameters:
                existing = part.optic_purchase or PurchasePart()
                text = "\n".join(value for value in (existing.parameters, legacy_parameter_text(parameters)) if value)
                part.optic_purchase = PurchasePart(existing.maker, existing.number, specifications=text)
            if part.mount_purchase is None and mount is not None and mount.model_revision is None:
                part.mount_purchase = PurchasePart(mount.maker, mount.number)
            part.model_revision = restore_model_source(part, legacy_sources)
            if stage_successor(binding):
                side = "Left" if binding.part_id.endswith("-left") else "Right"
                if part.spec_label == f"XR25P/M {side}-Handed":
                    part.spec_label = f"OCS-TS25-{side[0]} 25 mm Translation Stage ({side})"
            if mount is not None:
                part.mount = replace(mount, model_revision=restore_model_source(mount, legacy_sources))
            if (mount is not None or part.mount_purchase is not None) and component_symbol(part) not in MOUNT_TYPES_BY_SYMBOL:
                raise ValueError("This symbol does not have a mount slot.")
            project.components[part.id] = part
        if annotations.keys() - project.components.keys():
            raise ValueError("The project contains annotations for unknown components.")
        if orientation.keys() - project.components.keys():
            raise ValueError("The project contains automatic orientation settings for unknown components.")
        if optical.keys() - project.components.keys():
            raise ValueError("The project contains optical parameters for unknown components.")
        if mounts.keys() - project.components.keys():
            raise ValueError("The project contains mounts for unknown components.")
        if (optic_mounts.keys() | purchases.keys()) - project.components.keys():
            raise ValueError("The project contains assembly or purchase details for unknown components.")
        if revisions.keys() - project.components.keys():
            raise ValueError("The project contains model references for unknown components.")
        beams = data.get("beams", []) if data["version"] == 1 else data.get("beams")
        if not isinstance(beams, list):
            raise ValueError("The project has no valid beam list.")
        for entry in beams:
            if not isinstance(entry, dict):
                raise ValueError("The project contains an invalid beam record.")
            try:
                beam = Beam(**entry)
            except TypeError as error:
                raise ValueError("The project contains invalid beam fields.") from error
            if isinstance(beam.id, str) and beam.id in project.beams:
                raise ValueError("The project contains duplicate beam IDs.")
            project.store_beam(beam)
        if "layout" in data:
            layout = data["layout"]
            if not isinstance(layout, dict) or not isinstance(layout.get("placements"), dict):
                raise ValueError("The project contains invalid layout data.")
            project.resize_board(layout.get("width_mm"), layout.get("height_mm"))
            project.set_beam_height(layout.get("beam_height_mm") if data["version"] >= 3 else None)
            if "hole_grid" in layout:
                project.hole_grid = HoleGrid.from_data(layout["hole_grid"])
            for component_id, entry in layout["placements"].items():
                if not isinstance(entry, dict):
                    raise ValueError("The project contains an invalid layout placement.")
                try:
                    placement = Placement(**entry)
                except TypeError as error:
                    raise ValueError("The project contains invalid placement fields.") from error
                project.place(component_id, placement)
            stage_positions = layout.get("stage_positions_mm", {})
            if not isinstance(stage_positions, dict) or stage_positions.keys() - project.placements.keys():
                raise ValueError("The project contains invalid stage positions.")
            for component_id, position in stage_positions.items():
                project.place(component_id, replace(project.placements[component_id], stage_position_mm=position))
            locks = layout.get("position_locks", [])
            if not isinstance(locks, list) or any(not isinstance(k, str) or k not in project.placements
                                                  for k in locks):
                raise ValueError("Invalid locked component in Layout.")
            project.position_locks = set(locks)
            raw_payloads = layout.get("stage_payloads", {})
            if not isinstance(raw_payloads, dict):
                raise ValueError("The project contains invalid stage attachments.")
            payloads = {}
            for stage, members in raw_payloads.items():
                # Earlier projects stored a single component ID as a string.
                if isinstance(members, str):
                    members = [members]
                if not isinstance(members, list):
                    raise ValueError("The project contains invalid stage attachments.")
                payloads[stage] = tuple(members)
            project.validate_stage_payloads(payloads, project.placements)
            project.stage_payloads = payloads
            for field, symbols in LAYOUT_AIM_FIELDS.items():
                auto_aim = layout.get(field, [])
                if not isinstance(auto_aim, list) or any(
                    not isinstance(key, str) or key not in project.components
                    or component_symbol(project.components[key]) not in symbols for key in auto_aim
                ):
                    raise ValueError("The project contains invalid automatic alignment settings.")
                project.auto_aim_components.update(auto_aim)
            guides = layout.get("guides", [])
            if not isinstance(guides, list):
                raise ValueError("Invalid table guides list.")
            for entry in guides:
                guide = TableGuide.from_data(entry, project.components)
                if guide.id in project.guides:
                    raise ValueError("Duplicate table guide ID.")
                project.guides[guide.id] = guide
            dimensions = layout.get("dimensions", [])
            if not isinstance(dimensions, list):
                raise ValueError("The project contains an invalid table dimensions list.")
            for entry in dimensions:
                dimension = TableDimension.from_data(entry)
                if dimension.id in project.dimensions:
                    raise ValueError("The project contains duplicate table dimension IDs.")
                project.dimensions[dimension.id] = dimension
        measurements = data.get("measurements", [])
        if not isinstance(measurements, list):
            raise ValueError("The project contains an invalid measurement log.")
        for entry in measurements:
            if not isinstance(entry, dict):
                raise ValueError("The project contains an invalid measurement record.")
            try:
                record = Measurement(**entry)
            except TypeError as error:
                raise ValueError("The project contains invalid measurement fields.") from error
            record.validate()
            project.measurements.append(record)
        notes = data.get("maintenance_notes", [])
        if not isinstance(notes, list):
            raise ValueError("The project contains an invalid maintenance note log.")
        for entry in notes:
            if not isinstance(entry, dict):
                raise ValueError("The project contains an invalid maintenance note.")
            try:
                note = MaintenanceNote(**entry)
            except TypeError as error:
                raise ValueError("The project contains invalid maintenance note fields.") from error
            note.validate()
            project.maintenance_notes.append(note)
        beam_paths = data.get("beam_paths", [])
        if not isinstance(beam_paths, list):
            raise ValueError("The project contains an invalid beam path list.")
        for entry in beam_paths:
            if not isinstance(entry, dict) or not isinstance(entry.get("component_ids"), list):
                raise ValueError("The project contains an invalid beam path record.")
            try:
                path = BeamPath(**{**entry, "component_ids": tuple(entry["component_ids"])})
            except TypeError as error:
                raise ValueError("The project contains invalid beam path fields.") from error
            if isinstance(path.id, str) and path.id in project.beam_paths:
                raise ValueError("The project contains duplicate beam path IDs.")
            project.store_beam_path(path)
        reference = data.get("beam_path_reference")
        if reference is not None and (not isinstance(reference, str) or reference not in project.beam_paths):
            raise ValueError("The project contains an invalid reference beam path.")
        project.beam_path_reference = reference
        project.import_path_optics()
        return project

    def import_path_optics(self):
        """Read P1/P2 values only when all routes agree. Explicit clears stay empty."""
        feature = self.feature_extensions.get("beam-propagation")
        if not isinstance(feature, dict) or not isinstance(feature.get("paths"), dict):
            return
        candidates = defaultdict(lambda: defaultdict(set))
        for key, cfg in feature["paths"].items():
            path = self.beam_paths.get(key)
            if not path or not path.component_ids or not isinstance(cfg, dict):
                continue
            for field in ("nm", "diameter", "waist_mm"):
                value = cfg.get(field, 0 if field == "waist_mm" else None)
                if type(value) in (int, float) and abs(value) <= 1e9:
                    candidates[path.component_ids[0]][field].add(value)
            for group, field in (("lenses", "f"), ("apertures", "aperture")):
                if isinstance(cfg.get(group), dict):
                    for k, value in cfg[group].items():
                        if type(value) in (int, float) and abs(value) <= 1e9:
                            candidates[k][field].add(value)
        for k, fields in candidates.items():
            part = self.components.get(k)
            if part and part.beam_parameters is None and component_symbol(part) in ("source", "beam_entry", "lens"):
                part.beam_parameters = {name: next(iter(values)) for name, values in fields.items()
                                        if len(values) == 1}
                if any(len(values)>1 for values in fields.values()):
                    part.beam_parameters["conflict"] = 1

    def save(self, path, *, dlc_requirements=None):
        data = {
            "version": 3,
            "schematic_marks": [asdict(mark) for mark in self.marks.values()],
            **schematic_payload(self.components.values(), self.beams.values()),
            "layout": {
                "width_mm": self.board_width_mm,
                "height_mm": self.board_height_mm,
                "beam_height_mm": self.beam_height_mm,
                "hole_grid": asdict(self.hole_grid),
                "placements": {key: {"x_mm": pose.x_mm, "y_mm": pose.y_mm, "yaw_deg": pose.yaw_deg,
                                     "reference": pose.reference} for key, pose in self.placements.items()},
            },
            "measurements": [asdict(entry) for entry in self.measurements],
        }
        if self.guides:
            data["layout"]["guides"] = [asdict(guide) for guide in self.guides.values()]
        if self.dimensions:
            data["layout"]["dimensions"] = [asdict(dimension) for dimension in self.dimensions.values()]
        stage_positions = {key: pose.stage_position_mm for key, pose in self.placements.items()
                           if pose.stage_position_mm}
        if stage_positions:
            data["layout"]["stage_positions_mm"] = stage_positions
        if self.position_locks:
            data["layout"]["position_locks"] = sorted(self.position_locks)
        if self.stage_payloads:
            data["layout"]["stage_payloads"] = self.stage_payloads
        for field, symbols in LAYOUT_AIM_FIELDS.items():
            keys = sorted(key for key in self.auto_aim_components if component_symbol(self.components[key]) in symbols)
            if keys:
                data["layout"][field] = keys
        if self.maintenance_notes:
            data["maintenance_notes"] = [asdict(note) for note in self.maintenance_notes]
        if self.feature_extensions:
            data["feature_extensions"] = self.feature_extensions
        if self.beam_paths:
            data["beam_paths"] = [asdict(path) for path in self.beam_paths.values()]
        if self.beam_path_reference is not None:
            data["beam_path_reference"] = self.beam_path_reference
        requirements = self.dlc_requirements if dlc_requirements is None else dlc_requirements
        keys = dict.fromkeys(model_key(model) for model in assembly_models(self.components.values()))
        used = {key: requirements[key] for key in keys if key in requirements}
        if used:
            data["dlc_requirements"] = [dependency.to_data() for dependency in used.values()]
        binary = (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
        file = QSaveFile(str(path))
        if not file.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError(file.errorString())
        if file.write(binary) != len(binary) or not file.commit():
            raise OSError(file.errorString())
        self.dlc_requirements.update(used)
