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
from automation.diagnosis import heading as heading_of
from automation.messages import describe
from automation.operations import ROLES, TYPES
from automation.reporting import moment, stability, stability_text

FAILED = {"FAIL", "ERROR"}
PLAIN = {"PASS": tr("Adım beklendiği gibi çalıştı."), "SKIP": tr("Bu adım atlandı. Bağlı olduğu koşul sağlanmamış, devre dışı bırakılmış ya da yalnızca bir not olabilir."),
         "DISABLED": tr("Bu adım devre dışı, test onu atlar."), "CANCELLED": tr("Test bu adımdayken durduruldu."),
         "RUNNING": tr("Bu adım şu an çalışıyor."), "PAUSED": tr("Test bu adımdan önce bekliyor. Devam et deyince sürer.")}


WRONG_VALUE = tr("Beklenen değeri düzelt veya sayfanın o an ne gösterdiğini ekran görüntüsünden kontrol et.")
TONES = {status: look[2] for status, look in RESULTS.items()}


def page_facts(evidence):
    if not evidence or not evidence.get("url"):
        return ()
    status = f" (HTTP {evidence['status']})" if evidence.get("status") else ""
    lines = [tr("Açık sayfa: {}", evidence["url"] + status), tr("Sayfa başlığı: {}", evidence["title"]) if evidence.get("title") else ""]
    for item in evidence.get("problems", ()):
        if item["kind"] == "request":
            lines.append(tr("Yanıt vermeyen istek: {} ({})", item["text"], item.get("status") or item.get("reason")))
        else:
            lines.append(tr("Sayfadaki kod hatası: {}", item["text"]))
    return tuple(lines)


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
    def __init__(self, parent, name, status, *, number="", message="", values=(), facts="", shot="", verdict=None, evidence=None, inside="", repairs=(), healed=None, adopt=None, actions=()):
        label, glyph, _, _, _, background = RESULTS.get(status, RESULTS[""])
        super().__init__(parent, tr("{}. adım", number) if number else tr("Sonuç"), 1040 if shot else 540)
        failed = status in FAILED
        told = describe(message) if failed and message else None
        cause = tr("Değer beklenenden farklı.") if values else told.cause if told else PLAIN.get(status, tr("Bu adım bu çalıştırmada çalışmadı."))
        advice = () if values and verdict else (WRONG_VALUE,) if values else told.advice if told else ()
        verdict = verdict if failed else None
        if verdict:
            advice = tuple(dict.fromkeys((*verdict["advice"], *(advice if verdict["source"] == "unknown" or not verdict["advice"] else ()))))[:3]
        detail = "\n".join(filter(None, (told.detail if told else "", *(page_facts(evidence) if failed else ()))))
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
        if verdict:
            story_column.addSpacing(6)
            story_column.addWidget(heading(heading_of(verdict)))
            story_column.addWidget(text_label(verdict["text"]))
            if verdict.get("passed"):
                story_column.addWidget(muted(tr("Son geçtiği koşu: {}", moment(verdict["passed"]))))
        if inside:
            story_column.insertWidget(0, muted(tr("Ortak adımların içinde: {}", inside)))
            story_column.insertSpacing(1, 4)
        if healed:
            story_column.addWidget(text_label(tr("Nesnenin sayfadaki yeri değişmiş. Xtudio onu yazısından ve adresinden yeniden buldu. Doğru nesneyse yeni yerini kaydet, sonraki koşular daha hızlı ve güvenilir olur.")))
            self.heal_btn = button(tr("Yeni yerini kaydet"), lambda: (healed(), self.accept()), glyph="save")
            self.heal_btn.setAutoDefault(False)
            story_column.addWidget(self.heal_btn, 0, Qt.AlignmentFlag.AlignLeft)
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
        if repairs and adopt:
            story_column.addSpacing(6)
            story_column.addWidget(heading(tr("Sayfadaki benzer nesneler")))
            story_column.addWidget(muted(tr("Aradığın bunlardan biriyse seç, adım onu kullansın.")))
            for item in repairs:
                story_column.addLayout(self.repair_row(item, adopt))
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
        self.summary = "\n".join(part for part in (f"{self.windowTitle()}: {label}", name, facts, cause, *(f"{key}: {value}" for key, value in values), *((heading_of(verdict), verdict["text"]) if verdict else ()), *advice, detail) if part)
        done = button(tr("Tamam"), self.accept, primary=True)
        done.setDefault(True)
        row.addStretch()
        for label, callback, glyph in actions:
            control = button(label, lambda callback=callback: (self.accept(), callback()), glyph=glyph)
            control.setAutoDefault(False)
            row.addWidget(control)
        row.addWidget(copy_button(self.summary))
        row.addWidget(done)
        self.body.addSpacing(4)
        self.body.addLayout(row)
        done.setFocus()

    def repair_row(self, item, adopt):
        row, name = QHBoxLayout(), text_label(f"“{item['name']}”  ·  {type_name(item['role'])}")
        control = button(tr("Bunu kullan"), lambda: (self.accept(), adopt(item["locators"])))
        control.setAutoDefault(False)
        control.setAccessibleName(tr("Bunu kullan: {}", item["name"]))
        row.setSpacing(8)
        row.addWidget(name, 1)
        row.addWidget(control, 0, Qt.AlignmentFlag.AlignTop)
        return row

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
    return ((tr("Beklenen"), str(step.get("expected"))), (tr("Bulunan"), tr("Nesne bulunamadı") if step["actual"] is None else str(step["actual"]))) if step["status"] == "FAIL" and "actual" in step else ()


