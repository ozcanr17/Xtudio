import json
import re

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QMenu, QSplitter, QStackedWidget, QVBoxLayout, QWidget

from app.libraries import functions
from app.project import read_json, write_text
from automation import __all__ as API
from automation.actions import ACTIONS
from automation.messages import explain
from .editors import Editor, make_target_entries
from .footer import ElidedLabel
from .object_panel import line
from .step_panel import StepPanel
from .test_steps import StepsView
from .theme import colors, scaled
from .widgets import CodeEdit, button, format_json, glyph_button, set_flag

NEVER, STALE = "Henüz çalışmadı", "Son değişiklikten sonra çalışmadı"


class StatusBadge(QLabel):
    def __init__(self):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.kind = "muted"

    def show_status(self, text, kind):
        self.kind = kind
        self.setText(text)
        self.setAccessibleName(text)
        set_flag(self, "badge", kind)
        self.setStyleSheet(f"color: {colors()['focus' if kind == 'running' else kind]};")


class CaseHeader(QWidget):
    def __init__(self, title, menu, panel):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 12, 12, 12)
        row.setSpacing(10)
        self.title = ElidedLabel(title)
        self.title.setObjectName("caseTitle")
        row.addWidget(self.title, 1)
        self.badge = StatusBadge()
        row.addWidget(self.badge)
        self.views = QHBoxLayout()
        self.views.setSpacing(0)
        row.addLayout(self.views)
        self.panel_btn = button("Adımı düzenle", panel)
        self.panel_btn.hide()
        row.addWidget(self.panel_btn)
        self.menu_btn = glyph_button("more", "Test seçenekleri", menu)
        row.addWidget(self.menu_btn)


