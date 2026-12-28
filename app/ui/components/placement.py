import ctypes
import os
import sys
from ctypes import wintypes
from functools import lru_cache

from PySide6.QtCore import QEvent, QObject, QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFontMetricsF, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QApplication, QLabel, QMenu
from shiboken6 import isValid

from app.ui.components.theme import colors

TIP_WIDTH, TIP_LINES, MARGIN = 380, 6, 6
POPUP_BEAT, GUARDS = 150, []
TIP_WAIT, TIP_LIFE, TIP_SLACK = 1300, 15000, 6


class PopupGuard(QObject):
    def __init__(self):
        super().__init__(QGuiApplication.instance())
        self.ours, self.timer = False, QTimer(self, interval=POPUP_BEAT, timeout=self.look)

    def begin(self):
        self.ours = in_front()
        self.timer.start()

    def look(self):
        popup = QApplication.activePopupWidget()
        if popup is None:
            self.timer.stop()
        elif in_front():
            self.ours = True
        elif self.ours:
            while popup is not None:
                popup.close()
                popup = following if (following := QApplication.activePopupWidget()) is not popup else None


def in_front():
    if sys.platform != "win32":
        return QGuiApplication.applicationState() == Qt.ApplicationState.ApplicationActive
    owner, user = wintypes.DWORD(), ctypes.windll.user32
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetWindowThreadProcessId(wintypes.HWND(user.GetForegroundWindow()), ctypes.byref(owner))
    return owner.value == os.getpid()


def guard_popup():
    if not GUARDS or not isValid(GUARDS[0]):
        GUARDS[:] = [PopupGuard()]
    GUARDS[0].begin()


def owner_window(widget):
    window = widget.window()
    while isinstance(window, QMenu) and window.parentWidget():
        window = window.parentWidget().window()
    return window


def inside(area, size, corner):
    x = max(area.left() + MARGIN, min(corner.x(), area.right() - size.width() - MARGIN))
    y = max(area.top() + MARGIN, min(corner.y(), area.bottom() - size.height() - MARGIN))
    return QPoint(x, y)


def keep_inside(popup, owner):
    window = owner_window(owner)
    if popup is not window:
        popup.move(inside(window.frameGeometry(), popup.size(), popup.pos()))


def broken_lines(text, metrics, width=TIP_WIDTH, limit=TIP_LINES):
    lines = []
    for paragraph in str(text).splitlines():
        line = ""
        for word in paragraph.split(" "):
            candidate = f"{line} {word}" if line else word
            if metrics.horizontalAdvance(candidate) <= width:
                line = candidate
                continue
            if line:
                lines.append(line)
            while metrics.horizontalAdvance(word) > width:
                cut = next(size for size in range(len(word), 0, -1) if size == 1 or metrics.horizontalAdvance(word[:size]) <= width)
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        lines.append(line)
    return [*lines[:limit - 1], lines[limit - 1] + " …"] if len(lines) > limit else lines


class Tip(QLabel):
    def __init__(self):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        for attribute in (Qt.WidgetAttribute.WA_TranslucentBackground, Qt.WidgetAttribute.WA_ShowWithoutActivating,
                          Qt.WidgetAttribute.WA_TransparentForMouseEvents):
            self.setAttribute(attribute)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setContentsMargins(11, 7, 11, 7)
        self.spot, self.widget, self.left, self.wanted = QPoint(), None, 0, None
        self.watch = QTimer(self, interval=80)
        self.watch.timeout.connect(self.look)
        self.waiting = QTimer(self, singleShot=True, interval=TIP_WAIT)
        self.waiting.timeout.connect(self.arrive)

    def paintEvent(self, event):
        painter, palette = QPainter(self), colors()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(palette["ring"]), 1))
        painter.setBrush(QColor(palette["surface"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 8, 8)
        painter.end()
        super().paintEvent(event)

    def present(self, widget, position, text):
        self.setStyleSheet(f"color: {colors()['text']}; background: transparent;")
        self.setText("\n".join(broken_lines(text, QFontMetricsF(self.font()))))
        self.adjustSize()
        area, corner = owner_window(widget).frameGeometry(), position + QPoint(8, 18)
        if corner.y() + self.height() > area.bottom() - MARGIN:
            corner.setY(position.y() - self.height() - 8)
        self.move(inside(area, self.size(), corner))
        self.widget, self.spot, self.left = widget, QCursor.pos(), TIP_LIFE // self.watch.interval()
        self.show()
        self.watch.start()

    def look(self):
        self.left -= 1
        moved = (QCursor.pos() - self.spot).manhattanLength() > TIP_SLACK
        if moved or self.left <= 0 or not isValid(self.widget) or not self.widget.isVisible() or QGuiApplication.mouseButtons():
            self.dismiss()

    def dismiss(self):
        self.watch.stop()
        self.waiting.stop()
        self.hide()

    def arrive(self):
        widget, position, text, spot = self.wanted
        if QCursor.pos() == spot and isValid(widget) and widget.isVisible() and not QGuiApplication.mouseButtons():
            self.present(widget, position, text)


@lru_cache(maxsize=1)
def tip():
    label = Tip()
    QGuiApplication.instance().aboutToQuit.connect(label.deleteLater)
    return label


def show_tip(widget, position, text):
    tip().dismiss()
    if text:
        tip().present(widget, position, text)


def offer_tip(widget, position, text):
    tip().dismiss()
    if text:
        tip().wanted = widget, position, text, QCursor.pos()
        tip().waiting.start()


class Tipped:
    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            show_tip(self, event.globalPos(), self.toolTip())
            return True
        return super().event(event)


class TipKeeper(QObject):
    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.ToolTip and watched.toolTip():
            offer_tip(watched, event.globalPos(), watched.toolTip())
            return True
        return False


@lru_cache(maxsize=1)
def keeper():
    return TipKeeper(QGuiApplication.instance())


def explain_with(widget, text):
    widget.setToolTip(text)
    widget.installEventFilter(keeper())
    return widget
