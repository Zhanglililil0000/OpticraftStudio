"""Read-only DLC model browsing and shared catalog widgets."""

from ui_language import ui_message, ui_text, translated_node
from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHeaderView, QLabel, QLineEdit, QTableWidget, QTableWidgetItem,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from asset_library import identity
from library_types import CATEGORY_GROUPS, optic_type_matches_symbol
from schematic_symbols import category_icon, component_symbol

USER_DATA = Qt.ItemDataRole.UserRole


def table(headers):
    widget = QTableWidget()
    widget.setColumnCount(len(headers))
    widget.setHorizontalHeaderLabels([ui_text(label) for label in headers])
    widget.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    widget.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    widget.setAlternatingRowColors(True)
    widget.verticalHeader().hide()
    widget.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return widget


def add_row(widget, values, data=None, translated=()):
    row = widget.rowCount()
    widget.insertRow(row)
    for column, value in enumerate(values):
        item = QTableWidgetItem(str(value))
        if column in translated:
            item.source_label = str(value)
            item.setText(ui_message(item.source_label))
            widget.setProperty("translatedRows", True)
        if column == 0:
            item.setData(USER_DATA, data)
        widget.setItem(row, column, item)


def heading(value):
    label = QLabel(ui_text(value))
    label.setProperty("role", "heading")
    return label


class CatalogBrowser(QWidget):
    selectionChanged = Signal()

    def __init__(self, catalog, *, symbol=None, current_model_id=None):
        super().__init__()
        options = catalog.library_models(require_cad=symbol is not None)
        self.entries = {model.model_id: model for model in options
                        if symbol is None or optic_type_matches_symbol(model.type_id, symbol)}
        self.icons = catalog.category_icons()
        self.query = QLineEdit()
        self.query.setPlaceholderText(ui_text("Search models, DLCs or categories"))
        self.query.setClearButtonEnabled(True)
        self.categories = QTreeWidget()
        self.categories.setHeaderHidden(True)
        self.categories.setAccessibleName(ui_text("Component categories"))
        self.categories.setMaximumHeight(220)
        self.models = table(("Model", "DLC"))
        self.models.setAccessibleName(ui_text("DLC models"))
        header = self.models.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)

        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setProperty("role", "secondary")
        panel = QVBoxLayout(self)
        panel.setContentsMargins(0, 0, 0, 0)
        panel.addWidget(self.query)
        panel.addWidget(self.categories)
        panel.addWidget(self.models, 1)
        panel.addWidget(self.message)
        self.populate_categories()
        self.refresh_models(current_model_id)
        self.categories.currentItemChanged.connect(lambda: self.refresh_models())
        self.query.textChanged.connect(lambda: self.refresh_models())
        self.models.itemSelectionChanged.connect(self.selectionChanged.emit)

    def populate_categories(self):
        root = translated_node(QTreeWidgetItem(self.categories), "All Categories")
        root.setData(0, USER_DATA, [])
        paths = {model.category_path for model in self.entries.values()}
        for group in (*CATEGORY_GROUPS, "Unclassified"):
            names = {path[1] for path in paths if path[0] == group and len(path) > 1}
            if names or (group,) in paths:
                branch = translated_node(QTreeWidgetItem(self.categories), group)
                branch.setData(0, USER_DATA, [group])
                for name in sorted(names, key=identity):
                    leaf = translated_node(QTreeWidgetItem(branch), name)
                    leaf.setData(0, USER_DATA, [group, name])
        self.categories.expandAll()
        self.categories.setCurrentItem(root)

    def refresh_models(self, model_id=None):
        selected = self.current_model()
        if model_id is None and selected is not None:
            model_id = selected.model_id
        category = tuple(self.categories.currentItem().data(0, USER_DATA) or ())
        words = identity(self.query.text()).split()
        with QSignalBlocker(self.models):
            self.models.setRowCount(0)
            selected_row = 0
            for model in sorted(self.entries.values(), key=lambda item: identity(item.display_name)):
                if model.category_path[:len(category)] != category:
                    continue
                haystack = identity(" ".join((model.spec_label, model.pack_name, model.pack_id,
                                               model.declared_type, *model.category_path)))
                if not all(word in haystack for word in words):
                    continue
                row = self.models.rowCount()
                add_row(self.models, (model.display_name, model.pack_name), model.model_id)
                self.models.item(row, 0).setIcon(category_icon(model.type_id, self.icons))
                self.models.item(row, 0).setToolTip(model.display_name)
                if model.model_id == model_id:
                    selected_row = row
            if self.models.rowCount():
                self.models.selectRow(selected_row)
        if not self.entries:
            self.message.setText(ui_text("Install or enable a compatible DLC in Settings → Manage DLCs."))
        else:
            self.message.setText(ui_message("" if self.models.rowCount() else "No models match this category and search."))
        self.message.setVisible(bool(self.message.text()))
        self.selectionChanged.emit()

    def current_model(self):
        item = self.models.item(self.models.currentRow(), 0)
        return self.entries.get(item.data(USER_DATA)) if item is not None else None


class CatalogPicker(QDialog):
    def __init__(self, catalog, part, parent):
        super().__init__(parent)
        self.setWindowTitle(ui_text("Choose DLC Model"))
        self.resize(620, 590)
        self.snapshot = None
        layout = QVBoxLayout(self)
        record = catalog.model_record(part)
        model_id = record["model_id"] if record is not None else None
        self.browser = CatalogBrowser(catalog, symbol=component_symbol(part), current_model_id=model_id)
        layout.addWidget(self.browser)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        choose = buttons.addButton(ui_text("Use Selected Model"), QDialogButtonBox.ButtonRole.AcceptRole)
        choose.setEnabled(self.browser.current_model() is not None)
        self.browser.selectionChanged.connect(lambda: choose.setEnabled(self.browser.current_model() is not None))
        self.browser.models.cellDoubleClicked.connect(self.choose)
        buttons.accepted.connect(self.choose)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def choose(self):
        model = self.browser.current_model()
        if model is not None:
            self.snapshot = model.snapshot()
            self.accept()

