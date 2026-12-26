"""Studio's window caption and native Windows resize hit testing."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QToolButton, QWidget

from app.identity import mark_window
from app.language import tr
from app.ui.components.buttons import ToolButton
from app.ui.components.focus import FocusRelease
from app.ui.components.theme import colors, icon, icon_pixmap


SAVING = {"saved": (tr("✓ Kaydedildi"), "success", False), "waiting": (tr("Kaydedilmedi"), "next", True), "failed": (tr("Kaydedilemedi"), "error", True)}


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
    project_clicked = Signal()

    def __init__(self, window, project_menu, settings, pages):
        super().__init__(window)
        self.owner = window
        self.setObjectName("studioCaption")
        self.glyphs = {}
        bar = QHBoxLayout(self)
        bar.setContentsMargins(12, 0, 0, 0)
        bar.setSpacing(2)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

        branding = CaptionDragArea(window)
        brand = QHBoxLayout(branding)
        brand.setContentsMargins(0, 0, 8, 0)
        brand.setSpacing(8)
        self.symbol = QLabel()
        self.symbol.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        brand.addWidget(self.symbol)
        title = self.title = QLabel("Xtudio")
        title.setProperty("brand", True)
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        brand.addWidget(title)
        bar.addWidget(branding)
        self.menu_button = ToolButton(self)
        self.menu_button.setObjectName("projectMenu")
        self.menu_button.setMenu(project_menu)
        self.menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu_button.setToolTip(tr("Menü"))
        self.menu_button.setAccessibleName(tr("Menü"))
        self.menu_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.glyphs[self.menu_button] = "menu"
        bar.addWidget(self.menu_button)
        bar.addSpacing(4)
        self.navigation = QButtonGroup(self)
        for index, (name, glyph) in enumerate(pages):
            control = ToolButton()
            control.setProperty("pageGlyph", glyph)
            control.setText(name)
            control.setCheckable(True)
            control.setProperty("nav", True)
            control.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            self.navigation.addButton(control, index)
            bar.addWidget(control)
        self.navigation.idClicked.connect(self.navigated)
        bar.addSpacing(8)
        self.divider = QFrame()
        self.divider.setProperty("divider", True)
        self.divider.setFixedSize(1, 16)
        bar.addWidget(self.divider)
        bar.addSpacing(4)
        self.project = ToolButton(self)
        self.project.setObjectName("projectName")
        self.project.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.project.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.project.clicked.connect(self.project_clicked)
        bar.addWidget(self.project)
        self.saved = QLabel()
        self.saved.setObjectName("savedNote")
        self.saved.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        bar.addWidget(self.saved)
        self.saved_timer = QTimer(self, singleShot=True, interval=3500)
        self.saved_timer.timeout.connect(self.saved.clear)
        self.project_name = ""

        drag = CaptionDragArea(window)
        drag.setAccessibleName(tr("Pencereyi taşı"))
        bar.addWidget(drag, 1)
        self.help = self.tool("help", tr("Yardım (F1)"), window.show_help)
        self.undo = self.tool("undo", tr("Geri al (Ctrl+Z)"), window.undo)
        self.redo = self.tool("redo", tr("Yinele (Ctrl+Y)"), window.redo)
        self.settings = self.tool("settings", tr("Ayarlar"), settings)
        for control in (self.undo, self.redo):
            control.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            control.setEnabled(False)
        for control in (self.undo, self.redo, self.help, self.settings):
            bar.addWidget(control)
        self.minimize = self.tool("minimize", tr("Küçült"), window.showMinimized)
        self.maximize = self.tool("maximize", tr("Büyüt"), self.toggle_maximize)
        self.close_button = self.tool("close", tr("Kapat"), window.close)
        for control in (self.minimize, self.maximize, self.close_button):
            bar.addWidget(control)
        self.close_button.setProperty("captionClose", True)
        window.installEventFilter(self)
        FocusRelease(window)

    def tool(self, glyph, label, callback):
        control = ToolButton(self)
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
        self.symbol.setPixmap(icon_pixmap("logo", palette["logo"], 18))
        self.setFixedHeight(40)
        for control, glyph in self.glyphs.items():
            control.setIconSize(QSize(16, 16))
            history = glyph in {"undo", "redo"}
            control.setIcon(icon(glyph, "#FFFFFF" if history else self.text_color, palette["ring"] if history else None))
            control.setProperty("glyphName", glyph)
        self.fit()
        self.update_maximize()

    def select(self, index):
        chosen = self.navigation.button(index)
        self.navigation.setExclusive(chosen is not None)
        if chosen:
            chosen.setChecked(True)
            return
        for control in self.navigation.buttons():
            control.setChecked(False)

    def show_history(self, undo, redo):
        self.undo.setEnabled(undo)
        self.redo.setEnabled(redo)

    def show_saving(self, state):
        text, color, lasting = SAVING[state]
        self.saved.setText(text)
        self.saved.setStyleSheet(f"color: {colors()[color]};")
        self.saved_timer.stop() if lasting else self.saved_timer.start()

    def set_project(self, name):
        if name != self.project_name:
            self.saved.clear()
        self.project_name = name
        self.project.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, bool(name))
        self.project.setFocusPolicy(Qt.FocusPolicy.NoFocus if name else Qt.FocusPolicy.TabFocus)
        self.fit()

    def fit(self):
        self.title.setVisible(self.owner.width() >= 1110)
        for control in self.navigation.buttons():
            control.setProperty("glyphName", control.property("pageGlyph") if self.owner.width() >= 1040 else None)
            control.updateGeometry()
        room = max(80, self.owner.width() - 950)
        name = self.project_name or tr("Yeni proje")
        hint = tr("Proje: {}", name) if self.project_name else tr("Açık proje yok. Yeni proje oluşturmak için tıkla.")
        self.project.setProperty("glyphName", None if self.project_name else "add")
        self.project.setIcon(QIcon() if self.project_name else icon("add", colors()["muted"]))
        self.divider.setVisible(self.owner.width() >= 860)
        self.saved.setVisible(self.owner.width() >= 940)
        self.project.setText(self.project.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, room) if self.owner.width() >= 860 else "")
        self.project.setVisible(self.owner.width() >= 860 or not self.project_name)
        self.project.setToolTip(hint)
        self.project.setAccessibleName(hint)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def update_maximize(self):
        if not hasattr(self, "text_color"):
            return
        maximized = self.owner.isMaximized()
        self.maximize.setProperty("glyphName", "restore" if maximized else "maximize")
        self.maximize.setIcon(icon(self.maximize.property("glyphName"), self.text_color))
        label = tr("Geri yükle") if maximized else tr("Büyüt")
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


def round_corners(window):
    if sys.platform == "win32":
        choice = ctypes.c_int(2)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(int(window.winId())), 33, ctypes.byref(choice), 4)


def make_resizable(window):
    if sys.platform != "win32":
        return
    user, handle = ctypes.windll.user32, wintypes.HWND(int(window.winId()))
    style = user.GetWindowLongW(handle, -16)
    wanted = style | 0x00070000
    if style != wanted:
        user.SetWindowLongW(handle, -16, wanted)
        user.SetWindowPos(handle, None, 0, 0, 0, 0, 0x0037)
    mark_window(int(window.winId()))
    round_corners(window)


def native_frame(window, event_type, message):
    if sys.platform != "win32" or event_type != b"windows_generic_MSG":
        return None
    msg = wintypes.MSG.from_address(int(message))
    if msg.message == 0x0083 and msg.wParam:
        return 0
    if msg.message != 0x0084 or window.isMaximized() or window.isFullScreen():
        return None
    rect = wintypes.RECT()
    get_rect = ctypes.windll.user32.GetWindowRect
    get_rect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    if not get_rect(msg.hWnd, ctypes.byref(rect)):
        return None
    x = ctypes.c_short(msg.lParam & 0xffff).value - rect.left
    y = ctypes.c_short((msg.lParam >> 16) & 0xffff).value - rect.top
    return resize_hit(x, y, rect.right - rect.left, rect.bottom - rect.top, round(6 * window.devicePixelRatio()))
