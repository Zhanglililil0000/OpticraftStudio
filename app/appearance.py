"""Westlake Photonics theme engine and Phosphor Duotone icon registry for OpticraftStudio."""

from functools import lru_cache
from pathlib import Path
import tempfile
import time

from PySide6.QtCore import QByteArray, QEvent, QObject, QPoint, QRectF, QSettings, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QComboBox, QFrame, QHBoxLayout, QProxyStyle, QStyle, QToolButton, QToolTip, QWidget

from ui_language import ui_text

PRODUCT = "OpticraftStudio"
DEFAULT_THEME = "aurora_light"
THEME_ORDER = ("aurora_light", "darkroom", "titanium")
DEFAULT_SYMBOL_PACK = "westlake"
SYMBOL_PACKS = (
    ("westlake", "Modern Westlake"),
    ("classic", "Classic Original"),
)

THEME_META = {
    "aurora_light": ("Aurora Light", "sun"),
    "darkroom": ("Darkroom", "moon"),
    "titanium": ("Titanium", "titanium"),
}

THEMES = {
    "aurora_light": {
        "is_dark": False,
        "bg_app": "#f6f8fc",
        "bg_chrome": "#ffffff",
        "bg_panel": "#fafcff",
        "bg_card": "#ffffff",
        "bg_card_subtle": "#f5f8fd",
        "bg_canvas": "#ffffff",
        "bg_canvas_grid": "#9fb1c6",
        "bg_input": "#ffffff",
        "bg_hover": "#eef4fb",
        "bg_table_header": "#f4f8fc",
        "bg_table_stripe": "#fbfdff",
        "bg_group": "#f3f6fb",
        "bg_badge": "#eef3f9",
        "bg_badge_selected": "#dceafa",
        "bg_icon_slot": "#f6f9fd",
        "border_subtle": "#eaf0f7",
        "border_default": "#dce5f0",
        "border_strong": "#c2d1e3",
        "text_primary": "#0d1d33",
        "text_secondary": "#465b75",
        "text_muted": "#8496ad",
        "text_on_accent": "#ffffff",
        "accent": "#004990",
        "accent_end": "#1474d6",
        "accent_hover": "#005bb5",
        "accent_active": "#003a73",
        "accent_soft": "#e8f1fa",
        "accent_soft_border": "#9ec2e6",
        "accent_text": "#004990",
        "highlight": "#f18d00",
        "highlight_soft": "#fef4e6",
        "highlight_border": "#f6c47e",
        "highlight_text": "#c26d00",
        "danger": "#d9264e",
        "disabled_bg": "#f0f4f8",
        "disabled_text": "#8a9bb0",
        "icon_stroke": "#294666",
        "icon_fill": "#004990",
        "sym_stroke": "#1a3b61",
        "sym_accent": "#f18d00",
        "sym_glass": "#dcebfa",
        "sym_metal": "#dce4ee",
        "sym_crystal": "#dde9f8",
        "sym_waveplate": "#fde6c4",
        "sym_detector": "#d4dfec",
        "sym_beam": "#d9264e",
        "sym_beam_green": "#0d9468",
        "sym_beam_violet": "#6d4aff",
        "board_bg": "#edf2f7",
        "board_surface": "#ffffff",
        "board_hole_near": "#ccd6e2",
        "board_hole_far": "#e1e8f0",
        "board_border": "#53677d",
        "staging_bg": "#e5edf5",
        "staging_border": "#a2b5c9",
    },
    "darkroom": {
        "is_dark": True,
        "bg_app": "#060b14",
        "bg_chrome": "#09101d",
        "bg_panel": "#091120",
        "bg_card": "#0d172a",
        "bg_card_subtle": "#111e35",
        "bg_canvas": "#070e1b",
        "bg_canvas_grid": "#354f75",
        "bg_input": "#091120",
        "bg_hover": "#14233d",
        "bg_table_header": "#101c32",
        "bg_table_stripe": "#0b1424",
        "bg_group": "#122038",
        "bg_badge": "#162642",
        "bg_badge_selected": "#1d3966",
        "bg_icon_slot": "#111e35",
        "border_subtle": "#152238",
        "border_default": "#1f3250",
        "border_strong": "#304b75",
        "text_primary": "#eef4fc",
        "text_secondary": "#98aec9",
        "text_muted": "#647b99",
        "text_on_accent": "#ffffff",
        "accent": "#2a85ff",
        "accent_end": "#0058b0",
        "accent_hover": "#4c9aff",
        "accent_active": "#004990",
        "accent_soft": "#12284a",
        "accent_soft_border": "#2b60ad",
        "accent_text": "#74b4ff",
        "highlight": "#ffa21f",
        "highlight_soft": "#2c1e0b",
        "highlight_border": "#8a560f",
        "highlight_text": "#ffbe5c",
        "danger": "#fb7185",
        "disabled_bg": "#101929",
        "disabled_text": "#566a85",
        "icon_stroke": "#bfd2ea",
        "icon_fill": "#2a85ff",
        "sym_stroke": "#c7d8ee",
        "sym_accent": "#ffa21f",
        "sym_glass": "#142c4c",
        "sym_metal": "#1b2b44",
        "sym_crystal": "#183057",
        "sym_waveplate": "#3d290d",
        "sym_detector": "#20334f",
        "sym_beam": "#fb7185",
        "sym_beam_green": "#34d399",
        "sym_beam_violet": "#a78bfa",
        "board_bg": "#060b14",
        "board_surface": "#0b1322",
        "board_hole_near": "#283e5e",
        "board_hole_far": "#18273e",
        "board_border": "#4d6c99",
        "staging_bg": "#0e182b",
        "staging_border": "#2f476b",
    },
    "titanium": {
        "is_dark": False,
        "bg_app": "#ebf0f7",
        "bg_chrome": "#f4f7fc",
        "bg_panel": "#f0f4fa",
        "bg_card": "#f9fbfe",
        "bg_card_subtle": "#edf2f9",
        "bg_canvas": "#fbfdff",
        "bg_canvas_grid": "#95a9c0",
        "bg_input": "#ffffff",
        "bg_hover": "#e2eaf5",
        "bg_table_header": "#e9eff8",
        "bg_table_stripe": "#f4f7fc",
        "bg_group": "#e8eff8",
        "bg_badge": "#e3ebf5",
        "bg_badge_selected": "#cfe0f4",
        "bg_icon_slot": "#eef3fa",
        "border_subtle": "#dce5f0",
        "border_default": "#c8d5e6",
        "border_strong": "#adc0d8",
        "text_primary": "#0f2036",
        "text_secondary": "#445973",
        "text_muted": "#7d90a8",
        "text_on_accent": "#ffffff",
        "accent": "#004990",
        "accent_end": "#1c7be0",
        "accent_hover": "#005ab0",
        "accent_active": "#003870",
        "accent_soft": "#dce8f6",
        "accent_soft_border": "#8eb5df",
        "accent_text": "#004990",
        "highlight": "#f18d00",
        "highlight_soft": "#fdf1df",
        "highlight_border": "#f2be72",
        "highlight_text": "#bf6b00",
        "danger": "#d9264e",
        "disabled_bg": "#e4ebf3",
        "disabled_text": "#7e90a6",
        "icon_stroke": "#254363",
        "icon_fill": "#004990",
        "sym_stroke": "#1a3b61",
        "sym_accent": "#f18d00",
        "sym_glass": "#d4e6f8",
        "sym_metal": "#d5dfe9",
        "sym_crystal": "#d6e4f6",
        "sym_waveplate": "#fce1b8",
        "sym_detector": "#cbd8e6",
        "sym_beam": "#d9264e",
        "sym_beam_green": "#0d9468",
        "sym_beam_violet": "#6d4aff",
        "board_bg": "#e3eaf3",
        "board_surface": "#fafcff",
        "board_hole_near": "#c0cddb",
        "board_hole_far": "#d9e2ec",
        "board_border": "#495d73",
        "staging_bg": "#dce5f1",
        "staging_border": "#96abc2",
    },
}

