"""Review tabletop placement and mechanical geometry."""

from ui_language import ui_message, ui_text
from dataclasses import dataclass
from math import dist

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QHeaderView, QLabel, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from placement_geometry import mounting_origin
from schematic_symbols import component_symbol


@dataclass(frozen=True)
class TableIssue:
    kind: str
    keys: tuple[str, ...]
    detail: str


def table_issues(project, view):
    height = project.beam_height_mm

    def label_key(key):
        return project.components[key].display_label.casefold(), key

    issues = []
    for key in sorted(view.outside, key=label_key):
        issues.append(TableIssue("Beyond table edge", (key,), "The footprint extends beyond the table."))
    pairs = (tuple(sorted(pair, key=label_key)) for pair in view.clash_pairs)
    for pair in sorted(pairs, key=lambda keys: tuple(map(label_key, keys))):
        provisional = any(not view.shapes.get(key) for key in pair)
        detail = ("At least one footprint is a placeholder." if provisional else
                  "The plan projections of the parts or their supports overlap.")
        issues.append(TableIssue("Overlapping footprints", pair, detail))
    for key in sorted(project.components, key=label_key):
        if key not in project.placements:
            issues.append(TableIssue("Unplaced", (key,), "In the staging area below the table."))
            continue
        if component_symbol(project.components[key]) == "beam_entry":
            continue
        geometry = view.geometries.get(key)
        if not view.shapes.get(key):
            issues.append(TableIssue("Missing CAD", (key,), "The board shows an estimated footprint."))
        elif geometry is not None and geometry.status:
            issues.append(TableIssue("Assembly check", (key,), geometry.status))
        if height is not None:
            minimum = view.minimum_height(key)
            if height + 0.005 < minimum:
                issues.append(TableIssue("Table clearance", (key,),
                                         f"Beam height is {height:g} mm. This assembly needs {minimum:.2f} mm."))
            if geometry is not None and not geometry.ports_share_height():
                issues.append(TableIssue("Port heights", (key,), "Calibrated ports are at different heights."))
            if (project.stage_for(key) is None and view.shapes.get(key) and view.post_on_board(key)
                    and geometry is not None and geometry.optical_point):
                x, y, _ = mounting_origin(project.placements[key], geometry.optical_point)
                hole = project.hole_grid.nearest_hole(x, y, project.board_width_mm, project.board_height_mm)
                if hole is None or dist(hole, (x, y)) > 0.01:
                    detail = f"Post center ({x:.2f}, {y:.2f}) mm."
                    detail += (f" Nearest hole ({hole[0]:.2f}, {hole[1]:.2f}) mm."
                               if hole is not None else " This table has no holes inside the margin.")
                    issues.append(TableIssue("Post center off hole", (key,), detail))
    return issues


class TableCheckDialog(QDialog):
    locateRequested = Signal(tuple)

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(ui_text("Table Check"))
        self.resize(780, 325)
        layout = QVBoxLayout(self)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels((ui_text("Issue"), ui_text("Components"), ui_text("Detail")))
        self.tree.setRootIsDecorated(False)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.tree)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.locate = buttons.addButton(ui_text("Locate on Table"), QDialogButtonBox.ButtonRole.ActionRole)
        self.locate.clicked.connect(self.locate_current)
        buttons.rejected.connect(self.close)
        layout.addWidget(buttons)
        self.tree.currentItemChanged.connect(lambda current, _: self.locate.setEnabled(current is not None))
        self.tree.itemActivated.connect(lambda *_: self.locate_current())

    def set_issues(self, project, issues):
        current = self.tree.currentItem()
        selected = current.data(0, Qt.ItemDataRole.UserRole) if current is not None else None
        self.tree.clear()
        for issue in issues:
            names = ", ".join(project.components[key].display_label for key in issue.keys)
            item = QTreeWidgetItem((ui_message(issue.kind), names, ui_message(issue.detail)))
            item.source_issue = issue
            self.tree.setProperty("translatedTree", True)
            item.setData(0, Qt.ItemDataRole.UserRole, issue)
            item.setToolTip(2, ui_message(issue.detail))
            self.tree.addTopLevelItem(item)
            if issue == selected:
                self.tree.setCurrentItem(item)
        self.summary.setText(
            ui_message(f"{len(issues)} to review. Footprints include supports and show their projection onto the table."
            if issues else "No tabletop issues detected.")
        )
        self.locate.setEnabled(self.tree.currentItem() is not None)

    def locate_current(self):
        item = self.tree.currentItem()
        if item is not None:
            self.locateRequested.emit(item.data(0, Qt.ItemDataRole.UserRole).keys)
