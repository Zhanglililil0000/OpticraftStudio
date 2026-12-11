"""Read a user-selected optolayout v1 JSON file into a new project."""

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from project import OPTICAL_REFERENCE, Beam, Component, Placement, Project, SCHEMATIC_CARD_SIZE, identity


@dataclass
class ImportResult:
    project: Project
    generated_components: int = 0
    outside_board: list[str] = field(default_factory=list)
    conflicting_parts: list[str] = field(default_factory=list)
    missing_links: list[str] = field(default_factory=list)
    duplicate_links: int = 0
    omitted_fields: dict[str, set[str]] = field(default_factory=dict)

    def note_fields(self, section, record, used):
        omitted = {key for key in record.keys() - used if record[key] not in (None, "", [], {})}
        if omitted:
            self.omitted_fields.setdefault(section, set()).update(omitted)

    def summary(self):
        project = self.project
        lines = [
            f"Components: {len(project.components)}",
            f"Board placements: {len(project.placements)}",
            f"Directed beams: {len(project.beams)}",
        ]
        if self.omitted_fields:
            lines.append("See Show Details for source fields that are not imported.")
        if self.generated_components:
            lines.append(f"Schematic components created from board-only records: {self.generated_components}")
        if self.outside_board:
            lines.append(f"Components left unplaced because their positions are outside the board: "
                         f"{len(self.outside_board)}")
        if self.conflicting_parts:
            lines.append(f"Conflicting part numbers resolved using the physical layout: "
                         f"{len(self.conflicting_parts)}")
        if self.missing_links:
            lines.append(f"Beams skipped due to missing endpoints or self-connections: {len(self.missing_links)}")
        if self.duplicate_links:
            lines.append(f"Identical beams merged: {self.duplicate_links}")
        lines.append("Save as an .opticraft file to keep the imported project.")
        return "\n".join(lines)

    def details(self):
        lines = ["Only the selected JSON file was read. CAD, related files, and logbooks are not imported."]
        if self.omitted_fields:
            lines.append("\nSource fields without an equivalent in this import:")
            for section, keys in self.omitted_fields.items():
                lines.append(f"  {section}: {', '.join(sorted(keys))}")
        for title, records in (
            ("Unplaced board components", self.outside_board),
            ("Conflicting part numbers", self.conflicting_parts),
            ("Skipped beam records", self.missing_links),
        ):
            if records:
                lines.append(f"\n{title}: {', '.join(records)}")
        return "\n".join(lines)


def records(document, key):
    rows = document.get(key, [])
    if not isinstance(rows, list):
        raise ValueError(f"'{key}' must be a list.")
    by_id = {}
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"].strip():
            raise ValueError(f"Record {index} in '{key}' is missing a valid ID.")
        if row["id"] in by_id:
            raise ValueError(f"Duplicate ID '{row['id']}' in '{key}'.")
        by_id[row["id"]] = row
    return by_id


def coordinate(record, key, default=None):
    value = record.get(key, default)
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"'{record.get('id', 'table')}' has an invalid {key} value.")
    return value


def text_field(record, key):
    value = record.get(key, "")
    if not isinstance(value, str):
        raise ValueError(f"'{record['id']}' has an invalid {key} value.")
    return value.strip()


def add_component(project, record, *, layer, category_key, scale, y_offset=0):
    key = f"{layer}:{record['id']}"
    category = text_field(record, category_key).replace("_", " ").capitalize() or "Imported component"
    label = text_field(record, "label") or category
    x = coordinate(record, "x") * scale
    y = coordinate(record, "y") * scale + y_offset
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError(f"Component '{record['id']}' has out-of-range coordinates.")
    project.components[key] = Component(key, category, label, "", text_field(record, "part_number"), x, y)
    return key


def space_schematic_cards(components):
    width, height = SCHEMATIC_CARD_SIZE
    x_spacing, y_spacing = width + 14, height + 12
    placed = []
    for part in sorted(components, key=lambda card: (card.y, card.x)):
        neighbors = sorted(other.y for other in placed if abs(part.x - other.x) < x_spacing)
        for y in neighbors:
            if abs(part.y - y) < y_spacing:
                part.y = y + y_spacing
        placed.append(part)


