"""Carry a catalog component snapshot through a native Qt drag."""

import json
from dataclasses import asdict
from types import SimpleNamespace

from PySide6.QtCore import QMimeData, QPoint, Qt
from PySide6.QtGui import QDrag

from library_types import DlcComponentType, ModelRevision
from schematic_symbols import SYMBOLS, component_symbol, symbol_icon


COMPONENT_MIME = "application/x-opticraftstudio-component"
COMPONENT_FIELDS = frozenset(("category", "spec_label", "maker", "number"))


def start_component_drag(widget, snapshot):
    mime = QMimeData()
    data = {**snapshot, "model_revision": snapshot["model_revision"].to_data()}
    if "component_kind" in snapshot:
        data["component_kind"] = asdict(snapshot["component_kind"])
    mime.setData(COMPONENT_MIME, json.dumps(data, ensure_ascii=False).encode("utf-8"))
    drag = QDrag(widget)
    drag.setMimeData(mime)
    symbol = component_symbol(SimpleNamespace(**{"symbol": "auto", **snapshot}))
    icon = symbol_icon(symbol).pixmap(36, 36)
    drag.setPixmap(icon)
    drag.setHotSpot(QPoint(icon.width() // 2, icon.height() // 2))
    drag.exec(Qt.DropAction.CopyAction)


def dragged_component(mime):
    if not mime.hasFormat(COMPONENT_MIME):
        return None
    try:
        snapshot = json.loads(bytes(mime.data(COMPONENT_MIME)))
    except ValueError:
        return None
    if (not isinstance(snapshot, dict) or snapshot.keys() - {"component_kind"} != COMPONENT_FIELDS | {"symbol", "model_revision"}
            or not all(isinstance(snapshot[key], str) for key in COMPONENT_FIELDS | {"symbol"})
            or not snapshot["spec_label"].strip() or snapshot.get("symbol", "auto") not in SYMBOLS):
        return None
    try:
        snapshot["model_revision"] = ModelRevision.from_data(snapshot["model_revision"])
        if "component_kind" in snapshot:
            kind = DlcComponentType.from_data(snapshot["component_kind"])
            if snapshot["symbol"] != kind.symbol:
                return None
            snapshot["component_kind"] = kind
    except ValueError:
        return None
    return snapshot