# Phosphor Duotone SVG paths (24x24 viewBox, 1.65px stroke + 0.16 opacity duotone fill)
ICON_PATHS = {
    "sun": (
        '<circle cx="12" cy="12" r="4.2" fill="{fill}" fill-opacity="0.22"/>'
        '<path d="M12 2.5v2.2M12 19.3v2.2M4.8 4.8l1.6 1.6M17.6 17.6l1.6 1.6'
        'M2.5 12h2.2M19.3 12h2.2M4.8 19.2l1.6-1.6M17.6 6.4l1.6-1.6"/>'
    ),
    "moon": (
        '<path d="M20.2 14.5A8.2 8.2 0 0 1 9.5 3.8a8.2 8.2 0 1 0 10.7 10.7Z" '
        'fill="{fill}" fill-opacity="0.22"/>'
    ),
    "titanium": (
        '<polygon points="12,3 20.5,12 12,21 3.5,12" fill="{fill}" fill-opacity="0.18"/>'
        '<path d="M12 3v18M3.5 12h17"/>'
    ),
    "file_new": (
        '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6Z" '
        'fill="{fill}" fill-opacity="0.16"/>'
        '<path d="M14 3v6h6M12 12v6M9 15h6"/>'
    ),
    "folder_open": (
        '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v1H3V7Z" fill="{fill}" fill-opacity="0.18"/>'
        '<path d="M3 10h18l-1.5 7.4A2 2 0 0 1 17.5 19H6.5a2 2 0 0 1-2-1.6L3 10Z"/>'
    ),
    "save": (
        '<path d="M5 4h11l3 3v12a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1Z" '
        'fill="{fill}" fill-opacity="0.16"/>'
        '<path d="M8 4v5h7V4M8 20v-6h8v6"/>'
    ),
    "undo": (
        '<path d="M9 14 4 9l5-5"/>'
        '<path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>'
    ),
    "redo": (
        '<path d="m15 14 5-5-5-5"/>'
        '<path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>'
    ),
    "select": (
        '<path d="m5 4 6 16 2.5-6.5L20 11 5 4Z" fill="{fill}" fill-opacity="0.18"/>'
    ),
    "beam": (
        '<circle cx="5.2" cy="17.2" r="2.2" fill="{fill}" fill-opacity="0.22"/>'
        '<circle cx="18.8" cy="6.8" r="2.2" fill="{fill}" fill-opacity="0.22"/>'
        '<path d="M7.1 15.8 16.9 8.2"/><path d="m12.3 9.2 2.6-.5-.6 2.5"/>'
    ),
    "text": (
        '<rect x="4" y="4" width="16" height="4" rx="1" fill="{fill}" fill-opacity="0.14" stroke="none"/>'
        '<path d="M5 7V4.5h14V7M12 4.5v15M9 19.5h6"/>'
    ),
    "dashed_box": (
        '<rect x="4" y="4" width="16" height="16" rx="2" stroke-dasharray="3 2.5" '
        'fill="{fill}" fill-opacity="0.14"/>'
    ),
    "fit": (
        '<rect x="8" y="8" width="8" height="8" rx="1.2" fill="{fill}" fill-opacity="0.18"/>'
        '<path d="M4 9V5a1 1 0 0 1 1-1h4M15 4h4a1 1 0 0 1 1 1v4M20 15v4a1 1 0 0 1-1 1h-4M9 20H5a1 1 0 0 1-1-1v-4"/>'
    ),
    "zoom_in": (
        '<circle cx="11" cy="11" r="6.5" fill="{fill}" fill-opacity="0.16"/>'
        '<path d="m16 16 4.5 4.5M11 8.5v5M8.5 11h5"/>'
    ),
    "zoom_out": (
        '<circle cx="11" cy="11" r="6.5" fill="{fill}" fill-opacity="0.16"/>'
        '<path d="m16 16 4.5 4.5M8.5 11h5"/>'
    ),
    "parts_list": (
        '<rect x="5" y="4" width="14" height="17" rx="2" fill="{fill}" fill-opacity="0.16"/>'
        '<path d="M9 4V3h6v1M9 10h6M9 14h6M9 18h4"/>'
    ),
    "sync": (
        '<path d="M4 9h14l-3-3M20 15H6l3 3"/>'
    ),
    "table": (
        '<rect x="3.5" y="5" width="17" height="14" rx="2" fill="{fill}" fill-opacity="0.16"/>'
        '<path d="M3.5 10h17M9.5 10v9M15 10v9"/>'
    ),
    "cube3d": (
        '<path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z" fill="{fill}" fill-opacity="0.16"/>'
        '<path d="m12 12 8-4.5M12 12v9M12 12 4 7.5"/>'
    ),
    "snap": (
        '<path d="M6 4v7a6 6 0 0 0 12 0V4h-3v7a3 3 0 0 1-6 0V4H6Z" fill="{fill}" fill-opacity="0.18"/>'
        '<path d="M6 8h3M15 8h3"/>'
    ),
    "guides": (
        '<path d="M7.8 15.15l2.4-1.8M13.8 10.65l2.4-1.8"/>'
        '<circle cx="4" cy="18" r="1.7" fill="{fill}" fill-opacity="0.24"/>'
        '<circle cx="20" cy="6" r="1.7" fill="{fill}" fill-opacity="0.24"/>'
    ),
    "check": (
        '<circle cx="12" cy="12" r="8.5" fill="{fill}" fill-opacity="0.16"/>'
        '<path d="m8.8 12.2 2.2 2.2 4.3-4.6"/>'
    ),
    "display": (
        '<path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6Z" fill="{fill}" fill-opacity="0.16"/>'
        '<circle cx="12" cy="12" r="2.6"/>'
    ),
    "paths": (
        '<path d="M4 18h5l4-12h7" fill="none"/>'
        '<circle cx="4" cy="18" r="2" fill="{fill}" fill-opacity="0.24"/>'
        '<circle cx="20" cy="6" r="2" fill="{fill}" fill-opacity="0.24"/>'
    ),
    "simulate": (
        '<path d="M3 12c2.5-6 5.5-6 8 0s5.5 6 10 0" fill="none"/>'
        '<circle cx="12" cy="12" r="3" fill="{fill}" fill-opacity="0.22"/>'
    ),
    "measure": (
        '<circle cx="12" cy="12" r="8.5" fill="{fill}" fill-opacity="0.16"/>'
        '<path d="M12 12 16 8M12 7v1.5M7 12h1.5M17 12h-1.5"/>'
    ),
    "note": (
        '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6Z" fill="{fill}" fill-opacity="0.16"/>'
        '<path d="M14 3v6h6M8 13h8M8 17h5"/>'
    ),
    "history": (
        '<circle cx="12" cy="12" r="8.5" fill="{fill}" fill-opacity="0.16"/>'
        '<path d="M12 7.5v4.8l3.2 1.8"/>'
    ),
    "components": (
        '<rect x="3.5" y="3.5" width="7" height="7" rx="1.5" fill="{fill}" fill-opacity="0.18"/>'
        '<rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/>'
        '<rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/>'
        '<rect x="13.5" y="13.5" width="7" height="7" rx="1.5" fill="{fill}" fill-opacity="0.18"/>'
    ),
    "details": (
        '<circle cx="12" cy="12" r="8.5" fill="{fill}" fill-opacity="0.16"/>'
        '<path d="M12 11v5M12 8h.01"/>'
    ),
    "search": (
        '<circle cx="11" cy="11" r="6.5" fill="{fill}" fill-opacity="0.14"/>'
        '<path d="m16 16 4.2 4.2"/>'
    ),
    "wrench": (
        '<path d="M14.7 6.3a4.5 4.5 0 0 0-5.8 5.8L4 17a1.8 1.8 0 0 0 2.5 2.5l4.9-4.9a4.5 4.5 0 0 0 5.8-5.8l-2.6 2.6-2.5-2.5 2.6-2.6Z" '
        'fill="{fill}" fill-opacity="0.16"/>'
    ),
}


