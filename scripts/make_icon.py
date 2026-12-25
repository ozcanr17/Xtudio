import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def tile(size):
    from PySide6.QtCore import QBuffer, QByteArray, QRectF, Qt
    from PySide6.QtGui import QColor, QImage, QPainter

    from app.ui.theme import PALETTES, icon_pixmap

    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(PALETTES["Dark"]["bg"]))
    painter.drawRoundedRect(QRectF(0, 0, size, size), size * .18, size * .18)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    edge = size * (.06 if size < 32 else .12)
    mark = icon_pixmap("logo", PALETTES["Dark"]["logo"], size, 2.4 if size < 32 else 2)
    painter.drawPixmap(QRectF(edge, edge, size - 2 * edge, size - 2 * edge), mark, QRectF(mark.rect()))
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def main():
    from app.bootstrap import prepare
    prepare()
    from PySide6.QtGui import QGuiApplication

    application = QGuiApplication([])
    images = [tile(size) for size in SIZES]
    offset = 6 + 16 * len(images)
    table = struct.pack("<HHH", 0, 1, len(images))
    for size, data in zip(SIZES, images):
        table += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    (ROOT / "app/assets/icons/xtudio.ico").write_bytes(table + b"".join(images))
    del application


if __name__ == "__main__":
    main()
