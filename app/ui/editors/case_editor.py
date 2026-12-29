import json
import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from app.browser.browser_session import flag
from app.code_completion import Completer
from app.projects.conversion import convert
from app.projects.libraries import functions
from app.projects.project import new_id, read_json, write_text
from automation import __all__ as API
from automation.actions import ACTIONS
from automation.messages import explain
from automation.names import CodeNames
from automation.steps import following_target
from automation.script import Issue, IssueError, generate, parse, reconcile, render
from app.language import tr
from app.ui.editors.code_editor import CodeView, ScriptEdit
from app.ui.editors.editors import Editor, make_target_entries, parsed
from app.ui.editors.run_fields import RunSheet
from app.ui.shell.footer import ElidedLabel
from app.ui.objects.object_panel import line
from app.ui.steps.step_trace import StepTrace
from app.ui.steps.step_panel import StepPanel
from app.ui.steps.test_steps import StepsView
from app.ui.components.film_view import film_of, watch
from app.ui.components.theme import colors, scaled
from app.ui.components.widgets import CodeEdit, GlideRow, Menu, Splitter, button, format_json, glyph_button, least_width, set_flag

NEVER, STALE = tr("Henüz çalışmadı"), tr("Son değişiklikten sonra çalışmadı")
BROKEN = (tr("Kod görünümünde düzeltilmesi gereken bir satır var. Adımlar son geçerli hâlinde duruyor. "
          "Adımları değiştirmek veya testi çalıştırmak için önce Kod görünümündeki satırı düzelt."))


PROTECTED = ("id", "mode", "script", "steps", "code_draft")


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
    def __init__(self, title, menu, panel, settings=None, film=lambda: None):
        super().__init__()
        row = GlideRow(self)
        row.setContentsMargins(16, 12, 12, 12)
        row.setSpacing(10)
        self.back_btn = button(tr("Koşuma dön"), self.go_back, outline=True, glyph="left")
        self.back_btn.hide()
        self.back, self.back_label = None, ""
        row.addWidget(self.back_btn)
        self.title = ElidedLabel(title)
        self.title.setObjectName("caseTitle")
        row.addWidget(self.title, 1)
        self.panel_btn = button(tr("Adımı düzenle"), panel)
        self.panel_btn.hide()
        row.addWidget(self.panel_btn)
        self.badge = StatusBadge()
        row.addWidget(self.badge)
        self.film_btn = button(tr("Videoyu izle"), film, outline=True, glyph="video")
        self.film_btn.setAccessibleName(tr("Son çalıştırmanın videosunu izle"))
        self.film_btn.setToolTip(tr("Son çalıştırmanın videosunu izle"))
        self.film_btn.hide()
        row.addWidget(self.film_btn)
        self.views = QHBoxLayout()
        self.views.setSpacing(0)
        row.addLayout(self.views)
        self.settings_label = tr("Test ayarları")
        self.settings_btn = button(self.settings_label, settings or menu, glyph="settings")
        self.settings_btn.setAccessibleName(self.settings_label)
        row.addWidget(self.settings_btn)
        if settings is None:
            self.settings_btn.hide()
        self.menu_btn = glyph_button("more", tr("Test seçenekleri"), menu)
        self.menu_btn.setProperty("tool", True)
        row.addWidget(self.menu_btn)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def show_back(self, back=None, label=""):
        self.back, self.back_label = back, label or tr("Koşuma dön")
        self.back_btn.setAccessibleName(self.back_label)
        self.back_btn.setToolTip(self.back_label)
        self.back_btn.setVisible(back is not None)
        self.arrange()

    def go_back(self):
        back = self.back
        self.show_back()
        if back:
            back()

    def show_status(self, text, kind):
        self.badge.show_status(text, kind)
        self.arrange()

    def show_settings_count(self, count):
        self.settings_label = tr("Test ayarları") + (f" · {count}" if count else "")
        self.settings_btn.setToolTip(tr("{} ayar bu teste özel", count) if count else tr("Tarayıcı, ekran, boyut, açılış adresi gibi ayarları yalnız bu test için değiştir"))
        self.arrange()

    def arrange(self):
        row = self.layout()
        needed = lambda: row.sizeHint().width() - max(0, self.title.sizeHint().width() - scaled(180)) + (self.badge.sizeHint().width() + row.spacing() if self.badge.isHidden() else 0)
        labels = ((self.settings_btn, self.settings_label), (self.film_btn, tr("Videoyu izle")), (self.back_btn, self.back_label if self.back else ""))
        for control, label in labels:
            control.setText(label)
        for control, _ in labels:
            if needed() > self.width():
                control.setText("")
        self.badge.setVisible(self.width() >= needed())
        self.setMinimumWidth(least_width(row, {self.title: scaled(56), self.badge: 0, self.settings_btn: self.menu_btn.sizeHint().width(), self.film_btn: self.menu_btn.sizeHint().width(), self.back_btn: self.menu_btn.sizeHint().width()}))


