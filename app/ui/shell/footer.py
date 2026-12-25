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


class Notice:
    __slots__ = ("moment", "text", "error", "place", "count")

    def __init__(self, text, error, place, count=1):
        self.moment, self.text, self.error, self.place, self.count = time.strftime("%H:%M"), text, error, place, count


class ElidedLabel(Tipped, QLabel):
    clicked = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.cursor().shape() == Qt.CursorShape.PointingHandCursor:
            self.clicked.emit()
        else:
            super().mousePressEvent(event)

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
        self.shown, self.locate = None, lambda: None
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 10, 16, 10)
        row.setSpacing(8)
        self.sign = QLabel()
        row.addWidget(self.sign)
        self.note = ElidedLabel()
        self.note.setAccessibleName(tr("Durum"))
        self.note.clicked.connect(lambda: self.follow(self.shown))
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

    def show_note(self, text, level, notice=None):
        self.level, self.shown = level, notice
        self.note.set_text(text)
        linked = bool(notice and notice.place)
        self.note.setCursor(Qt.CursorShape.PointingHandCursor if linked else Qt.CursorShape.ArrowCursor)
        if linked:
            self.note.setToolTip(tr("{} Yerine gitmek için tıkla.", text))
        self.apply_colors()

    def apply_colors(self):
        palette = colors()
        glyph, color = SIGNS[self.level]
        self.sign.setPixmap(icon_pixmap(glyph, palette[color], scaled(16)))
        self.sign.setVisible(bool(self.note.full))
        self.note.setStyleSheet(f"color: {palette['error' if self.level == 'error' else 'text' if self.level != 'muted' else 'muted']};")
        if self.guide:
            set_glyph(self.next_btn, self.guide.glyph or "arrow")

    def message(self, text, duration=4800, error=False, place=None):
        if not text:
            return
        former = next((item for item in self.past if (item.text, item.error) == (text, error)), None)
        if former:
            self.past.remove(former)
        notice = Notice(text, error, place or self.locate(), former.count + 1 if former else 1)
        self.past.appendleft(notice)
        failures = sum(item.error for item in self.past)
        self.past_btn.setText(tr("{} hata", failures) if failures else "")
        self.past_btn.setAccessibleName(tr("Son bildirimler ve hatalar"))
        set_glyph(self.past_btn, "warning" if failures else "clock")
        self.past_btn.show()
        self.show_note(text, "error" if error else "info", notice)
        self.clear_timer.start(duration)

    def open_past(self):
        menu, palette = Menu(parent=self), colors()
        menu.setToolTipsVisible(True)
        for notice in self.past:
            shown = self.fontMetrics().elidedText(notice.text, Qt.TextElideMode.ElideRight, scaled(560))
            times = f"   ×{notice.count}" if notice.count > 1 else ""
            action = menu.addAction(icon("warning" if notice.error else "check", palette["error" if notice.error else "muted"]),
                                    f"{notice.moment}   {shown}{times}", lambda notice=notice: self.follow(notice))
            action.setToolTip(tr("{} Yerine gitmek için tıkla.", notice.text) if notice.place else notice.text)
        menu.addSeparator()
        menu.addAction(tr("Listeyi temizle"), self.clear_past)
        corner = self.past_btn.mapToGlobal(self.past_btn.rect().topLeft())
        menu.exec(corner - QPoint(0, menu.sizeHint().height() + 6))

    def follow(self, notice):
        if notice and (not notice.place or notice.place() is False):
            notify(self.window(), tr("Bildirim"), notice.text)

    def clear_past(self):
        self.past.clear()
        self.past_btn.hide()
