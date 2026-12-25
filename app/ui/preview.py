from PySide6.QtCore import QFileInfo, Qt
from PySide6.QtGui import QImageReader, QPixmap, QPixmapCache
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout

from app.language import tr
from .widgets import button, muted


def read_pixmap(path):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    return QPixmap.fromImage(reader.read())


def thumbnail(path, width, height):
    info = QFileInfo(str(path))
    key = f"xtudio:{path}:{info.lastModified().toMSecsSinceEpoch()}:{info.size()}:{width}x{height}"
    pixmap = QPixmap()
    if not QPixmapCache.find(key, pixmap):
        pixmap = read_pixmap(path)
        if not pixmap.isNull():
            pixmap = pixmap.scaled(width * 2, height * 2, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            pixmap.setDevicePixelRatio(2)
        QPixmapCache.insert(key, pixmap)
    return pixmap


def show_image(parent, path, title):
    dialog, source = QDialog(parent), read_pixmap(path)
    dialog.setWindowTitle(title)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(14, 14, 14, 12)
    layout.setSpacing(10)
    picture = QLabel()
    picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
    picture.setAccessibleName(title)
    if source.isNull():
        picture.setText(tr("Görsel açılamadı."))
    else:
        window = parent.window().size()
        limit = source.size().scaled(max(240, window.width() * 3 // 4), max(160, window.height() * 3 // 4 - 60), Qt.AspectRatioMode.KeepAspectRatio)
        fits = source.width() <= limit.width() and source.height() <= limit.height()
        picture.setPixmap(source if fits else source.scaled(limit, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
    layout.addWidget(picture, 1)
    row = QHBoxLayout()
    row.addWidget(muted("" if source.isNull() else tr("{} × {} piksel", source.width(), source.height())), 1)
    close = button(tr("Kapat"), dialog.accept)
    close.setDefault(True)
    row.addWidget(close)
    layout.addLayout(row)
    dialog.exec()