class CaseEditor(Editor):
    converted = Signal(str)
    image_requested = Signal(str)

    def __init__(self, project, relative, *, inspector=None, commands=()):
        super().__init__(project, relative)
        self.data = read_json(project.path(relative))
        self.commands, self.studio = commands, getattr(inspector, "studio", None)
        self.outcome, self.stale, self.running = None, False, False
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.split = Splitter()
        self.layout.addWidget(self.split)
        middle = QFrame()
        middle.setProperty("panel", True)
        content = QVBoxLayout(middle)
        content.setContentsMargins(1, 1, 1, 1)
        content.setSpacing(0)
        self.header = CaseHeader(self.data["name"], self.open_menu, self.toggle_panel, self.edit_settings if self.studio else None, self.watch)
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
        self.script = self.code = self.names = self.trace = None
        self.inspector = inspector
        self.locked = self.syncing = self.broken = self.outdated = False
        self.removed = {}
        if self.data.get("mode", "steps") == "python":
            self.build_script(inspector)
        else:
            self.build_steps(inspector)
        details = {key: value for key, value in self.data.items() if key not in PROTECTED}
        self.details = CodeEdit(format_json(details), "json")
        self.details.setProperty("flat", True)
        self.details.content_changed.connect(self.edit)
        self.pages.addWidget(self.details)
        self.panel.closed.connect(self.toggle_panel)
        self.split.addWidget(self.panel)
        self.split.setStretchFactor(0, 1)
        self.split.setSizes([780, 390])
        self.narrow = None
        self.show_summary()
        self.show_run_note()
        self.show_switch()

    def build_script(self, inspector):
        script = self.project.path(self.data["script"])
        self.script = ScriptEdit(script.read_text(encoding="utf-8-sig"))
        self.build_names()
        self.script.completion_changed.connect(self.changed.emit)
        self.script.content_changed.connect(self.changed_content)
        self.pages.addWidget(self.script)
        self.panel = StepPanel(self.project, inspector, add_label=tr("Koda ekle"), only_new=True)
        self.panel.created.connect(self.insert_action)
        self.panel.choice_changed.connect(self.changed.emit)
        self.trace = StepTrace(self.project, lambda: self.data["name"])
        self.pages.addWidget(self.trace)
        self.add_view(tr("Kod"), 0)
        self.add_view(tr("Sonuç"), 1)

    def build_steps(self, inspector):
        self.steps = StepsView(self.project, self.data.setdefault("steps", []), inspector,
                               None if self.relative.startswith("shared_steps/") else (*(self.data.get("variables") or {}), *(self.data.get("parameters") or {})))
        self.steps.own = self.data.get("case_id", "")
        self.steps.test_name = lambda: self.data["name"]
        self.pages.addWidget(self.steps)
        self.code = CodeView()
        self.code.synced.connect(self.code_synced)
        self.code.convert_requested.connect(self.convert)
        self.code.discard_requested.connect(self.discard_code)
        self.code.line_changed.connect(self.changed.emit)
        self.pages.addWidget(self.code)
        self.panel = StepPanel(self.project, inspector)
        self.steps.form = self.panel
        self.steps.bind_panel(self.panel)
        self.panel.travelled = lambda: (self.steps.pages_seen, self.steps.last, self.data)
        self.panel.applied.connect(self.apply_step)
        self.panel.edited.connect(self.changed.emit)
        self.panel.add_requested.connect(self.steps.add_step)
        self.panel.settings_requested.connect(self.image_requested)
        self.panel.dialog_requested.connect(self.steps.edit_selected)
        self.panel.choice_changed.connect(self.changed.emit)

        self.steps.edited.connect(self.changed_content)
        self.steps.edited.connect(self.generate)
        self.steps.selection_changed.connect(self.show_selected)
        self.add_view(tr("Adımlar"), 0)
        self.add_view(tr("Kod"), 1)
        if inspector:
            inspector.catalog_changed.connect(self.refresh_names)
            inspector.resources_changed.connect(self.refresh_names)
        self.outdated = True
        if draft := self.data.get("code_draft"):
            self.build_names()
            self.code.load(draft)
            self.code.show_issues(parse(draft, self.names)[1])
            self.outdated = False
            self.broken = True
        self.show_selected()

    def completions(self):
        return [*API, *ACTIONS, *(name for name, _, _ in functions(self.project)), *make_target_entries(self.project, "object")]

    def add_view(self, label, page):
        control = button(label, lambda: self.show_view(page))
        control.setCheckable(True)
        control.setProperty("segment", "first" if page == 0 else "last")
        self.group.addButton(control, page)
        self.header.views.addWidget(control)
        control.setChecked(page == 0)

    def show_switch(self):
        wanted = self.steps is None or self.studio is None or flag(self.studio.settings, "show_code")
        for control in self.group.buttons():
            control.setVisible(wanted or self.broken or self.pages.currentIndex() != 0)
        self.header.arrange()

    def offer_code(self):
        if self.steps and self.code_view and not flag(self.studio.settings, "show_code") and not self.broken:
            self.show_view(0)
        self.show_switch()

    @property
    def code_view(self):
        return self.pages.currentWidget() in {self.script, self.code}

    def settle(self, drop=False):
        return self.steps is None or self.steps.settle(drop)

    def show_view(self, page):
        if page != self.pages.currentIndex() and not self.settle():
            self.group.button(self.pages.currentIndex()).setChecked(True)
            return
        if self.steps and self.code_view and self.pages.widget(page) is not self.code:
            self.code.flush()
            if not self.broken and (row := self.code.step_at_cursor()) is not None:
                self.steps.grid.selectRow(row)
        self.pages.setCurrentIndex(page)
        if control := self.group.button(page):
            control.setChecked(True)
        else:
            self.group.setExclusive(False)
            for control in self.group.buttons():
                control.setChecked(False)
            self.group.setExclusive(True)
        if self.steps:
            if self.code_view and self.outdated:
                self.generate()
                self.code.editor.go_to_line(self.code.step_line(self.steps.current()))
            if self.code_view:
                self.code.editor.setFocus()
            self.set_broken(self.broken)
        self.arrange()
        self.changed.emit()

    def edit_settings(self, advanced=False):
        try:
            details = json.loads(self.details.toPlainText())
        except ValueError:
            self.show_settings()
            return
        if self.locked or not self.studio:
            return
        given = details.pop("run", None) or {}
        sheet = RunSheet(self, self.studio.settings, self.data["name"], given, details, self.project, advanced)
        if sheet.exec():
            values = sheet.fields.values()
            self.details.setPlainText(format_json({**sheet.details, **({"run": values} if values else {})}))
            self.show_run_note()

    def show_run_note(self):
        try:
            count = len(json.loads(self.details.toPlainText()).get("run") or {})
        except (ValueError, AttributeError):
            return
        self.header.show_settings_count(count)

    def show_settings(self):
        self.show_view(self.pages.indexOf(self.details))

    def refresh_names(self):
        self.steps.refresh_targets()
        self.steps.refresh()
        if self.syncing or self.outdated:
            return
        self.build_names()
        if not self.broken and not self.code.pending and self.source() != self.shown_source:
            self.generate()

    def show_selected(self):
        row = self.steps.current()
        if row is None:
            self.panel.show_step(None)
            return
        self.panel.offer(self.steps.steps, row)
        if not self.panel.shows(self.steps.steps[row], row + 1):
            step = self.steps.steps[row]
            self.panel.show_step(step, row + 1, bool((step.get("params") or {}).get("until_next")) and not following_target(self.steps.steps, row))

    def apply_step(self, step):
        row = next((index for index, item in enumerate(self.steps.steps) if item["id"] == step["id"]), None)
        if row is not None:
            self.steps.refresh_targets()
            self.steps.update_step(row, step, quiet=True)


    def insert_action(self, step):
        self.build_names()
        cursor = self.script.textCursor()
        cursor.movePosition(cursor.MoveOperation.EndOfBlock)
        text = cursor.block().text()
        indent = re.match(r"[ \t]*", text).group()
        if text.rstrip().endswith(":"):
            indent += "    "
        cursor.insertText(f"\n{indent}{render(step, self.names)}")
        self.script.setTextCursor(cursor)

    def build_names(self):
        names = CodeNames(self.project)
        if self.inspector:
            names.add_catalog(self.inspector.catalog, self.inspector.replay_url)
        if self.steps:
            names.add_steps(self.steps.steps)
        self.names = names
        completer = Completer(names, self.completions() if self.script else ())
        if self.script:
            self.script.completer_source = completer
        else:
            self.code.set_names(names, completer)

    def source(self):
        return generate(self.data["name"], self.steps.steps, self.names)

    def generate(self):
        if self.syncing or self.broken:
            return
        self.outdated = not self.code_view
        if self.outdated:
            return
        self.build_names()
        self.shown_source = self.source()
        self.code.load(self.shown_source)

    def code_synced(self, statements):
        self.syncing, broken = True, statements is None
        try:
            if not broken:
                self.steps.replace(reconcile(self.steps.steps, statements, self.names, new_id, self.save_target, self.removed))
        except IssueError as exc:
            broken = True
            self.code.show_issues([exc.issue])
        except (OSError, ValueError) as exc:
            broken = True
            self.code.show_issues([Issue(self.code.line, explain(str(exc)))])
        finally:
            self.syncing = False
        changed = broken or self.broken
        self.set_broken(broken)
        if not broken:
            self.build_names()
            self.shown_source = self.source()
        if changed:
            self.edit()
        self.changed.emit()

    def set_broken(self, broken):
        self.broken = broken
        self.apply_lock()
        self.note.setText(BROKEN if broken else "")
        self.note.setVisible(broken and not self.code_view)
        self.show_switch()

    def discard_code(self):
        self.set_broken(False)
        self.generate()
        self.edit()

    def save_target(self, entry):
        return self.inspector.add_catalog_target(entry)

    def convert(self):
        if not self.settle():
            return
        if self.outdated:
            self.build_names()
        source = self.source() if self.outdated else self.code.editor.toPlainText()
        self.syncing = True
        try:
            relative = convert(self.project, self.data, source, self.names, self.save_target)
        except (OSError, ValueError) as exc:
            self.note.setText(explain(str(exc)))
            self.note.show()
            return
        finally:
            self.syncing = False
        if self.broken:
            self.discard_code()
        self.converted.emit(relative)

    def ready(self):
        if self.steps:
            self.code.flush()
        return not self.broken

    def changed_content(self):
        self.stale = self.stale or self.outcome is not None
        self.outcome = None
        self.note.hide()
        self.show_summary()
        self.edit()

    def undo(self):
        self.history("undo")

    def redo(self):
        self.history("redo")

    def history(self, name):
        source = self.script or self.code.editor if self.code_view else self.steps
        if source is not None:
            getattr(source, name)()

    def set_locked(self, locked):
        self.locked = locked
        self.apply_lock()

    def apply_lock(self):
        locked = self.locked
        (self.script or self.code.editor).setReadOnly(locked)
        self.details.setReadOnly(locked)
        if self.steps:
            locked = locked or self.broken
            self.steps.set_locked(locked)
        self.panel.body.setEnabled(not locked)
        self.panel.new_btn.setEnabled(not locked)

    def begin(self):
        self.running, self.outcome, self.stale = True, None, False
        self.header.show_back()
        self.note.hide()
        self.forget()
        if self.steps:
            self.steps.refresh()
        if self.trace:
            self.show_view(1)
        self.show_summary()

    def forget(self):
        for shown in filter(None, (self.steps and self.steps.results, self.trace)):
            shown.clear()

    def mark(self, event):
        if self.trace:
            self.trace.mark(event)
            self.show_summary()
        if self.steps:
            self.steps.mark(event)
            self.show_summary()

    def watch(self):
        if watch(self, self.project, self.outcome, self.data["name"]):
            self.show_summary()

    def finish(self, event):
        self.running, self.outcome = False, event
        for shown in filter(None, (self.steps, self.trace)):
            shown.film = {**event, "name": self.data["name"]}
        if self.steps:
            for key in [key for key, item in self.steps.results.items() if item["status"] == "RUNNING"]:
                del self.steps.results[key]
            shown = (self.panel.saved or {}).get("id")
            self.steps.refresh(next((row for row, step in enumerate(self.steps.steps) if step["id"] == shown), None))
            if not shown:
                self.show_selected()
        if self.trace:
            for key in [key for key, item in self.trace.steps.items() if item["status"] == "RUNNING"]:
                del self.trace.steps[key]
            self.trace.load(self.trace.steps)
        shown = (self.steps or self.trace).counts()[2]
        message = event.get("message") if event["status"] in {"FAIL", "ERROR"} and not shown else ""
        self.note.setText(explain(message) if message else "")
        self.note.setVisible(bool(message))
        self.show_summary()

    def restore(self, results, outcome):
        if outcome:
            if self.steps:
                self.steps.results.update(results)
            else:
                self.trace.load(results)
            self.finish(outcome)

    def show_summary(self):
        total, passed, failed = (self.steps or self.trace).counts() if self.steps or self.trace else (0, 0, 0)
        status = (self.outcome or {}).get("status")
        if self.running:
            text, kind = tr("Çalışıyor, {} / {}", min(total, passed + failed + 1), total) if total and self.steps else tr("Çalışıyor"), "running"
        elif not status:
            text, kind = STALE if self.stale else NEVER, "muted"
        elif failed:
            text, kind = tr("{} adım başarısız", failed) + (tr(", {} geçti", passed) if passed else ""), "error"
        elif status in {"FAIL", "ERROR"}:
            text, kind = tr("Başarısız") if status == "FAIL" else tr("Hata"), "error"
        elif status == "CANCELLED":
            text, kind = tr("Durduruldu") + (tr(", {} adım geçti", passed) if passed else ""), "muted"
        elif total and passed < total:
            text, kind = tr("{} adım geçti, {} çalışmadı", passed, total - passed), "muted"
        else:
            text, kind = tr("{} adımın hepsi geçti", total) if total > 1 else tr("Geçti"), "success"
        if tried := (self.outcome or {}).get("tried"):
            text += tr(" ({}. denemede)", len(tried) + 1)
        self.header.film_btn.setVisible(not self.running and bool(film_of(self.project, self.outcome)))
        self.header.arrange()
        self.header.show_status(text, kind)

    def apply_colors(self):
        (self.script or self.code).apply_colors()
        self.details.highlighter.apply_colors()
        self.show_summary()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        narrow = self.width() < scaled(760)
        changed = narrow != self.narrow
        self.narrow = narrow
        steps = self.steps is not None and self.pages.currentWidget() is self.steps or self.script is not None and self.pages.currentIndex() == 0
        self.header.panel_btn.setText(tr("Koda işlem ekle") if self.script else tr("Düzenle"))
        self.header.panel_btn.setVisible(steps and (narrow or self.script is not None) and self.panel.isHidden())
        self.panel.close_btn.setVisible(narrow or self.script is not None)
        if changed or not steps:
            self.panel.setVisible(steps and not narrow and self.script is None)
            self.header.panel_btn.setVisible(steps and self.panel.isHidden())
        elif steps and not narrow and self.script is None:
            self.panel.show()

    def toggle_panel(self):
        self.panel.setVisible(self.panel.isHidden())
        self.header.panel_btn.setVisible(self.panel.isHidden())
        if self.narrow:
            width = self.panel.minimumWidth()
            self.split.setSizes([max(1, self.width() - width - self.split.handleWidth()), width])

    def open_menu(self):
        menu = Menu(parent=self)
        for action in self.commands:
            menu.addAction(action) if action else menu.addSeparator()
        menu.addSeparator()
        menu.addAction(tr("Test ayarları"), lambda: self.edit_settings())
        menu.addAction(tr("Gelişmiş ayarlar"), lambda: self.edit_settings(True))
        if self.steps:
            menu.addAction(tr("Python testine dönüştür"), self.convert).setEnabled(bool(self.steps.steps) and not self.locked and self.relative.startswith("test_cases/"))
        menu.exec(self.header.menu_btn.mapToGlobal(self.header.menu_btn.rect().bottomLeft()))

    def shown_text(self, path):
        return self.script.toPlainText() if self.script is not None and path.suffix == ".py" else None

    def save(self):
        if self.steps:
            self.code.flush()
        if self.dirty:
            details = parsed(self.details.toPlainText(), tr("Test ayarları"))
            if not isinstance(details, dict) or not isinstance(details.get("name"), str):
                raise ValueError(tr("Test ayarlarında bir ad olmalı."))
            for protected in PROTECTED:
                details.pop(protected, None)
            preserved = {key: self.data[key] for key in ("id", "mode", "script", "steps") if key in self.data}
            if self.steps:
                preserved["steps"] = self.steps.steps
                if self.broken:
                    preserved["code_draft"] = self.code.editor.toPlainText()
                self.data.pop("code_draft", None)
            if self.script is not None:
                write_text(self.project.path(self.data["script"]), self.script.toPlainText())
            self.data.update(details)
            self.header.title.set_text(self.data["name"])
            self.project.save(self.relative, {**details, **preserved})
        self.saved()
