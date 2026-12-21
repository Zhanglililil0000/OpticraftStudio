"""Select an optical symbol shared by multiple physical models."""

from functools import lru_cache
from types import SimpleNamespace

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from appearance import current_symbol_pack, current_theme_name, recolor_optical_svg, theme_tokens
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


# Unified Westlake Photonics optical SVG templates (preserving exact viewBoxes & BEAM_PORTS).
OPTICAL_SVG_TEMPLATES = {
    "source": (
        "-16 -16 32 32",
        '<rect x="-12" y="-7" width="16" height="14" rx="2.5" fill="{metal}" stroke="{stroke}" stroke-width="1.55"/>'
        '<circle cx="-5.5" cy="0" r="2.5" fill="{accent}" stroke="{stroke}" stroke-width="1.2"/>'
        '<path d="M4 0h9M10 -3l3 3-3 3" fill="none" stroke="{beam}" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"/>',
    ),
    "beam_entry": (
        "-22 -15 30 30",
        '<rect x="-19" y="-6.5" width="11" height="13" rx="2" fill="{metal}" stroke="{stroke}" stroke-width="1.5"/>'
        '<path d="M-8 0h10M-1 -3l3 3-3 3" fill="none" stroke="{accent}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
        '<circle cx="0" cy="0" r="2" fill="{accent}"/>',
    ),
    "detector": (
        "-16 -16 32 32",
        '<path d="M-5 -9 H2 A9 9 0 0 1 2 9 H-5 Z" fill="{detector}" stroke="{stroke}" stroke-width="1.55" stroke-linejoin="round"/>'
        '<path d="M-5 -9v18" stroke="{accent}" stroke-width="2.2" stroke-linecap="round"/>'
        '<path d="M11 0h3" stroke="{stroke}" stroke-width="1.55" stroke-linecap="round"/>',
    ),
    "beam_dump": (
        "-15 -13 26 26",
        '<path d="M-6 -7.5 L5 -5 V5 L-6 7.5 Z" fill="{detector}" stroke="{stroke}" stroke-width="1.5" stroke-linejoin="round"/>'
        '<path d="M-6 -7.5v15" stroke="{accent}" stroke-width="1.8" stroke-linecap="round"/>'
        '<path d="M5 -3.5h3.5M5 0h3.5M5 3.5h3.5" stroke="{stroke}" stroke-width="1.4" stroke-linecap="round"/>',
    ),
    "mirror": (
        "-16 -16 32 32",
        '<path d="M-8 8 L8 -8" stroke="{stroke}" stroke-width="2.2" stroke-linecap="round"/>'
        '<path d="M-5 8l3-1M-2 5l3-1M1 2l3-1M4 -1l3-1M7 -4l3-1" stroke="{stroke}" stroke-width="1.25" stroke-linecap="round"/>',
    ),
    "concave_mirror": (
        "-16 -16 32 32",
        '<path d="M-9 5 Q0 2 6 -9 L10 -6 Q3 6 -6 9 Z" fill="{metal}" stroke="{stroke}" stroke-width="1.45" stroke-linejoin="round"/>'
        '<path d="M-9 5 Q0 2 6 -9" fill="none" stroke="{stroke}" stroke-width="2.0" stroke-linecap="round"/>',
    ),
    "convex_mirror": (
        "-16 -16 32 32",
        '<path d="M-6 9 Q-3 -2 8 -8 L10 -4 Q2 1 -2 11 Z" fill="{metal}" stroke="{stroke}" stroke-width="1.45" stroke-linejoin="round"/>'
        '<path d="M-6 9 Q-3 -2 8 -8" fill="none" stroke="{stroke}" stroke-width="2.0" stroke-linecap="round"/>',
    ),
    "parabolic_mirror": (
        "-16 -16 32 32",
        '<path d="M-9 5 Q1 2 6 -9 L10 -4 L-3 10 Z" fill="{metal}" stroke="{stroke}" stroke-width="1.45" stroke-linejoin="round"/>'
        '<path d="M-7 -5h8l3 4" fill="none" stroke="{accent}" stroke-width="1.4" stroke-linecap="round"/>'
        '<circle cx="-3" cy="-5" r="1.5" fill="{accent}"/>',
    ),
    "roof_mirror": (
        "-16 -16 32 32",
        '<path d="M0 -10 L9 0 L0 10 L-3 8 L5 0 L-3 -8 Z" fill="{metal}" stroke="{stroke}" stroke-width="1.45" stroke-linejoin="round"/>'
        '<path d="M-9 -5h10v10H-9" fill="none" stroke="{accent}" stroke-width="1.45" stroke-linecap="round"/>'
        '<path d="M-6.5 -7.5L-9 -5l2.5 2.5M-6.5 2.5L-9 5l2.5 2.5" fill="none" stroke="{accent}" stroke-width="1.35" stroke-linecap="round"/>',
    ),
    "lens": (
        "-16 -16 32 32",
        '<path d="M0 -11 Q6.5 0 0 11 Q-6.5 0 0 -11 Z" fill="{glass}" stroke="{stroke}" stroke-width="1.55" stroke-linejoin="round"/>',
    ),
    "cylindrical_lens": (
        "-16 -16 32 32",
        '<path d="M-4 -10 H1 Q7 0 1 10 H-4 Z" fill="{glass}" stroke="{stroke}" stroke-width="1.55" stroke-linejoin="round"/>'
        '<path d="M-8 -10v20" stroke="{stroke}" stroke-width="1.25" stroke-dasharray="2.5 2.5" stroke-linecap="round"/>',
    ),
    "prism": (
        "-16 -16 32 32",
        '<polygon points="0,-11 11,9 -11,9" fill="{glass}" stroke="{stroke}" stroke-width="1.55" stroke-linejoin="round"/>'
        '<path d="M-11 1 L-3 1 L5 -1 L12 -4" fill="none" stroke="{accent}" stroke-width="1.35"/>'
        '<path d="M5 0 L12 1" stroke="{beam_green}" stroke-width="1.35"/>'
        '<path d="M5 1 L12 5" stroke="{beam_violet}" stroke-width="1.35"/>',
    ),
    "filter": (
        "-16 -16 32 32",
        '<rect x="-4" y="-11" width="8" height="22" rx="1.5" fill="{glass}" stroke="{stroke}" stroke-width="1.55"/>'
        '<path d="M-3.5 -5l7-3M-3.5 1l7-3M-3.5 7l7-3" stroke="{beam_green}" stroke-width="1.45"/>',
    ),
    "window": (
        "-16 -16 32 32",
        '<rect x="-2.8" y="-11" width="5.6" height="22" rx="1.2" fill="{glass}" stroke="{stroke}" stroke-width="1.55"/>'
        '<path d="M-1 4l2.2-2.2M-1 8l2.2-2.2" stroke="{stroke}" stroke-width="1.15" stroke-linecap="round"/>',
    ),
    "mask": (
        "-16 -16 32 32",
        '<rect x="-6.5" y="-11" width="13" height="22" rx="2" fill="{detector}" stroke="{stroke}" stroke-width="1.5"/>'
        '<rect x="-1.8" y="-6.5" width="3.6" height="13" rx="0.8" fill="{bg_canvas}" stroke="{stroke}" stroke-width="1.1"/>',
    ),
    "splitter": (
        "-16 -16 32 32",
        '<rect x="-9" y="-9" width="18" height="18" rx="1.5" fill="{glass}" stroke="{stroke}" stroke-width="1.55"/>'
        '<path d="M-9 9 L9 -9" stroke="{stroke}" stroke-width="1.55"/>',
    ),
    "pbs": (
        "-16 -16 32 32",
        '<rect x="-9" y="-9" width="18" height="18" rx="1.5" fill="{glass}" stroke="{stroke}" stroke-width="1.55"/>'
        '<path d="M-9 9 L9 -9" stroke="{stroke}" stroke-width="1.5" stroke-dasharray="3 2"/>'
        '<circle cx="-4" cy="-4" r="1.4" fill="{stroke}"/>'
        '<path d="M2 4h4M4 2v4" stroke="{stroke}" stroke-width="1.2"/>',
    ),
    "plate": (
        "-16 -16 32 32",
        '<rect x="-3" y="-10" width="6" height="20" rx="1.2" fill="{waveplate}" stroke="{stroke}" stroke-width="1.55"/>'
        '<path d="M0 -6v12" stroke="{stroke}" stroke-width="1.1"/>',
    ),
    "hwp": (
        "-16 -16 32 32",
        '<rect x="-3" y="-7" width="6" height="18" rx="1.2" fill="{waveplate}" stroke="{stroke}" stroke-width="1.55"/>'
        '<text x="0" y="-9" text-anchor="middle" font-size="7" font-weight="700" font-family="Consolas, monospace" fill="{stroke}">λ/2</text>',
    ),
    "qwp": (
        "-16 -16 32 32",
        '<rect x="-3" y="-7" width="6" height="18" rx="1.2" fill="{waveplate}" stroke="{stroke}" stroke-width="1.55"/>'
        '<path d="M0 -3v10" stroke="{stroke}" stroke-width="1.1" stroke-dasharray="2 1.5"/>'
        '<text x="0" y="-9" text-anchor="middle" font-size="7" font-weight="700" font-family="Consolas, monospace" fill="{stroke}">λ/4</text>',
    ),
    "aperture": (
        "-16 -16 32 32",
        '<path d="M0 -12v8M0 4v8" stroke="{stroke}" stroke-width="2.2" stroke-linecap="round"/>'
        '<path d="M-3.5 -4h7M-3.5 4h7" stroke="{stroke}" stroke-width="1.55" stroke-linecap="round"/>',
    ),
    "crystal": (
        "-16 -16 32 32",
        '<polygon points="-7,-8 9,-8 6,8 -10,8" fill="{crystal}" stroke="{stroke}" stroke-width="1.55" stroke-linejoin="round"/>',
    ),
    "nonlinear_crystal": (
        "-16 -16 32 32",
        '<polygon points="-7,-8 9,-8 6,8 -10,8" fill="{crystal}" stroke="{stroke}" stroke-width="1.55" stroke-linejoin="round"/>'
        '<text x="-0.5" y="3" text-anchor="middle" font-size="9" font-weight="700" font-family="Consolas, monospace" fill="{stroke}">χ²</text>',
    ),
    "cuvette": (
        "-16 -16 32 32",
        '<rect x="-7" y="-10" width="14" height="20" rx="1.5" fill="{glass}" stroke="{stroke}" stroke-width="1.55"/>'
        '<path d="M-6.5 -1 Q-3 -2.5 0 -1 T6.5 -1 V9 H-6.5 Z" fill="{accent}" fill-opacity="0.22" stroke="{accent}" stroke-width="1.15"/>',
    ),
    "fiber": (
        "-16 -16 32 32",
        '<rect x="-12" y="-4" width="10" height="8" rx="1.5" fill="{metal}" stroke="{stroke}" stroke-width="1.45"/>'
        '<path d="M-2 0 C4 0 4 -6 12 -5" fill="none" stroke="{accent}" stroke-width="1.75" stroke-linecap="round"/>'
        '<circle cx="12" cy="-5" r="1.8" fill="{accent}"/>',
    ),
    "grating": (
        "-16 -16 32 32",
        '<rect x="-5" y="-11" width="10" height="22" rx="1.2" fill="{metal}" stroke="{stroke}" stroke-width="1.55"/>'
        '<path d="M-4.5 -7l9 2M-4.5 -3l9 2M-4.5 1l9 2M-4.5 5l9 2" stroke="{stroke}" stroke-width="1.3"/>',
    ),
    "cvbg": (
        "-16 -16 32 32",
        '<rect x="-11" y="-7" width="22" height="14" rx="2" fill="{crystal}" stroke="{stroke}" stroke-width="1.55"/>'
        '<path d="M-7 -6v12M-4 -6v12M-0.2 -6v12M4.5 -6v12M8 -6v12" stroke="{stroke}" stroke-width="1.15"/>',
    ),
    "aom": (
        "-16 -16 32 32",
        '<rect x="-10" y="-8" width="20" height="16" rx="2" fill="{glass}" stroke="{stroke}" stroke-width="1.55"/>'
        '<path d="M-7 -3q2-2 4 0t4 0t4 0M-7 3q2-2 4 0t4 0t4 0" fill="none" stroke="{accent}" stroke-width="1.35"/>',
    ),
    "chopper": (
        "-16 -16 32 32",
        '<circle cx="0" cy="0" r="10.5" fill="none" stroke="{stroke}" stroke-width="1.35"/>'
        '<path d="M0 0 L0 -10 A10 10 0 0 1 8 -5 Z M0 0 L10 0 A10 10 0 0 1 5 8 Z M0 0 L0 10 A10 10 0 0 1 -8 5 Z M0 0 L-10 0 A10 10 0 0 1 -5 -8 Z" fill="{metal}" stroke="{stroke}" stroke-width="1.05"/>'
        '<circle cx="0" cy="0" r="2.2" fill="{bg_canvas}" stroke="{stroke}" stroke-width="1.3"/>',
    ),
    "shutter": (
        "-16 -16 32 32",
        '<rect x="-9" y="-8" width="18" height="17" rx="2.5" fill="{metal}" stroke="{stroke}" stroke-width="1.5"/>'
        '<path d="M-3 -10.5h6" stroke="{stroke}" stroke-width="1.6" stroke-linecap="round"/>'
        '<circle cx="0" cy="0.5" r="5" fill="{bg_canvas}" stroke="{stroke}" stroke-width="1.3"/>'
        '<path d="M-4.6 2.2 L4.6 -1.5 A5 5 0 0 0 -4.6 2.2 Z" fill="{accent}"/>',
    ),
    "translation_stage": (
        "-16 -16 32 32",
        '<rect x="-11" y="-7" width="22" height="14" rx="2" fill="{metal}" stroke="{stroke}" stroke-width="1.55"/>'
        '<path d="M-6 0h12M-3.5 -2.5L-6 0l2.5 2.5M3.5 -2.5L6 0l-2.5 2.5" fill="none" stroke="{stroke}" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"/>',
    ),
    "generic": (
        "-16 -16 32 32",
        '<rect x="-8" y="-8" width="16" height="16" rx="2.5" fill="{glass}" stroke="{stroke}" stroke-width="1.55"/>'
        '<circle cx="0" cy="0" r="2.2" fill="{accent}"/>',
    ),
}


