from pathlib import Path

from PySide6.QtCore import QRectF, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QStackedWidget, QVBoxLayout, QWidget

from automation.errors import difference
from app.language import tr
from app.projects.project import read_json, slug
from app.projects.run_history import FAILED, delete_run, export_run, grouped, runs
from automation.messages import explain
from automation.reporting import all_steps, moment, stability, stability_text, tally
from app.ui.shell.footer import ElidedLabel
from app.ui.components.picture_view import show_image
from app.ui.components.sheet import ask
from app.ui.steps.result_sheet import found_values, page_info, show_result, told
from app.ui.steps.result_strip import ResultStrip
from app.ui.steps.step_table import Cell, StepTable, badge_width
from app.ui.steps.step_view import RESULTS, decimal
from app.ui.components.theme import colors, scaled
from app.ui.components.widgets import Menu, Splitter, button, clearable, combo, glyph_button, heading, muted

FILTERS = ((tr("Hepsi"), "all"), (tr("Başarılı"), "passed"), (tr("Başarısız"), "failed"), (tr("Denemeler hariç"), "full"))
FILES = ((tr("Tek dosya rapor (HTML)"), ".html"), (tr("Rapor ve görüntüler (ZIP)"), ".zip"), (tr("Tablo (CSV)"), ".csv"),
         (tr("JUnit (XML)"), ".xml"), (tr("Ham veri (JSON)"), ".json"))
RECENT = 20


def duration(value):
    whole = round(float(value))
    return tr("{} dk {} sn", *divmod(whole, 60)) if whole >= 60 else tr("{} sn", decimal(round(float(value), 1)))


def result_badge(status):
    label, glyph, color, _, _, background = RESULTS.get(status, RESULTS[""])
    return Cell(label, glyph, color, badge=background)


class Trend(QWidget):
    def __init__(self):
        super().__init__()
        self.records = []
        self.setFixedHeight(scaled(22))

    def show_records(self, records):
        self.records = records
        passed = sum(record["status"] == "PASS" for record in records)
        text = tr("Son {} çalıştırmanın {} tanesi başarılı", len(records), passed)
        self.setAccessibleName(text)
        self.setToolTip(text)
        self.setFixedWidth(max(1, len(records) * scaled(10)))
        self.update()

    def paintEvent(self, event):
        painter, palette = QPainter(self), colors()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        for index, record in enumerate(self.records):
            color = "success" if record["status"] == "PASS" else "error" if record["status"] in FAILED else "faint"
            height = self.height() if color == "success" else self.height() * .6
            painter.setBrush(QColor(palette[color]))
            painter.drawRoundedRect(QRectF(index * scaled(10), self.height() - height, scaled(6), height), 2, 2)
        painter.end()


