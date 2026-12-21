"""Project operations shared by the desktop and local automation adapters."""
from collections import defaultdict
from copy import copy
from dataclasses import asdict, replace
from math import isfinite
from uuid import uuid4
import unicodedata

from board_view import BoardView
from dlc_support import preferred_builtin_mount
from placement_geometry import carried_placement
from optical_analysis import alignment_report, port_checks
from project import Beam, Placement, LAYOUT_SPLITTER_SYMBOLS, identity
from schematic_orientation import orient_schematic_edit
from schematic_symbols import component_symbol
from table_check import table_issues


def available_models(catalog):
    return {m.model_id: m for m in catalog.drawing_models() if m.symbol}


def describe(project):
    components = []
    for key, part in project.components.items():
        ref = part.model_revision
        components.append(dict(id=key, label=part.display_label, symbol=component_symbol(part),
                               part_id=ref.part_id if ref else None, pack_id=ref.pack_id if ref else None,
                               x=part.x, y=part.y, angle_deg=part.schematic_angle_deg,
                               placement=asdict(project.placements[key]) if key in project.placements else None,
                               locked=bool(project.movement_lock(key)), stage=project.stage_for(key),
                               auto_aim=key in project.auto_aim_components))
    return dict(board_mm=[project.board_width_mm, project.board_height_mm],
                beam_height_mm=project.beam_height_mm, components=components,
                paths=[asdict(path) for path in project.beam_paths.values()],
                reference_path=project.beam_path_reference,
                beams=[asdict(b) for b in project.beams.values()])


def inspect_project(project, catalog, *, alignment=False):
    view = BoardView(catalog=catalog)
    try:
        view.refresh_footprints(project)
        view.render_project(project, None)
        if alignment:
            return alignment_report(project, view.geometries)
        issues = [asdict(issue) for issue in table_issues(project, view)]
        issues.extend(port_checks(project, view.geometries))
        connected = {key for b in project.beams.values() for key in (b.source, b.target)}
        branches = defaultdict(list)
        for beam in project.beams.values():
            if component_symbol(project.components[beam.source]) in LAYOUT_SPLITTER_SYMBOLS:
                branches[beam.source].append(beam)
        for key, outgoing in branches.items():
            if len({b.target for b in outgoing}) > 1 and any(b.exit_port == "auto" for b in outgoing):
                issues.append(dict(kind="Check splitter exits", keys=[key],
                                   detail="Multiple targets with automatic exits. Review the intended branches."))
        for key, part in project.components.items():
            if key not in connected and component_symbol(part) != "translation_stage":
                issues.append(dict(kind="Unconnected", keys=[key], detail="No incident or outgoing beam."))
        return issues
    finally:
        view.annotations.stop()
        view.deleteLater()


def fields(row, required, optional=""):
    if (not isinstance(row, dict) or not set(required.split()) <= row.keys()
            or row.keys() - set((required + " " + optional).split())):
        raise ValueError(f"Expected {required}. Optional fields: {optional or 'none'}.")


def text(value):
    if (not isinstance(value, str) or not value.strip() or len(value) > 100
            or any(unicodedata.category(c).startswith("C") for c in value)):
        raise ValueError("Use 1–100 printable characters for names and references.")
    return value.strip()


def number(value):
    if type(value) not in (int, float) or not -1e6 <= value <= 1e6 or not isfinite(value):
        raise ValueError("Expected a finite number within ±1000000.")
    return value


def prepare(project, catalog, changes, aim):
    """Validate the complete batch against separate dictionaries before any UI mutation."""
    fields(changes, "", "add connect place")
    if (not all(isinstance(rows, list) for rows in changes.values())
            or not 1 <= sum(map(len, changes.values())) <= 64):
        raise ValueError("Provide 1–64 operations in a batch.")
    draft = copy(project)
    draft.components = project.components.copy()
    draft.beams = project.beams.copy()
    draft.placements = project.placements.copy()
    aliases = {}
    used = {identity(p.display_label) for p in project.components.values()}
    models = available_models(catalog) if changes.get("add") else {}
    for op in changes.get("add", []):
        fields(op, "label model_id x y")
        label = text(op["label"])
        if identity(label) in used or label in project.components:
            raise ValueError(f"Choose a unique component label: {label}")
        if type(op["model_id"]) is not int or op["model_id"] not in models:
            raise ValueError("Choose a drawable model from list_models.")
        model = models[op["model_id"]]
        snapshot = dict(model.snapshot(), symbol=model.symbol, label=label, component_kind=model.component_kind)
        part = draft.make_component(snapshot, (number(op["x"]), number(op["y"])))
        draft.components[part.id] = replace(part, mount=preferred_builtin_mount(catalog, part))
        aliases[label] = part.id
        used.add(identity(label))

    def resolve(value):
        key = text(value)
        key = aliases.get(key, key)
        if key not in draft.components:
            raise ValueError("Use an existing component ID or a new label from this batch.")
        return key

    for op in changes.get("connect", []):
        fields(op, "source target", "name wavelength_nm exit_port")
        source, target = resolve(op["source"]), resolve(op["target"])
        port = text(op.get("exit_port", "auto"))
        if port != "auto" and component_symbol(draft.components[source]) not in LAYOUT_SPLITTER_SYMBOLS:
            raise ValueError("Only splitters have reflected and transmitted exits.")
        wavelength = number(op["wavelength_nm"]) if "wavelength_nm" in op else None
        draft.store_beam(Beam(uuid4().hex, source, target, text(op["name"]) if "name" in op else "",
                              wavelength, port))
    draft.components = orient_schematic_edit(project, draft.components, draft.beams)

    updates = {}
    for op in changes.get("place", []):
        fields(op, "component", "x_mm y_mm yaw_deg reference stage_position_mm")
        key = resolve(op["component"])
        if key in updates or draft.stage_for(key):
            raise ValueError("Place each component once. Move mounted payloads through their stage.")
        previous = project.placements.get(key)
        if previous is None and not {"x_mm", "y_mm"} <= op.keys():
            raise ValueError("First placement requires x_mm and y_mm.")
        values = {k: number(v) for k, v in op.items() if k not in ("component", "reference")}
        if "reference" in op:
            values["reference"] = text(op["reference"])
        pose = replace(previous or Placement(0, 0, 0), **values)
        draft.validate_placement(key, pose)
        updates[key] = pose
        for payload in project.stage_payloads.get(key, ()):
            updates[payload] = carried_placement(previous, pose, project.placements[payload])
    draft.place_many(updates)
    if any(p.stage_position_mm for p in updates.values()):
        view = BoardView(catalog=catalog)
        try:
            view.refresh_footprints(draft)
            for key, pose in updates.items():
                travel = getattr(view.geometries.get(key), "stage_travel", None)
                if pose.stage_position_mm and (not travel or not travel.contains(pose.stage_position_mm)):
                    raise ValueError("Carriage position exceeds the stage travel.")
        finally:
            view.deleteLater()
    draft.place_many(aim(draft))
    draft.validate_stage_payloads(draft.stage_payloads, draft.placements)
    if (draft.components, draft.beams, draft.placements) == (project.components, project.beams, project.placements):
        raise ValueError("The proposal would make no changes.")
    return draft, aliases


def differences(before, after):
    """Include indirect changes from auto orientation and linked stages in the review."""
    old = {p["id"]: p for p in describe(before)["components"]}
    new = describe(after)
    return dict(components=[dict(before=old.get(p["id"]), after=p) for p in new["components"]
                            if old.get(p["id"]) != p],
                beams=[b for b in new["beams"] if b["id"] not in before.beams])
