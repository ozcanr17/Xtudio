from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QAbstractButton, QApplication

CLICKS = {QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease}


def clear_button_focus(window):
    focus = QApplication.focusWidget()
    if isinstance(focus, QAbstractButton) and focus.window() is window:
        QTimer.singleShot(0, focus, focus.clearFocus)


def drop_stray_focus(window):
    focus = QApplication.focusWidget()
    if focus is not None and not focus.property("nav"):
        clear_button_focus(window)


class FocusRelease(QObject):
    surface = None

    def __init__(self, window):
        super().__init__(window)
        window.installEventFilter(self)

    @property
    def owner(self):
        return self.parent()

    def let_go(self, event):
        focus = QApplication.focusWidget()
        if focus is None or focus.window() is not self.owner:
            return
        if event.type() == QEvent.Type.MouseButtonRelease:
            clear_button_focus(self.owner)
            return
        target = self.owner.childAt(event.position().toPoint())
        while target is not None and target is not self.owner:
            if target is focus or target.isEnabled() and target.focusPolicy() & Qt.FocusPolicy.ClickFocus:
                return
            target = target.parentWidget()
        focus.clearFocus()

    def eventFilter(self, watched, event):
        if watched is self.surface and event.type() in CLICKS:
            self.let_go(event)
        elif watched is self.owner and event.type() == QEvent.Type.Show and self.surface is not self.owner.windowHandle():
            self.surface = self.owner.windowHandle()
            self.surface.installEventFilter(self)
        return False
