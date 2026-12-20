"""The reusable optical symbols available to place on the schematic."""

from ui_language import ui_text, translated_node
from collections import Counter

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from catalog import normalize
from catalog_ui import USER_DATA, heading
from dlc_support import BUILTIN_PACK_ID, preferred_dlc_model
from library_types import SCHEMATIC_GROUPS as GROUPS
from library_types import TYPES_BY_SYMBOL
from schematic_drag import start_component_drag
from schematic_symbols import SEARCH_ALIASES, SYMBOLS, category_icon


# Palette shortcuts select actual CAD variants without creating new optical types.
VARIANTS = {
    "opticraftstudio.defaults.plano-convex-lens-1inch": ("Lens (1 inch)", "一英寸 1寸"),
    "opticraftstudio.defaults.plano-convex-lens-2inch": ("Lens (2 inch)", "两英寸 二英寸 两寸 2寸 50.8"),
    "opticraftstudio.defaults.cylindrical-lens": ("Cylindrical Lens (V)", "竖直 竖放"),
    "opticraftstudio.defaults.cylindrical-lens-horizontal": ("Cylindrical Lens (H)", "水平 横放"),
}


def variant_info(model):
    return VARIANTS.get(model.part_id) if model.pack_id == BUILTIN_PACK_ID else None


class PaletteTree(QTreeWidget):
    dragRequested = Signal()

    def startDrag(self, supported_actions):
        self.dragRequested.emit()

    def mousePressEvent(self, event):
        point = event.position().toPoint()
        item = self.itemAt(point)
        if (event.button() == Qt.MouseButton.LeftButton and item is not None and item.parent() is None
                and self.visualItemRect(item).contains(point)):
            item.setExpanded(not item.isExpanded())
            event.accept()
            return
        super().mousePressEvent(event)