class CaseEditor(Editor):
    def __init__(self, project, relative, *, inspector=None, commands=()):
        super().__init__(project, relative)
        self.data = read_json(project.path(relative))
        self.commands = commands
        self.outcome, self.stale, self.running = None, False, False
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(12)
        self.layout.addWidget(self.split)
        middle = QFrame()
        middle.setProperty("panel", True)
        content = QVBoxLayout(middle)
        content.setContentsMargins(1, 1, 1, 1)
        content.setSpacing(0)
        self.header = CaseHeader(self.data["name"], self.open_menu, self.toggle_panel)
        content.addWidget(self.header)
        content.addWidget(line())
        self.note = QLabel()
        self.note.setProperty("error", True)
        self.note.setContentsMargins(16, 10, 16, 10)
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.hide()
        content.addWidget(self.note)
        self.pages = QStackedWidget()
        content.addWidget(self.pages, 1)
        self.split.addWidget(middle)
        self.group = QButtonGroup(self)
        self.script = self.preview = None
        self.inspector = inspector
        if self.data.get("mode", "steps") == "python":
            self.build_script(inspector)
        else:
            self.build_steps(inspector)
        details = {key: value for key, value in self.data.items() if key not in {"steps", "id", "script", "mode"}}
        self.details = CodeEdit(format_json(details), "json")
        self.details.setProperty("flat", True)
        self.details.textChanged.connect(self.edit)
        self.pages.addWidget(self.details)
        self.panel.closed.connect(self.toggle_panel)
        self.split.addWidget(self.panel)
        self.split.setStretchFactor(0, 1)
        self.split.setSizes([780, 390])
        self.narrow = None
        self.show_summary()

    def build_script(self, inspector):
        script = self.project.path(self.data["script"])
        self.script = CodeEdit(script.read_text(encoding="utf-8-sig"), completions=self.completions())
        self.script.setProperty("flat", True)
        self.script.textChanged.connect(self.changed_content)
        self.pages.addWidget(self.script)
        self.panel = StepPanel(self.project, inspector, add_label="Koda ekle", only_new=True)
        self.panel.created.connect(self.insert_action)
        self.panel.choice_changed.connect(self.changed.emit)
        self.add_view("Kod", 0)

    def build_steps(self, inspector):
        self.steps = StepsView(self.project, self.data.setdefault("steps", []), inspector)
        self.pages.addWidget(self.steps)
        self.preview = CodeEdit()
        self.preview.setProperty("flat", True)
        self.preview.setReadOnly(True)
        self.pages.addWidget(self.preview)
        self.panel = StepPanel(self.project, inspector)
        self.panel.applied.connect(self.apply_step)
        self.panel.created.connect(self.create_step)
        self.panel.dialog_requested.connect(self.steps.edit_selected)
        self.panel.choice_changed.connect(self.changed.emit)
        self.steps.grid.clicked.connect(lambda *_: self.panel.fresh and self.show_selected())
        self.steps.edited.connect(self.changed_content)
        self.steps.edited.connect(self.generate)
        self.steps.selection_changed.connect(self.show_selected)
        self.add_view("Adımlar", 0)
        self.add_view("Kod", 1)
        if inspector:
            inspector.catalog_changed.connect(self.refresh_names)
            inspector.resources_changed.connect(self.refresh_names)
        self.generate()
        if self.steps.steps:
            self.show_selected()
        else:
            self.panel.start_new()

    def completions(self):
        return [*API, *ACTIONS, *(name for name, _, _ in functions(self.project)), *make_target_entries(self.project, "object")]

    def add_view(self, label, page):
        control = button(label, lambda: self.show_view(page))
        control.setCheckable(True)
        control.setProperty("segment", "first" if page == 0 and self.steps else "last" if self.steps else "only")
        self.group.addButton(control, page)
        self.header.views.addWidget(control)
        control.setChecked(page == 0)

    @property
    def code_view(self):
        return self.pages.currentWidget() in {self.script, self.preview}

    def show_view(self, page):
        self.pages.setCurrentIndex(page)
        if control := self.group.button(page):
            control.setChecked(True)
        else:
            self.group.setExclusive(False)
            for control in self.group.buttons():
                control.setChecked(False)
            self.group.setExclusive(True)
        self.arrange()
        self.changed.emit()

    def show_settings(self):
        self.show_view(self.pages.indexOf(self.details))

    def refresh_names(self):
        self.steps.refresh_targets()
        self.steps.refresh()

    def show_selected(self):
        row = self.steps.current()
        if row is None:
            if not self.panel.fresh:
                self.panel.show_step(None)
        elif self.panel.fresh or self.panel.step != self.steps.steps[row] or not self.panel.title.text().endswith(f" {row + 1}"):
            self.panel.show_step(self.steps.steps[row], row + 1)

    def apply_step(self, step):
        row = next((index for index, item in enumerate(self.steps.steps) if item["id"] == step["id"]), None)
        if row is not None:
            self.steps.refresh_targets()
            self.steps.update_step(row, step, quiet=True)

    def create_step(self, step):
        self.panel.fresh = False
        self.steps.add(step)

    def insert_action(self, step):
        target = step["target"]
        if isinstance(target, str) and target:
            match = next((item for _, item in self.project.catalog("objects") if item["id"] == target), None)
            target = f'{match["engine"]}.{match["key"]}' if match else target
        arguments = f"{step['action']!r}, {target!r}"
        if "timeout" in step:
            arguments += f", timeout={step['timeout']!r}"
        for name, value in step.get("params", {}).items():
            arguments += f", {name}={value!r}"
        cursor = self.script.textCursor()
        cursor.movePosition(cursor.MoveOperation.EndOfBlock)
        text = cursor.block().text()
        indent = re.match(r"[ \t]*", text).group()
        if text.rstrip().endswith(":"):
            indent += "    "
        cursor.insertText(f"\n{indent}action({arguments})")
        self.script.setTextCursor(cursor)
        self.script.set_completions(self.completions())

    def generate(self):
        lines = ["from automation import action, step", ""]
        for item in self.steps.steps:
            if not item.get("enabled", True):
                continue
            description = item.get("description") or item["action"]
            if item["action"] == "comment":
                lines.extend(f"# {text}" for text in description.splitlines())
                continue
            lines.append(f"with step({description!r}):")
            timeout = f", timeout={item['timeout']!r}" if "timeout" in item else ""
            lines.append(f"    action({item['action']!r}, {item.get('target', '')!r}{timeout}, **{item.get('params', {})!r})")
        self.preview.setPlainText("\n".join(lines) + "\n")

    def changed_content(self):
        self.stale = self.stale or self.outcome is not None
        self.outcome = None
        self.note.hide()
        self.show_summary()
        self.edit()

    def undo(self):
        self.script.undo() if self.script else self.steps.undo()

    def redo(self):
        self.script.redo() if self.script else self.steps.redo()

    def set_locked(self, locked):
        if self.steps:
            self.steps.set_locked(locked)
        if self.script:
            self.script.setReadOnly(locked)
        self.details.setReadOnly(locked)
        self.panel.body.setEnabled(not locked)
        self.panel.new_btn.setEnabled(not locked)

    def begin(self):
        self.running, self.outcome, self.stale = True, None, False
        self.note.hide()
        if self.steps:
            self.steps.results.clear()
            self.steps.refresh()
        self.show_summary()

    def mark(self, event):
        if self.steps:
            self.steps.mark(event)
            self.show_summary()

    def finish(self, event):
        self.running, self.outcome = False, event
        if self.steps:
            for key in [key for key, item in self.steps.results.items() if item["status"] == "RUNNING"]:
                del self.steps.results[key]
            self.steps.refresh()
        shown = self.steps and self.steps.counts()[2]
        message = event.get("message") if event["status"] in {"FAIL", "ERROR"} and not shown else ""
        self.note.setText(explain(message) if message else "")
        self.note.setVisible(bool(message))
        self.show_summary()

    def restore(self, results, outcome):
        if outcome:
            if self.steps:
                self.steps.results.update(results)
            self.finish(outcome)

    def show_summary(self):
        total, passed, failed = self.steps.counts() if self.steps else (0, 0, 0)
        status = (self.outcome or {}).get("status")
        if self.running:
            text, kind = f"Çalışıyor, {min(total, passed + failed + 1)} / {total}" if total else "Çalışıyor", "running"
        elif not status:
            text, kind = STALE if self.stale else NEVER, "muted"
        elif failed:
            text, kind = f"{failed} adım başarısız" + (f", {passed} geçti" if passed else ""), "error"
        elif status in {"FAIL", "ERROR"}:
            text, kind = "Başarısız" if status == "FAIL" else "Hata", "error"
        elif status == "CANCELLED":
            text, kind = "Durduruldu" + (f", {passed} adım geçti" if passed else ""), "muted"
        elif total and passed < total:
            text, kind = f"{passed} adım geçti, {total - passed} çalışmadı", "muted"
        else:
            text, kind = f"{total} adımın hepsi geçti" if total > 1 else "Geçti", "success"
        self.header.badge.show_status(text, kind)

    def apply_colors(self):
        self.show_summary()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        narrow = self.width() < scaled(760)
        changed = narrow != self.narrow
        self.narrow = narrow
        steps = self.steps is not None and self.pages.currentWidget() is self.steps or self.script is not None and self.pages.currentIndex() == 0
        self.header.panel_btn.setText("Koda işlem ekle" if self.script else "Düzenle")
        self.header.panel_btn.setVisible(steps and (narrow or self.script is not None) and self.panel.isHidden())
        self.panel.close_btn.setVisible(narrow or self.script is not None)
        if changed or not steps:
            self.panel.setVisible(steps and not narrow and self.script is None)
            self.header.panel_btn.setVisible(steps and self.panel.isHidden())
        elif steps and not narrow and self.script is None:
            self.panel.show()
        self.fit_steps()

    def fit_steps(self):
        if self.steps:
            QTimer.singleShot(0, self, lambda: self.steps.set_narrow(self.steps.width() < scaled(430)))
        self.header.badge.setVisible(self.width() >= scaled(560) and not (self.narrow and not self.panel.isHidden()))

    def toggle_panel(self):
        self.panel.setVisible(self.panel.isHidden())
        self.header.panel_btn.setVisible(self.panel.isHidden())
        if self.narrow:
            width = self.panel.minimumWidth()
            self.split.setSizes([max(1, self.width() - width - self.split.handleWidth()), width])
        self.fit_steps()

    def open_menu(self):
        menu = QMenu(self)
        for action in self.commands:
            menu.addAction(action) if action else menu.addSeparator()
        menu.addSeparator()
        menu.addAction("Test ayarları", self.show_settings)
        menu.exec(self.header.menu_btn.mapToGlobal(self.header.menu_btn.rect().bottomLeft()))

    def save(self):
        if self.dirty:
            details = json.loads(self.details.toPlainText())
            if not isinstance(details, dict) or not isinstance(details.get("name"), str):
                raise ValueError("Test ayarlarında bir ad olmalı.")
            for protected in ("id", "mode", "script", "steps"):
                details.pop(protected, None)
            preserved = {key: self.data[key] for key in ("id", "mode", "script", "steps") if key in self.data}
            if self.steps:
                preserved["steps"] = self.steps.steps
            if self.script is not None:
                write_text(self.project.path(self.data["script"]), self.script.toPlainText())
            self.data.update(details)
            self.header.title.set_text(self.data["name"])
            self.project.save(self.relative, {**details, **preserved})
        self.saved()
