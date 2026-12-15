"""Select an optical symbol shared by multiple physical models."""

from functools import lru_cache
from types import SimpleNamespace

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from asset_library import asset_path, model_for_part, svg_renderer
from library_types import MOUNT_TYPES_BY_SYMBOL, PART_TYPES, TYPES_BY_SYMBOL, UNCLASSIFIED, optic_type_matches_symbol


SYMBOLS = {
    "auto": ("Automatic", "C"),
    "generic": ("General Component", "C"),
    "source": ("Light Source", "S"),
    "beam_entry": ("Beam Entry", "IN"),
    "filter": ("Filter", "FL"),
    "convex_mirror": ("Convex Mirror", "CXM"),
    "concave_mirror": ("Concave Mirror", "CCM"),
    "roof_mirror": ("Hollow Roof Mirror", "HRM"),
    "parabolic_mirror": ("Parabolic Mirror", "PM"),
    "right_angle_prism": ("Right-Angle Prism Reflector", "RAP"),
    "prism": ("Prism", "PR"),
    "window": ("Optical Window", "W"),
    "cylindrical_lens": ("Cylindrical Lens", "CL"),
    "mask": ("Mask", "MK"),
    "mirror": ("Mirror", "M"),
    "lens": ("Lens", "L"),
    "splitter": ("Beam Splitter", "BS"),
    "pbs": ("Polarizing Beam Splitter", "PBS"),
    "plate": ("Wave Plate / Polarizer", "P"),
    "hwp": ("Half-Wave Plate", "HWP"),
    "qwp": ("Quarter-Wave Plate", "QWP"),
    "aperture": ("Aperture / Iris", "I"),
    "crystal": ("Crystal / Sample", "X"),
    "nonlinear_crystal": ("Nonlinear Crystal", "NLC"),
    "cuvette": ("Cuvette", "CUV"),
    "detector": ("Detector", "D"),
    "beam_dump": ("Beam Dump", "BD"),
    "fiber": ("Fiber Coupler", "F"),
    "grating": ("Grating", "G"),
    "cvbg": ("CVBG Module", "CVBG"),
    "aom": ("Acousto-Optic Modulator", "AOM"),
    "chopper": ("Optical Chopper", "CH"),
    "shutter": ("Optical Shutter", "SH"),
    "translation_stage": ("Translation Stage", "ST"),
}

SEARCH_ALIASES = {
    "filter": "滤镜 滤光片",
    "convex_mirror": "凸面镜",
    "concave_mirror": "凹面镜",
    "roof_mirror": "回射器 中空屋脊棱镜反射镜 roof reflector retroreflector",
    "parabolic_mirror": "抛物面镜",
    "right_angle_prism": "直角棱镜反射镜 retroreflector",
    "prism": "棱镜",
    "window": "窗口片 窗片",
    "cylindrical_lens": "柱透镜 柱面透镜",
    "mask": "掩模 掩膜 光掩模",
    "grating": "光栅 diffraction",
    "chopper": "斩波器",
    "shutter": "快门",
}

REFERENCE_SYMBOLS = {
    "aom": "aom",
    "aperture": "iris",
    "beam_dump": "dump",
    "beam_entry": "beam_entry",
    "cuvette": "cuvette",
    "cvbg": "cvbg",
    "hwp": "hwp",
    "nonlinear_crystal": "nonlinear_crystal",
    "pbs": "pbs",
    "qwp": "qwp",
    "splitter": "bs",
    "translation_stage": "translation_stage",
}

# Incoming and outgoing points in each source SVG's coordinates.
BEAM_PORTS = {
    "roof_mirror": ((-8, -8), (-8, 8)),
    "right_angle_prism": ((-8, -8), (-8, 8)),
    "beam_dump": ((-3, 0), (-3, 0)),
    "beam_entry": ((0, 0), (0, 0)),
    "source": ((13, 0), (13, 0)),
    "detector": ((-5, 0), (-5, 0)),
    "fiber": ((-12, 5), (12, -5)),
    "grating": ((-5, 0), (-5, 0)),
}


def beam_port(symbol, outgoing):
    ports = BEAM_PORTS.get(symbol)
    if ports is None:
        return 0, 0
    x, y = ports[outgoing]
    box = symbol_renderer(symbol).viewBoxF()
    return 32 * (x - box.center().x()) / box.width(), 32 * (y - box.center().y()) / box.height()


