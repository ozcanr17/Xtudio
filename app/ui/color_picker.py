import os

from PySide6.QtCore import QEventLoop, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from app.language import tr
from .theme import colors

RADIUS, ZOOM = 7, 11


class ColorOverlay(QWidget):
    picked = Signal(object)

    def __init__(self, screen):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAccessibleName(tr("Renk seçilecek ekran"))
        self.setGeometry(screen.geometry())
        self.pixmap = screen.grabWindow(0)
        self.image = self.pixmap.toImage()
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.point = None

    def pixel(self, point):
        ratio = self.image.width() / max(1, self.width())
        return QPoint(min(self.image.width() - 1, max(0, int(point.x() * ratio))),
                      min(self.image.height() - 1, max(0, int(point.y() * ratio))))

    def color_at(self, point):
        return self.image.pixelColor(self.pixel(point)).name().upper()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawPixmap(self.rect(), self.pixmap)
        if self.point is not None:
            self.paint_lens(painter)
        painter.end()

    def paint_lens(self, painter):
        palette, side = colors(), (2 * RADIUS + 1) * ZOOM
        x = self.point.x() + 24 if self.point.x() + 40 + side < self.width() else self.point.x() - 24 - side
        y = self.point.y() + 24 if self.point.y() + 80 + side < self.height() else self.point.y() - 60 - side
        lens, center = QRect(x, y, side, side), self.pixel(self.point)
        name = self.color_at(self.point)
        box = lens.adjusted(-6, -6, 6, 40)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(palette["line"]))
        painter.setBrush(QColor(palette["panel"]))
        painter.drawRoundedRect(box, 9, 9)
        painter.drawImage(lens, self.image, QRect(center.x() - RADIUS, center.y() - RADIUS, 2 * RADIUS + 1, 2 * RADIUS + 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(palette["focus"]), 2))
        painter.drawRect(x + RADIUS * ZOOM, y + RADIUS * ZOOM, ZOOM, ZOOM)
        painter.setPen(QColor(palette["muted"]))
        painter.setBrush(QColor(name))
        painter.drawRoundedRect(x, lens.bottom() + 9, 24, 24, 6, 6)
        painter.setPen(QColor(palette["text"]))
        painter.drawText(QRect(x + 34, lens.bottom() + 9, side - 34, 24), Qt.AlignmentFlag.AlignVCenter, name)

    def mouseMoveEvent(self, event):
        self.point = event.position().toPoint()
        self.update()

    def leaveEvent(self, event):
        self.point = None
        self.update()

    def mousePressEvent(self, event):
        self.picked.emit(self.color_at(event.position().toPoint()) if event.button() == Qt.MouseButton.LeftButton else None)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.picked.emit(None)


def target_screens():
    screens = QGuiApplication.screens()
    if os.environ.get("RPA_STUDIO_TEST_RIGHT_MONITOR") == "1":
        return [max(screens, key=lambda screen: screen.geometry().x())]
    return screens


def pick_screen_color(window):
    maximized = window.isMaximized()
    window.showMinimized()
    loop, chosen = QEventLoop(), []
    QTimer.singleShot(350, loop.quit)
    loop.exec()
    overlays = []

    def finish(color):
        chosen.append(color)
        loop.quit()

    try:
        overlays = [ColorOverlay(screen) for screen in target_screens()]
        for overlay in overlays:
            overlay.picked.connect(finish)
            overlay.show()
        overlays[-1].activateWindow()
        overlays[-1].setFocus()
        loop.exec()
    finally:
        for overlay in overlays:
            overlay.close()
        window.showMaximized() if maximized else window.showNormal()
        window.raise_()
        window.activateWindow()
    return chosen[0] if chosen else None
