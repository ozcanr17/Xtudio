import ctypes
import os
import sys

from PySide6.QtCore import QEventLoop, QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLineEdit, QWidget

from app.language import tr
from app.ui.components.preview import paint_plus
from app.ui.components.theme import colors, scaled
from app.ui.components.widgets import button

HIDDEN, SHOWN, SETTLE, SMALLEST = 0x11, 0, 90, 5
UNSEEN = "unseen"
CHOSEN_HINT = tr("Enter veya Boşluk: kaydet · Dışına sürükle: yeniden seç · Esc: vazgeç")
NAMED_HINT = tr("Yazmaya başla: ad ver")
AIMED_HINT = tr("Sağ tık: tıklanacak nokta · Enter veya Boşluk: kaydet · Dışına sürükle: yeniden seç · Esc: vazgeç")


def exclude_from_capture(active):
    if sys.platform != "win32":
        return False
    windows = [widget for widget in QApplication.topLevelWidgets() if widget.isVisible() and not widget.property(UNSEEN)]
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


class NameBar(QFrame):
    def __init__(self, parent, name, finish):
        super().__init__(parent)
        self.setProperty("naming", True)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 6, 6, 6)
        row.setSpacing(6)
        self.field = QLineEdit(name)
        self.field.setAccessibleName(tr("Görünen ad"))
        self.field.setPlaceholderText(name)
        self.field.setMaxLength(80)
        self.field.setFixedWidth(scaled(220))
        self.field.returnPressed.connect(finish)
        self.save_btn = button("", finish, primary=True, glyph="check")
        self.save_btn.setAccessibleName(tr("Bu adla kaydet"))
        self.save_btn.setToolTip(tr("Bu adla kaydet"))
        self.save_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        row.addWidget(self.field)
        row.addWidget(self.save_btn)
        self.hide()

    def name(self):
        return " ".join(self.field.text().split()) or self.field.placeholderText()

    def stand(self, area, room):
        self.adjustSize()
        gap, below = 10, area.bottom() + 10
        top = below if below + self.height() <= room.bottom() - gap else area.top() - self.height() - gap
        top = area.bottom() - self.height() - gap if top < room.top() + gap else top
        self.move(min(max(room.left() + gap, area.center().x() - self.width() // 2), room.right() - self.width() - gap), top)
        self.show()
        self.raise_()

    def write(self, text):
        if not self.field.isModified():
            self.field.clear()
        self.field.setFocus()
        self.field.insert(text)
        self.field.setModified(True)


class AreaOverlay(Overlay):
    begun = Signal()

    def __init__(self, screen, hint, aimed=False, within=None, name=""):
        super().__init__(screen, tr("Alan seçilecek ekran"))
        self.hint, self.aimed, self.start = hint, aimed, None
        self.chosen, self.aim = QRect(), None
        self.origin = screen.geometry().topLeft()
        self.naming = NameBar(self, name, self.finish) if name else None
        self.limit = self.rect()
        if within is not None:
            ratio = self.ratio()
            self.limit = self.rect() & QRect(round((within.x - self.origin.x()) / ratio), round((within.y - self.origin.y()) / ratio),
                                             round(within.width / ratio), round(within.height / ratio))

    def selection(self):
        if self.start is None or self.point is None:
            return QRect()
        return QRect(self.start, self.point).normalized().intersected(self.limit)

    def drawn(self):
        chosen = self.selection()
        return chosen if min(chosen.width(), chosen.height()) >= SMALLEST else QRect()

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
        drawing = self.drawn()
        area, shade = self.chosen if drawing.isEmpty() else drawing, QPainterPath()
        shade.addRect(QRectF(self.rect()))
        if not area.isEmpty():
            shade.addRect(QRectF(area))
        painter.fillPath(shade, QColor(8, 11, 18, 105))
        focus = QColor(colors()["focus"])
        if self.limit != self.rect() and not self.limit.isEmpty():
            painter.setPen(QPen(focus, 2, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(self.limit.adjusted(1, 1, -1, -1))
        if area.isEmpty():
            if self.point:
                painter.setPen(QPen(QColor(focus.red(), focus.green(), focus.blue(), 130), 1))
                painter.drawLine(0, self.point.y(), self.width(), self.point.y())
                painter.drawLine(self.point.x(), 0, self.point.x(), self.height())
            self.pill(painter, self.hint, self.rect().center(), 26)
            return
        painter.setPen(QPen(focus, 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(area)
        size = self.area(area).size()
        below = area.bottom() + 10 if area.bottom() + 50 < self.height() else area.top() + 10
        if self.naming and self.naming.isVisible():
            below = area.top() - 44 if self.naming.y() > area.top() and area.top() > 54 else area.top() + 10
        self.pill(painter, f"{size.width()} × {size.height()}", area.center(), below)
        if not drawing.isEmpty():
            return
        if self.aimed:
            self.paint_aim(painter)
        hint = AIMED_HINT if self.aimed else CHOSEN_HINT
        self.pill(painter, f"{NAMED_HINT} · {hint}" if self.naming else hint, self.rect().center(), 26 if area.top() > 80 else self.height() - 70)

    def paint_aim(self, painter):
        paint_plus(painter, self.aim)

    def area(self, chosen):
        first, last = self.pixel(chosen.topLeft()), self.pixel(chosen.bottomRight())
        return QRect(first, last)

    def forget(self):
        self.chosen, self.aim = QRect(), None
        self.hide_name()
        self.update()

    def hide_name(self):
        if self.naming:
            self.naming.hide()

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        inside = self.start is None and self.chosen.contains(self.point)
        self.setCursor(Qt.CursorShape.ArrowCursor if inside else Qt.CursorShape.CrossCursor)

    def mousePressEvent(self, event):
        point = event.position().toPoint()
        self.activateWindow()
        self.setFocus()
        if event.button() == Qt.MouseButton.RightButton:
            if self.aimed and not self.chosen.isEmpty():
                self.aim = point
        elif event.button() == Qt.MouseButton.LeftButton and not self.chosen.contains(point):
            self.start = self.point = point
            self.hide_name()
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self.start is None:
            return
        self.point = event.position().toPoint()
        drawing = self.drawn()
        self.start = None
        if not drawing.isEmpty():
            self.chosen, self.aim = drawing, drawing.center()
        if self.naming and not self.chosen.isEmpty():
            self.naming.stand(self.chosen, self.rect())
        if not drawing.isEmpty():
            self.begun.emit()
        self.update()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.chosen.contains(event.position().toPoint()):
            self.finish()
        else:
            self.mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() not in {Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space}:
            if self.naming and self.naming.isVisible() and event.text().isprintable() and event.text().strip():
                self.naming.write(event.text())
                return
            super().keyPressEvent(event)
        elif not self.chosen.isEmpty():
            self.finish()

    def finish(self):
        area = self.area(self.chosen)
        result = (self.origin.x() + area.x(), self.origin.y() + area.y(), area.width(), area.height()), self.image.copy(area)
        if self.aimed:
            aim, center = self.pixel(self.aim), self.pixel(self.chosen.center())
            result = *result, (aim.x() - center.x(), aim.y() - center.y())
        self.picked.emit((*result, self.naming.name() if self.naming else ""))


def pause(milliseconds):
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def choose_on_screen(window, create, before=None):
    hidden = exclude_from_capture(True)
    maximized = window.isMaximized()
    if not hidden:
        window.showMinimized()
    loop, chosen, overlays = QEventLoop(), [], []

    def finish(value):
        chosen.append(value)
        loop.quit()

    try:
        if before:
            before()
        pause(SETTLE if hidden and not before else 350)
        overlays = [create(screen) for screen in target_screens()]
        for overlay in overlays:
            overlay.picked.connect(finish)
            for other in overlays:
                if other is not overlay and isinstance(other, AreaOverlay):
                    overlay.begun.connect(other.forget)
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


def choose_area(window, hint, before=None, within=lambda: None, name=""):
    return choose_on_screen(window, lambda screen: AreaOverlay(screen, hint, within=within(), name=name), before)


def choose_pattern(window, hint, name=""):
    return choose_on_screen(window, lambda screen: AreaOverlay(screen, hint, True, name=name))