def import_layout(filename):
    data = json.loads(Path(filename).read_text(encoding="utf-8-sig"))
    if (not isinstance(data, dict) or data.get("format") != "optolayout"
            or type(data.get("version")) is not int or data["version"] != 1):
        raise ValueError("Choose an optolayout version 1 JSON file.")
    table = data.get("table", {})
    schematic = data.get("schematic", {})
    if not isinstance(table, dict) or not isinstance(schematic, dict):
        raise ValueError("The table and schematic sections must be objects.")

    project = Project()
    project.resize_board(coordinate(table, "width", 609.6), coordinate(table, "height", 457.2))
    width, height = project.board_width_mm, project.board_height_mm
    result = ImportResult(project)
    result.note_fields("Project", data, {"format", "version", "table", "schematic", "components", "beams"})
    result.note_fields("Table", table, {"width", "height"})
    result.note_fields("Schematic", schematic, {"elements", "links"})

    schematic_ids = {}
    for source_id, element in records(schematic, "elements").items():
        result.note_fields("Schematic components", element, {"id", "kind", "label", "x", "y", "part_number"})
        schematic_ids[source_id] = add_component(project, element, layer="schematic", category_key="kind", scale=4)

    board = records(data, "components")
    board_y_offset = 0
    if schematic_ids and board:
        # Put generated schematic cards below the source schematic. Board coordinates use their own frame.
        board_y_offset = (max(part.y for part in project.components.values()) + 120
                          - min(coordinate(row, "y") for row in board.values()) * 6)
    layout_ids = {}
    associated = set()
    for source_id, part in board.items():
        result.note_fields("Board components", part, {"id", "type", "x", "y", "angle", "label", "part_number", "sch_id"})
        reference_id = text_field(part, "sch_id")
        component_id = schematic_ids.get(reference_id)
        if component_id is None or component_id in associated:
            component_id = add_component(project, part, layer="layout", category_key="type",
                                         scale=6, y_offset=board_y_offset)
            result.generated_components += 1
        else:
            associated.add(component_id)
            component = project.components[component_id]
            number = text_field(part, "part_number")
            if number:
                if component.number and identity(component.number) != identity(number):
                    result.conflicting_parts.append(component.spec_label)
                component.number = number
        layout_ids[source_id] = component_id

        x, y = coordinate(part, "x"), coordinate(part, "y")
        yaw = coordinate(part, "angle", 0)
        if abs(yaw) > 360:
            yaw = math.remainder(yaw, 360)
        if -1e-6 <= x <= width + 1e-6 and -1e-6 <= y <= height + 1e-6:
            project.place(component_id, Placement(min(max(x, 0), width), height - min(max(y, 0), height),
                                                  yaw, OPTICAL_REFERENCE))
        else:
            result.outside_board.append(project.components[component_id].spec_label)

    seen = set()
    for section, rows, endpoints in (
        ("Schematic links", records(schematic, "links"), schematic_ids),
        ("Board beams", records(data, "beams"), layout_ids),
    ):
        for source_id, link in rows.items():
            result.note_fields(section, link, {"id", "source", "target", "label", "wavelength_nm"})
            start = endpoints.get(text_field(link, "source"))
            end = endpoints.get(text_field(link, "target"))
            if start is None or end is None or start == end:
                result.missing_links.append(f"{section} / {source_id}")
                continue
            name = text_field(link, "label")
            wavelength = link.get("wavelength_nm")
            signature = (start, end, identity(name), wavelength)
            beam = Beam(f"{section}:{source_id}", start, end, name, wavelength)
            if type(wavelength) in (int, float, type(None)) and signature in seen:
                result.duplicate_links += 1
                continue
            project.store_beam(beam)
            seen.add(signature)
    space_schematic_cards(project.components.values())
    return result
