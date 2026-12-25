"""Resource, suite and base editors."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from app.projects.libraries import functions
from app.projects.project import read_json, write_text
from automation import __all__ as API
from automation.messages import explain
from app.language import tr
from app.ui.components.delegates import SelectionDelegate
from app.ui.steps.step_view import RESULTS
from app.ui.components.theme import colors, icon_pixmap, scaled
from app.ui.components.widgets import CodeEdit, button, combo, format_json, heading, muted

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
            self.layout.addWidget(muted(tr("{} × {} px", pixmap.width(), pixmap.height())))
            self.layout.addWidget(image, 1)
        elif self.suffix == ".html" or self.path.stat().st_size > 2_000_000:
            self.layout.addWidget(muted(tr("Bu dosyayı Windows’taki uygulamasıyla aç.")), 1)
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            self.layout.addWidget(button(tr("Dosyayı aç"), lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path)))))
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


class SuiteEditor(Editor):
    def __init__(self, project, relative):
        super().__init__(project, relative)
        self.data = read_json(project.path(relative))
        self.outcomes = {}
        self.layout.setContentsMargins(0, 0, 0, 0)
        panel = QFrame()
        panel.setProperty("panel", True)
        content = QVBoxLayout(panel)
        content.setContentsMargins(16, 14, 16, 14)
        content.setSpacing(9)
        self.title = QLabel(self.data["name"])
        self.title.setObjectName("caseTitle")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        content.addWidget(self.title)
        content.addWidget(muted(tr("Testler bu sırayla çalışır. Sıralamak için sürükle.")))
        self.note = QLabel()
        self.note.setProperty("error", True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        self.note.hide()
        content.addWidget(self.note)
        self.list = QListWidget()
        self.list.setAccessibleName(tr("Paketteki testler"))
        self.list.setItemDelegate(SelectionDelegate(self.list))
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.model().rowsMoved.connect(self.edit)
        self.available = combo()
        self.available.setAccessibleName(tr("Eklenecek test"))
        self.cases = dict((item["id"], item["name"]) for _, item in project.catalog("test_cases"))
        for identifier, name in self.cases.items():
            self.available.addItem(name, identifier)
        for identifier in self.data.get("cases", []):
            self.add_item(identifier)
        content.addWidget(self.list, 1)
        bar = QHBoxLayout()
        bar.addWidget(self.available, 1)
        self.add_btn = button(tr("Test ekle"), self.add, glyph="add")
        self.remove_btn = button(tr("Kaldır"), self.remove)
        bar.addWidget(self.add_btn)
        bar.addWidget(self.remove_btn)
        content.addLayout(bar)
        self.details = CodeEdit(format_json({key: value for key, value in self.data.items() if key not in {"cases", "id"}}), "json")
        self.details.setMaximumHeight(150)
        self.details.textChanged.connect(self.edit)
        content.addWidget(muted(tr("Paket ayarları")))
        content.addWidget(self.details)
        self.layout.addWidget(panel)

    def add_item(self, identifier):
        item = QListWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole, identifier)
        self.list.addItem(item)
        self.show_outcome(item)

    def show_outcome(self, item):
        identifier = item.data(Qt.ItemDataRole.UserRole)
        status = self.outcomes.get(identifier, "")
        name = self.cases.get(identifier, identifier)
        label, glyph, color = RESULTS.get(status, RESULTS[""])[:3]
        item.setText(f"{name}   ·   {label}" if status else name)
        item.setIcon(QIcon(icon_pixmap(glyph, colors()[color], scaled(16))) if status else QIcon())

    def set_outcome(self, identifier, status):
        self.outcomes[identifier] = status
        for row in range(self.list.count()):
            self.show_outcome(self.list.item(row))

    def show_problem(self, message):
        self.note.setText(explain(message) if message else "")
        self.note.setVisible(bool(message))

    def begin(self):
        self.show_problem("")
        self.outcomes.clear()
        self.apply_colors()

    def apply_colors(self):
        for row in range(self.list.count()):
            self.show_outcome(self.list.item(row))

    def set_locked(self, locked):
        for control in (self.list, self.available, self.add_btn, self.remove_btn):
            control.setEnabled(not locked)
        self.details.setReadOnly(locked)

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
                raise ValueError(tr("Paket ayarlarında bir ad olmalı."))
            self.data = {**details, "id": self.data["id"], "cases": [
                self.list.item(index).data(Qt.ItemDataRole.UserRole) for index in range(self.list.count())]}
            self.title.setText(self.data["name"])
            self.project.save(self.relative, self.data)
        self.saved()
