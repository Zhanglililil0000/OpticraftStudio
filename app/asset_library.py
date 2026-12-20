"""Shared drawing symbols, legacy model identities and installed top views."""

import json
import sys
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


ASSET_ROOT = (
    Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
) / "assets"


def identity(text):
    return unicodedata.normalize("NFKC", text).casefold()


def asset_path(relative):
    path = (ASSET_ROOT / relative).resolve()
    if not path.is_relative_to(ASSET_ROOT):
        raise ValueError("Asset paths must remain inside the assets directory.")
    return path


@dataclass(frozen=True)
class ModelAsset:
    category: str
    spec_label: str
    maker: str
    number: str
    symbol: str
    source: str
    mesh: str
    drawing: str
    sha256: str
    alignment: dict

    @property
    def key(self):
        return identity(self.maker), identity(self.number)


@lru_cache(maxsize=1)
def model_index():
    return read_model_index(ASSET_ROOT / "catalog.json")


@lru_cache(maxsize=1)
def archived_model_index():
    return read_model_index(ASSET_ROOT / "reference" / "archived_models.json")[0]


def read_model_index(index):
    if not index.is_file():
        return {}, ()
    try:
        payload = json.loads(index.read_text(encoding="utf-8"))
        if payload["version"] != 1 or not isinstance(payload["models"], list):
            raise ValueError("Unsupported asset catalog format.")
        entries = [ModelAsset(**entry) for entry in payload["models"]]
        models = {entry.key: entry for entry in entries}
        if len(models) != len(entries):
            raise ValueError("The asset catalog contains duplicate model identities.")
    except (OSError, ValueError, TypeError, KeyError) as error:
        return {}, (f"{index.name}: {error}",)
    return models, ()


def model_for_part(part, *, include_archived=False):
    key = identity(part.maker), identity(part.number)
    model = model_index()[0].get(key)
    if model is None and include_archived:
        model = archived_model_index().get(key)
    return model


def is_archived_model(record):
    model = archived_model_index().get((identity(record["maker"]), identity(record["number"])))
    if (model is None or record["digest"] != model.sha256 or record["category"] != model.category
            or record["name"] != model.spec_label or record["source_name"] != Path(model.source).name):
        return False
    try:
        return json.loads(record["alignment"]) == model.alignment
    except (TypeError, ValueError):
        return False


def aligned_top_view(record):
    if record is not None and "top_view" in record.keys() and record["top_view"]:
        return record["top_view"]
    return None


@lru_cache(maxsize=128)
def svg_renderer(source):
    from PySide6.QtCore import QByteArray
    from PySide6.QtSvg import QSvgRenderer

    if isinstance(source, bytes):
        renderer = QSvgRenderer(QByteArray(source))
    elif source.is_file():
        renderer = QSvgRenderer(str(source))
    else:
        return None
    if renderer.isValid():
        return renderer
    return None


