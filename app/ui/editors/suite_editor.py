import time
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from app.language import alphabetic, tr
from app.projects.project import read_json
from app.projects.run_history import outcome_of, runs
from app.ui.components.theme import colors, icon, scaled
from app.ui.components.widgets import CodeEdit, Menu, button, combo, format_json, glyph_button, heading, muted
from app.ui.editors.case_editor import CaseHeader
from app.ui.editors.editors import Editor, parsed
from app.ui.editors.run_fields import CAPTION, RunFields
from app.ui.objects.object_panel import line, scroll_area
from app.ui.components.film_view import film_choice
from app.ui.components.picture_view import show_image
from app.ui.steps.result_sheet import found_values, page_info, show_result, told
from app.ui.steps.result_strip import ResultStrip
from app.ui.steps.step_table import Cell, StepTable, badge_width
from app.ui.steps.step_view import RESULTS, TestNames, kind, shown_status
from automation.labels import span
from automation.messages import explain

FAILED = {"FAIL", "ERROR", "BLOCKED"}
KNOWN = {"id", "name", "cases", "stop_on_failure", "repeat", "environment", "run"}
TONES = {"PASS": "success", "FAIL": "error", "ERROR": "error", "BLOCKED": "error", "RUNNING": "focus", "PAUSED": "next"}


class Progress(QWidget):
    def __init__(self):
        super().__init__()
        self.states = []
        self.setFixedHeight(scaled(6))

    def show_states(self, states):
        self.states = states
        self.update()

    def paintEvent(self, event):
        painter, palette, gap = QPainter(self), colors(), 3
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        width = (self.width() - gap * (len(self.states) - 1)) / max(1, len(self.states))
        for index, status in enumerate(self.states):
            painter.setBrush(QColor(palette[TONES.get(status, "surface")]))
            painter.drawRoundedRect(QRectF(index * (width + gap), 0, max(1, width), self.height()), 3, 3)
        painter.end()


