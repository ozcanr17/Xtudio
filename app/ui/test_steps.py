import copy

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QAbstractItemView, QDialog, QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from app.draft import StepList
from app.project import new_id, new_step, read_json
from app.language import tr
from .object_panel import line
from .step_clipboard import can_paste, copy_steps, pasted_steps
from .step_dialog import StepDialog
from .step_table import Cell, StepTable
from .step_view import RESULTS, UNTIMED, TestNames, decimal, result_note, step_label, value_cell
from .widgets import Menu, button, muted


class StepsView(QWidget):
    selection_changed = Signal()
    edited = Signal()
    screenshot_requested = Signal(str)

    def __init__(self, project, steps, inspector=None):
        super().__init__()
        self.project, self.inspector = project, inspector
        self.model = StepList(steps)
        self.results = {}
        self.locked = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 0, 1, 1)
        layout.setSpacing(0)
        self.pages = QStackedWidget()
        empty = QWidget()
        box = QVBoxLayout(empty)
        box.setContentsMargins(24, 24, 24, 24)
        box.addStretch()
        title = QLabel(tr("Bu testte henüz adım yok"))
        title.setProperty("title", True)
        title.setWordWrap(True)
        hint = muted(tr("Sağdaki panelden bir nesne ve işlem seçip Adımı ekle düğmesine bas. Kayıt ekranındaki taslağı da buraya aktarabilirsin."))
        hint.setWordWrap(True)
        box.addWidget(title)
        box.addWidget(hint)
        box.addStretch(2)
        self.pages.addWidget(empty)
        self.grid = StepTable([tr("Sıra"), tr("İşlem"), tr("Değer"), tr("Zaman aşımı"), tr("Sonuç")], [44, 0, 0, 64, 128], lines=2)
        self.grid.setAccessibleName(tr("Test adımları"))
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.grid.itemSelectionChanged.connect(self.selected_changed)
        self.grid.itemDoubleClicked.connect(self.edit_selected)
        self.grid.moved.connect(self.drag)
        self.grid.shifted.connect(self.move)
        self.grid.removal.connect(self.delete)
        self.grid.opened.connect(self.open_screenshot)
        self.grid.copied.connect(self.copy)
        self.grid.cut.connect(self.cut)
        self.grid.pasted.connect(self.paste)
        self.grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self.menu)
        self.pages.addWidget(self.grid)
        layout.addWidget(self.pages, 1)
        layout.addWidget(line())
        bar = QHBoxLayout()
        bar.setContentsMargins(8, 7, 8, 7)
        bar.setSpacing(4)
        self.up_btn = button(tr("Yukarı taşı"), lambda: self.move(-1), quiet=True, glyph="up")
        self.down_btn = button(tr("Aşağı taşı"), lambda: self.move(1), quiet=True, glyph="down")
        self.delete_btn = button(tr("Adımı sil"), self.delete, quiet=True)
        bar.addWidget(self.up_btn)
        bar.addWidget(self.down_btn)
        bar.addStretch()
        bar.addWidget(self.delete_btn)
        layout.addLayout(bar)
        self.refresh_targets()
        self.refresh(0 if steps else -1)

    @property
    def steps(self):
        return self.model.steps

    def refresh_targets(self):
        try:
            self.names = TestNames(self.project, self.inspector)
            path = self.project.path("configuration/execution.json")
            self.default_timeout = (read_json(path) if path.is_file() else {}).get("timeout", 10)
        except (OSError, ValueError):
            self.names = getattr(self, "names", None) or TestNames.__new__(TestNames)
            self.default_timeout = getattr(self, "default_timeout", 10)

    def selected(self):
        return self.grid.rows()

    def current(self):
        chosen = self.selected()
        row = self.grid.currentRow()
        return row if row in chosen else chosen[0] if chosen else None

    def row(self, step, index):
        event = self.results.get(step.get("id")) or {}
        enabled = step.get("enabled", True)
        color = "text" if enabled else "muted"
        sub = self.names.object(step)
        if step.get("group"):
            sub = f'{step["group"]} · {sub}' if sub else step["group"]
        timeout = "" if step["action"] in UNTIMED else tr("{} sn", decimal(step.get("timeout") or self.default_timeout))
        status = event.get("status", "") if enabled else "DISABLED"
        stop = step.get("breakpoint")
        return ((Cell(index + 1, "record" if stop else None, "error" if stop else "muted"), Cell(step_label(step), color=color, strong=True, sub=sub),
                 value_cell(step, self.names.value(step), self.project, color=color), Cell(timeout, color="muted", right=True),
                 Cell(*RESULTS.get(status, RESULTS[""]))), result_note(step, event))

    def refresh(self, current=None):
        if current is None:
            chosen = self.current()
            current = -1 if chosen is None else chosen
        current = min(current, len(self.steps) - 1)
        self.grid.set_rows([self.row(step, index) for index, step in enumerate(self.steps)], current)
        self.pages.setCurrentIndex(1 if self.steps else 0)
        self.update_controls()

    def update_controls(self):
        current, free = self.current(), not self.locked
        self.up_btn.setEnabled(free and current is not None and current > 0)
        self.down_btn.setEnabled(free and current is not None and current < len(self.steps) - 1)
        self.delete_btn.setEnabled(free and current is not None)

    def set_locked(self, locked):
        self.locked = self.grid.locked = locked
        self.update_controls()

    def set_narrow(self, narrow):
        for column in (2, 3):
            self.grid.setColumnHidden(column, narrow)
        for control, label in ((self.up_btn, tr("Yukarı taşı")), (self.down_btn, tr("Aşağı taşı"))):
            control.setText("" if narrow else label)
            control.setAccessibleName(label)
            control.setToolTip(label if narrow else "")
        self.grid.fit()

    def selected_changed(self):
        self.update_controls()
        self.selection_changed.emit()

    def mutated(self, current):
        self.results.clear()
        self.refresh(current)
        self.selection_changed.emit()
        self.edited.emit()

    def undo(self):
        if not self.locked and self.model.undo():
            self.mutated(None)

    def redo(self):
        if not self.locked and self.model.redo():
            self.mutated(None)

    def replace(self, steps):
        if steps != self.steps:
            self.model.remember()
            self.model.steps = steps
            self.mutated(None)

    def update_step(self, row, step, *, quiet=False):
        if self.locked or not 0 <= row < len(self.steps) or self.steps[row] == step:
            return
        self.model.update(row, step)
        self.results.clear()
        self.refresh(row)
        if not quiet:
            self.selection_changed.emit()
        self.edited.emit()

    def add(self, definition=None, position=None):
        if self.locked:
            return
        if position is None:
            row = self.current()
            position = len(self.steps) if row is None else row + 1
        self.model.insert(position, definition or new_step())
        self.refresh_targets()
        self.mutated(position)

    def append_steps(self, steps, position=None):
        if steps and not self.locked:
            first = len(self.steps) if position is None else position
            self.model.insert_all(first, steps)
            self.refresh_targets()
            self.mutated(first)
            self.grid.select_rows(first, first + len(steps) - 1)

    def copy(self):
        rows = self.selected()
        copy_steps([self.steps[row] for row in rows], [f"{row + 1}. {step_label(self.steps[row])}: {self.names.object(self.steps[row])}"
                                                       for row in rows], self.project) if rows else None

    def cut(self):
        if self.selected() and not self.locked:
            self.copy()
            self.delete()

    def paste(self):
        chosen = self.selected()
        self.append_steps(pasted_steps(self.project), chosen[-1] + 1 if chosen else None)

    def delete(self):
        rows = self.selected()
        if rows and not self.locked:
            self.model.remove(*rows)
            self.mutated(min(rows[0], len(self.steps) - 1))

    def duplicate(self):
        row = self.current()
        if row is not None:
            self.add({**copy.deepcopy(self.steps[row]), "id": new_id()}, row + 1)

    def move(self, offset):
        row = self.current()
        if row is not None:
            self.drag(row, row + offset)

    def drag(self, source, target):
        if not self.locked and self.model.move(source, target):
            self.mutated(target)

    def toggle(self, key):
        row = self.current()
        if row is not None:
            self.update_step(row, {**self.steps[row], key: not self.steps[row].get(key, key == "enabled")})

    def add_dialog(self, before=False):
        dialog = StepDialog(self.project, None, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.add(dialog.result_step, self.current() if before else None)

    def edit_selected(self, *_):
        row = self.current()
        if row is None or self.locked:
            return
        dialog = StepDialog(self.project, self.steps[row], self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.update_step(row, dialog.result_step)

    def screenshot(self, row):
        return (self.results.get(self.steps[row].get("id")) or {}).get("screenshot") if row is not None and 0 <= row < len(self.steps) else None

    def open_screenshot(self, row):
        if path := self.screenshot(row):
            self.screenshot_requested.emit(path)

    def menu(self, position):
        menu, row = Menu(parent=self), self.current()
        step = self.steps[row] if row is not None else {}
        chosen, free = row is not None, not self.locked
        if self.screenshot(row):
            menu.addAction(tr("Ekran görüntüsünü aç"), lambda: self.open_screenshot(row))
            menu.addSeparator()
        if self.grid.picture_of(-1 if row is None else row):
            menu.addAction(tr("Görseli aç"), lambda: self.grid.show_picture(row))
            menu.addSeparator()
        for label, callback, enabled, *keys in (
                (tr("Kopyala"), self.copy, chosen, "Ctrl+C"), (tr("Kes"), self.cut, chosen, "Ctrl+X"),
                (tr("Yapıştır"), self.paste, can_paste(), "Ctrl+V"), (None, None, None),
                (tr("Tüm ayarlar…"), self.edit_selected, chosen), (tr("Araya adım ekle…"), lambda: self.add_dialog(True), True),
                (tr("Not ekle"), lambda: self.add(new_step("comment", description=tr("Not"))), True),
                (tr("Çoğalt"), self.duplicate, chosen), (tr("Sil"), self.delete, chosen, "Delete"), (None, None, None),
                (tr("Adımı aç") if step.get("enabled") is False else tr("Adımı kapat"), lambda: self.toggle("enabled"), chosen),
                (tr("Kesme noktasını kaldır") if step.get("breakpoint") else tr("Kesme noktası koy"), lambda: self.toggle("breakpoint"), chosen)):
            if label is None:
                menu.addSeparator()
            else:
                action = menu.addAction(label, callback)
                action.setEnabled(enabled and (free or label == tr("Kopyala")))
                if keys:
                    action.setShortcut(QKeySequence(keys[0]))
        menu.exec(self.grid.viewport().mapToGlobal(position))

    def mark(self, event):
        row = next((index for index, step in enumerate(self.steps) if step.get("id") == event.get("id")), None)
        if row is not None:
            self.results[event["id"]] = event
            self.refresh(row if event["status"] == "RUNNING" or event["status"] in {"FAIL", "ERROR"} else None)

    def counts(self):
        states = [self.results.get(step.get("id"), {}).get("status", "") for step in self.steps
                  if step.get("enabled", True) and step["action"] != "comment"]
        return len(states), states.count("PASS"), states.count("FAIL") + states.count("ERROR")
