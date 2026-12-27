"""Resource, suite and base editors."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.projects.libraries import functions
from app.projects.project import WRITTEN, signature, write_text
from automation import __all__ as API
from app.language import tr
from app.ui.components.widgets import CodeEdit, button, heading, muted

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


def parsed(text, name=""):
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(tr("{} okunamadı. {}. satırdaki yazımı kontrol et.", name or tr("Gelişmiş ayarlar"), exc.lineno)) from exc


class Editor(QWidget):
    changed = Signal()

    def __init__(self, project, relative):
        super().__init__()
        self.project = project
        self.relative = relative
        self.dirty = self.running = False
        self.seen, self.used = {}, 0
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(9, 8, 9, 8)
        self.steps = None

    def edit(self):
        self.dirty = True
        self.changed.emit()

    def files(self):
        relatives = [self.relative, getattr(self, "data", {}).get("script")]
        return [path for relative in relatives if relative and (path := self.project.path(relative)).is_file()]

    def witness(self):
        self.seen = {path: (signature(path), path.read_bytes()) for path in self.files()}

    def altered(self):
        for path in self.files():
            if path not in self.seen:
                continue
            (sign, content), now = self.seen[path], signature(path)
            if now in (sign, WRITTEN.get(str(path))):
                continue
            found = path.read_bytes()
            if found != content and found.decode("utf-8-sig", "replace").replace("\r\n", "\n") != self.shown_text(path):
                return True
            self.seen[path] = now, found
        return False

    def shown_text(self, path):
        return None

    def saved(self):
        self.dirty = False
        self.witness()
        self.changed.emit()

    def commit(self):
        return True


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
            self.text.content_changed.connect(self.edit)
            self.layout.addWidget(self.text, 1)

    def files(self):
        return super().files() if self.text else []

    def shown_text(self, path):
        return self.text.toPlainText()

    def save(self):
        if self.text and self.dirty:
            content = self.text.toPlainText()
            if self.suffix == ".json":
                data = parsed(content, self.path.name)
                self.project.save(self.relative, data)
            else:
                write_text(self.path, content)
        self.saved()
