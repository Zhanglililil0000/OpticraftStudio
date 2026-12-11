"""Load compact, calibrated board drawings independently of the 3D meshes."""

import json
from functools import lru_cache

import numpy as np

from asset_library import asset_path, svg_renderer
from cad_assets import Alignment


@lru_cache(maxsize=1)
def shipped_plans():
    manifest = asset_path("layout/plan_views.json")
    if not manifest.is_file():
        return {}
    authored = json.loads(manifest.read_text(encoding="utf-8"))
    plans = {}
    for digest, entry in authored.items():
        frame = Alignment.from_json(json.dumps(entry["alignment"]))
        views = {}
        for name, view in entry["views"].items():
            views[name] = (tuple(map(tuple, view["outline"])), view["lowest_z"],
                           asset_path(f"layout/{view['svg']}"))
        plans[digest] = frame.anchor, frame.rotation(), entry["mesh_sha256"], views
    return plans


def preload_plan_drawings():
    for _, _, _, views in shipped_plans().values():
        for _, _, drawing in views.values():
            svg_renderer(drawing)


def prepared_plan(piece):
    prepared = shipped_plans().get(piece.asset["digest"])
    if prepared is None or piece.offset != (0, 0, 0):
        return None
    anchor, basis, mesh_digest, views = prepared
    if (piece.anchor != anchor or not np.array_equal(piece.basis, basis)
            or piece.asset["mesh_digest"] not in (None, mesh_digest)):
        return None
    name = {None: "body", 0: "fixed", 1: "moving"}[piece.stage_group]
    return views.get(name)