class ComponentPalette(QWidget):
    componentChosen = Signal(dict)
    manageDlcsRequested = Signal()

    def __init__(self, catalog=None):
        super().__init__()
        self.catalog = catalog
        self.category_icons = {}
        self.models = {}
        self.groups_open = set(GROUPS)
        panel = QVBoxLayout(self)
        panel.setContentsMargins(0, 0, 0, 0)
        panel.addWidget(heading("Schematic Symbols"))

        self.query = QLineEdit()
        self.query.setPlaceholderText(ui_text("Search symbols"))
        self.query.setClearButtonEnabled(True)
        panel.addWidget(self.query)

        self.tree = PaletteTree()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(16)
        self.tree.setUniformRowHeights(True)
        self.tree.setIconSize(QSize(24, 24))
        self.tree.setDragEnabled(True)
        self.tree.setDragDropMode(QTreeWidget.DragDropMode.DragOnly)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        panel.addWidget(self.tree, 1)
        self.tree.itemExpanded.connect(self.opened_group)
        self.tree.itemCollapsed.connect(self.closed_group)
        self.tree.currentItemChanged.connect(self.update_placement)
        self.tree.itemDoubleClicked.connect(self.place_current)
        self.tree.dragRequested.connect(self.drag_current)
        self.query.textChanged.connect(self.refresh_symbols)

        self.empty = QLabel(ui_text("Install or enable a DLC to place its components."))
        self.empty.setProperty("role", "secondary")
        self.empty.setWordWrap(True)
        panel.addWidget(self.empty)
        self.manage_dlcs = QPushButton(ui_text("Manage DLCs…"))
        self.manage_dlcs.clicked.connect(self.manageDlcsRequested)
        panel.addWidget(self.manage_dlcs)
        self.place = QPushButton(ui_text("Place Symbol"))
        self.place.setObjectName("primary")
        self.place.setToolTip(ui_text("Click to place, or drag a symbol to the drawing."))
        self.place.clicked.connect(self.place_current)
        panel.addWidget(self.place)
        self.refresh_icons()

    def opened_group(self, item):
        if item.parent() is None and not self.query.text().strip():
            self.groups_open.add(item.source_label)

    def closed_group(self, item):
        if item.parent() is None and not self.query.text().strip():
            self.groups_open.discard(item.source_label)

    def selected_symbol(self):
        item = self.tree.currentItem()
        return item.data(0, USER_DATA) if item is not None else None

    def refresh_symbols(self, query):
        previous = self.selected_symbol()
        tokens = [token for word in query.split() if (token := normalize(word))]
        search = normalize(query)
        first = selected = exact = None
        self.tree.blockSignals(True)
        self.tree.clear()
        titles = {}
        for key, model in self.models.items():
            variant = variant_info(model)
            if variant:
                titles[key] = variant[0]
            else:
                titles[key] = model.component_kind.name if model.component_kind else SYMBOLS[key][0]
        counts = Counter(normalize(title) for title in titles.values())
        for title, symbols in GROUPS.items():
            matches = []
            for key, model in self.models.items():
                symbol = model.symbol if model.component_kind or variant_info(model) else key
                if symbol not in symbols:
                    continue
                aliases = SEARCH_ALIASES.get(symbol, "")
                variant = variant_info(model)
                hint = variant[1] if variant else ""
                text = normalize(" ".join((key, titles[key], ui_text(titles[key]), model.spec_label, model.pack_name, aliases, hint)))
                if all(token in text for token in tokens):
                    matches.append((key, model, symbol))
            if not matches:
                continue
            group = translated_node(QTreeWidgetItem(self.tree), title)
            group.setFlags(Qt.ItemFlag.ItemIsEnabled)
            font = group.font(0)
            font.setBold(True)
            group.setFont(0, font)
            group.setBackground(0, QBrush(QColor("#edf3fa")))
            for key, model, symbol in matches:
                caption = titles[key]
                if model.component_kind and counts[normalize(caption)] > 1:
                    caption = f"{caption} ({model.pack_name})"
                item = translated_node(QTreeWidgetItem(group), caption)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled)
                item.setData(0, USER_DATA, key)
                item.setIcon(0, category_icon(TYPES_BY_SYMBOL[symbol], self.category_icons))
                item.setToolTip(0, model.label)
                item.setSizeHint(0, QSize(0, 30))
                if first is None:
                    first = item
                if tokens and exact is None and search in (normalize(titles[key]), normalize(SEARCH_ALIASES.get(symbol, ""))):
                    exact = item
                if key == previous:
                    selected = item
            group.setExpanded(bool(tokens) or title in self.groups_open)
        if exact is not None:
            selected = exact
        if selected is None and tokens:
            selected = first
        if selected is not None and selected.parent().isExpanded():
            self.tree.setCurrentItem(selected)
            self.tree.scrollToItem(selected)
        self.tree.blockSignals(False)
        self.update_placement()

    def update_placement(self):
        self.place.setEnabled(self.selected_symbol() is not None)

    def refresh_icons(self):
        self.category_icons = self.catalog.category_icons() if self.catalog is not None else {}
        models = self.catalog.drawing_models() if self.catalog is not None else ()
        defaults = tuple(model for model in models if model.component_kind is None)
        self.models = {key: model for key in TYPES_BY_SYMBOL if (model := preferred_dlc_model(defaults, key)) is not None}
        for model in defaults:
            if variant_info(model) and model != self.models.get(model.symbol):
                self.models[model.part_id] = model
        custom = sorted((model for model in models if model.component_kind and model.symbol),
                        key=lambda model: (model.component_kind.name.casefold(), model.pack_id, model.spec_label.casefold()))
        for model in custom:
            self.models.setdefault(f"{model.pack_id}:{model.component_kind.type_id}", model)
        self.empty.setVisible(not self.models)
        self.manage_dlcs.setVisible(not self.models)
        self.refresh_symbols(self.query.text())

    def snapshot(self):
        key = self.selected_symbol()
        model = self.models.get(key)
        if model is None:
            return None
        if model.component_kind is not None:
            return {**model.snapshot(), "symbol": model.symbol, "component_kind": model.component_kind}
        return {**model.snapshot(), "symbol": model.symbol if variant_info(model) else key}

    def drag_current(self):
        if snapshot := self.snapshot():
            start_component_drag(self.tree, snapshot)

    def place_current(self):
        if snapshot := self.snapshot():
            self.componentChosen.emit(snapshot)
