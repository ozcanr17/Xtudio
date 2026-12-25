import time
from collections import deque

from PySide6.QtCore import QPoint, QTimer, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QWidget

from app.language import tr
from app.ui.components.placement import Tipped
from app.ui.components.sheet import notify
from app.ui.components.theme import colors, icon, icon_pixmap, scaled
from app.ui.components.widgets import Menu, button, muted, set_glyph

SIGNS = {"muted": ("check", "faint"), "success": ("check", "success"), "running": ("live", "focus"), "info": ("check", "focus"),
         "warning": ("warning", "next"), "error": ("warning", "error")}


class ElidedLabel(Tipped, QLabel):
    def __init__(self, text=""):
        super().__init__()
        self.full = ""
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.set_text(text)

    def set_text(self, text):
        self.full = text
        self.setToolTip(text)
        self.setAccessibleName(text)
        self.updateGeometry()
        self.fit()

    def fit(self):
        self.setText(self.fontMetrics().elidedText(self.full, Qt.TextElideMode.ElideRight, max(24, self.width())))

    def sizeHint(self):
        size = super().sizeHint()
        size.setWidth(self.fontMetrics().horizontalAdvance(self.full) + 4)
        return size

    def minimumSizeHint(self):
        size = super().minimumSizeHint()
        size.setWidth(24)
        return size

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()


class FooterBar(QWidget):
    triggered = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("studioFooter")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.guide, self.past, self.level = None, deque(maxlen=12), "muted"
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 10, 16, 10)
        row.setSpacing(8)
        self.sign = QLabel()
        row.addWidget(self.sign)
        self.note = ElidedLabel()
        self.note.setAccessibleName(tr("Durum"))
        row.addWidget(self.note, 1)
        self.past_btn = button("", self.open_past, quiet=True, glyph="clock")
        self.past_btn.setToolTip(tr("Son bildirimler ve hatalar"))
        self.past_btn.hide()
        row.addWidget(self.past_btn)
        row.addSpacing(10)
        self.done_caption, self.done = muted(tr("Tamamlanan")), ElidedLabel()
        self.done.setProperty("strong", True)
        row.addWidget(self.done_caption)
        row.addWidget(self.done)
        row.addSpacing(10)
        row.addWidget(muted(tr("Sıradaki")))
        self.hint = ElidedLabel()
        self.hint.setProperty("strong", True)
        row.addWidget(self.hint)
        self.next_btn = button("", lambda: self.triggered.emit(self.guide.action), primary=True)
        row.addWidget(self.next_btn)
        self.clear_timer = QTimer(self, singleShot=True)
        self.clear_timer.timeout.connect(self.show_status)

    def show_guide(self, guide):
        self.guide = guide
        self.done.set_text(guide.done)
        self.done.setVisible(bool(guide.done))
        self.done_caption.setVisible(bool(guide.done))
        action = guide.owner == "footer"
        self.next_btn.setVisible(action)
        self.hint.setVisible(not action)
        self.hint.set_text(guide.hint)
        self.next_btn.setText(guide.hint)
        if not self.clear_timer.isActive():
            self.show_status()
        self.apply_colors()

    def show_status(self):
        if self.guide:
            self.show_note(self.guide.status, self.guide.level)

    def show_note(self, text, level):
        self.level = level
        self.note.set_text(text)
        self.apply_colors()

    def apply_colors(self):
        palette = colors()
        glyph, color = SIGNS[self.level]
        self.sign.setPixmap(icon_pixmap(glyph, palette[color], scaled(16)))
        self.sign.setVisible(bool(self.note.full))
        self.note.setStyleSheet(f"color: {palette['error' if self.level == 'error' else 'text' if self.level != 'muted' else 'muted']};")
        if self.guide:
            set_glyph(self.next_btn, self.guide.glyph or "arrow")

    def message(self, text, duration=4800, error=False):
        if not text:
            return
        self.past.appendleft((time.strftime("%H:%M"), text, error))
        failures = sum(item[2] for item in self.past)
        self.past_btn.setText(tr("{} hata", failures) if failures else "")
        self.past_btn.setAccessibleName(tr("Son bildirimler ve hatalar"))
        set_glyph(self.past_btn, "warning" if failures else "clock")
        self.past_btn.show()
        self.show_note(text, "error" if error else "info")
        self.clear_timer.start(duration)

    def open_past(self):
        menu, palette = Menu(parent=self), colors()
        for moment, text, error in self.past:
            shown = self.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, scaled(420))
            menu.addAction(icon("warning" if error else "check", palette["error" if error else "muted"]), f"{moment}   {shown}",
                           lambda text=text: notify(self.window(), tr("Bildirim"), text))
        menu.addSeparator()
        menu.addAction(tr("Listeyi temizle"), self.clear_past)
        corner = self.past_btn.mapToGlobal(self.past_btn.rect().topLeft())
        menu.exec(corner - QPoint(0, menu.sizeHint().height() + 6))

    def clear_past(self):
        self.past.clear()
        self.past_btn.hide()
