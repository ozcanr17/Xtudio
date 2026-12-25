"""Structured authoring, Python and resource editors."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel,
    QListWidget, QListWidgetItem, QMenu, QSplitter, QTabWidget,
    QVBoxLayout, QWidget,
)

from app.libraries import functions
from app.project import new_id, new_step, read_json, write_text
from automation import __all__ as API
from automation.actions import ACTIONS
from automation.capabilities import object_actions
from .labels import STATUS_NAMES, action_label, field_label
from .step_dialog import REQUIRED, StepDialog
from .widgets import CodeEdit, button, combo, format_json, heading, muted, table, table_cell, text_value

TARGET_KEYS = ("object", "pattern", "function", "window")


def make_target_entries(project, kind):
    if kind == "object":
        entries = [f'{item["engine"]}.{item["key"]}' for _, item in project.catalog("objects")]
        return entries + make_target_entries(project, "pattern")
    if kind == "pattern":
        return [f'images.{item["key"]}' for _, item in project.catalog("images")]
    if kind == "function":
        return [name for name, _, _ in functions(project)]
    if kind == "window":
        return [item.get("window", "") for _, item in project.catalog("regions") if item.get("window")]
    return []


class StepTable(QWidget):
    selection_changed = Signal()
    edited = Signal()

    def __init__(self, project, steps):
        super().__init__()
        self.project = project
        self.steps = steps
        self.results = {}
        self.history = []
        self.future = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        self.grid = table(["#", "İşlem", "Hedef", "Değerler", "Sonuç"])
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.grid.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.grid.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.grid.setColumnWidth(0, 45)
        self.grid.setColumnWidth(2, 165)
        self.grid.setColumnWidth(4, 82)
        self.grid.itemSelectionChanged.connect(self.selection_changed)
        self.grid.itemDoubleClicked.connect(self.edit_selected)
        self.grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self.menu)
        self.empty_hint = muted("Henüz adım yok. Hedeften bir öğe alın veya aşağıdaki düğmeyle bir adım seçin.")
        self.empty_hint.setWordWrap(True)
        layout.addWidget(self.empty_hint, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.grid, 1)
        bar = QHBoxLayout()
        self.add_btn = button("Adım ekle", self.add_dialog, primary=True)
        self.edit_btn = button("Düzenle", self.edit_selected)
        self.up_btn = button("Yukarı", lambda: self.move(-1))
        self.down_btn = button("Aşağı", lambda: self.move(1))
        self.delete_btn = button("Sil", self.delete)
        self.up_btn.setAccessibleName("Adımı yukarı taşı")
        self.down_btn.setAccessibleName("Adımı aşağı taşı")
        for control in (self.add_btn, self.edit_btn, self.up_btn, self.down_btn, self.delete_btn):
            bar.addWidget(control)
        bar.addStretch()
        layout.addLayout(bar)
        self.selection_changed.connect(self.update_controls)
        self.refresh_targets()
        self.refresh()

    def refresh_targets(self):
        self.target_names = {}
        self.sensitive_targets = set()
        try:
            for _, item in self.project.catalog("objects"):
                name = item.get("name") or item.get("key") or item["id"]
                logical = f'{item.get("engine", "")}.{item.get("key", "")}'
                for key in (item["id"], logical):
                    self.target_names[key] = name
                    if item.get("metadata", {}).get("sensitive") or any(
                        word in name.lower() for word in ("password", "secret", "token", "parola", "şifre")
                    ):
                        self.sensitive_targets.add(key)
        except ValueError:
            pass

    def update_controls(self):
        current = self.current()
        self.edit_btn.setEnabled(current is not None)
        self.up_btn.setEnabled(current is not None and current > 0)
        self.down_btn.setEnabled(current is not None and current < len(self.steps) - 1)
        self.delete_btn.setEnabled(current is not None)

    def selected(self):
        return sorted({index.row() for index in self.grid.selectedIndexes()})

    def current(self):
        chosen = self.selected()
        return chosen[0] if chosen else None

    def refresh(self, current=None):
        selected = self.selected() if current is None else [current]
        self.grid.blockSignals(True)
        self.grid.setRowCount(len(self.steps))
        for row, step in enumerate(self.steps):
            action = step.get("action") or ""
            label = action_label(action)
            if step.get("description"):
                label = step["description"]
            if step.get("group"):
                label = f'{step["group"]} / {label}'
            if step.get("breakpoint"):
                label = "●  " + label
            params = step.get("params", {})
            target = step.get("target", "")
            sensitive = isinstance(target, str) and target in self.sensitive_targets
            visible = []
            for key, value in params.items():
                text = "••••••" if sensitive or str(value).startswith("${env:") else text_value(value)
                if len(params) > 1:
                    text = f"{field_label(key, action)} · {text}"
                visible.append(text)
            result = self.results.get(step.get("id"), "")
            shown_target = self.target_names.get(target, target) if isinstance(target, str) else "Gömülü seçici"
            values = [row + 1, label, shown_target, ", ".join(visible),
                      STATUS_NAMES.get(result, result) or ("" if step.get("enabled", True) else "Kapalı")]
            for col, value in enumerate(values):
                self.grid.setItem(row, col, table_cell(value))
        self.grid.clearSelection()
        for row in selected:
            if 0 <= row < len(self.steps):
                self.grid.selectRow(row)
        self.grid.blockSignals(False)
        self.empty_hint.setVisible(not self.steps)
        self.update_controls()

    def add_dialog(self, insert=False):
        dialog = StepDialog(self.project, None, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.add(insert, dialog.result_step)

    def edit_selected(self, *_):
        row = self.current()
        if row is None:
            return
        dialog = StepDialog(self.project, self.steps[row], self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.update_step(row, dialog.result_step)

    def remember(self):
        self.history.append(copy.deepcopy(self.steps))
        self.history = self.history[-60:]
        self.future.clear()

    def replace(self, updated):
        self.steps[:] = updated
        self.refresh()
        self.selection_changed.emit()
        self.edited.emit()

    def undo(self):
        if self.history:
            self.future.append(copy.deepcopy(self.steps))
            self.replace(self.history.pop())

    def redo(self):
        if self.future:
            self.history.append(copy.deepcopy(self.steps))
            self.replace(self.future.pop())

    def update_step(self, row, update):
        if not 0 <= row < len(self.steps) or self.steps[row] == update:
            return
        self.remember()
        self.steps[row] = update
        self.refresh(row)
        self.edited.emit()

    def add(self, insert=False, definition=None):
        self.remember()
        row = self.current()
        position = row if insert and row is not None else len(self.steps)
        self.steps.insert(position, definition or new_step())
        self.refresh(position)
        self.selection_changed.emit()
        self.edited.emit()

    def append_steps(self, steps):
        if not steps:
            return
        self.remember()
        self.refresh_targets()
        self.steps.extend(steps)
        self.refresh(len(self.steps) - len(steps))
        self.selection_changed.emit()
        self.edited.emit()

    def delete(self):
        rows = self.selected()
        if rows:
            self.remember()
            for row in reversed(rows):
                self.steps.pop(row)
            self.refresh(min(rows[0], len(self.steps) - 1))
            self.selection_changed.emit()
            self.edited.emit()

    def duplicate(self):
        row = self.current()
        if row is not None:
            self.remember()
            self.steps.insert(row + 1, {**copy.deepcopy(self.steps[row]), "id": new_id()})
            self.refresh(row + 1)
            self.selection_changed.emit()
            self.edited.emit()

    def move(self, offset):
        row = self.current()
        if row is not None and 0 <= row + offset < len(self.steps):
            self.remember()
            self.steps.insert(row + offset, self.steps.pop(row))
            self.refresh(row + offset)
            self.selection_changed.emit()
            self.edited.emit()

    def toggle(self, key):
        row = self.current()
        if row is not None:
            self.update_step(row, {**self.steps[row], key: not self.steps[row].get(key, key == "enabled")})
            self.selection_changed.emit()

    def menu(self, position):
        menu = QMenu(self)
        for label, callback in (("Araya adım ekle", lambda: self.add_dialog(True)),
                                ("Adımı düzenle", self.edit_selected),
                                ("Not ekle", lambda: self.add(definition=new_step("comment", description="Not"))),
                                ("Çoğalt", self.duplicate), ("Sil", self.delete),
                                ("Adımı aç veya kapat", lambda: self.toggle("enabled")),
                                ("Kesme noktası", lambda: self.toggle("breakpoint"))):
            menu.addAction(label, callback)
        menu.exec(self.grid.viewport().mapToGlobal(position))


class Editor(QWidget):
    changed = Signal()

    def __init__(self, project, relative):
        super().__init__()
        self.project = project
        self.relative = relative
        self.dirty = False
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(9, 8, 9, 8)
        self.steps = None

    def edit(self):
        self.dirty = True
        self.changed.emit()

    def saved(self):
        self.dirty = False
        self.changed.emit()


class DocumentEditor(Editor):
    def __init__(self, project, relative):
        super().__init__(project, relative)
        self.path = project.path(relative)
        self.suffix = self.path.suffix.lower()
        bar = QHBoxLayout()
        bar.addWidget(heading(self.path.name), 1)
        bar.addWidget(muted(str(Path(relative).parent)))
        self.layout.addLayout(bar)
        self.text = None
        if self.suffix in {".png", ".jpg", ".jpeg", ".bmp", ".webp"}:
            image = QLabel()
            pixmap = QPixmap(str(self.path))
            image.setPixmap(pixmap.scaled(780, 510, Qt.AspectRatioMode.KeepAspectRatio,
                                          Qt.TransformationMode.SmoothTransformation))
            image.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.layout.addWidget(muted(f"{pixmap.width()} × {pixmap.height()} px"))
            self.layout.addWidget(image, 1)
        elif self.suffix == ".html" or self.path.stat().st_size > 2_000_000:
            self.layout.addWidget(muted("Open this resource in its associated Windows application."), 1)
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            self.layout.addWidget(button("Open file", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path)))))
        else:
            completions = [*API, *(name for name, _, _ in functions(project)), *make_target_entries(project, "object")]
            self.text = CodeEdit(self.path.read_text(encoding="utf-8-sig"),
                                 "python" if self.suffix == ".py" else "json", completions)
            self.text.textChanged.connect(self.edit)
            self.layout.addWidget(self.text, 1)

    def save(self):
        if self.text and self.dirty:
            content = self.text.toPlainText()
            if self.suffix == ".json":
                data = json.loads(content)
                self.project.save(self.relative, data)
            else:
                write_text(self.path, content)
        self.saved()


class CatalogActions(QWidget):
    def __init__(self, editor, inspector):
        super().__init__(editor)
        self.editor = editor
        self.inspector = inspector
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 7, 0, 8)
        layout.addWidget(heading("Nesne işlemleri"))
        self.target = combo(editable=True)
        self.target.lineEdit().setPlaceholderText("Katalogda nesne ara")
        self.target.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        layout.addWidget(self.target)
        self.actions = QListWidget()
        layout.addWidget(self.actions, 1)
        self.parameters = muted("")
        self.parameters.setWordWrap(True)
        layout.addWidget(self.parameters)
        self.apply_btn = button("Koda ekle" if editor.script is not None else "Adımı ekle", self.add, primary=True)
        layout.addWidget(self.apply_btn)
        self.target.currentIndexChanged.connect(self.update_actions)
        self.actions.currentItemChanged.connect(self.update_parameters)
        self.actions.itemDoubleClicked.connect(self.add)
        inspector.catalog_changed.connect(self.refresh)
        inspector.resources_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        selected = self.target.currentData()
        key = (selected or {}).get("id")
        project = self.editor.project
        saved = [item for _, item in project.catalog("objects") if item["engine"] in {"web", "windows"}]
        saved_ids = {item["id"] for item in saved}
        entries = [entry for entry in self.inspector.web_catalog.items
                   if entry.get("locators") and entry.get("project_id") not in saved_ids]
        self.target.blockSignals(True)
        self.target.clear()
        self.target.addItem("", None)
        for entry in sorted(saved, key=lambda item: item["key"].casefold()):
            self.target.addItem(entry.get("metadata", {}).get("name") or entry["key"], entry)
            self.target.setItemData(self.target.count() - 1, f'{entry["engine"]}.{entry["key"]}', Qt.ItemDataRole.ToolTipRole)
        for entry in entries:
            label = entry.get("name") or entry.get("technical_name") or entry["stem"]
            if entry.get("page_title"):
                label += f' · {entry["page_title"]}'
            self.target.addItem(label, entry)
        index = next((idx for idx in range(1, self.target.count()) if self.target.itemData(idx)["id"] == key), 0)
        self.target.setCurrentIndex(index)
        self.target.blockSignals(False)
        self.update_actions()
        if self.editor.script is not None:
            self.editor.script.set_completions([*API, *ACTIONS, *make_target_entries(project, "object"),
                                                *(name for name, _, _ in functions(project))])

    def update_actions(self, *_):
        previous = self.actions.currentItem()
        key = previous.data(Qt.ItemDataRole.UserRole) if previous else None
        self.actions.clear()
        entry = self.target.currentData()
        if entry:
            for action in object_actions(entry.get("engine", "web"), entry.get("metadata", entry)):
                item = QListWidgetItem(action_label(action), self.actions)
                item.setData(Qt.ItemDataRole.UserRole, action)
                if action == key:
                    self.actions.setCurrentItem(item)
            if self.actions.currentRow() < 0:
                self.actions.setCurrentRow(0)
        self.update_parameters()

    def update_parameters(self, *_):
        item = self.actions.currentItem()
        self.apply_btn.setEnabled(bool(item))
        if not item:
            self.parameters.setText("Bir katalog nesnesi seçin." if self.target.count() > 1 else
                                    "Nesneler sekmesinde bir web sayfasını tarayın veya nesne seçin.")
            return
        action = item.data(Qt.ItemDataRole.UserRole)
        names = [field_label(name, action) + (" *" if name in REQUIRED.get(action, ()) else "")
                 for name in ACTIONS[action].params]
        self.parameters.setText(" · ".join([*names, "Zaman aşımı (sn)"]))

    def add(self, *_):
        item, entry = self.actions.currentItem(), self.target.currentData()
        if item is None or entry is None:
            return
        action = item.data(Qt.ItemDataRole.UserRole)
        target = entry["id"] if entry.get("engine") else {
            "engine":"web", "locator":entry["locators"][0], "alternatives":entry["locators"][1:]}
        dialog = StepDialog(self.editor.project, None, self, preferred_action=action, preferred_target=target)
        if not dialog.exec():
            return
        step = dialog.result_step
        try:
            if not entry.get("engine") and step["target"] == target:
                step["target"] = self.inspector.add_catalog_target(entry)["id"]
            if self.editor.script is None:
                self.editor.steps.add(definition=step)
            else:
                target = step["target"]
                if isinstance(target, str) and target:
                    match = next((resource for _, resource in self.editor.project.catalog("objects")
                                  if resource["id"] == target), None)
                    if match:
                        target = f'{match["engine"]}.{match["key"]}'
                self.editor.insert_action(step, target)
        except (OSError, ValueError) as exc:
            self.parameters.setText(str(exc))


class CaseEditor(Editor):
    def __init__(self, project, relative, *, inspect, run, inspector=None):
        super().__init__(project, relative)
        self.data = read_json(project.path(relative))
        bar = QHBoxLayout()
        name = heading(self.data["name"])
        name.setWordWrap(True)
        bar.addWidget(name, 1)
        self.inspect_btn = button("Hedeften öğe al", inspect)
        self.run_btn = button("Testi çalıştır", run, primary=True)
        bar.addWidget(self.inspect_btn)
        bar.addWidget(self.run_btn)
        self.layout.addLayout(bar)
        self.guide = muted("")
        self.guide.setWordWrap(True)
        self.layout.addWidget(self.guide)
        self.tabs = QTabWidget()
        self.layout.addWidget(self.tabs, 1)
        self.script = self.preview = None
        if self.data.get("mode", "steps") == "python":
            script = self.project.path(self.data["script"])
            self.script = CodeEdit(script.read_text(encoding="utf-8-sig"), completions=[
                *API, *(name for name, _, _ in functions(project)), *make_target_entries(project, "object")])
            self.script.textChanged.connect(self.edit)
            self.tabs.addTab(self.authoring_view(self.script, inspector), "Python")
            self.inspect_btn.hide()
            self.guide.setText("Python kodunu düzenleyin ve testi çalıştırın.")
        else:
            self.steps = StepTable(project, self.data.setdefault("steps", []))
            self.steps.edited.connect(self.edit)
            self.steps.edited.connect(self.generate)
            self.steps.edited.connect(self.update_guide)
            self.tabs.addTab(self.authoring_view(self.steps, inspector), "Adımlar")
            self.preview = CodeEdit()
            self.preview.setReadOnly(True)
            self.tabs.addTab(self.preview, "Python")
            self.generate()
            self.update_guide()
        details = {key: value for key, value in self.data.items() if key not in {"steps", "id", "script", "mode"}}
        self.details = CodeEdit(format_json(details), "json")
        self.details.textChanged.connect(self.edit)
        self.tabs.addTab(self.details, "Test ayarları")

    def authoring_view(self, editor, inspector):
        if inspector is None:
            return editor
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(editor)
        self.catalog_actions = CatalogActions(self, inspector)
        split.addWidget(self.catalog_actions)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        split.setSizes([740, 230])
        return split

    def insert_action(self, step, target):
        arguments = f"{step['action']!r}, {target!r}"
        if "timeout" in step:
            arguments += f", timeout={step['timeout']!r}"
        for name, value in step.get("params", {}).items():
            arguments += f", {name}={value!r}"
        cursor = self.script.textCursor()
        cursor.movePosition(cursor.MoveOperation.EndOfBlock)
        line = cursor.block().text()
        indent = re.match(r"[ \t]*", line).group()
        if line.rstrip().endswith(":"):
            indent += "    "
        cursor.insertText(f"\n{indent}action({arguments})")
        self.script.setTextCursor(cursor)

    def update_guide(self):
        count = len(self.steps.steps)
        self.guide.setText(
            f"{count} adım   ·   Düzenlemek için bir satıra çift tıklayın." if count else
            "Web veya Windows hedefinden bir öğe alın ya da ilk adımı elle ekleyin."
        )

    def generate(self):
        lines = ["from automation import action, step", ""]
        for item in self.steps.steps:
            if not item.get("enabled", True):
                continue
            description = item.get("description") or item["action"]
            if item["action"] == "comment":
                lines.extend(f"# {line}" for line in description.splitlines())
                continue
            lines.append(f"with step({description!r}):")
            timeout = f", timeout={item['timeout']!r}" if "timeout" in item else ""
            lines.append(f"    action({item['action']!r}, {item.get('target', '')!r}{timeout}, **{item.get('params', {})!r})")
        self.preview.setPlainText("\n".join(lines) + "\n")

    def save(self):
        if self.dirty:
            details = json.loads(self.details.toPlainText())
            if not isinstance(details, dict) or not isinstance(details.get("name"), str):
                raise ValueError("Case details must contain a name.")
            for protected in ("id", "mode", "script", "steps"):
                details.pop(protected, None)
            preserved = {key: self.data[key] for key in ("id", "mode", "script", "steps") if key in self.data}
            if self.script is not None:
                write_text(self.project.path(self.data["script"]), self.script.toPlainText())
            self.data.update(details)
            self.project.save(self.relative, {**details, **preserved})
        self.saved()


class SuiteEditor(Editor):
    def __init__(self, project, relative, *, run):
        super().__init__(project, relative)
        self.data = read_json(project.path(relative))
        top = QHBoxLayout()
        top.addWidget(heading(self.data["name"]), 1)
        self.run_btn = button("Paketi çalıştır", run, primary=True)
        top.addWidget(self.run_btn)
        self.layout.addLayout(top)
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.model().rowsMoved.connect(self.edit)
        self.available = combo()
        self.cases = dict((item["id"], item["name"]) for _, item in project.catalog("test_cases"))
        for identifier, name in self.cases.items():
            self.available.addItem(name, identifier)
        for identifier in self.data.get("cases", []):
            self.add_item(identifier)
        self.layout.addWidget(muted("Test sırası"))
        self.layout.addWidget(self.list, 1)
        bar = QHBoxLayout()
        bar.addWidget(self.available, 1)
        bar.addWidget(button("Test ekle", self.add, primary=True))
        bar.addWidget(button("Kaldır", self.remove))
        self.layout.addLayout(bar)
        self.details = CodeEdit(format_json({key: value for key, value in self.data.items() if key not in {"cases", "id"}}), "json")
        self.details.setMaximumHeight(150)
        self.details.textChanged.connect(self.edit)
        self.layout.addWidget(muted("Paket ayarları"))
        self.layout.addWidget(self.details)

    def add_item(self, identifier):
        item = QListWidgetItem(self.cases.get(identifier, identifier))
        item.setData(Qt.ItemDataRole.UserRole, identifier)
        self.list.addItem(item)

    def add(self):
        identifier = self.available.currentData()
        if identifier and all(self.list.item(row).data(Qt.ItemDataRole.UserRole) != identifier
                              for row in range(self.list.count())):
            self.add_item(identifier)
            self.edit()

    def remove(self):
        if self.list.currentRow() >= 0:
            self.list.takeItem(self.list.currentRow())
            self.edit()

    def save(self):
        if self.dirty:
            details = json.loads(self.details.toPlainText())
            if not isinstance(details, dict) or not details.get("name"):
                raise ValueError("Suite settings require a name.")
            self.data = {**details, "id": self.data["id"], "cases": [
                self.list.item(index).data(Qt.ItemDataRole.UserRole) for index in range(self.list.count())]}
            self.project.save(self.relative, self.data)
        self.saved()
