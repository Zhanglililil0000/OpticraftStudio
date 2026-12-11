"""Copy a local reference library and export its drawing assets for OpticraftStudio."""

import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyvista as pv
from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QPainter, QPicture
from PySide6.QtSvg import QSvgGenerator
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from asset_library import ASSET_ROOT, asset_path, identity


@dataclass(frozen=True)
class StockModel:
    family: str
    brand: str
    number: str
    spec: str
    symbol: str


STOCK = {
    "3DSR475": StockModel("shutters", "Stanford Research Systems", "SR475", "SR475 Shutter", "shutter"),
    "CP33-Step": StockModel("lens-mounts", "Thorlabs", "CP33", "CP33 Cage Plate", "lens"),
    "CRM1T-Step": StockModel("rotation-mounts", "Thorlabs", "CRM1T", "CRM1T Cage Rotation Mount", "plate"),
    "DMM1_lab": StockModel("mirror-mounts", "Lab Custom", "DMM1_lab", "DMM1 Mirror with Lab Column", "mirror"),
    "IDA12": StockModel("irises", "Thorlabs", "IDA12", "IDA12 Iris", "aperture"),
    "KM05": StockModel("mirror-mounts", "Thorlabs", "KM05", "KM05 Mirror Mount", "mirror"),
    "KM100": StockModel("mirror-mounts", "Thorlabs", "KM100", "KM100 Mirror Mount", "mirror"),
    "KM100PM_no_platform": StockModel("mounts", "Thorlabs", "KM100PM", "KM100PM Without Platform", "generic"),
    "KS1T": StockModel("mirror-mounts", "Thorlabs", "KS1T", "KS1T Kinematic Mount", "mirror"),
    "LMR1-Step": StockModel("lens-mounts", "Thorlabs", "LMR1", "LMR1 Lens Mount", "lens"),
    "MC2000B-EC-Chopper-Head-Step": StockModel("choppers", "Thorlabs", "MC2000B-EC", "MC2000B-EC Chopper Head", "chopper"),
    "MDI-HS-2-3030": StockModel("mirror-mounts", "Radiant Dyes", "MDI-HS-2-3030", "MDI-HS Mirror Mount", "mirror"),
    "Newport-M05": StockModel("mirror-mounts", "Newport", "M05", "M05 Mirror Mount", "mirror"),
    "PAF2-A4A_on_HCA3": StockModel("fiber-couplers", "Thorlabs", "PAF2-A4A + HCA3", "Fiber Launcher and Adapter", "fiber"),
    "POLARIS-K05S1": StockModel("mirror-mounts", "Thorlabs", "POLARIS-K05S1", "Polaris Half-Inch Mirror Mount", "mirror"),
    "RSP05": StockModel("rotation-mounts", "Thorlabs", "RSP05", "RSP05 Rotation Mount", "plate"),
    "RSP1": StockModel("rotation-mounts", "Thorlabs", "RSP1", "RSP1 Rotation Mount", "plate"),
    "S121C-Step": StockModel("detectors", "Thorlabs", "S121C", "S121C Power Sensor", "detector"),
    "XR25P_M-Step-Left-Handed": StockModel("translation-stages", "Thorlabs", "XR25P/M (left)", "XR25P/M Left Micrometer", "translation_stage"),
    "XR25P_M-Step-Right-Handed": StockModel("translation-stages", "Thorlabs", "XR25P/M (right)", "XR25P/M Right Micrometer", "translation_stage"),
}

SHOP_FILES = {
    "cagemount": "LF_cagemount",
    "GnHAOM": "LF_IntraactionAOM-ATM",
    "GnHAOMv2": "LF_IntraactionAOM-ATM",
    "Newport_M05": "LF_newport_M05",
    "RDMount_new": "LF_polarismount",
    "SRSshutter-1mmwasher": "LF_SRSshutter-new",
    "SRSshutter-lower": "LF_SRSshutter-new",
}

VISUAL_EXTENSIONS = {".step", ".stp", ".stl", ".ply", ".vtp", ".png", ".svg", ".jpg", ".jpeg"}


def slug(value):
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")


def copy_asset(source, target):
    content = source.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() != digest:
        raise ValueError(f"A different file already exists at {target}.")
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return digest


def export_drawing(destination, draw, *, schematic=False):
    picture = QPicture()
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    draw(painter)
    painter.end()
    bounds = QRectF(picture.boundingRect()).adjusted(-2, -2, 2, 2)
    if schematic:
        side = max(bounds.width(), bounds.height())
        bounds = QRectF(bounds.center().x() - side / 2, bounds.center().y() - side / 2, side, side)
        size = QSize(32, 32)
    else:
        scale = 256 / max(bounds.width(), bounds.height())
        size = QSize(max(1, round(bounds.width() * scale)), max(1, round(bounds.height() * scale)))
    destination.parent.mkdir(parents=True, exist_ok=True)
    generator = QSvgGenerator()
    generator.setFileName(str(destination))
    generator.setSize(size)
    generator.setViewBox(bounds)
    painter = QPainter(generator)
    painter.drawPicture(0, 0, picture)
    painter.end()


