"""The reusable optical symbols available to place on the schematic."""

from collections import Counter

from PySide6.QtCore import QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QStyle,
    QStyledItemDelegate, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from appearance import theme_tokens, ui_icon
from catalog import normalize
from catalog_ui import USER_DATA
from dlc_support import BUILTIN_PACK_ID, preferred_dlc_model
from library_types import SCHEMATIC_GROUPS as GROUPS
from library_types import TYPES_BY_SYMBOL
from schematic_drag import start_component_drag
from schematic_symbols import SEARCH_ALIASES, SYMBOLS, category_icon
import ui_language
from ui_language import catalog as locale_catalog, translated_node, ui_text

CODE_ROLE = Qt.ItemDataRole.UserRole + 21
EN_NAME_ROLE = Qt.ItemDataRole.UserRole + 22
ZH_NAME_ROLE = Qt.ItemDataRole.UserRole + 23
IS_GROUP_ROLE = Qt.ItemDataRole.UserRole + 24
TYPE_ROLE = Qt.ItemDataRole.UserRole + 25

# Palette shortcuts select actual CAD variants without creating new optical types.
VARIANTS = {
    "opticraftstudio.defaults.plano-convex-lens-1inch": ("Lens (1 inch)", "一英寸 1寸"),
    "opticraftstudio.defaults.plano-convex-lens-2inch": ("Lens (2 inch)", "两英寸 二英寸 两寸 2寸 50.8"),
    "opticraftstudio.defaults.cylindrical-lens": ("Cylindrical Lens (V)", "竖直 竖放"),
    "opticraftstudio.defaults.cylindrical-lens-horizontal": ("Cylindrical Lens (H)", "水平 横放"),
}


def variant_info(model):
    return VARIANTS.get(model.part_id) if model.pack_id == BUILTIN_PACK_ID else None


