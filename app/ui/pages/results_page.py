from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRectF, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLineEdit, QStackedWidget, QVBoxLayout, QWidget

from app.language import folded, tr
from app.projects.project import read_json, slug
from app.projects.run_history import FAILED, delete_run, drop_films, export_run, film_of, films_in, grouped, outcome_of, runs, runs_of, size_text
from automation.labels import status_label
from automation.messages import explain
from automation.reporting import all_steps, moment, stability, stability_text, tally
from app.ui.shell.footer import ElidedLabel
from app.ui.components.film_view import confirm_erase, film_choice, watch
from app.ui.components.picture_view import show_image
from app.ui.components.sheet import ask
from app.ui.steps.result_strip import ResultStrip
from app.ui.steps.step_table import Cell, StepTable
from app.ui.steps.step_trace import duration, result_badge, show_step, step_row, step_shot, trace_table
from app.ui.steps.step_view import RESULTS
from app.ui.components.theme import colors, icon, scaled
from app.ui.components.widgets import Menu, Splitter, blank_page, button, clearable, combo, glyph_button, heading, muted

FILTERS = ((tr("Hepsi"), "all"), (tr("Başarılı"), "passed"), (tr("Başarısız"), "failed"), (tr("Bakılacak"), "review"), (tr("Denemeler hariç"), "full"), (tr("Testi silinenler"), "gone"))
FILES = ((tr("Tek dosya rapor (HTML)"), ".html"), (tr("Rapor ve görüntüler (ZIP)"), ".zip"), (tr("Tablo (CSV)"), ".csv"),
         (tr("JUnit (XML)"), ".xml"), (tr("Ham veri (JSON)"), ".json"))
RECENT, CROWDED = 20, 12
MONTHS = (tr("Ocak"), tr("Şubat"), tr("Mart"), tr("Nisan"), tr("Mayıs"), tr("Haziran"), tr("Temmuz"), tr("Ağustos"), tr("Eylül"), tr("Ekim"), tr("Kasım"), tr("Aralık"))
WEEKDAYS = (tr("Pazartesi"), tr("Salı"), tr("Çarşamba"), tr("Perşembe"), tr("Cuma"), tr("Cumartesi"), tr("Pazar"))


def period(started):
    then, today = datetime.fromisoformat(started).astimezone().date(), datetime.now().astimezone().date()
    age = (today - then).days
    if age < 7:
        name = tr("Bugün") if age < 1 else tr("Dün") if age == 1 else tr("{} {}, {}", then.day, MONTHS[then.month - 1], WEEKDAYS[then.weekday()])
        return f"day:{then.isoformat()}", name
    return f"day:{then:%Y-%m}", f"{MONTHS[then.month - 1]} {then.year}"


