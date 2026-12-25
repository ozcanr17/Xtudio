from PySide6.QtCore import QFileInfo, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImageReader, QPainter, QPainterPath, QPixmap, QPixmapCache
from PySide6.QtWidgets import QHBoxLayout, QLabel

from app.language import tr
from app.ui.components.placement import explain_with
from app.ui.components.theme import colors
from app.ui.components.widgets import button, muted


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
            size = pixmap.size()
            if size.width() > width * 2 or size.height() > height * 2:
                size.scale(width * 2, height * 2, Qt.AspectRatioMode.KeepAspectRatio)
            elif size.width() * 2 <= width * 2 and size.height() * 2 <= height * 2:
                size *= 2
            pixmap = pixmap.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            pixmap.setDevicePixelRatio(2)
        QPixmapCache.insert(key, pixmap)
    return pixmap


class ImagePreview(QLabel):
    def __init__(self, width=300, height=130):
        super().__init__()
        self.limit, self.path = (width, height), ""
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        explain_with(self, tr("Büyütmek için tıkla"))
        self.setAccessibleName(tr("Görsel önizleme"))
        self.hide()

    def show_path(self, path):
        self.path = path or ""
        image = thumbnail(path, *self.limit) if path else QPixmap()
        self.setVisible(not image.isNull())
        self.setPixmap(framed(image) if not image.isNull() else image)

    def mousePressEvent(self, event):
        if self.path:
            show_image(self, self.path, tr("Görsel önizleme"))


def framed(image, radius=3):
    size = image.deviceIndependentSize()
    ratio = image.devicePixelRatio()
    result = QPixmap(image.size())
    result.setDevicePixelRatio(ratio)
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    outline, path = QRectF(.5, .5, size.width() - 1, size.height() - 1), QPainterPath()
    path.addRoundedRect(outline, radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap(QPointF(0, 0), image)
    painter.setClipping(False)
    painter.setPen(QColor(colors()["line"]))
    painter.drawPath(path)
    painter.end()
    return result


def show_image(parent, path, title):
    from app.ui.components.sheet import Sheet
    source = read_pixmap(path)
    window = parent.window().size()
    dialog = Sheet(parent, title, min(source.width() + 40, window.width() * 3 // 4 + 40))
    layout = dialog.body
    picture = QLabel()
    picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
    picture.setAccessibleName(title)
    if source.isNull():
        picture.setText(tr("Görsel açılamadı."))
    else:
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
