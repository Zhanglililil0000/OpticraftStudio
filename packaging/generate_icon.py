"""Render Windows ICO and native macOS ICNS icons from the two application SVGs."""

from pathlib import Path
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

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
    for name, asset in (("OpticraftStudio", "studio"), ("OpticraftDLCEditor", "editor")):
        renderer = QSvgRenderer(str(root / "assets" / "brand" / (asset + ".svg")))
        if not renderer.isValid():
            raise ValueError(asset)
        out_path = root / "build" / (name + ".ico")
        write_ico(out_path, [(size, render_png(renderer, size)) for size in SIZES])
        if sys.platform == "darwin":
            import subprocess
            iconset = out_path.with_suffix(".iconset")
            iconset.mkdir(exist_ok=True)
            for size in (16, 32, 128, 256, 512):
                for scale, suffix in ((1, ""), (2, "@2x")):
                    (iconset / f"icon_{size}x{size}{suffix}.png").write_bytes(render_png(renderer, size * scale))
            subprocess.run(["iconutil", "-c", "icns", str(iconset)], check=True)
        print(f"Generated {out_path}")
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
