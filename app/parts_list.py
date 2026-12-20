"""Separate, modeless view of the active project's derived parts list."""

from ui_language import ui_message, ui_text, translated_node
import csv
import io
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, Signal, Qt
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHeaderView, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from catalog_ui import USER_DATA
from schematic_symbols import symbol_icon


def group_parameters(group):
    return "\n".join(dict.fromkeys(item.specifications for item in group if item.specifications))


def group_header(parent, title, symbol=None):
    node = translated_node(QTreeWidgetItem(parent), title)
    if symbol is not None:
        node.setIcon(0, symbol_icon(symbol))
    font = node.font(0)
    font.setBold(True)
    node.setFont(0, font)
    node.setFont(4, font)
    node.setToolTip(0, title)
    node.setTextAlignment(4, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return node, []


class PartsListDialog(QDialog):
    componentsLocated = Signal(list)

    def __init__(self, parent):
        super().__init__(parent)
        self.resize(900, 470)
        self.setMinimumSize(620, 300)
        self.setWindowTitle(ui_text("Project Parts List"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)

        self.summary = QLabel()
        self.summary.setProperty("role", "secondary")
        layout.addWidget(self.summary)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels((ui_text("Category"), ui_text("Part Number"), ui_text("Brand"), ui_text("Parameters"), ui_text("Qty")))
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setColumnWidth(1, 150)
        self.tree.setColumnWidth(2, 115)
        self.tree.itemClicked.connect(self.locate)
        self.tree.itemActivated.connect(self.locate_and_close)
        layout.addWidget(self.tree, 1)
        actions = QHBoxLayout()
        self.export_button = QPushButton(ui_text("Export CSV…"))
        self.export_button.clicked.connect(self.export_csv)
        actions.addWidget(self.export_button)
        actions.addStretch()
        close = QPushButton(ui_text("Close"))
        close.clicked.connect(self.close)
        actions.addWidget(close)
        layout.addLayout(actions)

    def refresh(self, project):
        self.project = project
        collapsed = set()
        for index in range(self.tree.topLevelItemCount()):
            section = self.tree.topLevelItem(index)
            if not section.isExpanded():
                collapsed.add((section.source_label,))
            for child in range(section.childCount()):
                category = section.child(child)
                if not category.isExpanded():
                    collapsed.add((section.source_label, category.source_label))
        self.tree.clear()
        groups = project.bill()
        self.export_button.setEnabled(bool(groups))
        headers = {}
        for group in groups:
            part = group[0]
            section = (part.section,)
            category = (*section, part.category)
            if section not in headers:
                headers[section] = group_header(self.tree, part.section)
            parent, section_ids = headers[section]
            if category not in headers:
                headers[category] = group_header(parent, part.category, part.symbol)
            node, component_ids = headers[category]
            number, maker = part.number, part.maker
            parameters = group_parameters(group)
            row = QTreeWidgetItem(node, ["", number or ui_text("Unspecified"), maker,
                                         " ".join(parameters.split()), str(len(group))])
            row.setToolTip(1, number)
            row.setToolTip(3, parameters)
            row.setTextAlignment(4, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            model_ids = [member.component_id for member in group]
            row.setData(0, USER_DATA, model_ids)
            component_ids.extend(model_ids)
            section_ids.extend(model_ids)
        for key, (node, component_ids) in headers.items():
            node.setData(0, USER_DATA, list(dict.fromkeys(component_ids)))
            node.setText(4, str(len(component_ids)))
            node.setExpanded(key not in collapsed)
        total = len(project.components)
        self.summary.setText(
            ui_message(f"Components: {total}   ·   Line items: {len(groups)}"
            if groups else "Add components to the schematic to build the parts list.")
        )

    def export_csv(self):
        filename, _ = QFileDialog.getSaveFileName(
            self, ui_text("Export Project Parts List"), "parts-list.csv", ui_message("CSV (*.csv)"),
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if not filename:
            return
        output = io.StringIO()
        rows = csv.writer(output)
        rows.writerow(("Category", "Part Number", "Brand", "Quantity", "Parameters", "Section"))
        for group in self.project.bill():
            part = group[0]
            rows.writerow((part.category, part.number, part.maker, len(group), group_parameters(group), part.section))
        data = output.getvalue().encode("utf-8-sig")
        file = QSaveFile(str(Path(filename).with_suffix(".csv")))
        if not file.open(QIODevice.OpenModeFlag.WriteOnly) or file.write(data) != len(data) or not file.commit():
            QMessageBox.warning(self, ui_text("Could Not Export Parts List"), ui_message(file.errorString()))

    def locate(self, item):
        self.componentsLocated.emit(item.data(0, USER_DATA))

    def locate_and_close(self, item):
        self.locate(item)
        if not item.childCount():
            self.close()
