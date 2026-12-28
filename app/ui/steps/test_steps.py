import copy

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import QDialog, QLabel, QStackedWidget, QVBoxLayout, QWidget

from app.projects.draft import StepList, copies
from app.projects.project import new_step, read_json
from app.language import alphabetic, tr
from app.ui.objects.object_panel import line
from app.ui.steps.result_strip import ResultStrip
from app.ui.steps.step_dialog import StepDialog
from app.ui.components.theme import scaled
from app.ui.steps.step_list import RESULT, SHOT, StepCommands, step_cells
from app.ui.steps.step_table import carried_shared
from app.ui.components.film_view import film_choice
from app.ui.steps.step_view import TestNames, read_value, result_note, shared_names, shown_status
from app.ui.components.sheet import prompt_text
from app.ui.components.widgets import muted
from automation.names import relocated
from automation.steps import OTHERWISE, SHARED, expanded, idle, level_after, level_of, merged_status, settled, shifted
from automation.messages import explain


class StepsView(StepCommands, QWidget):
    selection_changed = Signal()
    edited = Signal()
    noticed = Signal(str, str)
    run_requested = Signal(str)
    shared_opened = Signal(str)
    shared_made = Signal(str)

    def __init__(self, project, steps, inspector=None, known=()):
        super().__init__()
        self.known = known
        self.project, self.inspector = project, inspector
        self.model = StepList(steps)
        self.results, self.pages_seen, self.last, self.film = {}, {}, "", None
        self.locked, self.waiting, self.form, self.own = False, None, None, ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 0, 1, 1)
        layout.setSpacing(0)
        layout.addWidget(self.build_bar(tr("Adımlar")))
        layout.addWidget(line())
        self.pages = QStackedWidget()
        empty = QWidget()
        box = QVBoxLayout(empty)
        box.setContentsMargins(24, 24, 24, 24)
        box.addStretch()
        title = QLabel(tr("Bu testte henüz adım yok"))
        title.setProperty("title", True)
        title.setWordWrap(True)
        hint = muted(tr("Adım ekle ile boş bir adım aç, ne yapacağını sağdaki panelden seç. Kayıt ekranındaki taslağı da buraya aktarabilirsin."))
        hint.setWordWrap(True)
        box.addWidget(title)
        box.addWidget(hint)
        box.addStretch(2)
        self.pages.addWidget(empty)
        self.pages.addWidget(self.build_grid(tr("Test adımları")))
        self.grid.itemSelectionChanged.connect(self.selected_changed)
        self.grid.itemDoubleClicked.connect(self.edit_selected)
        self.grid.brought.connect(self.bring_shared)
        self.setAcceptDrops(True)
        layout.addWidget(self.pages, 1)
        self.strip = ResultStrip(self.grid)
        layout.addWidget(self.strip)
        self.refresh_targets()
        self.refresh(0 if steps else -1)

    @property
    def steps(self):
        return self.model.steps

    @property
    def editable(self):
        return not self.locked

    def step_names(self):
        return self.names

    def step_form(self):
        return self.form

    def step_project(self):
        return self.project

    paste_project = step_project

    def notify(self, text, step=""):
        self.noticed.emit(text, step)

    def refresh_targets(self):
        try:
            self.names = TestNames(self.project, self.inspector)
        except (OSError, ValueError):
            self.names = getattr(self, "names", None) or TestNames.__new__(TestNames)

    def selected(self):
        return self.grid.rows()

    def current(self):
        chosen = self.selected()
        row = self.grid.currentRow()
        return row if row in chosen else chosen[0] if chosen else None

    def outcome(self, step):
        event = self.results.get(step.get("id")) or {}
        if not step.get("enabled", True):
            return {**event, "status": "SKIP" if self.results else "DISABLED"}
        return {**event, "status": "PAUSED"} if step.get("id") == self.waiting and not event.get("status") else event

    def shot(self, step):
        relative = (self.results.get(step.get("id")) or {}).get("screenshot")
        path = self.project.path(relative) if relative else None
        return str(path) if path and path.is_file() else ""

    def row(self, step, index):
        event = self.results.get(step.get("id")) or {}
        status = self.outcome(step).get("status")
        if status == "PASS":
            status = "HEALED" if event.get("healed") else shown_status(event)
        return step_cells(step, index, self.names, self.project, status, self.shot(step), index in self.unused, read_value(step, event)), result_note(step, event) or self.lack_note(step)

    def healer(self, row, event):
        new = event.get("healed")
        return (lambda: self.adopt_place(row, new)) if new and event.get("status") == "PASS" and self.editable else None

    def repairer(self, row):
        return (lambda locators: self.adopt_place(row, *locators)) if self.editable and self.steps[row].get("target") else None

    def result_actions(self, row, event):
        found = film_choice(self, self.project, self.film, self.test_name(), event)
        key = (self.steps[row].get("params") or {}).get("shared") if self.steps[row].get("action") == SHARED and event.get("status") in {"FAIL", "ERROR"} else ""
        return (*found, *([(tr("Adım setini aç"), lambda: self.shared_opened.emit(key), "open")] if key in self.names.shared else ()))

    def refresh_shared(self):
        if shared_names(self.project) != self.names.shared:
            self.refresh_targets()
            self.refresh()

    def fill_shared_menu(self, menu, title, glyph):
        branch = menu.addMenu(title)
        branch.setIcon(self.action_icon(glyph))
        for key, (name, *_) in sorted(self.names.shared.items(), key=lambda item: alphabetic(item[1][0])):
            branch.addAction(name, lambda key=key: self.put(new_step(SHARED, params={"shared": key})))
        if not self.names.shared:
            branch.addAction(tr("Henüz adım seti yok")).setEnabled(False)
        return branch

    def steps_inside(self, step):
        return self.names.shared.get((step.get("params") or {}).get("shared"), ("", 0, ()))[2] if step.get("action") == SHARED else ()

    def dragEnterEvent(self, event):
        event.setAccepted(self.editable and bool(carried_shared(event)))

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event):
        if self.editable and (keys := carried_shared(event)):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.bring_shared(keys, len(self.steps))

    def bring_shared(self, keys, row):
        if self.own in keys:
            self.notify(tr("Adım seti kendi içine eklenemez."))
            return
        self.refresh_targets()
        steps = [new_step(SHARED, params={"shared": key}) for key in keys]
        self.insert_steps(steps, row, level_after(self.steps, row))
        self.notify(tr("“{}” {}. adım olarak eklendi. İçindekileri görmek için soldaki oka bas.", self.names.shared[keys[0]][0], row + 1), steps[0]["id"])

    def make_shared(self):
        rows = expanded(self.steps, self.grid.rows())
        if not rows or not self.settle():
            return
        if rows != list(range(rows[0], rows[-1] + 1)) or self.steps[rows[0]].get("action") == OTHERWISE:
            self.notify(tr("Yalnız art arda duran adımlar adım setine dönüşebilir."))
            return
        name, accepted = prompt_text(self, tr("Adım setine dönüştür"), tr("Adım setinin adı"), "")
        if not accepted or not name.strip():
            return
        block, level = self.steps[rows[0]:rows[-1] + 1], level_of(self.steps[rows[0]])
        try:
            relative = self.project.create_case(name.strip(), folder="shared_steps")
            data = read_json(self.project.path(relative))
            self.project.save(relative, {**data, "steps": copies(shifted(block, 0))})
        except (OSError, ValueError) as exc:
            self.notify(explain(exc))
            return
        call = {**new_step(SHARED, params={"shared": data["case_id"]}), **({"level": level} if level else {})}
        self.refresh_targets()
        self.replace(settled([*self.steps[:rows[0]], call, *self.steps[rows[-1] + 1:]]))
        self.grid.selectRow(rows[0])
        self.shared_made.emit(relative)
        self.notify(tr("“{}” adım setlerine eklendi. Başka bir teste eklemek için o testte Adım ekle’nin yanındaki oka bas.", name.strip()), call["id"])

    def adopt_place(self, row, new, *more):
        step = self.steps[row]
        target = step.get("target")
        try:
            if isinstance(target, dict):
                results, event = dict(self.results), self.results.pop(step["id"], {})
                self.replace_step(row, {**step, "target": relocated(target, new, *more)})
                self.results = {**results, step["id"]: {key: value for key, value in event.items() if key != "healed"}}
            else:
                relative, item = self.project.lookup("objects", target)
                self.project.save(relative, relocated(item, new, *more))
                for other in self.steps:
                    if other.get("target") == target and other["id"] in self.results:
                        self.results[other["id"]] = {key: value for key, value in self.results[other["id"]].items() if key != "healed"}
        except (OSError, ValueError) as exc:
            self.notify(explain(exc), step["id"])
            return
        self.refresh()
        self.notify(tr("Nesne güncellendi. Eski görünümüyle de tanınır.") if more else tr("Nesnenin yeni yeri kaydedildi. Eskisi yedek olarak duruyor."), step["id"])

    def refresh(self, current=None):
        if current is None:
            chosen = self.current()
            current = -1 if chosen is None else chosen
        current = min(current, len(self.steps) - 1)
        self.unused = idle(self.steps)
        if not self.locked and self.known is not None:
            self.find_strangers(self.known)
        self.show_results_column()
        self.fit_columns()
        self.unfold(current)
        self.grid.set_rows([*self.folded(self.row(step, index) for index, step in enumerate(self.steps))], current)
        self.hide_folded()
        self.grid.set_stops(self.steps, next((index for index, step in enumerate(self.steps) if step.get("id") == self.waiting), None))
        self.pages.setCurrentIndex(1 if self.steps else 0)
        self.update_bar()

    def show_failure(self):
        row = next((index for index, step in enumerate(self.steps)
                    if self.results.get(step.get("id"), {}).get("status") in {"FAIL", "ERROR"}), None)
        if row is not None:
            self.grid.selectRow(row)
            self.selected_changed()

    def set_locked(self, locked):
        self.locked = self.grid.locked = locked
        self.update_bar()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self, self.fit_columns)

    def fit_columns(self):
        extra = sum(self.grid.plain_width(column) for column in (RESULT, SHOT) if not self.grid.isColumnHidden(column))
        narrow = self.width() < scaled(560) + extra
        self.grid.tree_column = 2 if narrow else 1
        self.grid.setColumnHidden(1, narrow)
        self.fit_bar()

    def selected_changed(self):
        if self.guarded():
            return
        self.update_bar()
        self.selection_changed.emit()

    def mutated(self, current):
        self.results.clear()
        self.refresh(current)
        self.selection_changed.emit()
        self.edited.emit()

    def undo(self):
        if not self.locked and self.settle() and self.model.undo():
            self.mutated(None)

    def redo(self):
        if not self.locked and self.settle() and self.model.redo():
            self.mutated(None)

    def replace(self, steps):
        if steps != self.steps:
            self.model.remember()
            self.model.steps = steps
            self.mutated(None)

    def replace_steps(self, steps):
        self.refresh_targets()
        self.replace(steps)

    def update_step(self, row, step, *, quiet=False, current=None):
        if self.locked or not 0 <= row < len(self.steps) or self.steps[row] == step:
            return
        self.model.update(row, step)
        self.results.clear()
        self.refresh(row if current is None else current)
        if not quiet:
            self.selection_changed.emit()
        self.edited.emit()

    def replace_step(self, row, step):
        self.update_step(row, step, current=self.current())

    def add(self, definition=None, position=None):
        self.insert_steps([definition or new_step("")], position)

    def insert_steps(self, steps, index=None, level=None):
        if steps and not self.locked and self.settle():
            first = self.insertion_row() if index is None else index
            self.model.insert_all(first, steps, level)
            self.refresh_targets()
            self.mutated(first)
            self.grid.select_rows(first, first + len(steps) - 1)
            self.selected_changed()

    def append_steps(self, steps):
        self.insert_steps(steps, len(self.steps))

    def delete(self, rows=None):
        rows = rows or self.rows_to_delete()
        if rows and not self.locked and self.drop_edits(rows):
            self.model.remove(*rows)
            self.mutated(min(rows[0], len(self.steps) - 1))
            self.grid.setFocus()

    def drag(self, source, target):
        if not self.locked and self.settle() and 0 <= source < len(self.steps):
            identifier = self.steps[source]["id"]
            if self.model.move(source, target):
                self.mutated(self.place_of(identifier))

    def wait_at(self, step_id):
        self.waiting = step_id
        self.refresh()

    def edit_selected(self, *_):
        row = self.current()
        if row is None or self.locked or not self.settle() or not self.steps[row].get("action"):
            return
        dialog = StepDialog(self.project, self.steps[row], self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.update_step(row, dialog.result_step)

    def run_commands(self):
        ready = bool(self.selected()) and self.editable
        return ((tr("Buradan başlat"), lambda: self.run_requested.emit("from"), ready),
                (tr("Yalnız seçili adımları çalıştır"), lambda: self.run_requested.emit("selection"), ready))

    def extra_commands(self):
        row = self.current()
        key = (self.steps[row].get("params") or {}).get("shared") if row is not None and self.steps[row].get("action") == SHARED else ""
        shared = [(tr("Adım setini aç"), lambda: self.shared_opened.emit(key), key in self.names.shared)] if key else [
            (tr("Adım setine dönüştür…"), self.make_shared, row is not None and self.editable)]
        return [*self.result_commands(), *shared, (tr("Tüm ayarlar…"), self.edit_selected, row is not None and self.editable and self.steps[row].get("action"))]

    def mark(self, event):
        row = next((index for index, step in enumerate(self.steps) if step.get("id") == event.get("id")), None)
        if row is not None:
            if event.get("after"):
                self.pages_seen[event["id"]] = (copy.deepcopy(self.steps[row]), event["after"])
            if event["status"] in {"PASS", "FAIL", "ERROR"}:
                self.last = event["id"]
            former = self.results.get(event["id"]) or {}
            status = merged_status(former.get("status"), event["status"], any(number > 1 for number in event.get("rounds") or ()))
            if status == event["status"]:
                self.results[event["id"]] = event
            self.show_result(row, event["status"] in {"RUNNING", "FAIL", "ERROR"})

    def show_result(self, row, follow):
        grid = self.grid
        if len(self.results) < 2 or grid.rowCount() != len(self.steps) or grid.isRowHidden(row) or grid.isColumnHidden(RESULT) or grid.isColumnHidden(SHOT) and self.shot(self.steps[row]):
            self.refresh(row if follow else None)
            return
        cells, note = self.row(self.steps[row], row)
        if guides := self.guides():
            self.fold_cells(row, cells, guides[row])
        grid.update_row(row, cells, note, follow)
        self.update_bar()

    def counts(self):
        unused = idle(self.steps)
        states = [status for index, step in enumerate(self.steps) if step.get("enabled", True) and step["action"] != "comment" and index not in unused
                  and (status := self.results.get(step.get("id"), {}).get("status", "")) != "SKIP"]
        return len(states), states.count("PASS"), states.count("FAIL") + states.count("ERROR")
