from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QWidget

from .theme import colors, icon, scaled
from .widgets import button, muted, set_flag


class ElidedLabel(QLabel):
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
        self.guide = None
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 10, 16, 10)
        row.setSpacing(8)
        self.here, self.selected, self.done, self.note = ElidedLabel(), ElidedLabel(), ElidedLabel(), ElidedLabel()
        for title, value in (("Buradasın", self.here), ("Seçili", self.selected), ("Tamamlanan", self.done)):
            caption = muted(title)
            row.addWidget(caption)
            value.setProperty("strong", True)
            row.addWidget(value)
            row.addSpacing(16)
        self.done_caption = caption
        self.note.setProperty("muted", True)
        policy = self.note.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.note.setSizePolicy(policy)
        row.addWidget(self.note, 1)
        row.addWidget(muted("Sıradaki"))
        self.hint = ElidedLabel()
        self.hint.setProperty("strong", True)
        row.addWidget(self.hint)
        self.next_btn = button("", lambda: self.triggered.emit(self.guide.action), primary=True)
        row.addWidget(self.next_btn)
        self.clear_timer = QTimer(self, singleShot=True)
        self.clear_timer.timeout.connect(lambda: self.note.set_text(""))

    def show_guide(self, guide):
        self.guide = guide
        self.here.set_text(guide.here)
        self.selected.set_text(guide.selected)
        self.done.set_text(guide.done)
        self.done.setVisible(bool(guide.done))
        self.done_caption.setVisible(bool(guide.done))
        action = guide.owner == "footer"
        self.next_btn.setVisible(action)
        self.hint.setVisible(not action)
        self.hint.set_text(guide.hint)
        self.next_btn.setText(guide.hint)
        self.apply_colors()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.note.setVisible(self.width() >= scaled(960))

    def apply_colors(self):
        if self.guide and self.guide.glyph:
            palette = colors()
            self.next_btn.setIcon(icon(self.guide.glyph, palette["next_text"], palette["muted"]))
        elif self.guide:
            self.next_btn.setIcon(icon("arrow", colors()["next_text"]))

    def message(self, text, duration=4800, error=False):
        set_flag(self.note, "error", error)
        self.note.set_text(text)
        self.clear_timer.start(duration)
