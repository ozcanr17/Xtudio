from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import QLineEdit

from app.language import tr
from app.ui.components.widgets import set_flag
from automation.keys import shown_keys

KEYS = {getattr(Qt.Key, f"Key_{name}"): kept for name, kept in {
    "Return": "Enter", "Enter": "Enter", "Tab": "Tab", "Backtab": "Tab", "Escape": "Escape", "Space": "Space", "Backspace": "Backspace", "Delete": "Delete",
    "Insert": "Insert", "Home": "Home", "End": "End", "PageUp": "PageUp", "PageDown": "PageDown", "Up": "ArrowUp", "Down": "ArrowDown",
    "Left": "ArrowLeft", "Right": "ArrowRight", "Print": "PrintScreen", "Pause": "Pause", "CapsLock": "CapsLock",
    **{f"F{number}": f"F{number}" for number in range(1, 25)}}.items()}
HELD = {Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_AltGr, Qt.Key.Key_Meta}
MODIFIERS = ((Qt.KeyboardModifier.ControlModifier, "Control"), (Qt.KeyboardModifier.AltModifier, "Alt"),
             (Qt.KeyboardModifier.ShiftModifier, "Shift"), (Qt.KeyboardModifier.MetaModifier, "Meta"))


def pressed_keys(event):
    if event.key() in HELD:
        return ""
    held = [name for modifier, name in MODIFIERS if event.modifiers() & modifier]
    code, last = event.nativeVirtualKey(), KEYS.get(event.key(), "")
    if not last and (0x30 <= code <= 0x39 or 0x41 <= code <= 0x5A):
        last = chr(code) if held else chr(code).lower()
    if not last and 0 < event.key() < 0x10000:
        last = chr(event.key()) if held else chr(event.key()).lower()
    return "+".join([*held, last]) if last else ""


class KeyField(QLineEdit):
    captured = Signal(str)

    def __init__(self, hint=""):
        super().__init__()
        self.keys, self.listening = "", False
        self.hint = hint or tr("Tıkla, sonra tuşlara bas")
        self.setPlaceholderText(self.hint)
        self.setReadOnly(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_keys(self, keys):
        self.keys = keys or ""
        self.listen(False)

    def listen(self, active):
        self.listening = active
        self.setPlaceholderText(tr("Şimdi tuşlara bas…") if active else self.hint)
        self.setText("" if active else shown_keys(self.keys) if self.keys else "")
        set_flag(self, "listening", active)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self.listen(True)

    def contextMenuEvent(self, event):
        event.accept()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if self.listening:
            self.listen(False)

    def event(self, event):
        if self.listening and event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        if self.listening and event.type() == QEvent.Type.KeyPress:
            event.accept()
            if keys := pressed_keys(event):
                self.set_keys(keys)
                self.captured.emit(keys)
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space}:
            self.listen(True)
        else:
            super().keyPressEvent(event)