def when(started):
    then, now = datetime.fromisoformat(started).astimezone(), datetime.now().astimezone()
    if then.date() == now.date():
        return then.strftime("%H:%M")
    return then.strftime("%d.%m %H:%M" if then.year == now.year else "%d.%m.%Y")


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
        self.studio, self.records, self.shown, self.record, self.report, self.case = studio, [], [], None, None, None
        self.expanded, self.opened, self.lines, self.spans = set(), set(), [], {}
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
        self.list.gutter = 10
        self.list.soften()
        self.list.horizontalHeader().hide()
        self.list.setAccessibleName(tr("Geçmiş çalıştırmalar"))
        self.list.itemSelectionChanged.connect(self.selected)
        self.list.removal.connect(self.remove)
        self.list.setSelectionMode(self.list.SelectionMode.ExtendedSelection)
        self.list.cellClicked.connect(self.clicked)
        self.list.folded.connect(self.clicked)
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
        blank, center, self.blank_title, self.blank_text = blank_page()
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
        self.film_btn = button(tr("Videoyu izle"), self.watch, outline=True, glyph="video")
        self.film_btn.setToolTip(tr("Test çalışırken alınan ekran videosunu açar."))
        self.again_btn = button(tr("Yeniden çalıştır"), self.rerun, glyph="run")
        self.export_btn = button(tr("Dışa aktar"), self.open_exports, outline=True, glyph="save")
        self.more_btn = glyph_button("more", tr("Diğer"), self.open_more)
        self.more_btn.setProperty("tool", True)
        for control in (self.film_btn, self.again_btn, self.export_btn, self.more_btn):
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
        self.steps = trace_table()
        self.steps.inspected.connect(self.inspect)
        self.steps.cellClicked.connect(self.toggle_case)
        self.steps.followed.connect(self.follow)
        self.steps.menu_asked.connect(self.step_menu)
        self.steps.offers_menu = True
        self.steps.links = lambda row: row < len(self.places) and self.places[row][1] is not None and self.report["cases"][self.places[row][0]].get("id") in self.alive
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
        self.alive = {data.get("id") for _, data in self.project.catalog("test_cases")} if self.project else set()
        self.fill(select or (self.record or {}).get("id", ""))

    def show_run(self, identifier):
        with QSignalBlocker(self.search), QSignalBlocker(self.kind):
            self.search.clear()
            self.kind.setCurrentIndex(0)
        self.refresh(identifier)

    def gone(self, record):
        return any(record["ids"]) and not self.alive & set(record["ids"])

    def fits(self, record, kind):
        return {"all": True, "full": not record["trial"], "review": record["waiting"], "gone": self.gone(record)}.get(kind, (record["status"] == "PASS") == (kind == "passed"))

    def fill(self, select=""):
        forced = bool(select)
        query, kind = folded(self.search.text()), self.kind.currentData()
        select = select or (self.record or {}).get("id", "")
        self.shown = [record for record in self.records if query in folded(record["name"]) and self.fits(record, kind)]
        self.lines, spans = [], {}
        for block in grouped(self.shown):
            spans.setdefault(period(block[1][0]["started"]), []).append(block)
        self.divided = len(self.shown) > CROWDED and len(spans) > 1
        searching = bool(query) or kind != "all"
        for index, ((span, _), blocks) in enumerate(spans.items()):
            if self.divided:
                records = [record for _, members in blocks for record in members]
                self.lines.append((records[0], records, span, 0, None))
                if select and any(record["id"] == select for record in records) and forced:
                    self.spans[span] = True
                if not (searching or self.spans.get(span, not index)):
                    continue
            self.add_blocks(blocks, select)
        self.place_lines(select)

    def add_blocks(self, blocks, select):
        for key, members in blocks:
            if len(members) > 1 and any(record["id"] == select for record in members[1:]):
                self.expanded.add(key)
            first = members[0]
            if len(members) == 1 and len(first["names"]) > 1:
                key = f"set:{first['id']}"
                self.lines.append((first, members, key, 0, None))
                if key in self.expanded:
                    self.lines.extend((first, [], None, 1, number) for number in range(len(first["names"])))
                continue
            self.lines.append((first, members, key if len(members) > 1 else None, 0, None))
            if len(members) > 1 and key in self.expanded:
                self.lines.extend((record, [record], None, 1, None) for record in members)

    def place_lines(self, select):
        wanted = self.case if select == (self.record or {}).get("id") else None
        found = [index for index, line in enumerate(self.lines) if line[0]["id"] == select and not self.is_span(line)]
        current = next((index for index in found if wanted is not None and self.lines[index][4] == wanted),
                       next((index for index in found if self.lines[index][2] is None or self.lines[index][2] not in self.expanded or str(self.lines[index][2]).startswith("set:")), next((index for index, line in enumerate(self.lines) if not self.is_span(line)), 0 if self.lines else -1)))
        heads = [index for index, line in enumerate(self.lines) if line[2] is not None and not self.is_span(line)]
        self.list.cards = [(head, next((index for index in range(head + 1, len(self.lines)) if not self.lines[index][3]), len(self.lines)) - 1) for head in heads]
        with QSignalBlocker(self.list):
            self.list.set_rows([((self.line_cell(*line),), None) for line in self.lines], current)
        self.count.setText(tr("{} kayıt", len(self.shown)) if self.shown else "")
        self.selected()

    @staticmethod
    def is_span(line):
        return str(line[2]).startswith("day:")

    def moment_of(self, record):
        text = when(record["started"])
        return text.split()[-1] if self.divided and len(period(record["started"])[0]) > 11 else text

    def line_cell(self, record, members, key, level, number):
        if str(key).startswith("day:"):
            failed = sum(item["status"] in FAILED for item in members)
            parts = [tr("{} çalıştırma", len(members)), *([tr("{} başarısız", failed)] if failed else []), *self.look_parts(*members)]
            following = next((line for line in self.lines[next(index for index, line in enumerate(self.lines) if line[2] == key) + 1:]), None)
            return Cell(period(record["started"])[1], strong=True, sub=" · ".join(parts), fold="open" if following and not self.is_span(following) else "closed")
        if number is not None:
            name, status, took = record["names"][number]
            _, glyph, color, _, _, _ = RESULTS.get(status, RESULTS[""])
            return Cell(name, glyph, tone=color, aside=duration(took), level=1)
        _, glyph, color, _, _, _ = RESULTS.get(record["status"], RESULTS[""])
        plan = tr("Zamanlama: {}", record["plan"]) if record["plan"] else tr("zamanlanmış") if record["source"] == "schedule" else ""
        marks = (*(["video"] if any(item["films"] for item in members or [record]) else []), *(["clock"] if plan else []))
        if str(key).startswith("set:"):
            sub = tr("{} test, {} başarısız", len(record["names"]), record["failed"]) if record["failed"] else tr("{} test", len(record["names"]))
            sub = " · ".join((sub, *self.look_parts(record)))
            return Cell(record["name"], glyph, strong=True, tone=color, sub=sub, fold="open" if key in self.expanded else "closed", marks=marks,
                        aside=self.moment_of(record))
        if key is not None:
            failed = sum(item["status"] in FAILED for item in members)
            parts = [tr("{} deneme", len(members)), *([tr("{} başarısız", failed)] if failed else []), *self.look_parts(*members)]
            return Cell(record["name"], glyph, strong=True, tone=color, sub=" · ".join(parts), fold="open" if key in self.expanded else "closed", marks=marks, aside=self.moment_of(record))
        if level:
            return Cell(self.moment_of(record), glyph, tone=color, level=1, marks=marks, aside=duration(record["duration"]))
        parts = [duration(record["duration"]), *([tr("deneme")] if record["trial"] else []),
                 *([tr("set, {} test", record["cases"])] if record["suite"] else []), *([tr("testi silinmiş")] if self.gone(record) else []), *self.look_parts(record)]
        return Cell(record["name"], glyph, strong=True, tone=color, sub=" · ".join(parts), marks=marks, aside=self.moment_of(record))

    @staticmethod
    def look_parts(*records):
        waiting, flawed = (sum(record[key] for record in records) for key in ("waiting", "flawed"))
        return [*([tr("{} bakılacak", waiting)] if waiting else []), *([tr("{} sorunlu", flawed)] if flawed else [])]

    def clicked(self, row, _=0):
        if QGuiApplication.keyboardModifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            return
        key = self.lines[row][2] if row < len(self.lines) else None
        if key is not None:
            if str(key).startswith("day:"):
                self.spans[key] = row + 1 >= len(self.lines) or self.is_span(self.lines[row + 1])
            else:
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
        if not self.list.rows():
            return
        menu = Menu("", self)
        if len(self.list.rows()) == 1 and self.record:
            menu.addAction(tr("Yeniden çalıştır"), self.rerun).setEnabled(self.again_btn.isEnabled())
            menu.addAction(tr("Sonuç klasörünü aç"), lambda: self.studio.open_external(Path(self.record["path"]).parent))
            menu.addSeparator()
        menu.addAction(tr("Tümünü seç"), self.list.selectAll)
        if not chosen:
            menu.exec(self.list.viewport().mapToGlobal(position))
            return
        self.add_removals(menu)
        menu.exec(self.list.viewport().mapToGlobal(position))

    def add_removals(self, menu):
        chosen = self.chosen()
        films = [film for record in chosen for film in films_in(self.project, record, self.case if record is self.record else None)]
        if films:
            size = size_text(sum(self.project.path(film).stat().st_size for film in films))
            menu.addAction(tr("Yalnız videoyu sil ({})", size) if len(films) == 1 else tr("Yalnız {} videoyu sil ({})", len(films), size), lambda: self.remove_films(films))
        menu.addAction(tr("Seçilen {} sonucu sil", len(chosen)) if len(chosen) > 1 else tr("Sonucu sil"), self.remove)
        if len(chosen) == 1 and not chosen[0]["suite"] and len(set(chosen[0]["ids"])) == 1:
            kin = [record for record in runs_of(self.project, chosen[0]["ids"][0]) if not record["suite"] and len(set(record["ids"])) == 1]
            if len(kin) > 1:
                menu.addAction(tr("Bu testin bütün sonuçlarını sil ({})", len(kin)), lambda: self.remove(kin))

    def remove_films(self, films):
        if confirm_erase(self, len(films)):
            done = self.studio.call(lambda: drop_films(self.project, films) or True)
            self.refresh()
            if done:
                self.studio.footer.message(tr("{} video silindi.", len(films)))

    def selected(self):
        rows = self.list.rows()
        line = self.lines[rows[0]] if len(rows) == 1 and rows[0] < len(self.lines) else (None,) * 5
        span = line if self.is_span(line) else None
        if span:
            line = (None,) * 5
        self.record, self.case = line[0], line[4]
        self.delete_btn.setEnabled(bool(self.chosen()))
        try:
            self.report = read_json(Path(self.record["path"])) if self.record else None
        except (OSError, ValueError):
            self.report = None
        self.opened = {index for index, case in enumerate(self.report["cases"]) if case["status"] in FAILED} if self.report else set()
        self.pages.setCurrentIndex(1 if self.report else 0)
        if self.report:
            self.show_report()
        elif span:
            self.show_blank(period(span[0]["started"])[1], tr("{} çalıştırma. Üstteki çöp kutusu düğmesi veya Delete tuşu hepsini siler.", len(span[1])))
        elif len(rows) > 1:
            self.show_blank(tr("{} sonuç seçildi", len(self.chosen())), tr("Üstteki çöp kutusu düğmesi veya Delete tuşu hepsini siler."))
        elif self.records:
            self.show_blank(tr("Uygun sonuç yok"), tr("Aramayı veya süzgeci değiştir."))
        else:
            self.show_blank(tr("Henüz çalıştırma yok"), tr("Bir testi çalıştırdığında sonucu, adımları ve ekran görüntüleri burada saklanır."))
        self.studio.update_guide()

    def show_blank(self, title, text):
        for control in (self.search, self.kind):
            control.setVisible(bool(self.records))
        self.blank_title.setText(title)
        self.blank_text.setText(text)

    def show_report(self):
        for control in (self.search, self.kind):
            control.show()
        report, record = self.report, self.record
        cases = self.shown_cases()
        alone = self.case is not None and bool(cases)
        self.title.set_text(cases[0][1]["name"] if alone else record["name"])
        parts = [moment(report["started"]), duration(cases[0][1]["duration"] if alone else report["duration"]), *([tr("Set: {}", record["name"])] if alone else []),
                 *([tr("Zamanlama: {}", record["plan"])] if record["plan"] else []),
                 *([tr("Ortam: {}", report["environment"])] if report["environment"] not in {None, "", "local"} else [])]
        if report.get("trial"):
            parts.append(stability_text(stability(report)).rstrip("."))
        elif record["cases"] > 1 and not alone:
            parts.append(tr("{} test, {} başarısız", record["cases"], record["failed"]) if record["failed"] else tr("{} test", record["cases"]))
        if counts := tally([step for _, case in cases for step in all_steps(case)]):
            parts.append(counts)
        parts.extend(self.look_parts(record))
        self.facts.set_text("  ·  ".join(parts))
        same = [entry for entry in self.records if entry["name"] == record["name"]][:RECENT]
        self.trend.show_records(same[::-1])
        self.film_btn.setVisible(bool(self.films()))
        self.set_running(self.studio.is_running())
        self.show_steps()

    def shown_cases(self):
        return [(number, case) for number, case in enumerate(self.report["cases"]) if self.case is None or number == self.case]

    def unchecked(self):
        return bool(self.report) and any(case.get("unchecked") for _, case in self.shown_cases())

    def show_steps(self, current=None):
        rows, self.places, cases = [], [], self.shown_cases()
        for number, case in cases:
            steps, many = all_steps(case), len(cases) > 1
            if many or not steps:
                message = case.get("message") if not steps else ""
                glyph = ("expand" if number in self.opened else "right") if steps else "page"
                counts = "" if not steps else tally(steps)
                rows.append(((Cell(number + 1 if many else ""), Cell(case["name"] + (f"   ·   {counts}" if counts else ""), glyph, strong=True), result_badge(case["status"]),
                              Cell(duration(case["duration"])), Cell("")), ((explain(message), "error"),) if message else None))
                self.places.append((number, None))
            if not many or number in self.opened:
                rows.extend(step_row(self.project, step, int(many)) for step in steps)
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
            step = broken or {"description": case["name"], "status": case["status"], "message": case.get("message"), "duration": case["duration"], "at": 0}
        if show_step(self, self.project, step, case["name"], actions=(*film_choice(self, self.project, case, case["name"], step),
                                                                          *(((tr("Testte göster"), lambda: self.show_in_test(case, step), "follow"),) if case.get("id") else ()))):
            opened = self.opened
            self.refresh()
            self.opened = opened
            self.show_steps(row)

    def films(self):
        return [case for _, case in self.shown_cases() if film_of(self.project, case)]

    def watch(self):
        films = self.films()
        if len(films) == 1:
            self.play(films[0])
        elif films:
            menu = Menu("", self)
            for index, case in enumerate(films, 1):
                menu.addAction(f"{index}.  {case['name']}  ·  {status_label(case['status'])}", lambda case=case: self.play(case))
            menu.exec(self.film_btn.mapToGlobal(self.film_btn.rect().bottomLeft()))

    def play(self, case):
        if watch(self, self.project, case, case["name"]):
            self.refresh()

    def show_in_test(self, case, step=None):
        results = {}
        for item in all_steps(case):
            if item.get("id") and (results.get(item["id"]) or {}).get("status") not in FAILED:
                results[item["id"]] = item
        run, opened, row, height = self.record["id"], set(self.opened), self.steps.currentRow(), self.steps.verticalScrollBar().value()
        self.studio.show_in_test(case["id"], results, outcome_of(case), (step or {}).get("id") or "", lambda: self.come_back(run, opened, row, height))

    def come_back(self, run, opened, row, height):
        self.studio.go_to("results")
        if (self.record or {}).get("id") != run:
            self.show_run(run)
        if (self.record or {}).get("id") == run:
            self.opened = opened
            self.show_steps(row)
            self.steps.verticalScrollBar().setValue(height)
            self.steps.setFocus()

    def follow(self, row):
        number, step = self.places[row]
        self.show_in_test(self.report["cases"][number], step)

    def step_menu(self, row, point):
        number, step = self.places[row]
        case, menu = self.report["cases"][number], Menu(parent=self)
        if case.get("id") in self.alive:
            menu.addAction(icon("follow", colors()["muted"]), tr("Testte bu adıma git") if step else tr("Testi aç"), lambda: self.show_in_test(case, step))
        menu.addAction(icon("results", colors()["muted"]), tr("Sonucun ayrıntısı"), lambda: self.inspect(row))
        for label, callback, glyph in film_choice(self, self.project, case, case["name"], step):
            menu.addAction(icon(glyph, colors()["muted"]), label, callback)
        if step and step_shot(self.project, step):
            menu.addAction(icon("image", colors()["muted"]), tr("Ekran görüntüsünü büyüt"), lambda: self.open_shot(row))
        menu.exec(point)

    def failure_title(self, problem):
        number, step = self.places[problem.row]
        name = self.report["cases"][number]["name"] if len(self.report["cases"]) > 1 else ""
        return "  ·  ".join(part for part in (name, problem.title if step else problem.text) if part)

    def open_shot(self, row):
        step = self.places[row][1]
        if step and (path := step_shot(self.project, step)):
            show_image(self, path, tr("{}. adımın ekran görüntüsü", step.get("index") or row + 1))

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
        self.add_removals(menu)
        menu.exec(self.more_btn.mapToGlobal(self.more_btn.rect().bottomLeft()))

    def open_file(self):
        self.studio.open_external(Path(self.record["path"]).with_suffix(".html"))

    def export(self, suffix):
        name = slug(f"{self.record['name']} {moment(self.record['started'])}")
        path, _ = QFileDialog.getSaveFileName(self, tr("Sonucu dışa aktar"), name + suffix, f"*{suffix}")
        if path and self.studio.call(lambda: export_run(self.project, self.record, Path(path).with_suffix(suffix))):
            self.studio.message(tr("Sonuç kaydedildi · {}", Path(path).with_suffix(suffix).name))

    def rerun(self):
        self.studio.run(cases=list(dict.fromkeys(case["id"] for _, case in self.shown_cases() if case.get("id"))))

    def remove(self, records=None):
        chosen = records or self.chosen()
        if not chosen or not ask(self, tr("Sonucu sil"), tr("“{}” sonucu, görüntüleri ve videoları silinsin mi? Bu işlem geri alınamaz.", chosen[0]["name"]) if len(chosen) == 1 else
                                 tr("Seçilen {} sonuç, görüntüleri ve videoları silinsin mi? Bu işlem geri alınamaz.", len(chosen)), tr("Sil"), tr("Vazgeç"), danger=True):
            return
        first, gone = self.list.rows()[0], {record["id"] for record in chosen}
        done = self.studio.call(lambda: [delete_run(self.project, record) for record in chosen])
        following = next((line[0]["id"] for line in (*self.lines[first:], *reversed(self.lines[:first])) if line[0]["id"] not in gone), "")
        self.record = None
        self.refresh(following)
        if done:
            self.studio.footer.message(tr("{} sonuç silindi.", len(chosen)))

    def set_running(self, running):
        missing = bool(self.record) and self.gone(self.record)
        self.again_btn.setEnabled(not running and not missing)
        self.again_btn.setToolTip(tr("Bu test silinmiş, yeniden çalıştırılamaz.") if missing else "F5")