class _ThemeNotifier(QObject):
    changed = Signal(str)


_notifier = _ThemeNotifier()
_current_theme = DEFAULT_THEME
_current_symbol_pack = DEFAULT_SYMBOL_PACK
_dynamic_enabled = False
_toolbar_labels = False
_ANIM_EPOCH = time.monotonic()


def theme_notifier():
    return _notifier


def _settings():
    return QSettings("CraftStudio", PRODUCT)


def current_theme_name():
    return _current_theme


def is_dynamic_enabled():
    return _dynamic_enabled


def saved_dynamic_enabled():
    val = _settings().value("ui/dynamic_effects", False)
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def set_dynamic_enabled(enabled, persist=True):
    global _dynamic_enabled
    flag = bool(enabled)
    _dynamic_enabled = flag
    if persist:
        _settings().setValue("ui/dynamic_effects", flag)
    _notifier.changed.emit(_current_theme)
    return flag


def dynamic_phase():
    return time.monotonic() - _ANIM_EPOCH


def show_toolbar_labels():
    return _toolbar_labels


def saved_toolbar_labels():
    val = _settings().value("ui/toolbar_labels", False)
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def set_toolbar_labels(enabled, persist=True):
    global _toolbar_labels
    flag = bool(enabled)
    _toolbar_labels = flag
    if persist:
        _settings().setValue("ui/toolbar_labels", flag)
    _notifier.changed.emit(_current_theme)
    return flag