@lru_cache(maxsize=len(SYMBOLS) * 6)
def _themed_symbol_renderer(symbol, theme_key, pack):
    tokens = theme_tokens(theme_key)
    if pack == "westlake":
        template = OPTICAL_SVG_TEMPLATES.get(symbol)
        if template is not None:
            viewbox, body = template
            svg = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="{viewbox}">'
                + body.format(
                    stroke=tokens["sym_stroke"],
                    accent=tokens["sym_accent"],
                    glass=tokens["sym_glass"],
                    metal=tokens["sym_metal"],
                    crystal=tokens["sym_crystal"],
                    waveplate=tokens["sym_waveplate"],
                    detector=tokens["sym_detector"],
                    beam=tokens["sym_beam"],
                    beam_green=tokens["sym_beam_green"],
                    beam_violet=tokens["sym_beam_violet"],
                    bg_canvas=tokens["bg_canvas"],
                )
                + "</svg>"
            )
            renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
            if renderer.isValid():
                return renderer
    reference = REFERENCE_SYMBOLS.get(symbol)
    relative = f"schematic/reference/{reference}.svg" if reference else f"schematic/{symbol}.svg"
    path = asset_path(relative)
    if path.exists():
        raw = recolor_optical_svg(path.read_bytes()) if tokens["is_dark"] else path.read_bytes()
        renderer = QSvgRenderer(QByteArray(raw))
        if renderer.isValid():
            return renderer
    renderer = svg_renderer(path)
    if renderer is None and symbol != "generic":
        return _themed_symbol_renderer("generic", theme_key, pack)
    return renderer


