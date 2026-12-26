from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPen

from app.language import tr
from app.ui.components.screen_overlay import Overlay, choose_on_screen
from app.ui.components.theme import colors

RADIUS, ZOOM = 7, 11


class ColorOverlay(Overlay):
    def __init__(self, screen):
        super().__init__(screen, tr("Renk seçilecek ekran"))

    def color_at(self, point):
        return self.image.pixelColor(self.pixel(point)).name().upper()

    def caption(self, point):
        return self.color_at(point)

    def paint_over(self, painter):
        if self.point is None:
            return
        palette, side = colors(), (2 * RADIUS + 1) * ZOOM
        x = self.point.x() + 24 if self.point.x() + 40 + side < self.width() else self.point.x() - 24 - side
        y = self.point.y() + 24 if self.point.y() + 80 + side < self.height() else self.point.y() - 60 - side
        lens, center = QRect(x, y, side, side), self.pixel(self.point)
        name, text = self.color_at(self.point), self.caption(self.point)
        painter.setPen(QColor(palette["line"]))
        painter.setBrush(QColor(palette["panel"]))
        painter.drawRoundedRect(lens.adjusted(-6, -6, 6, 40), 9, 9)
        painter.drawImage(lens, self.image, QRect(center.x() - RADIUS, center.y() - RADIUS, 2 * RADIUS + 1, 2 * RADIUS + 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(palette["focus"]), 2))
        painter.drawRect(x + RADIUS * ZOOM, y + RADIUS * ZOOM, ZOOM, ZOOM)
        painter.setPen(QColor(palette["muted"]))
        painter.setBrush(QColor(name))
        painter.drawRoundedRect(x, lens.bottom() + 9, 24, 24, 5, 5)
        painter.setPen(QColor(palette["text"]))
        painter.drawText(QRect(x + 34, lens.bottom() + 9, side - 34, 24), Qt.AlignmentFlag.AlignVCenter, text)

    def mousePressEvent(self, event):
        self.picked.emit(self.color_at(event.position().toPoint()) if event.button() == Qt.MouseButton.LeftButton else None)


class PointOverlay(ColorOverlay):
    def __init__(self, screen):
        super().__init__(screen)
        self.origin = screen.geometry().topLeft()

    def place_at(self, point):
        spot = self.pixel(point)
        return self.origin.x() + spot.x(), self.origin.y() + spot.y()

    def caption(self, point):
        return "{}, {}".format(*self.place_at(point))

    def mousePressEvent(self, event):
        self.picked.emit(self.place_at(event.position().toPoint()) if event.button() == Qt.MouseButton.LeftButton else None)


def pick_screen_point(window):
    return choose_on_screen(window, PointOverlay)


def pick_screen_color(window):
    return choose_on_screen(window, ColorOverlay)
