"""Studio's window caption and native Windows resize hit testing."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QToolButton, QWidget

from .theme import colors, icon, icon_pixmap, scaled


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
    navigated = Signal(int)

    def __init__(self, window, project_menu, settings, pages):
        super().__init__(window)
        self.owner = window
        self.setObjectName("studioCaption")
        self.glyphs = {}
        bar = QHBoxLayout(self)
        bar.setContentsMargins(16, 0, 0, 0)
        bar.setSpacing(2)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

        branding = CaptionDragArea(window)
        brand = QHBoxLayout(branding)
        brand.setContentsMargins(0, 0, 14, 0)
        brand.setSpacing(10)
        self.symbol = QLabel()
        self.symbol.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        brand.addWidget(self.symbol)
        title = self.title = QLabel("RPA Studio X")
        title.setProperty("brand", True)
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        brand.addWidget(title)
        bar.addWidget(branding)
        self.navigation = QButtonGroup(self)
        for index, name in enumerate(pages):
            control = QToolButton()
            control.setText(name)
            control.setCheckable(True)
            control.setProperty("nav", True)
            control.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            self.navigation.addButton(control, index)
            bar.addWidget(control)
        self.navigation.idClicked.connect(self.navigated)
        bar.addSpacing(8)
        self.project = QToolButton(self)
        self.project.setObjectName("projectMenu")
        self.project.setMenu(project_menu)
        self.project.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.project.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.project.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        bar.addWidget(self.project)
        self.project_name = ""

        drag = CaptionDragArea(window)
        drag.setAccessibleName("Pencereyi taşı")
        bar.addWidget(drag, 1)
        self.settings = self.tool("settings", "Ayarlar", settings)
        bar.addWidget(self.settings)
        self.minimize = self.tool("minimize", "Küçült", window.showMinimized)
        self.maximize = self.tool("maximize", "Büyüt", self.toggle_maximize)
        self.close_button = self.tool("close", "Kapat", window.close)
        for control in (self.minimize, self.maximize, self.close_button):
            bar.addWidget(control)
        self.close_button.setProperty("captionClose", True)
        window.installEventFilter(self)

    def tool(self, glyph, label, callback):
        control = QToolButton(self)
        control.setObjectName(f"caption_{glyph}")
        control.setProperty("captionButton", True)
        control.setToolTip(label)
        control.setAccessibleName(label)
        control.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.glyphs[control] = glyph
        control.clicked.connect(callback)
        return control

    def apply_colors(self):
        palette = colors()
        self.text_color = palette["muted"]
        self.symbol.setPixmap(icon_pixmap("logo", palette["logo"], scaled(24)))
        self.setFixedHeight(scaled(52))
        for control, glyph in (*self.glyphs.items(), (self.project, "expand")):
            control.setIconSize(QSize(scaled(18), scaled(18)))
            control.setIcon(icon(glyph, self.text_color))
        self.project.setIconSize(QSize(scaled(12), scaled(12)))
        self.fit()
        self.update_maximize()

    def select(self, index):
        self.navigation.button(index).setChecked(True)

    def set_project(self, name):
        self.project_name = f"Proje: {name}" if name else "Yeni proje"
        self.fit()

    def fit(self):
        self.title.setVisible(self.owner.width() >= scaled(960))
        room = max(scaled(90), self.owner.width() - scaled(760))
        self.project.setText(self.project.fontMetrics().elidedText(self.project_name, Qt.TextElideMode.ElideRight, room))
        self.project.setToolTip(self.project_name)
        self.project.setAccessibleName(f"{self.project_name}, proje menüsü")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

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
