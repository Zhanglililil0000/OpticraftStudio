"""Generate a multi-resolution Windows .ico file for OpticraftStudio using PySide6 (zero extra deps)."""

from pathlib import Path
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#004990"/>
      <stop offset="100%" stop-color="#0f6bc4"/>
    </linearGradient>
    <linearGradient id="beam" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#F18D00" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#FFA21F"/>
    </linearGradient>
  </defs>
  <rect x="12" y="12" width="232" height="232" rx="54" fill="url(#bg)"/>
  <line x1="36" y1="154" x2="108" y2="132" stroke="url(#beam)" stroke-width="11" stroke-linecap="round"/>
  <line x1="150" y1="120" x2="218" y2="106" stroke="#70C5FF" stroke-width="10" stroke-linecap="round"/>
  <line x1="150" y1="128" x2="218" y2="148" stroke="#FFA21F" stroke-width="10" stroke-linecap="round"/>
  <polygon points="128,62 184,182 72,182" fill="#ffffff" fill-opacity="0.22" stroke="#ffffff" stroke-width="12" stroke-linejoin="round"/>
  <line x1="108" y1="132" x2="150" y2="124" stroke="#ffffff" stroke-width="7" stroke-linecap="round" stroke-opacity="0.9"/>
  <circle cx="128" cy="128" r="10" fill="#F18D00"/>
</svg>"""

SIZES = (16, 24, 32, 48, 64, 128, 256)


def render_png(renderer: QSvgRenderer, size: int) -> bytes:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buf, "PNG")
    return bytes(buf.data())


def write_ico(output: Path, png_entries: list[tuple[int, bytes]]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    header = struct.pack("<HHH", 0, 1, len(png_entries))
    offset = 6 + 16 * len(png_entries)
    dir_entries = []
    payloads = []
    for size, data in png_entries:
        dim = 0 if size >= 256 else size
        dir_entries.append(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset))
        payloads.append(data)
        offset += len(data)
    output.write_bytes(header + b"".join(dir_entries) + b"".join(payloads))


def main() -> int:
    app = QApplication.instance() or QApplication([])
    root = Path(__file__).resolve().parents[1]
    out_path = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "build" / "OpticraftStudio.ico"
    renderer = QSvgRenderer(QByteArray(ICON_SVG.encode("utf-8")))
    entries = [(size, render_png(renderer, size)) for size in SIZES]
    write_ico(out_path, entries)
    print(f"Generated {out_path} ({out_path.stat().st_size} bytes)")
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