class SuiteEditor(Editor):
    open_requested = Signal(str)
    schedule_requested = Signal()

    def __init__(self, project, relative, inspector=None):
        super().__init__(project, relative)
        self.data = read_json(project.path(relative))
        self.inspector, self.locked, self.running = inspector, False, False
        self.cases = list(self.data.get("cases", []))
        self.progress, self.outcomes, self.expanded, self.places = {}, {}, set(), []
        self.reread()
        self.names = TestNames(project, inspector) if inspector else None
        self.current, self.started, self.finished = "", 0, 0
        self.layout.setContentsMargins(0, 0, 0, 0)
        panel = QFrame()
        panel.setProperty("panel", True)
        content = QVBoxLayout(panel)
        content.setContentsMargins(1, 1, 1, 1)
        content.setSpacing(0)
        self.header = CaseHeader(self.data["name"], self.open_menu, lambda: None)
        content.addWidget(self.header)
        self.strip = QWidget()
        box = QVBoxLayout(self.strip)
        box.setContentsMargins(16, 0, 16, 12)
        box.setSpacing(8)
        self.summary = muted("")
        self.summary.setWordWrap(True)
        self.bar = Progress()
        box.addWidget(self.summary)
        box.addWidget(self.bar)
        content.addWidget(self.strip)
        content.addWidget(line())
        self.pages, self.group = QStackedWidget(), QButtonGroup(self)
        content.addWidget(self.pages, 1)
        self.pages.addWidget(self.build_tests())
        self.pages.addWidget(self.build_settings())
        for index, (label, side) in enumerate(((tr("Testler"), "first"), (tr("Ayarlar"), "last"))):
            control = button(label, lambda _=False, index=index: self.show_page(index))
            control.setCheckable(True)
            control.setProperty("segment", side)
            control.setChecked(not index)
            self.group.addButton(control, index)
            self.header.views.addWidget(control)
        self.layout.addWidget(panel)
        self.clock = QTimer(self, interval=1000)
        self.clock.timeout.connect(self.show_summary)
        self.restore()
        self.refresh()

    def build_tests(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        row = QHBoxLayout()
        row.setContentsMargins(15, 8, 10, 8)
        row.setSpacing(4)
        row.addWidget(heading(tr("Setteki testler")))
        row.addSpacing(6)
        self.count = muted("")
        row.addWidget(self.count)
        row.addStretch()
        self.up_btn = glyph_button("up", tr("Yukarı taşı"), lambda: self.shift(-1))
        self.down_btn = glyph_button("down", tr("Aşağı taşı"), lambda: self.shift(1))
        self.remove_btn = glyph_button("trash", tr("Setten çıkar"), self.remove)
        for control in (self.up_btn, self.down_btn, self.remove_btn):
            control.setProperty("tool", True)
            row.addWidget(control)
        row.addSpacing(8)
        self.add_btn = button(tr("Test ekle"), self.open_add, outline=True, glyph="add")
        row.addWidget(self.add_btn)
        layout.addLayout(row)
        layout.addWidget(line())
        self.empty = muted(tr("Bu sette henüz test yok. Test ekle düğmesiyle projendeki testlerden seç, set çalışınca hepsi sırayla koşar."))
        self.empty.setWordWrap(True)
        self.empty.setContentsMargins(24, 24, 24, 24)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self.empty, 1)
        self.table = StepTable([tr("Sıra"), tr("Test"), tr("İlerleme"), tr("Sonuç"), tr("Süre"), tr("Görüntü")],
                               (74, 0, 0, badge_width({look[0] for look in RESULTS.values()}), 92, 92))
        self.table.setAccessibleName(tr("Setteki testler"))
        self.table.inspectable, self.table.stoppable = True, False
        self.table.cellClicked.connect(self.toggle)
        self.table.cellDoubleClicked.connect(self.open_case)
        self.table.inspected.connect(self.inspect)
        self.table.followed.connect(self.follow)
        self.table.menu_asked.connect(self.step_menu)
        self.table.offers_menu = True
        self.table.links = lambda row: not self.locked and row < len(self.places) and self.places[row][1] is not None and self.cases[self.places[row][0]] in self.known
        self.table.moved.connect(self.drag)
        self.table.shifted.connect(self.shift)
        self.table.removal.connect(self.remove)
        self.table.itemSelectionChanged.connect(self.update_bar)
        layout.addWidget(self.table, 1)
        layout.addWidget(ResultStrip(self.table, self.failure_title))
        return page

    def show_page(self, index):
        self.pages.setCurrentIndex(index)
        self.strip.setVisible(not index)

    def build_settings(self):
        page, body = QWidget(), QWidget()
        outer = QHBoxLayout(page)
        outer.setContentsMargins(20, 16, 20, 16)
        body.setMaximumWidth(scaled(1160))
        outer.addWidget(body, 100)
        outer.addStretch(1)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.name = QLineEdit(self.data["name"])
        self.repeat = QSpinBox()
        self.repeat.setRange(1, 1000)
        self.repeat.setValue(int(self.data.get("repeat", 1)))
        self.environment = combo()
        for name in ("local", *sorted({path.stem for path in self.project.path("variables/environments").glob("*.json")} - {"local"})):
            self.environment.addItem(tr("Varsayılan") if name == "local" else name, name)
        self.environment.setCurrentIndex(max(0, self.environment.findData(self.data.get("environment", "local"))))
        for label, field in ((tr("Set adı"), self.name), (tr("Set kaç kez çalışsın"), self.repeat), (tr("Ortam"), self.environment)):
            if field is self.environment and field.count() < 2:
                continue
            row, caption = QHBoxLayout(), QLabel(label)
            caption.setBuddy(field)
            field.setAccessibleName(label)
            caption.setFixedWidth(CAPTION)
            row.setSpacing(16)
            row.addWidget(caption)
            field.setMaximumWidth(scaled(340))
            row.addWidget(field, 1)
            row.addStretch()
            layout.addLayout(row)
        self.halt = QCheckBox(tr("Bir test başarısız olunca seti durdur"))
        self.halt.setChecked(bool(self.data.get("stop_on_failure")))
        layout.addWidget(self.halt)
        layout.addSpacing(6)
        layout.addWidget(line())
        self.run_fields = RunFields(self.inspector.studio.settings, self.data.get("run") or {}, wide=True, project=self.project)
        layout.addWidget(self.run_fields)
        note = muted(tr("Setteki bütün testlere uygulanır. Kendi ayarı olan testte o testin ayarı geçerlidir."))
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addSpacing(6)
        layout.addWidget(heading(tr("Gelişmiş ayarlar")))
        layout.addWidget(muted(tr("Etiketle seçim (tags), değişkenler (variables), hazırlık ve kapanış adımları (setup, teardown).")))
        self.details = CodeEdit(format_json({key: value for key, value in self.data.items() if key not in KNOWN}), "json")
        self.details.setFixedHeight(scaled(130))
        layout.addWidget(self.details)
        layout.addStretch()
        self.name.textEdited.connect(self.edit)
        self.repeat.valueChanged.connect(self.edit)
        self.environment.currentIndexChanged.connect(self.edit)
        self.halt.toggled.connect(self.edit)
        self.run_fields.changed.connect(self.edit)
        self.details.content_changed.connect(self.edit)
        return scroll_area(page)

    def edit(self, *_):
        super().edit()

    def restore(self):
        found = next((record for record in runs(self.project) if record["suite"] == self.data["name"]), None)
        if not found:
            return
        try:
            report = read_json(Path(found["path"]))
        except (OSError, ValueError):
            return
        for case in report["cases"]:
            if case.get("id"):
                self.progress[case["id"]] = {"status": case["status"], "steps": case.get("steps", []), "duration": case.get("duration", 0),
                                             "message": case.get("message", "")}
                self.outcomes[case["id"]] = case["status"]

    def title_of(self, identifier):
        return self.known[identifier][1]["name"] if identifier in self.known else tr("Silinmiş test")

    def size_of(self, identifier):
        steps = self.known[identifier][1].get("steps", []) if identifier in self.known else []
        return sum(step.get("enabled", True) and step.get("action") != "comment" for step in steps)

    def story(self, identifier):
        state, size = self.progress.get(identifier), self.size_of(identifier)
        if not state:
            return tr("{} adım", size) if size else ""
        done = [step for step in state["steps"] if step["status"] not in {"RUNNING", "SKIP"}]
        if state["status"] in {"RUNNING", "PAUSED"}:
            now = next((step for step in reversed(state["steps"]) if step["status"] == "RUNNING"), None)
            return tr("{} / {}", len(done), max(size, len(done))) + (f"  ·  {now['description']}" if now else "")
        broken = next((step for step in state["steps"] if step["status"] in FAILED), None)
        if broken:
            return tr("{}. adımda hata: {}", broken["index"], explain(broken.get("message") or tr("Beklenen değer bulunamadı.")))
        if state["status"] in FAILED:
            return explain(state["message"])
        return tr("{} adım geçti", sum(step["status"] == "PASS" for step in done))

    def failure_title(self, problem):
        number, step = self.places[problem.row]
        return f"{self.title_of(self.cases[number])}  ·  {problem.text if step is None else problem.title}"

    def shot(self, step):
        path = self.project.path(step["screenshot"]) if step.get("screenshot") else None
        return str(path) if path and path.is_file() else ""

    def step_lines(self, identifier):
        state = self.progress.get(identifier)
        if state and state["steps"]:
            for step in state["steps"]:
                note = explain(step["message"]) if step.get("message") else ""
                yield (Cell(step.get("index") or "", level=1), Cell(step["description"], level=1), Cell(note, color="error" if step["status"] in FAILED else "muted"),
                       self.badge(shown_status(step)), Cell(span(step["duration"]) if step.get("duration") else ""), Cell("", picture=self.shot(step))), step
        elif identifier in self.known:
            for index, step in enumerate(self.known[identifier][1].get("steps", [])):
                label, glyph = kind(step)
                name = self.names.object(step) if self.names else ""
                yield (Cell(index + 1, color="muted", level=1), Cell(label, glyph, "muted", level=1), Cell(name, color="muted"), Cell(""), Cell(""), Cell("")), None

    @staticmethod
    def badge(status):
        label, glyph, color, _, _, background = RESULTS.get(status, RESULTS[""])
        return Cell(label, glyph, color, badge=background) if status else Cell("")

    def refresh(self, current=None):
        current = self.table.currentRow() if current is None else current
        rows, self.places = [], []
        for number, identifier in enumerate(self.cases):
            state = self.progress.get(identifier) or {}
            status = state.get("status", "")
            failing = next((step for step in state.get("steps", []) if step["status"] in FAILED), {})
            shown = identifier in self.expanded
            rows.append(((Cell(number + 1, color="muted"), Cell(self.title_of(identifier), "expand" if shown else "right", strong=True),
                          Cell(self.story(identifier), color="error" if status in FAILED else "muted"), self.badge(status),
                          Cell(span(state["duration"]) if state.get("duration") else ""), Cell("", picture=self.shot(failing))),
                         ((self.story(identifier), "error"),) if status in FAILED and not shown else None))
            self.places.append((number, None))
            if shown:
                for cells, step in self.step_lines(identifier):
                    rows.append((cells, ((cells[2].text or explain(tr("Beklenen değer bulunamadı.")), "error"),) if step and step["status"] in FAILED else None))
                    self.places.append((number, step or {}))
        self.table.set_rows(rows, min(current, len(rows) - 1))
        self.table.setColumnHidden(5, not any(cells[5].picture for cells, _ in rows))
        self.table.setVisible(bool(self.cases))
        self.empty.setVisible(not self.cases)
        self.count.setText(tr("{} test", len(self.cases)) if self.cases else "")
        self.show_summary()
        self.update_bar()

    def show_summary(self):
        states = [(self.progress.get(identifier) or {}).get("status", "") for identifier in self.cases]
        self.bar.show_states(states)
        passed, failed = states.count("PASS"), sum(status in FAILED for status in states)
        total = len(states) * self.repeat.value()
        if self.running:
            parts = [tr("{} / {} test bitti", self.finished, total), *([tr("{} başarısız", failed)] if failed else []), span(time.monotonic() - self.started)]
            now = tr("Şu an: {}", self.title_of(self.current)) if self.current else ""
            self.summary.setText("  ·  ".join(filter(None, (*parts, now))))
            self.header.show_status(tr("Bekliyor") if "PAUSED" in states else tr("Çalışıyor"), "running")
        elif passed or failed or any(states):
            took = sum((self.progress.get(identifier) or {}).get("duration") or 0 for identifier in self.cases)
            rest = len(states) - passed - failed
            self.summary.setText("  ·  ".join((tr("Son koşu: {} geçti, {} başarısız", passed, failed), *([tr("{} çalışmadı", rest)] if rest else []), span(took))))
            self.header.show_status(tr("{} test başarısız", failed) if failed else tr("Hepsi geçti") if passed == len(states) else tr("Yarım kaldı"),
                                          "error" if failed else "success" if passed == len(states) else "muted")
        else:
            self.summary.setText(tr("Testler bu sırayla çalışır. Adımlarını görmek için bir teste tıkla, testi açmak için çift tıkla."))
            self.header.show_status(tr("Henüz çalışmadı"), "muted")

    def begin(self):
        self.progress.clear()
        self.outcomes.clear()
        self.running, self.started, self.finished, self.current = True, time.monotonic(), 0, ""
        self.clock.start()
        self.refresh()

    def finish(self):
        if not self.running:
            return
        self.running = False
        self.clock.stop()
        for state in self.progress.values():
            if state["status"] in {"RUNNING", "PAUSED"}:
                state["status"] = "CANCELLED"
                state["steps"] = [step for step in state["steps"] if step["status"] != "RUNNING"]
        self.refresh()

    def pause(self, paused):
        if state := self.progress.get(self.current):
            if state["status"] in {"RUNNING", "PAUSED"}:
                state["status"] = "PAUSED" if paused else "RUNNING"
                self.refresh()

    def mark(self, event_kind, event):
        if event_kind == "case_start":
            self.current = event["id"]
            self.progress[self.current] = {"status": "RUNNING", "steps": [], "duration": 0, "message": ""}
        elif event_kind == "case_end":
            state = self.progress.setdefault(event["id"], {"steps": []})
            state.update(status=event["status"], duration=event.get("duration", 0), message=event.get("message") or "", video=event.get("video"))
            state["steps"] = event.get("steps") or state["steps"]
            self.outcomes[event["id"]] = event["status"]
            self.finished, self.current = self.finished + 1, ""
        elif state := self.progress.get(self.current):
            state["steps"] = [step for step in state["steps"] if step.get("id") != event.get("id") or step["status"] != "RUNNING"]
            state["steps"].append({**event, "status": "RUNNING"} if event_kind == "step_start" else event)
        self.refresh()

    def apply_colors(self):
        self.refresh()

    def set_locked(self, locked):
        self.locked = self.table.locked = locked
        for field in (self.name, self.repeat, self.environment, self.halt, self.run_fields):
            field.setEnabled(not locked)
        self.details.setReadOnly(locked)
        self.update_bar()

    def place(self):
        row = self.table.currentRow()
        return self.places[row][0] if 0 <= row < len(self.places) and self.table.rows() else None

    def update_bar(self):
        place, free = self.place(), not self.locked
        self.up_btn.setEnabled(free and bool(place))
        self.down_btn.setEnabled(free and place is not None and place < len(self.cases) - 1)
        self.remove_btn.setEnabled(free and place is not None)
        self.add_btn.setEnabled(free)

    def row_of(self, number):
        return next((row for row, (place, step) in enumerate(self.places) if place == number and step is None), -1)

    def toggle(self, row, column=0):
        number, step = self.places[row]
        if step is None and column < 3:
            self.expanded ^= {self.cases[number]}
            place = self.table.verticalScrollBar().value()
            self.refresh(row)
            self.table.verticalScrollBar().setValue(place)

    def open_case(self, row, _=0):
        identifier = self.cases[self.places[row][0]]
        if identifier in self.known:
            self.open_requested.emit(self.known[identifier][0])

    def follow(self, row):
        number, step = self.places[row]
        identifier = self.cases[number]
        state, studio = self.progress.get(identifier) or {}, self.inspector.studio
        results = {}
        for item in state.get("steps", []):
            if item.get("id") and (results.get(item["id"]) or {}).get("status") not in FAILED:
                results[item["id"]] = item

        def back():
            editor = studio.open_editor(self.relative)
            if editor and row < editor.table.rowCount():
                editor.table.selectRow(row)

        studio.show_in_test(identifier, results, outcome_of(state), (step or {}).get("id") or "", back, tr("Sete dön"))

    def step_menu(self, row, point):
        number, step = self.places[row]
        identifier, menu = self.cases[number], Menu(parent=self)
        state = self.progress.get(identifier) or {}
        if identifier in self.known:
            menu.addAction(icon("follow", colors()["muted"]), tr("Testte bu adıma git") if step else tr("Testi aç"), lambda: self.follow(row)).setEnabled(not self.locked)
        if state:
            menu.addAction(icon("results", colors()["muted"]), tr("Sonucun ayrıntısı"), lambda: self.inspect(row))
            for label, callback, glyph in film_choice(self, self.project, state, self.title_of(identifier), step):
                menu.addAction(icon(glyph, colors()["muted"]), label, callback)
        if step and (path := self.shot(step)):
            menu.addAction(icon("image", colors()["muted"]), tr("Ekran görüntüsünü büyüt"), lambda: show_image(self, path, step["description"]))
        if step is None:
            if state:
                menu.addSeparator()
            menu.addAction(icon("trash", colors()["muted"]), tr("Setten çıkar"), self.remove).setEnabled(not self.locked)
        menu.exec(point)

    def inspect(self, row):
        number, step = self.places[row]
        identifier = self.cases[number]
        state = self.progress.get(identifier) or {}
        step = step or next((item for item in state.get("steps", []) if item["status"] in FAILED), None) or {
            "description": self.title_of(identifier), "status": state.get("status", ""), "message": state.get("message", ""), "duration": state.get("duration"), "at": 0}
        if show_result(self, step["description"], shown_status(step), number=step.get("index") or "", message=step.get("message") or "", values=found_values(step), **told(step, self.project),
                    test=self.title_of(identifier), seconds=step.get("duration"), info=page_info(step), shot=self.shot(step),
                    actions=(*film_choice(self, self.project, state, self.title_of(identifier), step), *(((tr("Testte göster"), lambda: self.follow(row), "follow"),) if identifier in self.known and not self.locked else ()))):
            self.refresh(row)

    def changed_cases(self, number):
        self.refresh()
        self.table.selectRow(self.row_of(number))
        self.update_bar()
        self.edit()

    def drag(self, source, target):
        first = self.places[source][0]
        last = self.places[target][0] if target < len(self.places) else len(self.cases) - 1
        if not self.locked and first != last:
            self.cases.insert(last, self.cases.pop(first))
            self.changed_cases(last)

    def shift(self, direction):
        place = self.place()
        if not self.locked and place is not None and 0 <= place + direction < len(self.cases):
            self.cases.insert(place + direction, self.cases.pop(place))
            self.changed_cases(place + direction)

    def reread(self):
        self.known = {item["id"]: (path, item) for path, item in self.project.catalog("test_cases")}

    def showEvent(self, event):
        super().showEvent(event)
        former = self.known
        self.reread()
        if self.known != former:
            self.refresh()

    def free_cases(self):
        self.reread()
        return [(identifier, item["name"]) for identifier, (_, item) in self.known.items() if identifier not in self.cases]

    def open_add(self):
        menu, free = Menu(parent=self), sorted(self.free_cases(), key=lambda entry: alphabetic(entry[1]))
        for identifier, name in free:
            menu.addAction(name, lambda identifier=identifier: self.add(identifier))
        if len(free) > 1:
            menu.addSeparator()
            menu.addAction(tr("Hepsini ekle"), lambda: self.add(*(identifier for identifier, _ in free)))
        if not free:
            menu.addAction(tr("Projedeki bütün testler zaten bu sette")).setEnabled(False)
        menu.exec(self.add_btn.mapToGlobal(self.add_btn.rect().bottomLeft()))

    def add(self, *identifiers):
        fresh = [identifier for identifier in identifiers if identifier in self.known and identifier not in self.cases]
        if fresh and not self.locked:
            self.cases.extend(fresh)
            self.changed_cases(len(self.cases) - 1)

    def remove(self, identifier=""):
        place = self.cases.index(identifier) if identifier in self.cases else self.place()
        if not self.locked and place is not None:
            self.cases.pop(place)
            self.changed_cases(min(place, len(self.cases) - 1))

    def open_menu(self):
        menu = Menu(parent=self)
        menu.addAction(tr("Zamanla…"), self.schedule_requested.emit)
        menu.addAction(tr("Bütün testleri aç"), lambda: self.spread(True))
        menu.addAction(tr("Bütün testleri kapat"), lambda: self.spread(False))
        menu.exec(self.header.menu_btn.mapToGlobal(self.header.menu_btn.rect().bottomLeft()))

    def spread(self, shown):
        self.expanded = set(self.cases) if shown else set()
        self.refresh()

    def save(self):
        if self.dirty:
            details = parsed(self.details.toPlainText() or "{}")
            if not isinstance(details, dict):
                raise ValueError(tr("Gelişmiş ayarlar bir JSON nesnesi olmalı."))
            if not self.name.text().strip():
                raise ValueError(tr("Set ayarlarında bir ad olmalı."))
            wanted = {"stop_on_failure": self.halt.isChecked(), "repeat": self.repeat.value(), "environment": self.environment.currentData(), "run": self.run_fields.values()}
            plain = {"stop_on_failure": False, "repeat": 1, "environment": "local", "run": {}}
            kept = {key: value for key, value in wanted.items() if value != plain[key] or key in self.data}
            self.data = {**details, **kept, "name": self.name.text().strip(), "id": self.data["id"], "cases": list(self.cases)}
            self.header.title.set_text(self.data["name"])
            self.project.save(self.relative, self.data)
        self.saved()
