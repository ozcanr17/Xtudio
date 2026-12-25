"""Studio's window caption and native Windows resize hit testing."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QWidget

from .theme import icon


class CaptionDragArea(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.owner = window
        self.origin = None

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        handle = self.owner.windowHandle()
        if handle is None or not handle.startSystemMove():
            self.origin = event.globalPosition().toPoint() - self.owner.pos()
        event.accept()

    def mouseMoveEvent(self, event):
        if self.origin is not None and not self.owner.isMaximized() and event.buttons() & Qt.MouseButton.LeftButton:
            self.owner.move(event.globalPosition().toPoint() - self.origin)
            event.accept()

    def mouseReleaseEvent(self, event):
        self.origin = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.owner.caption.toggle_maximize()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)


class WindowCaption(QWidget):
    def __init__(self, window, project_menu, settings, live, pick, record):
        super().__init__(window)
        self.owner = window
        self.setObjectName("studioCaption")
        self.glyphs = {}
        bar = QHBoxLayout(self)
        bar.setContentsMargins(3, 2, 7, 2)
        bar.setSpacing(4)

        branding = CaptionDragArea(window)
        brand = QHBoxLayout(branding)
        brand.setContentsMargins(0, 0, 9, 0)
        brand.setSpacing(6)
        self.symbol = QLabel()
        self.symbol.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        brand.addWidget(self.symbol)
        title = QLabel("RPA Studio X")
        title.setProperty("brand", True)
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        brand.addWidget(title)
        bar.addWidget(branding)
        bar.addWidget(live)
        bar.addWidget(pick)
        bar.addWidget(record)

        drag = CaptionDragArea(window)
        drag.setAccessibleName("Pencereyi taşı")
        bar.addWidget(drag, 1)
        self.project = self.tool("open", "Proje işlemleri", menu=project_menu)
        self.settings = self.tool("settings", "Ayarlar", settings)
        bar.addWidget(self.project)
        bar.addWidget(self.settings)
        separator = QWidget()
        separator.setObjectName("captionDivider")
        separator.setFixedSize(1, 19)
        bar.addSpacing(3)
        bar.addWidget(separator)
        bar.addSpacing(3)
        self.minimize = self.tool("minimize", "Küçült", window.showMinimized)
        self.maximize = self.tool("maximize", "Büyüt", self.toggle_maximize)
        self.close_button = self.tool("close", "Kapat", window.close)
        for control in (self.minimize, self.maximize, self.close_button):
            bar.addWidget(control)
        self.close_button.setProperty("captionClose", True)
        window.installEventFilter(self)

    def tool(self, glyph, label, callback=None, *, menu=None):
        control = QToolButton(self)
        control.setObjectName(f"caption_{glyph}")
        control.setProperty("captionButton", True)
        control.setToolTip(label)
        control.setAccessibleName(label)
        control.setIconSize(QSize(16, 16))
        control.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.glyphs[control] = glyph
        if menu is not None:
            control.setMenu(menu)
            control.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        elif callback:
            control.clicked.connect(callback)
        return control

    def apply_colors(self, text, accent):
        self.text_color = text
        self.symbol.setPixmap(icon("inspect", accent).pixmap(22, 22))
        for control, glyph in self.glyphs.items():
            control.setIcon(icon(glyph, text))
        self.update_maximize()

    def update_maximize(self):
        if not hasattr(self, "text_color"):
            return
        maximized = self.owner.isMaximized()
        self.maximize.setIcon(icon("restore" if maximized else "maximize", self.text_color))
        label = "Geri yükle" if maximized else "Büyüt"
        self.maximize.setAccessibleName(label)
        self.maximize.setToolTip(label)

    def toggle_maximize(self):
        if self.owner.isMaximized():
            self.owner.showNormal()
        else:
            self.owner.showMaximized()

    def eventFilter(self, watched, event):
        if watched is self.owner and event.type() == QEvent.Type.WindowStateChange:
            self.update_maximize()
        return super().eventFilter(watched, event)


def resize_hit(x, y, width, height, border):
    if not (0 <= x < width and 0 <= y < height):
        return None
    left, right = x < border, x >= width - border
    if y < border:
        return 13 if left else 14 if right else 12
    if y >= height - border:
        return 16 if left else 17 if right else 15
    return 10 if left else 11 if right else None


def native_resize_edge(window, event_type, message):
    if sys.platform != "win32" or event_type != b"windows_generic_MSG" or window.isMaximized() or window.isFullScreen():
        return None
    msg = wintypes.MSG.from_address(int(message))
    if msg.message != 0x0084:
        return None
    rect = wintypes.RECT()
    get_rect = ctypes.windll.user32.GetWindowRect
    get_rect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    if not get_rect(msg.hWnd, ctypes.byref(rect)):
        return None
    x = ctypes.c_short(msg.lParam & 0xffff).value - rect.left
    y = ctypes.c_short((msg.lParam >> 16) & 0xffff).value - rect.top
    return resize_hit(x, y, rect.right - rect.left, rect.bottom - rect.top,
                      max(5, round(5 * window.devicePixelRatio())))
