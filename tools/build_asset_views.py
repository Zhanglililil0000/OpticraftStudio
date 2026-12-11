"""Rebuild the mesh and the aligned top-view SVG for packaged CAD models."""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from asset_library import asset_path, model_index
from cad_assets import Alignment, aligned_top_view_svg, encode_mesh, import_cad


def top_view(model, mesh, alignment):
    return aligned_top_view_svg(model.spec_label, mesh, alignment)


def main():
    models, errors = model_index()
    if errors:
        raise ValueError("\n".join(errors))
    for model in models.values():
        filename = asset_path(model.source)
        original, mesh = import_cad(filename)
        if hashlib.sha256(original).hexdigest() != model.sha256:
            raise ValueError(f"Source checksum differs for {filename.name}.")
        alignment = Alignment.from_json(json.dumps(model.alignment))
        drawing = top_view(model, mesh, alignment)
        asset_path(model.mesh).write_bytes(encode_mesh(mesh))
        asset_path(model.drawing).write_text(drawing, encoding="utf-8")
        print(f"{model.number}: {mesh.n_faces:,} triangles and an aligned top view")


if __name__ == "__main__":
    main()