class SymbolPaletteDelegate(QStyledItemDelegate):
    """Render rounded group headers and uniform bilingual rows with aligned icon slots and badges."""

    def sizeHint(self, option, index):
        if index.data(IS_GROUP_ROLE):
            return QSize(option.rect.width(), 32)
        return QSize(option.rect.width(), 42)

    def paint(self, painter, option, index):
        tokens = theme_tokens()
        tree = option.widget
        has_scroll = isinstance(tree, QTreeWidget) and tree.verticalScrollBar().isVisible()
        right_margin = 8 if has_scroll else 2
        rect = option.rect.adjusted(0, 2, -right_margin, -2)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if index.data(IS_GROUP_ROLE):
            pill = QRectF(rect.adjusted(0, 2, 0, -2))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tokens["bg_group"]))
            painter.drawRoundedRect(pill, 6, 6)

            title = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
            font = QFont(option.font)
            font.setPointSizeF(8.5)
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.setPen(QColor(tokens["text_secondary"]))
            text_rect = rect.adjusted(10, 2, -24, -2)
            elided = QFontMetrics(font).elidedText(title, Qt.TextElideMode.ElideRight, text_rect.width())
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)

            expanded = tree.isExpanded(index) if isinstance(tree, QTreeWidget) else True
            chevron = "▾" if expanded else "▸"
            painter.setPen(QColor(tokens["text_muted"]))
            painter.drawText(rect.adjusted(0, 2, -9, -2), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, chevron)
            painter.restore()
            return

        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        row_rect = QRectF(rect.adjusted(0, 1, 0, -1))
        if selected:
            painter.setBrush(QColor(tokens["accent_soft"]))
            painter.setPen(QPen(QColor(tokens["accent_soft_border"]), 1))
            painter.drawRoundedRect(row_rect, 7, 7)
        elif hovered:
            painter.setBrush(QColor(tokens["bg_hover"]))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(row_rect, 7, 7)

        # Uniform 26x26 transparent alignment box (clean floating icon, zero heavy gray square).
        slot_size = 26
        slot_rect = QRect(rect.left() + 6, rect.top() + (rect.height() - slot_size) // 2, slot_size, slot_size)
        # Resolve only visible rows against the current theme and symbol pack.
        icon = category_icon(index.data(TYPE_ROLE), self.category_icons)
        icon.paint(painter, slot_rect.adjusted(2, 2, -2, -2), Qt.AlignmentFlag.AlignCenter)

        # Fixed-alignment right monospace code badge (never clipped by scrollbar).
        code = str(index.data(CODE_ROLE) or "")
        badge_w = 0
        if code:
            mono = QFont("Consolas", 8)
            mono.setWeight(QFont.Weight.DemiBold)
            fm = QFontMetrics(mono)
            badge_w = max(28, fm.horizontalAdvance(code) + 12)
            badge_rect = QRectF(rect.right() - badge_w - 6, rect.top() + (rect.height() - 18) / 2, badge_w, 18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tokens["bg_badge_selected"] if selected else tokens["bg_badge"]))
            painter.drawRoundedRect(badge_rect, 4, 4)
            painter.setFont(mono)
            painter.setPen(QColor(tokens["accent_text"] if selected else tokens["text_muted"]))
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, code)

        # Bilingual stacked label: Chinese on top in zh mode, English on top in en mode.
        en_name = str(index.data(EN_NAME_ROLE) or index.data(Qt.ItemDataRole.DisplayRole) or "")
        zh_name = str(index.data(ZH_NAME_ROLE) or "")
        if ui_language._language == "zh" and zh_name:
            primary, secondary = zh_name, en_name
        else:
            primary, secondary = en_name, zh_name

        text_left = slot_rect.right() + 9
        text_right = rect.right() - (badge_w + 14 if code else 8)
        text_w = max(24, text_right - text_left)

        title_font = QFont(option.font)
        title_font.setPointSizeF(9.0)
        title_font.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Medium)
        painter.setFont(title_font)
        painter.setPen(QColor(tokens["accent_text"] if selected else tokens["text_primary"]))
        elided_primary = QFontMetrics(title_font).elidedText(primary, Qt.TextElideMode.ElideRight, text_w)

        if secondary and secondary.casefold() != primary.casefold():
            painter.drawText(QRect(text_left, rect.top() + 3, text_w, 17),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided_primary)
            sub_font = QFont(option.font)
            sub_font.setPointSizeF(7.8)
            painter.setFont(sub_font)
            painter.setPen(QColor(tokens["text_muted"]))
            elided_sub = QFontMetrics(sub_font).elidedText(secondary, Qt.TextElideMode.ElideRight, text_w)
            painter.drawText(QRect(text_left, rect.top() + 20, text_w, 15),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided_sub)
        else:
            painter.drawText(QRect(text_left, rect.top(), text_w, rect.height()),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided_primary)

        painter.restore()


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
        self.models = {}
        self.groups_open = set(GROUPS)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        card = QFrame(self)
        card.setObjectName("sidebarCard")
        outer.addWidget(card, 1)
        panel = QVBoxLayout(card)
        panel.setContentsMargins(0, 0, 0, 10)
        panel.setSpacing(8)

        header = QFrame(card)
        header.setObjectName("cardHeader")
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(12, 9, 10, 9)
        title_label = QLabel(ui_text("Schematic Symbols"))
        title_label.setObjectName("cardTitle")
        self.count_badge = QLabel("0")
        self.count_badge.setObjectName("countBadge")
        header_row.addWidget(title_label, 1)
        header_row.addWidget(self.count_badge)
        panel.addWidget(header)

        body = QVBoxLayout()
        body.setContentsMargins(10, 0, 10, 0)
        body.setSpacing(8)
        panel.addLayout(body, 1)

        self.query = QLineEdit()
        self.query.setPlaceholderText(ui_text("Search symbols"))
        self.query.setClearButtonEnabled(True)
        # Keep a Python-created action: the icon overload can lose its wrapper on Show.
        self._search_action = QAction(ui_icon("search", 14), "", self.query)
        self.query.addAction(self._search_action, QLineEdit.ActionPosition.LeadingPosition)
        body.addWidget(self.query)

        self.tree = PaletteTree()
        self.tree.setObjectName("symbolTree")
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(0)
        self.tree.setAnimated(False)
        self.tree.setMouseTracking(True)
        self.tree.setIconSize(QSize(22, 22))
        self.tree.setDragEnabled(True)
        self.tree.setDragDropMode(QTreeWidget.DragDropMode.DragOnly)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.delegate = SymbolPaletteDelegate(self.tree)
        self.tree.setItemDelegate(self.delegate)
        body.addWidget(self.tree, 1)
        self.tree.itemExpanded.connect(self.opened_group)
        self.tree.itemCollapsed.connect(self.closed_group)
        self.tree.currentItemChanged.connect(self.update_placement)
        self.tree.itemDoubleClicked.connect(self.place_current)
        self.tree.dragRequested.connect(self.drag_current)
        self.query.textChanged.connect(self.refresh_symbols)

        self.empty = QLabel(ui_text("Install or enable a DLC to place its components."))
        self.empty.setProperty("role", "secondary")
        self.empty.setWordWrap(True)
        body.addWidget(self.empty)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.manage_dlcs = QPushButton(ui_text("Manage DLCs…"))
        self.manage_dlcs.clicked.connect(self.manageDlcsRequested)
        actions.addWidget(self.manage_dlcs)
        self.place = QPushButton(ui_text("Place Symbol"))
        self.place.setObjectName("primary")
        self.place.setToolTip(ui_text("Click to place, or drag a symbol to the drawing."))
        self.place.clicked.connect(self.place_current)
        actions.addWidget(self.place, 1)
        body.addLayout(actions)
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

    def refresh_theme(self):
        self._search_action.setIcon(ui_icon("search", 14))
        self.tree.viewport().update()

    def refresh_symbols(self, query):
        zh_map = locale_catalog()
        previous = self.selected_symbol()
        tokens = [token for word in query.split() if (token := normalize(word))]
        search = normalize(query)
        first = selected = exact = None
        total = 0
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
                zh_label = zh_map.get(titles[key], "")
                text = normalize(" ".join((key, titles[key], zh_label, model.spec_label, model.pack_name, aliases, hint)))
                if all(token in text for token in tokens):
                    matches.append((key, model, symbol))
            if not matches:
                continue
            group = translated_node(QTreeWidgetItem(self.tree), title)
            group.setFlags(Qt.ItemFlag.ItemIsEnabled)
            group.setData(0, IS_GROUP_ROLE, True)
            group.setSizeHint(0, QSize(0, 32))
            for key, model, symbol in matches:
                total += 1
                en_caption = titles[key]
                zh_caption = zh_map.get(en_caption, "")
                if model.component_kind and counts[normalize(en_caption)] > 1:
                    en_caption = f"{en_caption} ({model.pack_name})"
                    if zh_caption:
                        zh_caption = f"{zh_caption} ({model.pack_name})"
                item = translated_node(QTreeWidgetItem(group), en_caption)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled)
                item.setData(0, USER_DATA, key)
                item.setData(0, CODE_ROLE, SYMBOLS.get(symbol, ("", ""))[1])
                item.setData(0, EN_NAME_ROLE, en_caption)
                item.setData(0, ZH_NAME_ROLE, zh_caption)
                item.setData(0, TYPE_ROLE, TYPES_BY_SYMBOL[symbol])
                item.setToolTip(0, model.label)
                item.setSizeHint(0, QSize(0, 42))
                if first is None:
                    first = item
                if tokens and exact is None and search in (normalize(titles[key]), normalize(zh_caption), normalize(SEARCH_ALIASES.get(symbol, ""))):
                    exact = item
                if key == previous:
                    selected = item
            group.setExpanded(bool(tokens) or title in self.groups_open)
        self.count_badge.setText(str(total))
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
        self.delegate.category_icons = self.catalog.category_icons() if self.catalog is not None else {}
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
