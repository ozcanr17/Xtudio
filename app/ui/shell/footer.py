import time
from collections import deque

from PySide6.QtCore import QPoint, QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

from app.language import tr
from app.ui.components.placement import Tipped
from app.ui.components.sheet import notify
from app.ui.components.theme import colors, icon, icon_pixmap, scaled
from app.ui.components.widgets import GlideRow, Menu, button, glyph_button, muted, set_flag, set_glyph

SIGNS = {"muted": ("check", "faint"), "hint": ("right", "faint"), "success": ("check", "success"), "running": ("live", "focus"), "info": ("check", "focus"),
         "warning": ("warning", "next"), "error": ("warning", "error")}

SHOWN = 8


class Notice:
    __slots__ = ("moment", "text", "error", "place", "count", "detail")

    def __init__(self, text, error, place, count=1, detail=""):
        self.detail = detail
        self.moment, self.text, self.error, self.place, self.count = time.strftime("%H:%M"), text, error, place, count


class ElidedLabel(Tipped, QLabel):
    clicked = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.cursor().shape() == Qt.CursorShape.PointingHandCursor:
            self.clicked.emit()
        else:
            super().mousePressEvent(event)

    def __init__(self, text="", cut=Qt.TextElideMode.ElideRight):
        super().__init__()
        self.full, self.cut = "", cut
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
        self.setText(self.fontMetrics().elidedText(self.full, self.cut, max(24, self.width())))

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
        self.shown, self.locate, self.held = None, lambda: None, False
        row = GlideRow(self)
        row.setContentsMargins(16, 10, 16, 10)
        row.setSpacing(8)
        self.sign = QLabel()
        row.addWidget(self.sign)
        self.note = ElidedLabel()
        self.note.setAccessibleName(tr("Durum"))
        self.note.clicked.connect(lambda: self.follow(self.shown))
        self.note.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.note.customContextMenuRequested.connect(self.note_menu)
        row.addWidget(self.note, 1)
        self.copy_btn = glyph_button("copy", tr("Hata metnini kopyala"), self.copy_note)
        self.copy_btn.hide()
        row.addWidget(self.copy_btn)
        self.past_btn = button("", self.open_past, quiet=True, glyph="clock")
        self.problems, self.remedies = [], lambda: ()
        self.past_btn.setToolTip(tr("Son bildirimler ve hatalar"))
        self.past_btn.hide()
        row.addWidget(self.past_btn)
        row.addSpacing(10)
        self.done_caption, self.done = muted(tr("Tamamlanan")), ElidedLabel()
        self.done.setProperty("strong", True)
        row.addWidget(self.done_caption)
        row.addWidget(self.done)
        row.addSpacing(4)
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
        self.next_btn.setText(guide.hint)
        if not self.clear_timer.isActive() and not self.held:
            self.show_status()
        self.apply_colors()

    def show_status(self):
        if self.guide:
            waiting = not self.guide.status and self.guide.owner != "footer"
            self.show_note(self.guide.hint if waiting else self.guide.status, "hint" if waiting else self.guide.level)

    def show_note(self, text, level, notice=None):
        self.level, self.shown = level, notice
        self.note.set_text(text)
        self.copy_btn.setVisible(bool(notice and notice.error))
        linked = bool(notice and (notice.place or notice.error))
        self.note.setCursor(Qt.CursorShape.PointingHandCursor if linked else Qt.CursorShape.ArrowCursor)
        if linked:
            self.note.setToolTip(tr("{} Yerine gitmek için tıkla.", text) if notice.place else tr("{} Ayrıntısı için tıkla.", text))
        self.apply_colors()

    def apply_colors(self):
        palette = colors()
        glyph, color = SIGNS[self.level]
        self.sign.setPixmap(icon_pixmap(glyph, palette[color], scaled(16)))
        self.sign.setVisible(bool(self.note.full))
        self.note.setStyleSheet(f"color: {palette['error' if self.level == 'error' else 'text' if self.level not in {'muted', 'hint'} else 'muted']};")
        if self.guide:
            set_glyph(self.next_btn, self.guide.glyph or "arrow")

    def message(self, text, duration=4800, error=False, place=None, detail="", level="info"):
        if not text:
            return
        former = next((item for item in self.past if (item.text, item.error) == (text, error)), None)
        if former:
            self.past.remove(former)
        notice = Notice(text, error, place or self.locate(), former.count + 1 if former else 1, detail)
        self.past.appendleft(notice)
        self.summarize()
        self.show_note(text, "error" if error else level, notice)
        self.held = not duration
        self.clear_timer.start(duration) if duration else self.clear_timer.stop()

    def release(self):
        self.held = False
        self.clear_timer.stop()
        self.show_status()

    def open_past(self):
        menu, palette = Menu(parent=self), colors()
        menu.setToolTipsVisible(True)
        for problem in self.problems[:SHOWN]:
            shown = self.fontMetrics().elidedText(problem.title, Qt.TextElideMode.ElideRight, scaled(620))
            menu.addAction(icon("warning", palette["next" if problem.warning else "error"]), shown, lambda problem=problem: problem.reveal()).setToolTip(problem.title)
        if len(self.problems) > SHOWN:
            menu.addAction(tr("{} sorun daha var", len(self.problems) - SHOWN)).setEnabled(False)
        if self.problems:
            for label, callback in self.remedies():
                menu.addAction(icon("open", palette["focus"]), label, callback)
            if self.past:
                menu.addSeparator()
                menu.addAction(tr("Son bildirimler")).setEnabled(False)
        for notice in self.past:
            shown = self.fontMetrics().elidedText(notice.text, Qt.TextElideMode.ElideRight, scaled(560))
            times = f"   ×{notice.count}" if notice.count > 1 else ""
            action = menu.addAction(icon("warning" if notice.error else "check", palette["error" if notice.error else "muted"]),
                                    f"{notice.moment}   {shown}{times}", lambda notice=notice: self.follow(notice))
            action.setToolTip(tr("{} Yerine gitmek için tıkla.", notice.text) if notice.place else notice.text)
        menu.addSeparator()
        menu.addAction(icon("copy", palette["muted"]), tr("Hepsini kopyala"), lambda: self.copy_text(self.everything()))
        if self.past:
            menu.addAction(icon("trash", palette["muted"]), tr("Bildirimleri temizle"), self.clear_past)
        corner = self.past_btn.mapToGlobal(self.past_btn.rect().topLeft())
        menu.exec(corner - QPoint(0, menu.sizeHint().height() + 6))

    def follow(self, notice):
        if notice and (not notice.place or notice.place() is False):
            notify(self.window(), tr("Bir sorun var") if notice.error else tr("Bildirim"), notice.text, error=notice.error, detail=notice.detail)

    def copy_text(self, text):
        QGuiApplication.clipboard().setText(text)
        set_glyph(self.copy_btn, "check")
        QTimer.singleShot(1500, self.copy_btn, lambda: set_glyph(self.copy_btn, "copy"))

    def copy_note(self):
        self.copy_text("\n".join(filter(None, (self.note.full, self.shown.detail if self.shown else ""))))

    def note_menu(self, position):
        if self.note.full:
            menu = Menu(parent=self)
            menu.addAction(icon("copy", colors()["muted"]), tr("Kopyala"), self.copy_note)
            menu.exec(self.note.mapToGlobal(position))

    def everything(self):
        return "\n".join((*(problem.title for problem in self.problems),
                          *("\n".join(filter(None, (f"{notice.moment}  {notice.text}", notice.detail))) for notice in self.past)))

    def clear_past(self):
        self.past.clear()
        self.summarize()

    def show_problems(self, problems):
        self.problems = problems
        self.summarize()

    def summarize(self):
        failures, first = sum(item.error for item in self.past), self.problems[0] if self.problems else None
        text = tr("{} hata", failures) if failures else ""
        if first:
            text = self.fontMetrics().elidedText(first.title, Qt.TextElideMode.ElideRight, max(scaled(160), min(scaled(460), self.width() // 3)))
            text += f"  +{len(self.problems) - 1}" if len(self.problems) > 1 else ""
        self.past_btn.setText(text)
        self.past_btn.setAccessibleName(first.title if first else tr("Son bildirimler ve hatalar"))
        self.past_btn.setToolTip(first.title if first else tr("Son bildirimler ve hatalar"))
        for flag, wanted in (("danger", bool(first and not first.warning)), ("caution", bool(first and first.warning)), ("quiet", not first)):
            set_flag(self.past_btn, flag, wanted)
        set_glyph(self.past_btn, "warning" if failures or first else "clock")
        self.past_btn.updateGeometry()
        self.past_btn.setVisible(bool(self.past or first))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.summarize()
