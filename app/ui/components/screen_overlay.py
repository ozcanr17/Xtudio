import ctypes
import os
import sys

from PySide6.QtCore import QEventLoop, QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget

from app.language import tr
from app.ui.components.theme import colors

HIDDEN, SHOWN, SETTLE, SMALLEST = 0x11, 0, 90, 5


def exclude_from_capture(active):
    if sys.platform != "win32":
        return False
    windows = [widget for widget in QApplication.topLevelWidgets() if widget.isVisible()]
    done = [ctypes.windll.user32.SetWindowDisplayAffinity(ctypes.c_void_p(int(widget.winId())), HIDDEN if active else SHOWN)
            for widget in windows]
    return all(done)


def target_screens():
    screens = QGuiApplication.screens()
    if os.environ.get("RPA_STUDIO_TEST_RIGHT_MONITOR") == "1":
        return [max(screens, key=lambda screen: screen.geometry().x())]
    return screens


class Overlay(QWidget):
    picked = Signal(object)

    def __init__(self, screen, title):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAccessibleName(title)
        self.setGeometry(screen.geometry())
        self.pixmap = screen.grabWindow(0)
        self.image = self.pixmap.toImage()
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.point = None

    def ratio(self):
        return self.image.width() / max(1, self.width())

    def pixel(self, point):
        ratio = self.ratio()
        return QPoint(min(self.image.width() - 1, max(0, int(point.x() * ratio))),
                      min(self.image.height() - 1, max(0, int(point.y() * ratio))))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawPixmap(self.rect(), self.pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.paint_over(painter)
        painter.end()

    def mouseMoveEvent(self, event):
        self.point = event.position().toPoint()
        self.update()

    def leaveEvent(self, event):
        self.point = None
        self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.picked.emit(None)


class AreaOverlay(Overlay):
    def __init__(self, screen, hint):
        super().__init__(screen, tr("Alan seçilecek ekran"))
        self.hint, self.start = hint, None
        self.origin = screen.geometry().topLeft()

    def selection(self):
        if self.start is None or self.point is None:
            return QRect()
        return QRect(self.start, self.point).normalized().intersected(self.rect())

    def pill(self, painter, text, center, top):
        metrics = painter.fontMetrics()
        box = QRectF(0, 0, metrics.horizontalAdvance(text) + 28, metrics.height() + 14)
        box.moveCenter(center)
        box.moveTop(top)
        palette = colors()
        painter.setPen(QPen(QColor(palette["line"]), 1))
        painter.setBrush(QColor(palette["panel"]))
        painter.drawRoundedRect(box, 8, 8)
        painter.setPen(QColor(palette["text"]))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def paint_over(self, painter):
        chosen, shade = self.selection(), QPainterPath()
        shade.addRect(QRectF(self.rect()))
        if not chosen.isEmpty():
            shade.addRect(QRectF(chosen))
        painter.fillPath(shade, QColor(8, 11, 18, 105))
        focus = QColor(colors()["focus"])
        if chosen.isEmpty():
            if self.point:
                painter.setPen(QPen(QColor(focus.red(), focus.green(), focus.blue(), 130), 1))
                painter.drawLine(0, self.point.y(), self.width(), self.point.y())
                painter.drawLine(self.point.x(), 0, self.point.x(), self.height())
            self.pill(painter, self.hint, self.rect().center(), 26)
            return
        painter.setPen(QPen(focus, 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(chosen)
        size = self.area(chosen).size()
        below = chosen.bottom() + 10 if chosen.bottom() + 50 < self.height() else chosen.top() + 10
        self.pill(painter, f"{size.width()} × {size.height()}", chosen.center(), below)

    def area(self, chosen):
        first, last = self.pixel(chosen.topLeft()), self.pixel(chosen.bottomRight())
        return QRect(first, last)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.start = self.point = event.position().toPoint()
        else:
            self.picked.emit(None)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self.start is None:
            return
        self.point = event.position().toPoint()
        area = self.area(self.selection())
        self.start = None
        if min(area.width(), area.height()) < SMALLEST:
            self.update()
            return
        self.picked.emit(((self.origin.x() + area.x(), self.origin.y() + area.y(), area.width(), area.height()), self.image.copy(area)))


class PatternOverlay(AreaOverlay):
    def __init__(self, screen, hint):
        super().__init__(screen, hint)
        self.chosen, self.aim = QRect(), None

    def paint_over(self, painter):
        if self.chosen.isEmpty():
            super().paint_over(painter)
            return
        shade = QPainterPath()
        shade.addRect(QRectF(self.rect()))
        shade.addRect(QRectF(self.chosen))
        painter.fillPath(shade, QColor(8, 11, 18, 105))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(colors()["focus"]), 2))
        painter.drawRect(self.chosen)
        for color, width in ((colors()["chrome"], 5), (colors()["next"], 2)):
            painter.setPen(QPen(QColor(color), width))
            painter.drawEllipse(self.aim, 7, 7)
            painter.drawLine(self.aim - QPoint(13, 0), self.aim + QPoint(13, 0))
            painter.drawLine(self.aim - QPoint(0, 13), self.aim + QPoint(0, 13))
        self.pill(painter, tr("Tıklanacak noktayı değiştirmek için tıkla. Kaydetmek için Enter veya çift tıkla."), self.rect().center(), 26)

    def mousePressEvent(self, event):
        if self.chosen.isEmpty() or event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        self.aim = event.position().toPoint()
        self.update()

    def mouseReleaseEvent(self, event):
        if not self.chosen.isEmpty() or event.button() != Qt.MouseButton.LeftButton or self.start is None:
            return
        self.point = event.position().toPoint()
        chosen = self.selection()
        area = self.area(chosen)
        self.start = None
        if min(area.width(), area.height()) >= SMALLEST:
            self.chosen, self.aim = chosen, chosen.center()
        self.update()

    def mouseDoubleClickEvent(self, event):
        if not self.chosen.isEmpty() and event.button() == Qt.MouseButton.LeftButton:
            self.finish()

    def keyPressEvent(self, event):
        if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter} and not self.chosen.isEmpty():
            self.finish()
        else:
            super().keyPressEvent(event)

    def finish(self):
        area, aim, center = self.area(self.chosen), self.pixel(self.aim), self.pixel(self.chosen.center())
        rect = self.origin.x() + area.x(), self.origin.y() + area.y(), area.width(), area.height()
        self.picked.emit((rect, self.image.copy(area), (aim.x() - center.x(), aim.y() - center.y())))


def pause(milliseconds):
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def choose_on_screen(window, create):
    hidden = exclude_from_capture(True)
    maximized = window.isMaximized()
    if not hidden:
        window.showMinimized()
    loop, chosen, overlays = QEventLoop(), [], []

    def finish(value):
        chosen.append(value)
        loop.quit()

    try:
        pause(SETTLE if hidden else 350)
        overlays = [create(screen) for screen in target_screens()]
        for overlay in overlays:
            overlay.picked.connect(finish)
            overlay.show()
        overlays[-1].activateWindow()
        overlays[-1].setFocus()
        loop.exec()
    finally:
        for overlay in overlays:
            overlay.close()
        exclude_from_capture(False)
        if not hidden:
            window.showMaximized() if maximized else window.showNormal()
        window.raise_()
        window.activateWindow()
    return chosen[0] if chosen else None


def choose_area(window, hint):
    return choose_on_screen(window, lambda screen: AreaOverlay(screen, hint))


def choose_pattern(window, hint):
    return choose_on_screen(window, lambda screen: PatternOverlay(screen, hint))
