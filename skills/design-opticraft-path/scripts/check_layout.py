"""Inspect an existing default-library project without saving it."""
import os
import sys
import argparse
from dataclasses import replace
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "app"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from beam_paths import compare_paths
from board_view import BoardView
from catalog import Catalog
from component_pack import load_pack
from placement_geometry import carry_stage_payloads
from mirror_assembly import assembly_models
from dlc_support import missing_dlc
from dlc_support import install_builtin_file
from project import Project
from table_check import table_issues


def inspect(project, catalog, strict_specs=False):
    view = BoardView(catalog=catalog)
    view.refresh_footprints(project)
    view.render_project(project, None)
    failed = False
    dependencies = missing_dlc(catalog, assembly_models(project.components.values()), project.dlc_requirements)
    if dependencies:
        print("Missing DLC:", dependencies)
        return 1
    empty = [c.display_label for c in project.components.values() if not c.schematic_parameters.strip()]
    if empty:
        print("Missing specifications:", empty)
        failed = strict_specs
    print(len(project.components), "components,", len(project.beams), "beams")
    for key, result in compare_paths(project, catalog).items():
        print(project.beam_paths[key].name, result.total_mm, "mm, missing links:",
              result.missing_links, "fallback anchors:", result.anchors)
        if result.total_mm is None or result.missing_links:
            failed = True
    issues = table_issues(project, view)
    for issue in issues:
        labels = [project.components[key].display_label for key in issue.keys]
        print(issue.kind, ", ".join(labels), issue.detail)
        if issue.kind != "Post center off hole":
            failed = True
    print("Table issues:", len(issues))
    home = project.placements.copy()
    limits = {}
    for key in project.stage_payloads:
        travel = view.geometries[key].stage_travel
        if travel is None:
            print("Missing travel limits:", project.components[key].display_label)
            return 1
        limits[key] = (travel.min_mm, (travel.min_mm + travel.max_mm) / 2, travel.max_mm)
    if limits:
        # Limit combinatorial growth in projects with many independent axes.
        cases = (list(dict(zip(limits, values)) for values in product(*limits.values()))
                 if len(limits) <= 4 else [{k: v} for k, values in limits.items() for v in values])
        try:
            for case in cases:
                moves = {k: replace(home[k], stage_position_mm=v) for k, v in case.items()}
                project.place_many(carry_stage_payloads(home, project.stage_payloads, moves))
                view.render_project(project, None)
                problems = [i for i in table_issues(project, view) if i.kind != "Post center off hole"]
                if problems:
                    print("Stage issues:", case, problems)
                    failed = True
                project.place_many(home)
        finally:
            project.place_many(home)
        print("Stage configurations checked:", len(cases))
    return int(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("--dlc", type=Path, action="append", default=[])
    parser.add_argument("--strict-specs", action="store_true")
    args = parser.parse_args()
    app = QApplication([])
    project = Project.load(args.project)
    with TemporaryDirectory(dir=ROOT / "Test") as folder:
        catalog = Catalog(Path(folder) / "catalog.sqlite3")
        install_builtin_file(catalog)
        for path in args.dlc:
            catalog.install_pack(load_pack(path))
        sys.exit(inspect(project, catalog, args.strict_specs))