def type_name(role):
    return TYPES[ROLES.get(role, "nesne")][0]


def told(step):
    return {"verdict": step.get("diagnosis"), "evidence": step.get("evidence"), "inside": step.get("inside") or "", "repairs": step.get("repairs") or ()}


def show_stability(parent, report):
    found = stability(report)
    steady, never = found["passed"] == found["total"], not found["passed"]
    if steady and found["helped"]:
        text = tr("{} denemede bir adım ancak yeniden denenince geçti. Test zaman zaman kalabilir.", found["helped"])
    elif steady:
        text = tr("Test her seferinde geçti. Kararlı görünüyor.")
    elif never:
        text = tr("Test hiç geçmedi. Bu bir kararsızlık değil, düzeltilmesi gereken bir hata.")
    else:
        text = tr("Aynı test bazen geçiyor, bazen kalıyor. Zorlanan adımlar aşağıda.")
    sheet = Sheet(parent, tr("Kararlılık denemesi"), 560)
    title = text_label(stability_text(found))
    title.setProperty("title", True)
    sheet.body.addWidget(title)
    sheet.body.addWidget(text_label(text))
    for item in found["troubles"][:3]:
        verdict = item["step"].get("diagnosis")
        name = ": ".join(filter(None, (tr("{}. adım", item["index"]) if item["index"] else "", item["description"])))
        values = [(tr("Sonuç"), tr("{} kez kaldı", item["count"]))]
        if verdict and not never and verdict["source"] in {"site", "unknown"}:
            values.extend(((tr("Neden"), tr("Bu adım bazı denemelerde geçti. Sayfa geç yükleniyor veya her açılışta farklı geliyor olabilir.")),
                           (tr("Öneri"), tr("Adımın en çok bekleme süresini artır veya öncesine nesneyi bekleyen bir adım ekle."))))
        elif verdict:
            values.append((tr("Neden"), f"{heading_of(verdict)}. {verdict['text']}"))
            if verdict["advice"]:
                values.append((tr("Öneri"), verdict["advice"][0]))
        sheet.body.addWidget(ResultSheet.cause_card(name, values))
    if len(found["troubles"]) > 3:
        sheet.body.addWidget(muted(tr("{} adım daha var. Hepsi sonuçlarda.", len(found["troubles"]) - 3)))
    row, wants = QHBoxLayout(), []
    done = button(tr("Tamam"), sheet.accept, primary=True)
    done.setDefault(True)
    row.addStretch()
    row.addWidget(button(tr("Sonuçları aç"), lambda: (wants.append(True), sheet.accept())))
    row.addWidget(done)
    sheet.body.addSpacing(4)
    sheet.body.addLayout(row)
    done.setFocus()
    sheet.exec()
    return bool(wants)


def show_result(parent, name, status, **options):
    ResultSheet(parent, name, status, **options).exec()
