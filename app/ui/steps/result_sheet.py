from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from automation.errors import said, unmet
from app.language import tr
from app.projects.run_history import judge, report_of
from app.ui.components.picture_view import PictureView, show_image
from app.ui.components.sheet import SPACE, Sheet, copy_button, field_values, notify, text_label
from app.ui.components.theme import colors, icon_pixmap, scaled
from app.ui.components.widgets import button, heading, muted, set_glyph
from app.ui.steps.step_table import Cell, StepDelegate
from app.ui.steps.step_view import RESULTS, decimal
from automation.diagnosis import heading as heading_of, origin, shown as short_address
from automation.messages import compares, describe, explain
from automation.operations import ROLES, TYPES
from automation.reporting import moment, stability, stability_text

FAILED = {"FAIL", "ERROR"}
PLAIN = {"PASS": tr("Adım beklendiği gibi çalıştı."), "MET": tr("Koşul sağlandı, içindeki adımlar çalıştı."), "UNMET": tr("Koşul sağlanmadı. Bu bir hata değil: test, varsa “Değilse (Else)” adımlarıyla, yoksa alttaki adımla sürdü."), "SKIP": tr("Bu adım atlandı. Bağlı olduğu koşul sağlanmamış, devre dışı bırakılmış ya da yalnızca bir not olabilir."),
         "DISABLED": tr("Bu adım devre dışı, test onu atlar."), "CANCELLED": tr("Test bu adımdayken durduruldu."),
         "REVIEW": tr("Görüntü alındı. Karar senin: resme bak, uygun mu değil mi söyle."), "FINE": tr("Görüntü alındı, uygun buldun."), "FLAWED": tr("Görüntü alındı, sorunlu buldun."),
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


def quiet_default(control):
    control.setAutoDefault(False)
    return control


def big_label(text):
    label = text_label(text)
    label.setProperty("title", True)
    return label


def soft(text):
    label = text_label(text)
    label.setProperty("muted", True)
    return label


def rows_of(pairs):
    grid = QGridLayout()
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(5)
    grid.setColumnStretch(1, 1)
    for row, (key, value) in enumerate(pairs):
        grid.addWidget(muted(key), row, 0, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(text_label(value), row, 1)
    return grid


def group_box(title, glyph, tone="plain"):
    frame, layout, row, mark = QFrame(), QVBoxLayout(), QHBoxLayout(), QLabel()
    frame.setProperty("group", tone)
    outer = QVBoxLayout(frame)
    outer.setContentsMargins(14, 11, 14, 13)
    outer.setSpacing(6)
    mark.setPixmap(icon_pixmap(glyph, colors()[{"error": "error", "success": "success"}.get(tone, "muted")], scaled(16)))
    row.setSpacing(7)
    row.addWidget(mark)
    row.addWidget(heading(title), 1)
    layout.setSpacing(6)
    outer.addLayout(row)
    outer.addLayout(layout)
    outer.addStretch()
    return frame, layout


def cause_card(cause, values):
    frame, layout = group_box(cause, "warning", "error")
    layout.addLayout(rows_of(values))
    return frame


class Look(QWidget):
    def __init__(self, question, opinion, usable):
        super().__init__()
        self.choices, self.text = {}, QPlainTextEdit((opinion or {}).get("text", ""))
        column, row, group = QVBoxLayout(self), QHBoxLayout(), QButtonGroup(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        if question:
            asked = text_label(question)
            asked.setProperty("strong", True)
            column.addWidget(asked)
        for fine, label, glyph in ((True, tr("Uygun"), "check"), (False, tr("Sorunlu"), "warning")):
            control = self.choices[fine] = quiet_default(button(label, lambda: None, glyph=glyph))
            control.setCheckable(True)
            control.setProperty("stage", True)
            control.setChecked((opinion or {}).get("fine") is fine)
            group.addButton(control)
            row.addWidget(control)
        row.setSpacing(6)
        row.addStretch()
        column.addLayout(row)
        self.text.setPlaceholderText(tr("Yorumun (isteğe bağlı)"))
        self.text.setAccessibleName(tr("Yorumun"))
        self.text.setTabChangesFocus(True)
        self.text.setFixedHeight(scaled(66))
        column.addWidget(self.text)
        if not usable:
            column.addWidget(muted(tr("Test bitince karar verip yorum yazabilirsin.")))
        for control in (*self.choices.values(), self.text):
            control.setEnabled(usable)

    def values(self):
        return next((fine for fine, control in self.choices.items() if control.isChecked()), None), self.text.toPlainText().strip()


class ResultSheet(Sheet):
    editable = False

    def __init__(self, parent, name, status, *, number="", message="", values=(), test="", act="", seconds=None, info=(), shot="", verdict=None, evidence=None, inside="", repairs=(), ask=None, opinion=None, judged=None, healed=None, adopt=None, wanted=(), actions=()):
        label, glyph, _, _, _, background = RESULTS.get(status, RESULTS[""])
        super().__init__(parent, tr("{}. adım", number) if number else tr("Sonuç"), 540)
        failed = status in FAILED
        self.look, self.judged, self.changed = Look(ask, opinion, bool(judged)) if ask is not None and not failed else None, judged, False
        told = describe(message) if failed and message else None
        cause = tr("Değer beklenenden farklı.") if values else told.cause if told else explain(message) if status == "SKIP" and message else PLAIN.get(status, tr("Bu adım bu çalıştırmada çalışmadı."))
        verdict = verdict if failed else None
        advice = () if values and verdict else (WRONG_VALUE,) if values else told.advice if told else ()
        if verdict:
            advice = tuple(dict.fromkeys((*verdict["advice"], *(advice if verdict["source"] == "unknown" or not verdict["advice"] else ()))))[:3]
        note = "" if not told else told.detail or (message if values and not compares(message) else "")
        detail = "\n".join(filter(None, (note, *(page_facts(evidence) if failed else ()))))
        took = tr("{} sn", decimal(round(seconds, 1))) if seconds is not None else ""
        self.head(name, test, " · ".join(filter(None, (act, took))), Pill(label, glyph, TONES.get(status, "muted"), background))
        self.story, self.preview, self.detail = QVBoxLayout(), None, None
        self.story.setSpacing(10)
        self.story.setContentsMargins(0, 0, 0, 0)
        self.left = QWidget()
        self.left.setLayout(self.story)
        columns = QHBoxLayout()
        columns.setSpacing(12)
        columns.addWidget(self.left, 0 if shot else 1)
        self.body.addLayout(columns)
        good = status in {"PASS", "MET", "FINE"}
        happened = self.group(tr("Ne oldu?"), "warning" if failed else "check" if good else "help", "error" if failed else "success" if good else "plain")
        if inside:
            happened.addWidget(soft(tr("Adım setinin içinde: {}", inside)))
        happened.addWidget(text_label(cause))
        if values:
            happened.addLayout(rows_of(values))
        if wanted and failed:
            self.sought = self.group(tr("Aranan buydu"), "target")
            for item in wanted:
                self.show_wanted(self.sought, item)
        if self.look:
            self.group(tr("Senin kararın"), "image").addWidget(self.look)
        if verdict:
            why = self.group(tr("Neden?"), "help")
            why.addWidget(text_label(heading_of(verdict)))
            why.itemAt(why.count() - 1).widget().setProperty("strong", True)
            why.addWidget(text_label(verdict["text"]))
            why.addLayout(rows_of(((tr("Kaynağı"), origin(verdict)), *(((tr("Son geçtiği koşu"), moment(verdict["passed"])),) if verdict.get("passed") else ()))))
        if healed:
            place = self.group(tr("Nesnenin yeri değişmiş"), "target")
            place.addWidget(text_label(tr("Xtudio onu yazısından ve adresinden yeniden buldu. Doğru nesneyse yeni yerini kaydet, sonraki koşular daha hızlı ve güvenilir olur.")))
            self.heal_btn = quiet_default(button(tr("Yeni yerini kaydet"), lambda: (healed(), self.accept()), glyph="save"))
            place.addWidget(self.heal_btn, 0, Qt.AlignmentFlag.AlignLeft)
        offered = repairs if adopt else ()
        if advice or offered:
            fix = self.group(tr("Nasıl düzeltirim?"), "settings")
            for index, text in enumerate(advice):
                row = QHBoxLayout()
                row.setSpacing(6)
                if len(advice) > 1:
                    place = muted(f"{index + 1}.")
                    place.setMinimumWidth(place.fontMetrics().horizontalAdvance("0.") + 1)
                    row.addWidget(place, 0, Qt.AlignmentFlag.AlignTop)
                row.addWidget(text_label(text), 1)
                fix.addLayout(row)
            if offered:
                fix.addSpacing(4)
                fix.addWidget(soft(tr("Sayfada buna benzeyen var. Aradığın buysa seç:") if len(offered) == 1 else tr("Sayfada buna benzeyenler var. Aradığını seç:")))
                for item in offered:
                    fix.addLayout(self.repair_row(item, adopt))
        facts = (*info, *(((tr("Süre"), took),) if took else ()))
        if not failed and facts:
            self.group(tr("Bilgiler"), "list").addLayout(rows_of(facts))
        self.story.setStretch(min(1, self.story.count() - 1), 1)
        if shot:
            frame, picture = group_box(tr("Ekran görüntüsü"), "image")
            self.preview = PictureView(shot)
            self.preview.opened.connect(lambda: show_image(self, shot, " · ".join(filter(None, (test, self.windowTitle(), name)))))
            picture.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignTop)
            columns.addWidget(frame)
        row = QHBoxLayout()
        row.setSpacing(8)
        if detail:
            self.detail = QPlainTextEdit(detail)
            self.detail.setReadOnly(True)
            self.detail.setAccessibleName(tr("Teknik ayrıntı"))
            self.detail.setFixedHeight(scaled(110))
            self.detail.hide()
            self.detail_btn = quiet_default(button(tr("Teknik ayrıntı"), self.toggle_detail, quiet=True, glyph="right"))
            self.body.addWidget(self.detail)
            row.addWidget(self.detail_btn)
        self.summary = "\n".join(part for part in (test, f"{self.windowTitle()}: {label}", " · ".join(filter(None, (name, act, took))), cause, *(f"{key}: {value}" for key, value in values),
                                                   *((heading_of(verdict), verdict["text"], tr("Kaynağı: {}", origin(verdict))) if verdict else ()), *advice, detail) if part)
        self.editable = self.careful = bool(self.look and judged)
        done = button(tr("Kaydet") if self.editable else tr("Tamam"), self.accept, primary=True)
        done.setDefault(True)
        row.addStretch()
        for text, callback, mark in actions:
            row.addWidget(quiet_default(button(text, lambda _=False, callback=callback: (self.accept(), callback()), glyph=mark)))
        row.addWidget(copy_button(self.summary))
        row.addWidget(done)
        self.body.addSpacing(4)
        self.body.addLayout(row)
        done.setFocus()

    def accept(self):
        if self.editable and field_values(self) != self.values:
            try:
                self.judged(*self.look.values())
                self.changed = True
            except (OSError, ValueError, KeyError) as exc:
                notify(self, tr("Yorum kaydedilemedi"), explain(exc), error=True)
                return
        super().accept()

    def show_wanted(self, layout, item):
        row, name = QHBoxLayout(), text_label(item["name"])
        name.setProperty("strong", True)
        row.setSpacing(10)
        if item.get("path"):
            picture = PictureView(item["path"])
            size, ratio = picture.size_of, picture.devicePixelRatioF()
            share = min(scaled(150) / size.width(), scaled(84) / size.height(), 1 / ratio)
            picture.setMinimumSize(1, 1)
            picture.setFixedSize(max(8, round(size.width() * share)), max(8, round(size.height() * share)))
            picture.setAccessibleName(tr("Aranan görsel: {}", item["name"]))
            picture.opened.connect(lambda: show_image(self, item["path"], item["name"]))
            row.addWidget(picture, 0, Qt.AlignmentFlag.AlignTop)
        about = QVBoxLayout()
        about.setSpacing(1)
        about.addWidget(name)
        about.addWidget(soft(tr("Görsel") if item["kind"] == "image" else tr("Nesne")))
        row.addLayout(about, 1)
        layout.addLayout(row)

    def head(self, name, test, about, pill):
        title = self.top.itemAt(0).widget()
        title.setProperty("title", True)
        place, what = QVBoxLayout(), QVBoxLayout()
        self.top.removeWidget(title)
        for column, upper, lower in ((place, muted(test) if test else None, title), (what, big_label(name), muted(about) if about else None)):
            column.setSpacing(1)
            for control in filter(None, (upper, lower)):
                column.addWidget(control)
        divider = QFrame()
        divider.setFixedWidth(1)
        divider.setProperty("divider", True)
        self.top.insertLayout(0, place)
        self.top.insertWidget(1, divider)
        self.top.insertLayout(2, what, 1)
        self.top.insertWidget(3, pill)
        self.top.setSpacing(14)

    def group(self, title, glyph, tone="plain"):
        frame, layout = group_box(title, glyph, tone)
        self.story.addWidget(frame)
        return layout

    def fit(self):
        if self.preview:
            self.balance((self.size() if self.covering else self.screen().availableSize()))
        super().fit()

    def balance(self, area):
        size = self.preview.size_of
        ratio, edges, inner = size.width() / size.height(), scaled(28), scaled(56)
        widest = area.width() - 2 * SPACE - 40 - 12
        tallest = area.height() - 2 * SPACE - scaled(170) - inner - (self.detail.height() if self.detail and not self.detail.isHidden() else 0)
        best = None
        for left in range(scaled(290), scaled(431), scaled(20)):
            need = self.story.totalHeightForWidth(left) if self.story.hasHeightForWidth() else self.left.sizeHint().height()
            width = min(max((need - inner) * ratio, scaled(300) if ratio >= 1 else scaled(180)), scaled(700), widest - left - edges, max(scaled(200), tallest) * ratio)
            gap = abs(need - inner - width / ratio)
            if best is None or gap < best[0] - 4:
                best = gap, left, int(width)
        _, left, width = best
        self.left.setFixedWidth(left)
        self.preview.setFixedSize(width, round(width / ratio))
        self.wanted = left + 12 + width + edges + 42, 0

    def repair_row(self, item, adopt):
        row, name = QHBoxLayout(), text_label(f"“{item['name']}”  ·  {type_name(item['role'])}" + (tr(", aynı yerde, yazısı değişmiş") if item.get("place") else ""))
        control = quiet_default(button(tr("Bunu kullan"), lambda: (self.accept(), adopt(item["locators"]))))
        control.setAccessibleName(tr("Bunu kullan: {}", item["name"]))
        row.setSpacing(8)
        row.addWidget(name, 1)
        row.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    def toggle_detail(self):
        shown = self.detail.isHidden()
        self.detail.setVisible(shown)
        set_glyph(self.detail_btn, "expand" if shown else "right")
        self.fit()


def found_values(step):
    if step.get("message") and isinstance(step.get("expected"), bool) and unmet(step.get("action"), step["expected"], step.get("actual"), step.get("target")):
        return ()
    return ((tr("Beklenen"), str(said(step.get("expected")))), (tr("Bulunan"), str(said(step["actual"])))) if step["status"] == "FAIL" and "actual" in step else ()


def page_info(step):
    return ((tr("Sayfa"), short_address(step["page"])),) if step.get("page") and step["page"] != "about:blank" else ()


def type_name(role):
    return TYPES[ROLES.get(role, "nesne")][0]


def wanted_picture(project, item):
    path = project.path(item["picture"]) if project and item.get("picture") else None
    return str(path) if path and path.is_file() else ""


def told(step, project=None):
    ready = project and step.get("ask") is not None and step.get("screenshot") and report_of(project, step).is_file()
    return {"ask": step.get("ask"), "opinion": step.get("opinion"), "judged": (lambda fine, text: judge(project, step, fine, text)) if ready else None,
            "wanted": [{**item, "path": wanted_picture(project, item)} for item in step.get("wanted") or ()], "verdict": step.get("diagnosis"), "evidence": step.get("evidence"), "inside": step.get("inside") or "", "repairs": step.get("repairs") or ()}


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
            values.append((tr("Kaynağı"), origin(verdict)))
            if verdict["advice"]:
                values.append((tr("Öneri"), verdict["advice"][0]))
        sheet.body.addWidget(cause_card(name, values))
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
    sheet = ResultSheet(parent, name, status, **options)
    sheet.exec()
    return sheet.changed