def alignment_for(source, model, heights, offsets):
    up = "+Y" if source.stem == "IDA12" else "+Z"
    if source.stem in heights:
        x, y = offsets.get(source.stem, (0, 0))
        height = heights[source.stem]
        anchor = (x, -height, -y) if up == "+Y" else (x, y, -height)
        optical = (0, 0, 0)
    else:
        bounds = np.asarray(pv.read(source).bounds).reshape(3, 2)
        center = bounds.mean(axis=1).tolist()
        anchor = (*center[:2], float(bounds[2, 0]))
        optical = anchor if model.family in ("LightFlow Mounts", "Olego Mounts", "Mount Hardware") else center
    return dict(anchor=anchor, optical_point=optical, forward="+X", up=up)


def main(reference):
    source_root = reference / "component_library"
    if not source_root.is_dir():
        raise FileNotFoundError("Select the local OpticalDesigner development directory.")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(reference))
    from optolayout.mounts3d import MODELS, MOUNT_BASE_OFFSET
    from optolayout.schematic import SCH_PART_SYMBOLS, SCH_SYMBOLS
    from optolayout.symbols import SYMBOLS as LAYOUT_SYMBOLS
    app = QApplication([])

    manifest_path = asset_path("catalog.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    existing = {(identity(item["maker"]), identity(item["number"])) for item in manifest["models"]}
    grouped = {}
    for stem, model in STOCK.items():
        grouped[stem] = (model, Path("components", model.family, slug(model.number)), source_root / "mesh" / f"{stem}.ply")
    for folder in ("LightFlow", "Olego"):
        for source in sorted((source_root / "mesh" / folder).glob("*.ply")):
            label = source.stem.removeprefix("LF_").removeprefix("Olego_").replace("_", " ")
            model = StockModel(f"{folder} Mounts", folder, source.stem, f"{folder} {label}", "generic")
            grouped[source.stem] = (model, Path("components", slug(model.family), slug(source.stem)), source)
    for source in sorted((source_root / "lightflow small mount - new").glob("*.STL")):
        if source.stem not in SHOP_FILES:
            model = StockModel("Mount Hardware", "Lab Custom", source.stem, source.stem, "generic")
            grouped[source.stem] = (model, Path("components", "mount-hardware", slug(source.stem)), source)

    builtins = {item["number"]: item for item in manifest["models"] if item["number"] in ("1mmCuvette", "CVBGmodule")}
    aliases = {"cuvette": "1mmCuvette", "chopper": "MC2000B-EC-Chopper-Head-Step"}
    files = []
    targets = {}
    for source in sorted(reference.rglob("*")):
        if not source.is_file() or any(folder in (".git", "__pycache__", ".venv") for folder in source.parts):
            continue
        local = source.is_relative_to(source_root)
        if not ((source.suffix.casefold() in VISUAL_EXTENSIONS) or
                (local and source.suffix.casefold() in (".json", ".md")) or source == reference / "LICENSE"):
            continue
        family = source.stem
        if family not in grouped and family not in builtins:
            family = next((stem for stem in (*grouped, *builtins, *aliases)
                           if source.stem.casefold().startswith(stem.casefold() + "_")), family)
        family = SHOP_FILES.get(family, aliases.get(family, family))
        if local and family in builtins:
            primary = Path(builtins[family]["source"])
            target = primary if primary.name == source.name else primary.parent / "reference" / source.name
        elif local and family in grouped:
            target = grouped[family][1] / "reference" / source.name
        else:
            target = Path("reference") / source.relative_to(reference)
        digest = copy_asset(source, asset_path(target))
        targets[source] = (target, digest)
        files.append(dict(source=source.relative_to(reference).as_posix(), asset=target.as_posix(),
                          sha256=digest, bytes=source.stat().st_size))

    heights = {Path(model.step).stem: model.base_height for model in MODELS.values() if model.step}
    for stem, (model, folder, source) in grouped.items():
        key = identity(model.brand), identity(model.number)
        if key in existing or source not in targets:
            continue
        relative, digest = targets[source]
        manifest["models"].append(dict(category=model.family.replace("-", " ").title(), spec_label=model.spec,
                                       maker=model.brand, number=model.number, symbol=model.symbol,
                                       source=relative.as_posix(), mesh=(folder / "mesh.vtp").as_posix(),
                                       drawing=(folder / "top.svg").as_posix(), sha256=digest,
                                       alignment=alignment_for(asset_path(relative), model, heights, MOUNT_BASE_OFFSET)))
        existing.add(key)

    layout_paths = {name: f"layout/reference/{name}.svg" for name in LAYOUT_SYMBOLS}
    schematic_paths = {name: f"schematic/reference/{name}.svg" for name in SCH_SYMBOLS | SCH_PART_SYMBOLS}
    for name, definition in LAYOUT_SYMBOLS.items():
        export_drawing(asset_path(layout_paths[name]), definition.draw)
    for name, draw in (SCH_SYMBOLS | SCH_PART_SYMBOLS).items():
        export_drawing(asset_path(schematic_paths[name]), draw, schematic=True)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    asset_path("reference/inventory.json").write_text(json.dumps(dict(files=files, layout_drawings=layout_paths,
                          schematic_symbols=schematic_paths), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(files)} files, {len(layout_paths)} layout drawings, {len(schematic_paths)} schematic symbols, "
          f"{len(manifest['models'])} catalog models")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else ROOT / "OpticalDesigner")