def current_symbol_pack():
    return _current_symbol_pack


def saved_symbol_pack():
    stored = str(_settings().value("ui/symbol_pack", DEFAULT_SYMBOL_PACK) or DEFAULT_SYMBOL_PACK)
    valid = {key for key, _ in SYMBOL_PACKS}
    return stored if stored in valid else DEFAULT_SYMBOL_PACK


def set_symbol_pack(pack, persist=True):
    global _current_symbol_pack
    valid = {key for key, _ in SYMBOL_PACKS}
    chosen = pack if pack in valid else DEFAULT_SYMBOL_PACK
    if chosen == _current_symbol_pack and not persist:
        return chosen
    _current_symbol_pack = chosen
    if persist:
        _settings().setValue("ui/symbol_pack", chosen)
    _notifier.changed.emit(_current_theme)
    return chosen


def theme_tokens(name=None):
    return THEMES.get(name or _current_theme, THEMES[DEFAULT_THEME])


def saved_theme_name():
    stored = str(_settings().value("ui/theme", DEFAULT_THEME) or DEFAULT_THEME)
    return stored if stored in THEMES else DEFAULT_THEME


@lru_cache(maxsize=256)
def _render_icon(name, stroke, fill, size):
    body = ICON_PATHS.get(name, ICON_PATHS["details"]).format(fill=fill)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" '
        f'fill="none" stroke="{stroke}" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">'
        f"{body}</svg>"
    )
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2.0)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(painter, QRectF(0, 0, size, size))
    painter.end()
    return QIcon(pixmap)


def ui_icon(name, size=16, accent=False, highlight=False):
    tokens = theme_tokens()
    if highlight:
        stroke = fill = tokens["highlight"]
    elif accent:
        stroke = fill = tokens["accent_text"]
    else:
        stroke = tokens["icon_stroke"]
        fill = tokens["icon_fill"]
    return _render_icon(name, stroke, fill, size)


def recolor_optical_svg(raw_bytes):
    """Harmonize optical schematic SVGs cleanly to the active Westlake theme."""
    tokens = theme_tokens()
    text = raw_bytes.decode("utf-8", errors="ignore")
    if tokens["is_dark"]:
        for old in ("#244c77", "#1a1a1a", "#000000", 'stroke="black"'):
            target = f'stroke="{tokens["sym_stroke"]}"' if old == 'stroke="black"' else tokens["sym_stroke"]
            text = text.replace(old, target)
        text = text.replace("#d4edf7", tokens["sym_glass"]).replace("#dceaf7", tokens["sym_glass"])
        text = text.replace("#f4c430", tokens["highlight"])
    else:
        text = text.replace("#244c77", tokens["sym_stroke"]).replace("#1a1a1a", tokens["sym_stroke"])
        text = text.replace("#f4c430", "#f6be58")
    return text.encode("utf-8")