def component_symbol(part):
    kind = getattr(part, "component_kind", None)
    if kind is not None:
        return kind.symbol
    if part.symbol != "auto":
        return part.symbol
    model = model_for_part(part, include_archived=True)
    if model is not None and model.symbol in SYMBOLS and model.symbol != "auto":
        return model.symbol
    text = f" {part.category} {part.spec_label} ".casefold()
    for symbol, hints in (
        ("beam_dump", ("beam dump", " beam stop ", "光阱")),
        ("beam_entry", ("beam entry",)),
        ("chopper", ("chopper", "斩波")),
        ("shutter", ("shutter", "快门")),
        ("aom", (" aom ", "acousto-optic", "声光")),
        ("translation_stage", ("translation stage", "micrometer", "位移台")),
        ("pbs", ("polarizing beam splitter", "polarising beam splitter", " pbs ")),
        ("splitter", ("splitter", "分束", "分光")),
        ("fiber", ("fiber", "fibre", "光纤")),
        ("cvbg", ("cvbg", "chirped volume bragg")),
        ("grating", ("grating", "光栅")),
        ("cuvette", ("cuvette", "比色皿")),
        ("nonlinear_crystal", ("nonlinear crystal", "非线性晶体")),
        ("crystal", ("crystal", "sample", "晶体", "样品")),
        ("hwp", ("half-wave plate", "half wave plate", " hwp ", "半波片")),
        ("qwp", ("quarter-wave plate", "quarter wave plate", " qwp ", "四分之一波片")),
        ("plate", ("wave plate", "waveplate", "polarizer", "polariser", "波片", "偏振片")),
        ("aperture", ("aperture", "iris", "光阑", "针孔")),
        ("detector", ("detector", "camera", "photodiode", "ccd", "探测器", "相机")),
        ("source", ("laser", "source", "激光", "光源")),
        ("filter", ('filter', '滤镜', '滤光片')),
        ("convex_mirror", ('convex mirror', '凸面镜')),
        ("concave_mirror", ('concave mirror', '凹面镜')),
        ("roof_mirror", ('hollow roof mirror', '回射器', '中空屋脊棱镜反射镜', 'roof mirror', 'roof reflector')),
        ("parabolic_mirror", ('parabolic mirror', '抛物面镜')),
        ("right_angle_prism", ('right-angle prism reflector', '直角棱镜反射镜', 'right angle prism', 'right-angle prism')),
        ("prism", ('prism', '棱镜')),
        ("window", ('optical window', '窗口片', '窗片')),
        ("cylindrical_lens", ('cylindrical lens', '柱透镜', '柱面透镜')),
        ("mask", ('mask', '掩模', '掩膜', '光掩模')),
        ("lens", ("lens", "lenses", "透镜")),
        ("mirror", ("mirror", "反射镜")),
    ):
        if any(hint in text for hint in hints):
            return symbol
    return "generic"


def catalog_model_matches_symbol(part, symbol, type_id=None):
    if type_id in PART_TYPES:
        return optic_type_matches_symbol(type_id, symbol)
    if inferred_library_type(part) in MOUNT_TYPES_BY_SYMBOL.values():
        return False
    return component_symbol(part) == symbol


def inferred_library_type(part):
    """Place an older, untyped specification in the shared category tree."""
    text = f"{part.category} {part.spec_label}".casefold()
    if "mirror mount" in text:
        return "optomechanics.mirror_mount"
    if "lens mount" in text:
        return "optomechanics.lens_mount"
    if any(name in text for name in ("rotation mount", "rotating mount", "wave plate mount", "waveplate mount")):
        return "optomechanics.rotation_mount"
    by_name = SimpleNamespace(symbol="auto", category="", spec_label=part.spec_label, maker=part.maker, number=part.number)
    symbol = component_symbol(by_name)
    if symbol != "generic":
        return TYPES_BY_SYMBOL.get(symbol, UNCLASSIFIED)
    named = [key for key, definition in PART_TYPES.items()
             if key != "general.component" and part.category.casefold() == definition.category.casefold()]
    if len(named) == 1:
        return named[0]
    if "optomechanic" in text:
        return "optomechanics.component"
    if part.spec_label.casefold() == "general component":
        return "general.component"
    return UNCLASSIFIED


@lru_cache(maxsize=len(SYMBOLS))
def symbol_renderer(symbol):
    reference = REFERENCE_SYMBOLS.get(symbol)
    relative = f"schematic/reference/{reference}.svg" if reference else f"schematic/{symbol}.svg"
    renderer = svg_renderer(asset_path(relative))
    if renderer is None and symbol != "generic":
        return symbol_renderer("generic")
    if renderer is None:
        renderer = QSvgRenderer(QByteArray(
            b'<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32">'
            b'<rect x="8" y="8" width="16" height="16" rx="2" fill="none" stroke="#244c77"/> '
            b'</svg>'
        ))
    return renderer


@lru_cache(maxsize=len(SYMBOLS))
def symbol_icon(symbol):
    image = QPixmap(48, 48)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    symbol_renderer(symbol).render(painter, QRectF(2, 2, 44, 44))
    painter.end()
    return QIcon(image)


def category_icon(type_id, overrides):
    symbol = overrides.get(type_id) or PART_TYPES[type_id].symbol or "generic"
    return symbol_icon(symbol)
