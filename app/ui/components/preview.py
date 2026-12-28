from PySide6.QtCore import QFileInfo, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImageReader, QPainter, QPainterPath, QPen, QPixmap, QPixmapCache
from PySide6.QtWidgets import QLabel

from app.language import tr
from app.ui.components.placement import explain_with
from app.ui.components.theme import RADIUS, colors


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
            from app.ui.components.picture_view import show_image
            show_image(self, self.path, tr("Görsel önizleme"))


class PictureStage(ImagePreview):
    HEIGHT, ROOM, LARGEST = 118, 12, 3

    def __init__(self):
        super().__init__()
        self.image = QPixmap()
        self.setFixedHeight(self.HEIGHT)
        self.setMinimumWidth(120)

    def show_path(self, path):
        self.path = path or ""
        self.image = read_pixmap(path) if path else QPixmap()
        self.setVisible(not self.image.isNull())
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(QPen(QColor(colors()["line"]), 1))
        painter.setBrush(QColor(colors()["input"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), RADIUS, RADIUS)
        if self.image.isNull():
            return
        room = self.rect().adjusted(self.ROOM, self.ROOM, -self.ROOM, -self.ROOM)
        factor = min(self.LARGEST, room.width() / self.image.width(), room.height() / self.image.height())
        box = QRectF(0, 0, self.image.width() * factor, self.image.height() * factor)
        box.moveCenter(QRectF(room).center())
        painter.drawPixmap(box, self.image, QRectF(self.image.rect()))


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


def paint_plus(painter, point, arm=5):
    shade = QColor(colors()["chrome"])
    shade.setAlpha(170)
    for color, width in ((shade, 4), (QColor(colors()["next"]), 1.8)):
        painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(point.x() - arm, point.y()), QPointF(point.x() + arm, point.y()))
        painter.drawLine(QPointF(point.x(), point.y() - arm), QPointF(point.x(), point.y() + arm))