def _control_svg_urls(theme_name, tokens):
    """Write tiny theme-tinted SVG chevrons/checkmarks so Qt ComboBox/SpinBox/CheckBox never draw legacy 3D arrows."""
    folder = Path(tempfile.gettempdir()) / "craftstudio_ui_svgs" / theme_name
    folder.mkdir(parents=True, exist_ok=True)
    color = tokens["text_secondary"]
    disabled_color = tokens["disabled_text"]
    svgs = {
        "down": (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
            f'<path d="M2.6 4.4 6 7.8 9.4 4.4" fill="none" stroke="{color}" stroke-width="1.6" '
            f'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        ),
        "down_disabled": (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
            f'<path d="M2.6 4.4 6 7.8 9.4 4.4" fill="none" stroke="{disabled_color}" stroke-width="1.5" '
            f'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        ),
        "up": (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
            f'<path d="M2.6 7.6 6 4.2 9.4 7.6" fill="none" stroke="{color}" stroke-width="1.6" '
            f'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        ),
        "up_disabled": (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
            f'<path d="M2.6 7.6 6 4.2 9.4 7.6" fill="none" stroke="{disabled_color}" stroke-width="1.5" '
            f'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        ),
        "guides": (
        '<path d="M7.8 15.15l2.4-1.8M13.8 10.65l2.4-1.8"/>'
        '<circle cx="4" cy="18" r="1.7" fill="{fill}" fill-opacity="0.24"/>'
        '<circle cx="20" cy="6" r="1.7" fill="{fill}" fill-opacity="0.24"/>'
    ),
    "check": (
            '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
            '<path d="M2.4 6.2 4.9 8.7 9.6 3.5" fill="none" stroke="#ffffff" stroke-width="1.8" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        ),
    }
    urls = {}
    for key, content in svgs.items():
        path = folder / f"{key}.svg"
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            path.write_text(content, encoding="utf-8")
        urls[key] = path.as_posix()
    return urls


def build_stylesheet(tokens, theme_name=None):
    svg = _control_svg_urls(theme_name or _current_theme, tokens)
    return f"""
QWidget {{
    font-family: "Segoe UI", "Microsoft YaHei UI", sans-serif;
    font-size: 12px;
    color: {tokens['text_primary']};
}}
QMainWindow, QDialog {{
    background: {tokens['bg_app']};
}}
QMenuBar {{
    background: {tokens['bg_chrome']};
    border-bottom: 1px solid {tokens['border_subtle']};
    padding: 0px 6px;
    font-size: 12px;
}}
QMenuBar::item {{
    padding: 4px 8px;
    margin: 1px 1px;
    border-radius: 4px;
    background: transparent;
}}
QMenuBar::item:selected, QMenu::item:selected {{
    background: {tokens['accent_soft']};
    color: {tokens['accent_text']};
}}
QMenu {{
    background: {tokens['bg_card']};
    padding: 4px;
    border: 1px solid {tokens['border_default']};
    border-radius: 7px;
}}
QMenu::item {{
    padding: 5px 22px 5px 10px;
    border-radius: 5px;
}}
QMenu::separator {{
    height: 1px;
    background: {tokens['border_subtle']};
    margin: 4px 8px;
}}
QToolBar#workspaceToolbar {{
    background: {tokens['bg_chrome']};
    border: none;
    border-bottom: 1px solid {tokens['border_default']};
    spacing: 2px;
    padding: 1px 8px;
}}
QToolBar#workspaceToolbar::separator {{
    background: {tokens['border_default']};
    width: 1px;
    margin: 5px 5px;
}}
QToolBar#workspaceToolbar QLabel {{
    color: {tokens['text_muted']};
    font-size: 11px;
    font-weight: 600;
    padding: 0 4px;
}}
QToolBar#workspaceToolbar QLineEdit,
QToolBar#workspaceToolbar QComboBox {{
    min-height: 20px;
    max-height: 24px;
    padding: 1px 7px;
    font-size: 12px;
    border-radius: 5px;
}}
QToolBar#workspaceToolbar QComboBox {{
    padding-right: 22px;
}}
QToolBar#workspaceToolbar QToolButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 3px 6px;
    font-size: 12px;
    color: {tokens['text_primary']};
}}
QToolBar#workspaceToolbar QToolButton[popupMode="2"] {{
    padding-right: 18px;
}}
QToolBar#workspaceToolbar QToolButton:hover {{
    background: {tokens['bg_hover']};
    border-color: {tokens['border_subtle']};
}}
QToolBar#workspaceToolbar QToolButton:checked {{
    background: {tokens['accent_soft']};
    color: {tokens['accent_text']};
    border-color: {tokens['accent_soft_border']};
    font-weight: 600;
}}
QTabWidget::pane {{
    border: 0;
    border-top: 1px solid {tokens['border_default']};
    background: {tokens['bg_app']};
}}
QTabBar {{
    background: {tokens['bg_panel']};
}}
QTabBar::tab {{
    padding: 5px 13px;
    font-size: 12px;
    color: {tokens['text_secondary']};
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:hover {{
    color: {tokens['text_primary']};
}}
QTabBar::tab:selected {{
    background: {tokens['bg_chrome']};
    color: {tokens['accent_text']};
    border-bottom: 2px solid {tokens['highlight']};
    font-weight: 600;
}}
QFrame#sidebarCard {{
    background: {tokens['bg_card']};
    border: 1px solid {tokens['border_default']};
    border-radius: 10px;
}}
QFrame#sidebarCard QScrollArea,
QFrame#sidebarCard QScrollArea > QWidget > QWidget,
QFrame#sidebarCard QStackedWidget {{
    background: transparent;
}}
QFrame#sidebarCard QFrame[role="propertyGroup"] {{
    background: {tokens['bg_card_subtle']};
    border: 1px solid {tokens['border_subtle']};
    border-radius: 8px;
}}
QFrame#cardHeader {{
    background: transparent;
    border: none;
    border-bottom: 1px solid {tokens['border_subtle']};
}}
QLabel#cardTitle {{
    font-size: 12.5px;
    font-weight: 600;
    color: {tokens['text_primary']};
}}
QLabel#countBadge {{
    background: {tokens['bg_badge']};
    color: {tokens['text_secondary']};
    border-radius: 9px;
    padding: 1px 7px;
    font-size: 11px;
    font-weight: 600;
}}
QTreeWidget#symbolTree {{
    background: transparent;
    border: none;
    outline: none;
}}
QTreeWidget#symbolTree::item {{
    padding: 0px;
    margin: 0px;
    border: none;
    background: transparent;
}}
QTreeWidget#symbolTree::item:hover,
QTreeWidget#symbolTree::item:selected {{
    background: transparent;
}}
QLabel[role="heading"] {{
    font-size: 14px;
    font-weight: 600;
    color: {tokens['text_primary']};
    padding: 1px 0;
}}
QLabel[role="secondary"] {{
    color: {tokens['text_secondary']};
}}
QLabel[role="error"] {{
    color: {tokens['danger']};
    font-weight: 500;
}}
QFrame[role="propertyGroup"] {{
    background: {tokens['bg_card_subtle']};
    border: 1px solid {tokens['border_subtle']};
    border-radius: 8px;
}}
QLabel[role="propertyTitle"] {{
    font-weight: 600;
    color: {tokens['text_primary']};
}}
QTableWidget, QTableView {{
    background: {tokens['bg_card']};
    alternate-background-color: {tokens['bg_table_stripe']};
    border: 1px solid {tokens['border_default']};
    border-radius: 7px;
    gridline-color: {tokens['border_subtle']};
    selection-background-color: {tokens['accent_soft']};
    selection-color: {tokens['accent_text']};
}}
QTableWidget::item {{
    padding: 3px 6px;
}}
QTreeWidget, QListWidget {{
    background: {tokens['bg_card']};
    border: 1px solid {tokens['border_default']};
    border-radius: 7px;
    outline: none;
}}
QTreeWidget::item, QListWidget::item {{
    padding: 4px 6px;
    border-radius: 5px;
}}
QTreeWidget::item:hover, QListWidget::item:hover {{
    background: {tokens['bg_hover']};
}}
QTreeWidget::item:selected, QListWidget::item:selected {{
    background: {tokens['accent_soft']};
    color: {tokens['accent_text']};
}}
QHeaderView::section {{
    background: {tokens['bg_table_header']};
    color: {tokens['text_secondary']};
    font-weight: 600;
    padding: 7px;
    border: none;
    border-bottom: 1px solid {tokens['border_default']};
}}
QGraphicsView {{
    background: {tokens['bg_canvas']};
    border: 1px solid {tokens['border_default']};
    border-radius: 10px;
}}
QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox, QPlainTextEdit, QTextEdit {{
    background: {tokens['bg_input']};
    color: {tokens['text_primary']};
    border: 1px solid {tokens['border_default']};
    border-radius: 7px;
    padding: 4px 8px;
    min-height: 20px;
}}
QComboBox {{
    padding-right: 24px;
}}
QComboBox:hover {{
    border-color: {tokens['border_strong']};
}}
QComboBox:on {{
    border-color: {tokens['accent']};
}}
QComboBox QLineEdit {{
    background: transparent;
    border: none;
    padding: 0px;
    margin: 0px;
    min-height: 0px;
}}
QDoubleSpinBox, QSpinBox {{
    padding-right: 20px;
}}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{
    border-color: {tokens['accent']};
}}
QLineEdit:disabled, QComboBox:disabled, QDoubleSpinBox:disabled, QSpinBox:disabled, QPlainTextEdit:disabled, QTextEdit:disabled {{
    background: {tokens['disabled_bg']};
    color: {tokens['disabled_text']};
    border-color: {tokens['border_subtle']};
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 22px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: url("{svg['down']}");
    width: 11px;
    height: 11px;
}}
QComboBox::down-arrow:disabled {{
    image: url("{svg['down_disabled']}");
}}
QDoubleSpinBox::up-button, QSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 18px;
    border: none;
    background: transparent;
    border-top-right-radius: 6px;
}}
QDoubleSpinBox::down-button, QSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 18px;
    border: none;
    background: transparent;
    border-bottom-right-radius: 6px;
}}
QDoubleSpinBox::up-button:hover, QSpinBox::up-button:hover,
QDoubleSpinBox::down-button:hover, QSpinBox::down-button:hover {{
    background: {tokens['bg_hover']};
}}
QDoubleSpinBox::up-arrow, QSpinBox::up-arrow {{
    image: url("{svg['up']}");
    width: 9px;
    height: 9px;
}}
QDoubleSpinBox::up-arrow:disabled, QSpinBox::up-arrow:disabled {{
    image: url("{svg['up_disabled']}");
}}
QDoubleSpinBox::down-arrow, QSpinBox::down-arrow {{
    image: url("{svg['down']}");
    width: 9px;
    height: 9px;
}}
QDoubleSpinBox::down-arrow:disabled, QSpinBox::down-arrow:disabled {{
    image: url("{svg['down_disabled']}");
}}
QToolButton[popupMode="2"] {{
    padding-right: 18px;
}}
QToolButton::menu-indicator {{
    image: url("{svg['down']}");
    width: 10px;
    height: 10px;
    subcontrol-origin: padding;
    subcontrol-position: center right;
    padding-right: 4px;
}}
QToolButton::menu-indicator:disabled {{
    image: url("{svg['down_disabled']}");
}}
QCheckBox {{
    spacing: 6px;
}}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid {tokens['border_strong']};
    background: {tokens['bg_input']};
}}
QCheckBox::indicator:hover {{
    border-color: {tokens['accent']};
}}
QCheckBox::indicator:checked {{
    background: {tokens['accent']};
    border-color: {tokens['accent']};
    image: url("{svg['check']}");
}}
QComboBox QAbstractItemView {{
    background: {tokens['bg_card']};
    color: {tokens['text_primary']};
    border: 1px solid {tokens['border_default']};
    border-radius: 8px;
    padding: 0px;
    selection-background-color: {tokens['accent_soft']};
    selection-color: {tokens['accent_text']};
    outline: 0px;
}}
QComboBox QAbstractItemView::item {{
    min-height: 24px;
    padding: 4px 10px;
    margin: 2px 3px;
    border-radius: 5px;
    border: none;
    background: transparent;
    color: {tokens['text_primary']};
}}
QComboBox QAbstractItemView::item:hover,
QComboBox QAbstractItemView::item:selected {{
    background: {tokens['accent_soft']};
    color: {tokens['accent_text']};
}}
QPushButton, QToolButton {{
    background: {tokens['bg_card']};
    color: {tokens['text_primary']};
    border: 1px solid {tokens['border_default']};
    border-radius: 7px;
    padding: 5px 10px;
}}
QPushButton:hover, QToolButton:hover {{
    background: {tokens['bg_hover']};
    border-color: {tokens['border_strong']};
}}
QPushButton:focus, QToolButton:focus {{
    border-color: {tokens['accent']};
}}
QToolButton:checked {{
    background: {tokens['accent_soft']};
    color: {tokens['accent_text']};
    border-color: {tokens['accent_soft_border']};
}}
QToolButton[role="propertyDisclosure"] {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 4px 4px;
    font-weight: 600;
    color: {tokens['text_primary']};
}}
QToolButton[role="propertyDisclosure"]:hover {{
    background: {tokens['bg_hover']};
}}
QFrame[role="propertyGroup"] QLineEdit,
QFrame[role="propertyGroup"] QPushButton {{
    padding: 4px 8px;
}}
QFrame[role="propertyGroup"] QComboBox {{
    padding: 4px 24px 4px 8px;
}}
QFrame[role="propertyGroup"] QDoubleSpinBox {{
    padding: 4px 20px 4px 8px;
}}
QPushButton#primary,
QFrame#sidebarCard QPushButton#primary {{
    color: {tokens['text_on_accent']};
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {tokens['accent']}, stop:1 {tokens['accent_end']});
    border: 1px solid {tokens['accent']};
    border-radius: 7px;
    font-weight: 600;
    padding: 7px 12px;
}}
QPushButton#primary:hover,
QFrame#sidebarCard QPushButton#primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {tokens['accent_hover']}, stop:1 {tokens['accent_end']});
}}
QPushButton#primary:pressed,
QFrame#sidebarCard QPushButton#primary:pressed {{
    background: {tokens['accent_active']};
}}
QPushButton:disabled, QPushButton#primary:disabled,
QFrame#sidebarCard QPushButton:disabled, QFrame#sidebarCard QPushButton#primary:disabled,
QToolButton:disabled {{
    color: {tokens['disabled_text']};
    background: {tokens['disabled_bg']};
    border-color: {tokens['border_subtle']};
}}
QStatusBar {{
    background: {tokens['bg_chrome']};
    border-top: 1px solid {tokens['border_subtle']};
    color: {tokens['text_secondary']};
}}
QSplitter::handle {{
    background: transparent;
    width: 10px;
    height: 10px;
}}
QSplitter::handle:hover {{
    background: {tokens['accent_soft']};
    border-radius: 3px;
}}
QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 2px 0px;
}}
QScrollBar::handle:vertical {{
    background: {tokens['border_strong']};
    border-radius: 3px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: {tokens['text_muted']};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
    height: 0px;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 6px;
    margin: 0px 2px;
}}
QScrollBar::handle:horizontal {{
    background: {tokens['border_strong']};
    border-radius: 3px;
    min-width: 28px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {tokens['text_muted']};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
    width: 0px;
}}
QToolTip {{
    background: {tokens['bg_card']};
    color: {tokens['text_primary']};
    border: 1px solid {tokens['border_default']};
    border-radius: 5px;
    padding: 4px 7px;
}}
QFrame#themeSwitcher {{
    background: {tokens['bg_app']};
    border: 1px solid {tokens['border_default']};
    border-radius: 6px;
}}
QFrame#themeSwitcher QToolButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 0px;
    margin: 0px;
    min-width: 22px;
    max-width: 22px;
    min-height: 18px;
    max-height: 18px;
}}
QFrame#themeSwitcher QToolButton:hover {{
    background: {tokens['bg_hover']};
}}
QFrame#themeSwitcher QToolButton:checked {{
    background: {tokens['bg_card']};
    border-color: {tokens['highlight']};
}}
"""


class _FastToolTipStyle(QProxyStyle):
    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.StyleHint.SH_ToolTip_WakeUpDelay:
            return 180
        if hint == QStyle.StyleHint.SH_ComboBox_Popup:
            return 0
        return super().styleHint(hint, option, widget, returnData)

    def polish(self, obj):
        super().polish(obj)
        if isinstance(obj, QWidget) and obj.metaObject().className() == "QComboBoxPrivateContainer":
            obj.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            if not obj.isVisible():
                obj.setWindowFlags(
                    obj.windowFlags()
                    | Qt.WindowType.FramelessWindowHint
                    | Qt.WindowType.NoDropShadowWindowHint
                )
            if obj.layout() is not None:
                obj.layout().setContentsMargins(0, 0, 0, 0)
        elif isinstance(obj, QComboBox):
            view = obj.view()
            if view is not None:
                view.setFrameShape(QFrame.Shape.NoFrame)
                view.setAutoFillBackground(False)
                if view.viewport() is not None:
                    view.viewport().setAutoFillBackground(False)


def apply_appearance(app=None, theme_name=None, persist=False):
    global _current_theme, _current_symbol_pack, _dynamic_enabled, _toolbar_labels
    app = app or QApplication.instance()
    chosen = theme_name if theme_name in THEMES else saved_theme_name()
    _current_theme = chosen
    _current_symbol_pack = saved_symbol_pack()
    _dynamic_enabled = saved_dynamic_enabled()
    _toolbar_labels = saved_toolbar_labels()
    if persist:
        _settings().setValue("ui/theme", chosen)
    tokens = THEMES[chosen]
    if app is not None:
        stylesheet = build_stylesheet(tokens, chosen)
        # Replacing a live application stylesheet recursively repolishes nested widgets
        # many times. Detach it first to expose the original proxy style.
        if app.styleSheet() and app.styleSheet() != stylesheet:
            app.setStyleSheet("")
        if not app.styleSheet() and not isinstance(app.style(), _FastToolTipStyle):
            app.setStyle(_FastToolTipStyle("Fusion"))
        palette = QPalette()
        roles = {
            "Window": tokens["bg_app"],
            "WindowText": tokens["text_primary"],
            "Base": tokens["bg_card"],
            "AlternateBase": tokens["bg_table_stripe"],
            "Text": tokens["text_primary"],
            "Button": tokens["bg_card"],
            "ButtonText": tokens["text_primary"],
            "Highlight": tokens["accent_soft"],
            "HighlightedText": tokens["accent_text"],
            "ToolTipBase": tokens["bg_card"],
            "ToolTipText": tokens["text_primary"],
            "PlaceholderText": tokens["text_muted"],
        }
        for role, color in roles.items():
            palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
        app.setPalette(palette)
        if app.styleSheet() != stylesheet:
            app.setStyleSheet(stylesheet)
    _notifier.changed.emit(chosen)
    return chosen


def cycle_appearance(persist=True):
    idx = THEME_ORDER.index(_current_theme) if _current_theme in THEME_ORDER else 0
    return apply_appearance(theme_name=THEME_ORDER[(idx + 1) % len(THEME_ORDER)], persist=persist)


class _HoverTipController(QObject):
    """Reliable hover tooltip popup for toolbar & corner-switcher widgets (enabled or disabled)."""

    def __init__(self, container):
        super().__init__(container)
        self.container = container
        self.current = None
        self._watched = set()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._show_current)
        container.setMouseTracking(True)
        container.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        container.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
        container.installEventFilter(self)

    def watch_children(self):
        for child in self.container.findChildren(QToolButton):
            if child not in self._watched:
                child.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
                child.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
                child.installEventFilter(self)
                self._watched.add(child)

    def _target_at(self, pos):
        w = self.container.childAt(pos)
        while w is not None and w is not self.container:
            if w.toolTip():
                return w
            w = w.parentWidget()
        return None

    def _activate(self, target):
        if target is self.current:
            return
        self.timer.stop()
        self.current = target
        if target is None or not (target.toolTip() or "").strip():
            QToolTip.hideText()
        elif QToolTip.isVisible():
            self._show_current()
        else:
            self.timer.start(140)

    def _show_current(self):
        w = self.current
        if w is None or not w.isVisible():
            return
        tip = (w.toolTip() or "").strip()
        if not tip:
            return
        anchor = w.mapToGlobal(QPoint(max(0, w.width() // 2 - 12), w.height() + 4))
        QToolTip.showText(anchor, tip, w)

    def eventFilter(self, obj, event):
        etype = event.type()
        if obj is self.container:
            if etype in (QEvent.Type.HoverMove, QEvent.Type.MouseMove):
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                self._activate(self._target_at(pos))
            elif etype in (QEvent.Type.HoverLeave, QEvent.Type.Leave, QEvent.Type.MouseButtonPress, QEvent.Type.Hide):
                self._activate(None)
        else:
            if etype in (QEvent.Type.Enter, QEvent.Type.HoverEnter):
                self._activate(obj)
            elif etype in (QEvent.Type.Leave, QEvent.Type.HoverLeave, QEvent.Type.MouseButtonPress, QEvent.Type.Hide):
                if self.current is obj:
                    self._activate(None)
        return False


def install_hover_tooltips(container):
    ctrl = getattr(container, "_hover_tip_controller", None)
    if ctrl is None:
        ctrl = _HoverTipController(container)
        container._hover_tip_controller = ctrl
    ctrl.watch_children()
    return ctrl


class ThemeSwitcher(QFrame):
    """Compact 3-icon theme switcher (Aurora Light / Darkroom / Titanium)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("themeSwitcher")
        self.setFixedSize(76, 22)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 1, 2, 1)
        layout.setSpacing(2)
        self.buttons = {}
        for key in THEME_ORDER:
            label, icon_name = THEME_META[key]
            btn = QToolButton(self)
            btn.setCheckable(True)
            btn.setAutoExclusive(True)
            btn.setFixedSize(22, 18)
            btn.setIconSize(QSize(12, 12))
            btn.setToolTip(ui_text(label))
            btn.setAccessibleName(ui_text(label))
            btn.clicked.connect(lambda checked, name=key: checked and apply_appearance(theme_name=name, persist=True))
            layout.addWidget(btn)
            self.buttons[key] = (btn, icon_name, label)
        theme_notifier().changed.connect(self.refresh)
        self.refresh(current_theme_name())
        install_hover_tooltips(self)

    def refresh(self, active=None):
        active = active or current_theme_name()
        for key, (btn, icon_name, label) in self.buttons.items():
            selected = key == active
            btn.setChecked(selected)
            btn.setToolTip(ui_text(label))
            btn.setIcon(ui_icon(icon_name, 12, highlight=selected))