class ResultsPage(QWidget):
    def __init__(self, studio):
        super().__init__()
        self.studio, self.records, self.shown, self.record, self.report = studio, [], [], None, None
        self.expanded, self.opened, self.lines = set(), set(), []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 9, 16, 8)
        split = Splitter()
        outer.addWidget(split)
        split.addWidget(self.build_list())
        split.addWidget(self.build_detail())
        split.setStretchFactor(1, 1)
        split.setSizes([330, 860])
        self.refresh()

    def build_list(self):
        side = QFrame()
        side.setProperty("panel", True)
        side.setMinimumWidth(250)
        layout = QVBoxLayout(side)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(15, 10, 14, 8)
        top.setSpacing(6)
        top.addWidget(heading(tr("Çalıştırmalar")))
        self.count = muted("")
        top.addWidget(self.count)
        top.addStretch()
        self.plan_btn = glyph_button("calendar", tr("Zamanlı testler"), lambda: self.studio.open_schedules())
        self.delete_btn = glyph_button("trash", tr("Seçilenleri sil"), self.remove)
        for control in (self.plan_btn, self.delete_btn):
            control.setProperty("tool", True)
            top.addWidget(control)
        layout.addLayout(top)
        row = QHBoxLayout()
        row.setContentsMargins(14, 0, 14, 10)
        row.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Test ara"))
        self.search.setAccessibleName(tr("Sonuç ara"))
        clearable(self.search)
        self.search.textChanged.connect(lambda *_: self.fill())
        self.kind = combo()
        self.kind.setAccessibleName(tr("Sonuca göre süz"))
        for label, value in FILTERS:
            self.kind.addItem(label, value)
        self.kind.currentIndexChanged.connect(lambda *_: self.fill())
        row.addWidget(self.search, 1)
        row.addWidget(self.kind)
        layout.addLayout(row)
        self.list = StepTable([tr("Çalıştırma")], (0,), lines=2)
        self.list.locked = True
        self.list.setDragEnabled(False)
        self.list.gutter = 14
        self.list.horizontalHeader().hide()
        self.list.setAccessibleName(tr("Geçmiş çalıştırmalar"))
        self.list.itemSelectionChanged.connect(self.selected)
        self.list.removal.connect(self.remove)
        self.list.setSelectionMode(self.list.SelectionMode.ExtendedSelection)
        self.list.cellClicked.connect(self.clicked)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.list_menu)
        layout.addWidget(self.list, 1)
        return side

    def build_detail(self):
        panel = QFrame()
        panel.setProperty("panel", True)
        holder = QVBoxLayout(panel)
        holder.setContentsMargins(1, 1, 1, 1)
        self.pages = QStackedWidget()
        holder.addWidget(self.pages)
        blank = QWidget()
        center = QVBoxLayout(blank)
        center.setContentsMargins(36, 28, 36, 28)
        center.setSpacing(10)
        self.blank_title, self.blank_text = QLabel(), QLabel()
        for label, look in ((self.blank_title, "hero"), (self.blank_text, "lead")):
            label.setProperty(look, True)
            label.setWordWrap(True)
            center.addWidget(label)
        center.addStretch()
        self.pages.addWidget(blank)
        detail = QWidget()
        layout = QVBoxLayout(detail)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(18, 12, 12, 4)
        top.setSpacing(8)
        self.title = ElidedLabel()
        self.title.setProperty("title", True)
        top.addWidget(self.title, 1)
        self.again_btn = button(tr("Yeniden çalıştır"), self.rerun, glyph="run")
        self.export_btn = button(tr("Dışa aktar"), self.open_exports, outline=True, glyph="save")
        self.more_btn = glyph_button("more", tr("Diğer"), self.open_more)
        self.more_btn.setProperty("tool", True)
        for control in (self.again_btn, self.export_btn, self.more_btn):
            top.addWidget(control)
        layout.addLayout(top)
        facts = QHBoxLayout()
        facts.setContentsMargins(18, 0, 18, 12)
        facts.setSpacing(12)
        self.facts = ElidedLabel()
        self.facts.setProperty("muted", True)
        self.trend = Trend()
        facts.addWidget(self.facts, 1)
        facts.addWidget(self.trend)
        layout.addLayout(facts)
        self.steps = StepTable([tr("Sıra"), tr("Adım"), tr("Sonuç"), tr("Süre"), tr("Görüntü")], (78, 0, badge_width({look[0] for look in RESULTS.values()}), 86, 110))
        self.steps.locked = self.steps.inspectable = True
        self.steps.inspected.connect(self.inspect)
        self.steps.cellClicked.connect(self.toggle_case)
        self.steps.setDragEnabled(False)
        self.steps.setAccessibleName(tr("Çalışan adımlar"))
        layout.addWidget(self.steps, 1)
        self.failure = ResultStrip(self.steps, self.failure_title)
        self.steps.opened.connect(self.open_shot)
        layout.addWidget(self.failure)
        self.pages.addWidget(detail)
        return panel

    @property
    def project(self):
        return self.studio.project

    def refresh(self, select=""):
        self.root = self.studio.project_root()
        self.records = runs(self.project) if self.project else []
        self.fill(select or (self.record or {}).get("id", ""))

    def show_run(self, identifier):
        with QSignalBlocker(self.search), QSignalBlocker(self.kind):
            self.search.clear()
            self.kind.setCurrentIndex(0)
        self.refresh(identifier)

    def fill(self, select=""):
        query, kind = self.search.text().casefold(), self.kind.currentData()
        select = select or (self.record or {}).get("id", "")
        self.shown = [record for record in self.records if query in record["name"].casefold()
                      and (kind == "all" or (not record["trial"] if kind == "full" else (record["status"] == "PASS") == (kind == "passed")))]
        self.lines = []
        for key, members in grouped(self.shown):
            if len(members) > 1 and any(record["id"] == select for record in members[1:]):
                self.expanded.add(key)
            self.lines.append((members[0], members, key if len(members) > 1 else None, 0))
            if len(members) > 1 and key in self.expanded:
                self.lines.extend((record, [record], None, 1) for record in members)
        current = next((index for index, (record, _, key, _) in enumerate(self.lines) if record["id"] == select and (key is None or key not in self.expanded)),
                       0 if self.lines else -1)
        with QSignalBlocker(self.list):
            self.list.set_rows([((self.line_cell(*line),), None) for line in self.lines], current)
        self.count.setText(tr("{} kayıt", len(self.shown)) if self.shown else "")
        self.selected()

    def line_cell(self, record, members, key, level):
        if key is not None:
            failed = sum(item["status"] in FAILED for item in members)
            parts = [tr("{} deneme", len(members)), *([tr("{} başarısız", failed)] if failed else []), moment(record["started"])]
            return Cell(record["name"], "expand" if key in self.expanded else "right", strong=True, tone="muted", sub=" · ".join(parts))
        _, glyph, color, _, _, _ = RESULTS.get(record["status"], RESULTS[""])
        parts = [moment(record["started"]), duration(record["duration"]), *([tr("deneme")] if record["trial"] and not level else []),
                 *([tr("zamanlanmış")] if record["source"] == "schedule" else []), *([tr("set, {} test", record["cases"])] if record["suite"] else [])]
        return Cell(record["name"], glyph, strong=not level, tone=color, sub=" · ".join(parts), level=level)

    def clicked(self, row, _=0):
        if QGuiApplication.keyboardModifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            return
        key = self.lines[row][2] if row < len(self.lines) else None
        if key is not None:
            self.expanded ^= {key}
            place = self.list.verticalScrollBar().value()
            self.fill()
            with QSignalBlocker(self.list):
                self.list.selectRow(row)
            self.list.verticalScrollBar().setValue(place)
            self.selected()

    def chosen(self):
        return list({record["id"]: record for row in self.list.rows() if row < len(self.lines) for record in self.lines[row][1]}.values())

    def list_menu(self, position):
        chosen = self.chosen()
        if not chosen:
            return
        menu = Menu("", self)
        if len(self.list.rows()) == 1:
            menu.addAction(tr("Yeniden çalıştır"), self.rerun).setEnabled(self.again_btn.isEnabled())
            menu.addAction(tr("Sonuç klasörünü aç"), lambda: self.studio.open_external(Path(self.record["path"]).parent))
            menu.addSeparator()
        menu.addAction(tr("Tümünü seç"), self.list.selectAll)
        menu.addAction(tr("Seçilen {} sonucu sil", len(chosen)) if len(chosen) > 1 else tr("Sonucu sil"), self.remove)
        menu.exec(self.list.viewport().mapToGlobal(position))

    def selected(self):
        rows = self.list.rows()
        self.record = self.lines[rows[0]][0] if len(rows) == 1 and rows[0] < len(self.lines) else None
        self.delete_btn.setEnabled(bool(rows))
        try:
            self.report = read_json(Path(self.record["path"])) if self.record else None
        except (OSError, ValueError):
            self.report = None
        self.opened = {index for index, case in enumerate(self.report["cases"]) if case["status"] in FAILED} if self.report else set()
        self.pages.setCurrentIndex(1 if self.report else 0)
        if self.report:
            self.show_report()
        elif len(rows) > 1:
            self.show_blank(tr("{} sonuç seçildi", len(self.chosen())), tr("Üstteki çöp kutusu düğmesi veya Delete tuşu hepsini siler."))
        elif self.records:
            self.show_blank(tr("Uygun sonuç yok"), tr("Aramayı veya süzgeci değiştir."))
        else:
            self.show_blank(tr("Henüz çalıştırma yok"), tr("Bir testi çalıştırdığında sonucu, adımları ve ekran görüntüleri burada saklanır."))
        self.studio.update_guide()

    def show_blank(self, title, text):
        self.blank_title.setText(title)
        self.blank_text.setText(text)

    def show_report(self):
        report, record = self.report, self.record
        self.title.set_text(record["name"])
        parts = [moment(report["started"]), duration(report["duration"]),
                 *([tr("Ortam: {}", report["environment"])] if report["environment"] not in {None, "", "local"} else [])]
        if report.get("trial"):
            parts.append(stability_text(stability(report)).rstrip("."))
        elif record["cases"] > 1:
            parts.append(tr("{} test, {} başarısız", record["cases"], record["failed"]) if record["failed"] else tr("{} test", record["cases"]))
        if counts := tally([step for case in report["cases"] for step in all_steps(case)]):
            parts.append(counts)
        self.facts.set_text("  ·  ".join(parts))
        same = [entry for entry in self.records if entry["name"] == record["name"]][:RECENT]
        self.trend.show_records(same[::-1])
        self.show_steps()

    def show_steps(self, current=None):
        rows, self.places, cases = [], [], self.report["cases"]
        for number, case in enumerate(cases):
            steps, many = all_steps(case), len(cases) > 1
            if many or not steps:
                message = case.get("message") if not steps else ""
                glyph = ("expand" if number in self.opened else "right") if steps else "page"
                counts = "" if not steps else tally(steps)
                rows.append(((Cell(number + 1 if many else ""), Cell(case["name"] + (f"   ·   {counts}" if counts else ""), glyph, strong=True), result_badge(case["status"]),
                              Cell(duration(case["duration"])), Cell("")), ((explain(message), "error"),) if message else None))
                self.places.append((number, None))
            if not many or number in self.opened:
                rows.extend(self.step_row(step, int(many)) for step in steps)
                self.places.extend((number, step) for step in steps)
        failed = next((index for index, (cells, note) in enumerate(rows) if note), -1)
        self.steps.set_rows(rows, failed if current is None else current)
        if failed < 0 and current is None:
            self.steps.scrollToTop()

    def toggle_case(self, row, column):
        number, step = self.places[row] if row < len(self.places) else (0, True)
        if step is None and column != 2 and all_steps(self.report["cases"][number]):
            self.opened ^= {number}
            place = self.steps.verticalScrollBar().value()
            self.show_steps(row)
            self.steps.verticalScrollBar().setValue(place)

    def inspect(self, row):
        number, step = self.places[row]
        case = self.report["cases"][number]
        if step is None:
            broken = next((item for item in all_steps(case) if item["status"] in FAILED), None)
            step = broken or {"description": case["name"], "status": case["status"], "message": case.get("message"), "duration": case["duration"]}
        show_result(self, step["description"], step["status"], number=step.get("index") or "", message=step.get("message") or "", values=found_values(step), test=case["name"], seconds=step.get("duration"), info=page_info(step), **told(step),
                    shot=self.shot(step))

    def failure_title(self, problem):
        number, step = self.places[problem.row]
        name = self.report["cases"][number]["name"] if len(self.report["cases"]) > 1 else ""
        return "  ·  ".join(part for part in (name, problem.title if step else problem.text) if part)

    def open_shot(self, row):
        step = self.places[row][1]
        if step and (path := self.shot(step)):
            show_image(self, path, tr("{}. adımın ekran görüntüsü", step.get("index") or row + 1))

    def shot(self, step):
        path = self.project.path(step["screenshot"]) if step.get("screenshot") else None
        return str(path) if path and path.is_file() else ""

    def step_row(self, step, level=0):
        note = explain(step["message"]) if step.get("message") else ""
        if not note and step["status"] == "FAIL":
            note = difference(step.get("expected"), step.get("actual"))
        cells = (Cell(step.get("index") or "", level=level), Cell(step["description"], strong=bool(note), level=level), result_badge(step["status"]), Cell(duration(step["duration"]) if step.get("duration") is not None else ""),
                 Cell("", picture=self.shot(step)))
        return cells, ((note, "error" if step["status"] in FAILED else "text"),) if note else None

    def open_exports(self):
        menu = Menu("", self)
        for label, suffix in FILES:
            menu.addAction(label, lambda suffix=suffix: self.export(suffix))
        menu.exec(self.export_btn.mapToGlobal(self.export_btn.rect().bottomLeft()))

    def open_more(self):
        menu = Menu("", self)
        menu.addAction(tr("Raporu tarayıcıda aç"), self.open_file)
        menu.addAction(tr("Sonuç klasörünü aç"), lambda: self.studio.open_external(Path(self.record["path"]).parent))
        menu.addSeparator()
        menu.addAction(tr("Seçilen {} sonucu sil", len(self.chosen())) if len(self.chosen()) > 1 else tr("Sonucu sil"), self.remove)
        menu.exec(self.more_btn.mapToGlobal(self.more_btn.rect().bottomLeft()))

    def open_file(self):
        self.studio.open_external(Path(self.record["path"]).with_suffix(".html"))

    def export(self, suffix):
        name = slug(f"{self.record['name']} {moment(self.record['started'])}")
        path, _ = QFileDialog.getSaveFileName(self, tr("Sonucu dışa aktar"), name + suffix, f"*{suffix}")
        if path and self.studio.call(lambda: export_run(self.project, self.record, Path(path).with_suffix(suffix))):
            self.studio.message(tr("Sonuç kaydedildi · {}", Path(path).with_suffix(suffix).name))

    def rerun(self):
        self.studio.run(cases=list(dict.fromkeys(case["id"] for case in self.report["cases"] if case.get("id"))))

    def remove(self):
        chosen = self.chosen()
        if not chosen or not ask(self, tr("Sonucu sil"), tr("“{}” sonucu ve ekran görüntüleri silinsin mi? Bu işlem geri alınamaz.", chosen[0]["name"]) if len(chosen) == 1 else
                                 tr("Seçilen {} sonuç ve ekran görüntüleri silinsin mi? Bu işlem geri alınamaz.", len(chosen)), tr("Sil"), tr("Vazgeç"), danger=True):
            return
        first, gone = self.list.rows()[0], {record["id"] for record in chosen}
        self.studio.call(lambda: [delete_run(self.project, record) for record in chosen])
        following = next((line[0]["id"] for line in (*self.lines[first:], *reversed(self.lines[:first])) if line[0]["id"] not in gone), "")
        self.record = None
        self.refresh(following)
        self.studio.footer.message(tr("{} sonuç silindi.", len(chosen)))

    def set_running(self, running):
        self.again_btn.setEnabled(not running)