def symbol_renderer(symbol):
    return _themed_symbol_renderer(symbol, current_theme_name(), current_symbol_pack())


@lru_cache(maxsize=len(SYMBOLS) * 6)
def _themed_symbol_icon(symbol, theme_key, pack):
    """Render a crisp @2x palette icon optically centered on its exact ink bounding box."""
    renderer = _themed_symbol_renderer(symbol, theme_key, pack)
    probe_size = 96
    probe = QImage(probe_size, probe_size, QImage.Format.Format_ARGB32_Premultiplied)
    probe.fill(0)
    p = QPainter(probe)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(4, 4, probe_size - 8, probe_size - 8))
    p.end()

    # Find exact non-transparent ink bounds so off-center beam-port SVGs align dead-center.
    raw = bytes(probe.constBits())
    stride = probe.bytesPerLine()
    min_x, min_y, max_x, max_y = probe_size, probe_size, -1, -1
    for y in range(probe_size):
        row = raw[y * stride : y * stride + probe_size * 4]
        for x in range(probe_size):
            if row[x * 4 + 3] > 12:
                if x < min_x: min_x = x
                if x > max_x: max_x = x
                if y < min_y: min_y = y
                if y > max_y: max_y = y

    out_logical = 24
    image = QPixmap(out_logical * 2, out_logical * 2)
    image.setDevicePixelRatio(2.0)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    if max_x >= min_x and max_y >= min_y:
        ink_w = max_x - min_x + 1
        ink_h = max_y - min_y + 1
        target_box = 19.0
        scale = min(target_box / ink_w, target_box / ink_h)
        draw_w = ink_w * scale
        draw_h = ink_h * scale
        dst = QRectF((out_logical - draw_w) / 2.0, (out_logical - draw_h) / 2.0, draw_w, draw_h)
        src = QRectF(min_x, min_y, ink_w, ink_h)
        painter.drawImage(dst, probe, src)
    else:
        renderer.render(painter, QRectF(2, 2, out_logical - 4, out_logical - 4))
    painter.end()
    return QIcon(image)


def symbol_icon(symbol):
    return _themed_symbol_icon(symbol, current_theme_name(), current_symbol_pack())


def category_icon(type_id, overrides):
    symbol = overrides.get(type_id) or PART_TYPES[type_id].symbol or "generic"
    return symbol_icon(symbol)
