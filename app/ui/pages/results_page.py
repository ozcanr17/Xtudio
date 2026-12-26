from pathlib import Path

from PySide6.QtCore import QRectF, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLineEdit, QStackedWidget, QVBoxLayout, QWidget

from app.language import tr
from app.projects.project import read_json, slug
from app.projects.run_history import FAILED, delete_run, export_run, runs
from automation.messages import explain
from automation.reporting import all_steps, moment, tally
from app.ui.shell.footer import ElidedLabel
from app.ui.components.sheet import ask
from app.ui.steps.step_table import Cell, StepTable, badge_width
from app.ui.steps.step_view import RESULTS
from app.ui.components.theme import colors, scaled
from app.ui.components.widgets import Menu, Splitter, button, clearable, combo, glyph_button, heading, muted

FILTERS = ((tr("Hepsi"), "all"), (tr("Başarılı"), "passed"), (tr("Başarısız"), "failed"))
FILES = ((tr("Tek dosya rapor (HTML)"), ".html"), (tr("Rapor ve görüntüler (ZIP)"), ".zip"), (tr("Tablo (CSV)"), ".csv"),
         (tr("JUnit (XML)"), ".xml"), (tr("Ham veri (JSON)"), ".json"))
RECENT = 20


def duration(value):
    whole = round(float(value))
    return tr("{} dk {} sn", *divmod(whole, 60)) if whole >= 60 else tr("{} sn", round(float(value), 1))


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
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 8)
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
        top.addWidget(heading(tr("Çalıştırmalar")), 1)
        self.count = muted("")
        top.addWidget(self.count)
        layout.addLayout(top)
        row = QHBoxLayout()
        row.setContentsMargins(14, 0, 14, 10)
        row.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Test adına göre ara"))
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
        center.setSpacing(8)
        center.addStretch()
        self.blank_title, self.blank_text = heading(""), muted("")
        for label in (self.blank_title, self.blank_text):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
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
        self.steps = StepTable([tr("Sıra"), tr("Adım"), tr("Sonuç"), tr("Süre"), tr("Görüntü")], (60, 0, badge_width({look[0] for look in RESULTS.values()}), 86, 110))
        self.steps.locked = True
        self.steps.setDragEnabled(False)
        self.steps.setAccessibleName(tr("Çalışan adımlar"))
        layout.addWidget(self.steps, 1)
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
                      and (kind == "all" or (record["status"] == "PASS") == (kind == "passed"))]
        rows = []
        for record in self.shown:
            _, glyph, color, _, _, _ = RESULTS.get(record["status"], RESULTS[""])
            rows.append(((Cell(record["name"], glyph, strong=True, tone=color, sub=f"{moment(record['started'])} · {duration(record['duration'])}"),), None))
        current = next((index for index, record in enumerate(self.shown) if record["id"] == select), 0 if rows else -1)
        with QSignalBlocker(self.list):
            self.list.set_rows(rows, current)
        self.count.setText(str(len(self.shown)) if self.shown else "")
        self.selected()

    def selected(self):
        rows = self.list.rows()
        self.record = self.shown[rows[0]] if rows and rows[0] < len(self.shown) else None
        try:
            self.report = read_json(Path(self.record["path"])) if self.record else None
        except (OSError, ValueError):
            self.report = None
        self.pages.setCurrentIndex(1 if self.report else 0)
        if self.report:
            self.show_report()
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
        if record["cases"] > 1:
            parts.append(tr("{} test, {} başarısız", record["cases"], record["failed"]) if record["failed"] else tr("{} test", record["cases"]))
        if counts := tally([step for case in report["cases"] for step in all_steps(case)]):
            parts.append(counts)
        self.facts.set_text("  ·  ".join(parts))
        same = [entry for entry in self.records if entry["name"] == record["name"]][:RECENT]
        self.trend.show_records(same[::-1])
        rows = []
        for case in report["cases"]:
            steps = all_steps(case)
            if len(report["cases"]) > 1 or not steps:
                message = case.get("message") if not steps else ""
                rows.append(((Cell(""), Cell(case["name"], "page", "focus", strong=True), result_badge(case["status"]), Cell(duration(case["duration"])), Cell("")),
                             ((explain(message), "error"),) if message else None))
            rows.extend(self.step_row(step) for step in steps)
        failed = next((index for index, (cells, note) in enumerate(rows) if note), -1)
        self.steps.set_rows(rows, failed)
        if failed < 0:
            self.steps.scrollToTop()

    def step_row(self, step):
        note = explain(step["message"]) if step.get("message") else ""
        if not note and step["status"] == "FAIL":
            note = tr("Beklenen: {}. Bulunan: {}", step.get("expected"), step.get("actual"))
        shot = self.project.path(step["screenshot"]) if step.get("screenshot") else None
        cells = (Cell(step.get("index") or ""), Cell(step["description"], strong=bool(note)), result_badge(step["status"]), Cell(duration(step["duration"]) if step.get("duration") is not None else ""),
                 Cell("", picture=str(shot)) if shot and shot.is_file() else Cell(""))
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
        menu.addAction(tr("Sonucu sil"), self.remove)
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
        if not self.record or not ask(self, tr("Sonucu sil"), tr("“{}” sonucu ve ekran görüntüleri silinsin mi? Bu işlem geri alınamaz.", self.record["name"]),
                                      tr("Sil"), tr("Vazgeç"), danger=True):
            return
        self.studio.call(lambda: delete_run(self.project, self.record))
        self.refresh()

    def set_running(self, running):
        self.again_btn.setEnabled(not running)

