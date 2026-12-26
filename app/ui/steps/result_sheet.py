from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget

from app.language import tr
from app.ui.components.picture_view import NOTES, PictureView, show_image
from app.ui.components.sheet import Sheet, copy_button, text_label
from app.ui.components.theme import colors, scaled
from app.ui.components.widgets import button, heading, muted, set_glyph
from app.ui.steps.step_table import Cell, StepDelegate
from app.ui.steps.step_view import RESULTS
from automation.messages import describe

FAILED = {"FAIL", "ERROR"}
PLAIN = {"PASS": tr("Adım beklendiği gibi çalıştı."), "SKIP": tr("Bu adım atlandı. Bağlı olduğu koşul sağlanmamış, devre dışı bırakılmış ya da yalnızca bir not olabilir."),
         "DISABLED": tr("Bu adım devre dışı, test onu atlar."), "CANCELLED": tr("Test bu adımdayken durduruldu."),
         "RUNNING": tr("Bu adım şu an çalışıyor."), "PAUSED": tr("Test bu adımdan önce bekliyor. Devam et deyince sürer.")}


WRONG_VALUE = tr("Beklenen değeri düzelt veya sayfanın o an ne gösterdiğini ekran görüntüsünden kontrol et.")
TONES = {status: look[2] for status, look in RESULTS.items()}


class Pill(QWidget):
    def __init__(self, text, glyph, color, background):
        super().__init__()
        self.text, self.glyph, self.color, self.background = text, glyph, color, background
        self.setAccessibleName(text)
        self.setFixedSize(self.fontMetrics().horizontalAdvance(text) + scaled(38), scaled(24))

    def paintEvent(self, event):
        painter, palette = QPainter(self), colors()
        StepDelegate.paint_badge(painter, self.rect(), self.font(), Cell(self.text, self.glyph, self.color, badge=self.background or "surface"), palette)
        painter.end()


class ResultSheet(Sheet):
    def __init__(self, parent, name, status, *, number="", message="", values=(), facts="", shot=""):
        label, glyph, _, _, _, background = RESULTS.get(status, RESULTS[""])
        super().__init__(parent, tr("{}. adım", number) if number else tr("Sonuç"), 1040 if shot else 540)
        failed = status in FAILED
        told = describe(message) if failed and message else None
        cause = tr("Değer beklenenden farklı.") if values else told.cause if told else PLAIN.get(status, tr("Bu adım bu çalıştırmada çalışmadı."))
        advice = (WRONG_VALUE,) if values else told.advice if told else ()
        detail = told.detail if told else ""
        self.top.insertWidget(1, Pill(label, glyph, TONES.get(status, "muted"), background))
        if facts:
            self.top.insertWidget(2, muted(facts))
        self.top.setStretch(0, 0)
        self.top.insertStretch(self.top.count() - 1, 1)
        title = text_label(name)
        title.setProperty("title", True)
        self.body.addWidget(title)
        columns, story_column = QHBoxLayout(), QVBoxLayout()
        columns.setSpacing(20)
        story_column.setSpacing(8)
        story = QWidget()
        story.setLayout(story_column)
        story_column.setContentsMargins(0, 0, 0, 0)
        if shot:
            story.setFixedWidth(scaled(330))
        columns.addWidget(story, 0 if shot else 1)
        self.body.addLayout(columns, 1)
        story_column.addWidget(self.cause_card(cause, values) if failed else text_label(cause))
        if advice:
            story_column.addSpacing(6)
            story_column.addWidget(heading(tr("Ne yapabilirsin?")))
            for index, text in enumerate(advice):
                row, mark = QHBoxLayout(), muted(f"{index + 1}." if len(advice) > 1 else "•")
                row.setSpacing(8)
                mark.setFixedWidth(scaled(16))
                row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
                row.addWidget(text_label(text), 1)
                story_column.addLayout(row)
        story_column.addStretch()
        if shot:
            self.preview = PictureView(shot)
            self.preview.opened.connect(lambda: show_image(self, shot, self.windowTitle()))
            self.preview.setMinimumHeight(scaled(380))
            columns.addWidget(self.preview, 1)
            if self.preview.mark:
                hint = text_label(NOTES[self.preview.mark["kind"]])
                hint.setProperty("muted", True)
                story_column.insertWidget(1, hint)
        row = QHBoxLayout()
        row.setSpacing(8)
        if detail:
            self.detail = QPlainTextEdit(detail)
            self.detail.setReadOnly(True)
            self.detail.setAccessibleName(tr("Teknik ayrıntı"))
            self.detail.setFixedHeight(scaled(110))
            self.detail.hide()
            self.detail_btn = button(tr("Teknik ayrıntı"), self.toggle_detail, quiet=True, glyph="right")
            self.detail_btn.setAutoDefault(False)
            self.body.addWidget(self.detail)
            row.addWidget(self.detail_btn)
        self.summary = "\n".join(part for part in (f"{self.windowTitle()}: {label}", name, facts, cause, *(f"{key}: {value}" for key, value in values), *advice, detail) if part)
        done = button(tr("Tamam"), self.accept, primary=True)
        done.setDefault(True)
        row.addStretch()
        row.addWidget(copy_button(self.summary))
        row.addWidget(done)
        self.body.addSpacing(4)
        self.body.addLayout(row)
        done.setFocus()

    @staticmethod
    def cause_card(cause, values):
        card = QFrame()
        card.setProperty("cause", True)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        text = text_label(cause)
        text.setProperty("strong", True)
        layout.addWidget(text)
        if values:
            grid = QGridLayout()
            grid.setHorizontalSpacing(12)
            grid.setVerticalSpacing(4)
            grid.setColumnStretch(1, 1)
            for row, (key, value) in enumerate(values):
                grid.addWidget(muted(key), row, 0, Qt.AlignmentFlag.AlignTop)
                grid.addWidget(text_label(value), row, 1)
            layout.addLayout(grid)
        return card

    def toggle_detail(self):
        shown = self.detail.isHidden()
        self.detail.setVisible(shown)
        set_glyph(self.detail_btn, "expand" if shown else "right")
        self.fit()


def found_values(step):
    return ((tr("Beklenen"), str(step.get("expected"))), (tr("Bulunan"), str(step["actual"]))) if step["status"] == "FAIL" and "actual" in step else ()


def show_result(parent, name, status, **options):
    ResultSheet(parent, name, status, **options).exec()
