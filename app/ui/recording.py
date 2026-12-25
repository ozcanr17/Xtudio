"""A scratch recording can be edited, played and exported without a project."""
from __future__ import annotations

import copy
import time
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths, QTimer, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from app.draft import Draft
from app.project import new_step, write_text
from app.web_recording import python_script
from automation.messages import explain
from automation.steps import bounded_wait, wait_params
from app.language import tr
from .browser_preferences import browser_session_options
from .object_panel import line
from .step_clipboard import can_paste, copy_steps, pasted_steps
from .step_editor import StepEditor
from .step_panel import StepPanel
from .step_table import Cell, StepTable
from .step_view import RESULTS, StepNames, kind, value_cell, value_text
from .widgets import Menu, button, combo, glyph_button, heading, muted, set_flag

STATUS = {"running": "RUNNING", "passed": "PASS", "error": "ERROR", "skipped": "SKIP"}


def draft_path(settings):
    if settings.format() == QSettings.Format.IniFormat:
        return Path(settings.fileName()).parent / "draft.json"
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)) / "draft.json"


class TransferDialog(QDialog):
    def __init__(self, parent, cases):
        super().__init__(parent)
        self.setWindowTitle(tr("Teste aktar"))
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(8)
        layout.addWidget(heading(tr("Taslağı hangi teste aktaralım?")))
        layout.addWidget(muted(tr("Hedef test")))
        self.target = combo()
        self.target.setAccessibleName(tr("Hedef test"))
        self.target.addItem(tr("Yeni test"), None)
        for relative, name in cases:
            self.target.addItem(name, relative)
        layout.addWidget(self.target)
        self.name_label = muted(tr("Test adı"))
        layout.addWidget(self.name_label)
        self.name = QLineEdit(tr("Yeni senaryo"))
        self.name.setAccessibleName(tr("Test adı"))
        self.name.selectAll()
        layout.addWidget(self.name)
        self.note = muted("")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(tr("Vazgeç"), self.reject))
        self.accept_btn = button(tr("Aktar"), self.accept, primary=True)
        self.accept_btn.setDefault(True)
        row.addWidget(self.accept_btn)
        layout.addLayout(row)
        self.target.currentIndexChanged.connect(self.refresh)
        self.name.textChanged.connect(self.refresh)
        self.refresh()
        self.name.setFocus()

    def refresh(self, *_):
        new = self.target.currentData() is None
        self.name.setVisible(new)
        self.name_label.setVisible(new)
        self.note.setText("" if new else tr("Adımlar seçtiğin testin sonuna eklenir."))
        self.accept_btn.setEnabled(not new or bool(self.name.text().strip()))


class RecordingPage(QWidget):
    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.draft = Draft()
        self.results, self.notes = {}, {}
        self.running = False
        self.snapshot = []
        self.index = 0
        self.wait_end = None
        self.wait_target = None
        self.notice = ""
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.tick)
        self.save_timer = QTimer(self, singleShot=True, interval=400)
        self.save_timer.timeout.connect(self.save)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.build_strip(layout)
        workspace = QWidget()
        frame = QVBoxLayout(workspace)
        frame.setContentsMargins(16, 12, 16, 12)
        self.divider = QSplitter(Qt.Orientation.Horizontal)
        self.divider.setChildrenCollapsible(False)
        self.divider.setHandleWidth(12)
        frame.addWidget(self.divider)
        layout.addWidget(workspace, 1)
        self.build_list()
        self.editor = StepEditor()
        self.editor.changed.connect(self.edited)
        self.editor.shifted.connect(self.move)
        self.editor.removal.connect(self.remove)
        self.side = QStackedWidget()
        self.side.addWidget(self.editor)
        self.adder = None
        self.record_at = None
        self.divider.addWidget(self.side)
        self.divider.setStretchFactor(0, 5)
        self.divider.setStretchFactor(1, 2)
        self.divider.setSizes([1000, 400])
        self.restore()

    @property
    def steps(self):
        return self.draft.steps

    @property
    def recording(self):
        return self.draft.base is not None

    def build_strip(self, layout):
        self.strip = QWidget()
        self.strip.setProperty("bar", True)
        self.strip.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = QHBoxLayout(self.strip)
        row.setContentsMargins(16, 13, 16, 13)
        row.setSpacing(14)
        self.record_btn = self.studio.inspector.record_btn
        self.record_btn.setProperty("record", True)
        self.record_btn.setMinimumWidth(150)
        row.addWidget(self.record_btn)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        self.title = QLabel()
        self.title.setProperty("heading", True)
        self.feedback = muted("")
        self.feedback.setWordWrap(True)
        texts.addWidget(self.title)
        texts.addWidget(self.feedback)
        row.addLayout(texts, 1)
        self.play_btn = button(tr("Taslağı oynat"), self.play, glyph="run")
        self.stop_btn = button(tr("Durdur"), self.stop, glyph="stop")
        self.clear_btn = button(tr("Taslağı sil"), self.clear, quiet=True)
        self.menu_btn = glyph_button("more", tr("Taslak seçenekleri"), self.open_menu)
        for control in (self.play_btn, self.stop_btn, self.clear_btn, self.menu_btn):
            row.addWidget(control)
        layout.addWidget(self.strip)

    def build_list(self):
        panel = QFrame()
        panel.setProperty("panel", True)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(1, 0, 1, 1)
        layout.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(15, 7, 10, 7)
        top.setSpacing(8)
        top.addWidget(heading(tr("Kaydedilen adımlar")))
        self.count = muted("")
        top.addWidget(self.count)
        top.addStretch()
        self.undo_btn = button(tr("Geri al"), self.undo, quiet=True)
        self.wait_btn = button(tr("Bekleme ekle"), self.insert_wait, quiet=True, glyph="clock")
        self.wait_btn.setToolTip(tr("Sonraki nesne görününce bekleme erken biter."))
        self.step_btn = button(tr("Adım ekle"), self.show_adder, quiet=True, glyph="add")
        self.step_btn.setToolTip(tr("Seçili adımın altına yeni bir adım ekler."))
        top.addWidget(self.undo_btn)
        top.addWidget(self.step_btn)
        top.addWidget(self.wait_btn)
        layout.addLayout(top)
        layout.addWidget(line())
        self.pages = QStackedWidget()
        empty = QWidget()
        box = QVBoxLayout(empty)
        box.setContentsMargins(24, 24, 24, 24)
        box.addStretch()
        title = QLabel(tr("Henüz adım yok"))
        title.setProperty("title", True)
        note = muted(tr("Kaydı başlat, sonra tarayıcıda senaryonu yap. Tıklamalar, yazılanlar, sayfa geçişleri ve beklemeler buraya düşer."))
        note.setWordWrap(True)
        box.addWidget(title)
        box.addWidget(note)
        box.addStretch(2)
        self.pages.addWidget(empty)
        self.grid = StepTable([tr("Sıra"), tr("Tür"), tr("Nesne"), tr("Değer"), tr("Sonuç")], [40, 142, 0, 0, 104])
        self.grid.setAccessibleName(tr("Taslak adımları"))
        self.grid.itemSelectionChanged.connect(self.selected)
        self.grid.moved.connect(self.drag)
        self.grid.shifted.connect(self.move)
        self.grid.removal.connect(self.remove)
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.grid.copied.connect(self.copy)
        self.grid.cut.connect(self.cut)
        self.grid.pasted.connect(self.paste)
        self.grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self.step_menu)
        self.pages.addWidget(self.grid)
        layout.addWidget(self.pages, 1)
        self.divider.addWidget(panel)

    def restore(self):
        try:
            path = draft_path(self.studio.settings)
            if path.is_file():
                self.draft = Draft.load(path)
        except (OSError, ValueError, TypeError) as exc:
            self.notice = tr("Önceki taslak açılamadı: {}", exc)
        self.refresh(0 if self.steps else -1)

    def save(self):
        self.save_timer.stop()
        try:
            self.draft.save(draft_path(self.studio.settings))
        except OSError as exc:
            self.show_notice(tr("Taslak saklanamadı: {}", exc))

    def show_notice(self, text=""):
        self.notice = text
        self.update_strip()

    def update_strip(self):
        step = self.index if self.running else 0
        if self.recording:
            title, note = tr("Kaydediliyor"), tr("Tarayıcıdaki tıklama, yazma, sayfa geçişi ve beklemeler listeye eklenir.")
        elif self.running:
            title, note = tr("Taslak oynatılıyor"), tr("{} / {}. adım çalışıyor.", step, len(self.snapshot)) if step else tr("Tarayıcı hazırlanıyor…")
        elif not self.steps:
            title, note = tr("Senaryonu kaydet"), tr("Kaydı başlatınca tarayıcıda yaptıkların adıma dönüşür.")
        elif "error" in self.results.values():
            title, note = tr("Taslak {}. adımda durdu", self.index), tr("Adımı düzeltip taslağı yeniden oynat.")
        elif self.draft.transferred:
            title, note = tr("Taslak teste aktarıldı"), tr("Değiştirip yeniden aktarabilir veya kayda devam edebilirsin.")
        else:
            title, note = tr("Kayıt durdu, taslak hazır"), tr("Taslak henüz teste aktarılmadı. Oynatmak için kaydetmen gerekmez.")
        self.title.setText(title)
        self.feedback.setText(self.notice or note)
        set_flag(self.strip, "recording", self.recording)

    def update_buttons(self):
        idle, filled = not self.running and not self.recording, bool(self.steps)
        for control in (self.play_btn, self.clear_btn, self.wait_btn):
            control.setEnabled(idle and filled)
        self.step_btn.setEnabled(idle)
        if self.adder:
            self.adder.body.setEnabled(idle)
            self.adder.add_btn.setEnabled(idle)
        self.undo_btn.setEnabled(idle and bool(self.draft.past))
        self.play_btn.setVisible(not self.running)
        self.stop_btn.setVisible(self.running)
        self.grid.locked = not idle
        self.update_strip()
        self.studio.inspector.update_buttons()

    def row(self, step, index, names):
        label, glyph = kind(step)
        result = STATUS.get(self.results.get(step["id"]))
        note = self.notes.get(step["id"])
        return ((Cell(index + 1, color="muted"), Cell(label, glyph, "muted"), Cell(names.object(step), strong=True),
                 value_cell(step, value_text(step), self.studio.project), Cell(*RESULTS[result]) if result else Cell("")),
                ((note, "error"),) if note else None)

    def refresh(self, current=None, *, editor=True):
        if current is None:
            current = self.grid.currentRow()
        current = min(current, len(self.steps) - 1)
        names = StepNames(self.studio.inspector)
        self.grid.setColumnHidden(4, not self.results)
        self.grid.set_rows([self.row(step, index, names) for index, step in enumerate(self.steps)], current)
        self.pages.setCurrentIndex(1 if self.steps else 0)
        self.count.setText(tr("{} adım", len(self.steps)) if self.steps else "")
        if editor:
            self.show_editor(names)
        self.update_buttons()

    def show_editor(self, names=None):
        self.editor.show_step(self.steps, self.grid.currentRow(), names or StepNames(self.studio.inspector),
                              self.studio.project, self.running or self.recording)

    def selected(self):
        self.hide_adder()
        self.show_editor()
        self.studio.update_guide()

    def mutate(self, current, *, editor=True):
        self.results.clear()
        self.notes.clear()
        self.notice = ""
        self.refresh(current, editor=editor)
        self.save_timer.start()

    def set_steps(self, steps):
        self.draft.remember()
        self.draft.steps = steps
        self.mutate(0)

    def append_step(self, step, browser, url):
        self.draft.append(step, browser, url)
        self.mutate(len(self.steps) - 1)

    def edited(self, step):
        index = self.grid.currentRow()
        if 0 <= index < len(self.steps) and self.steps[index]["id"] == step["id"]:
            self.draft.update(index, step)
            self.mutate(index, editor=False)
            self.editor.show_note(self.steps, index)

    def insert_wait(self):
        if self.running or self.recording:
            return
        index = self.insertion_row()
        self.hide_adder()
        self.draft.insert(index, new_step("runtime.wait", params=wait_params()))
        self.mutate(index)
        field = self.editor.form.fields["sure"].editor
        field.setFocus()
        field.selectAll()

    def insertion_row(self):
        rows = self.grid.rows()
        return rows[-1] + 1 if rows else len(self.steps)

    def show_adder(self):
        if self.running or self.recording:
            return
        if self.adder is None or self.adder.project is not self.studio.project:
            if self.adder:
                self.side.removeWidget(self.adder)
                self.adder.deleteLater()
            self.adder = StepPanel(self.studio.project, self.studio.inspector, only_new=True, embed=True)
            self.adder.close_btn.show()
            self.adder.created.connect(self.create_step)
            self.adder.closed.connect(self.hide_adder)
            self.side.addWidget(self.adder)
        self.adder.start_new()
        self.side.setCurrentWidget(self.adder)

    def hide_adder(self):
        self.side.setCurrentWidget(self.editor)

    def create_step(self, step):
        inspector = self.studio.inspector
        if not self.steps and inspector.connected and step["action"].startswith(("object.", "assert.")):
            self.append_step(step, inspector.browser_channel or inspector.browser.currentData(), inspector.replay_url(inspector.connected_url))
        else:
            self.insert_steps([step])
        self.hide_adder()

    def insert_steps(self, steps):
        if not steps or self.running or self.recording:
            return
        index = self.insertion_row()
        self.draft.insert_all(index, steps)
        self.mutate(index)
        self.grid.select_rows(index, index + len(steps) - 1)

    def copy(self):
        names, rows = StepNames(self.studio.inspector), self.grid.rows()
        if rows:
            copy_steps([self.steps[row] for row in rows],
                       [f"{row + 1}. {kind(self.steps[row])[0]}: {names.object(self.steps[row])}" for row in rows], self.studio.project)
            self.show_notice(tr("{} adım kopyalandı. Taslağa veya bir teste yapıştırabilirsin.", len(rows)))

    def cut(self):
        if self.grid.rows() and not self.running and not self.recording:
            self.copy()
            self.remove()

    def paste(self):
        self.insert_steps(pasted_steps())

    def remove(self):
        rows = self.grid.rows()
        if not self.running and not self.recording and rows:
            self.draft.remove(*rows)
            self.mutate(min(rows[0], len(self.steps) - 1))
            self.show_notice(tr("{} adım silindi. Geri almak için Geri al düğmesine bas.", len(rows)) if len(rows) > 1 else
                             tr("Adım silindi. Geri almak için Geri al düğmesine bas."))

    def record_here(self):
        self.record_at = self.insertion_row()
        self.studio.record()

    def step_menu(self, position):
        menu, chosen, idle = Menu(parent=self), bool(self.grid.rows()), not self.running and not self.recording
        if self.grid.picture_of(self.grid.currentRow()):
            menu.addAction(tr("Görseli aç"), self.grid.show_picture)
            menu.addSeparator()
        for label, callback, enabled, *keys in (
                (tr("Kopyala"), self.copy, chosen, "Ctrl+C"), (tr("Kes"), self.cut, chosen and idle, "Ctrl+X"),
                (tr("Yapıştır"), self.paste, idle and can_paste(), "Ctrl+V"), (None, None, None),
                (tr("Altına adım ekle…"), self.show_adder, idle), (tr("Altına bekleme ekle"), self.insert_wait, idle and self.steps),
                (tr("Buradan sonrasına kaydet"), self.record_here, idle and chosen), (None, None, None),
                (tr("Sil"), self.remove, chosen and idle, "Delete")):
            if label is None:
                menu.addSeparator()
                continue
            action = menu.addAction(label, callback)
            action.setEnabled(bool(enabled))
            if keys:
                action.setShortcut(QKeySequence(keys[0]))
        menu.exec(self.grid.viewport().mapToGlobal(position))

    def move(self, direction):
        row = self.grid.currentRow()
        self.drag(row, row + direction)

    def drag(self, source, target):
        if not self.running and not self.recording and self.draft.move(source, target):
            self.mutate(target)

    def clear(self):
        if self.steps and not self.running and not self.recording:
            self.draft.clear()
            self.mutate(-1)
            self.show_notice(tr("Taslak silindi. Geri almak için Geri al düğmesine bas."))

    def undo(self):
        if not self.running and not self.recording and self.draft.undo():
            self.mutate(max(0, self.grid.currentRow()))

    def redo(self):
        if not self.running and not self.recording and self.draft.redo():
            self.mutate(max(0, self.grid.currentRow()))

    def continuation(self):
        return self.draft.continuation(self.record_at)

    def begin_recording(self):
        self.results.clear()
        self.notes.clear()
        self.notice = ""
        self.hide_adder()
        self.draft.begin(self.record_at)
        self.record_at = None
        self.refresh()

    def live(self, steps):
        if self.recording:
            self.draft.record(steps)
            self.refresh(self.draft.end - 1)

    def finish_recording(self, steps, tabs, tab, closed):
        if self.recording:
            self.draft.record(steps)
            last = self.draft.end - 1
            changed = self.draft.finish(None if closed else tabs, tab)
            self.refresh(last)
            self.save()
            message = "" if changed else tr("Yeni işlem kaydedilmedi.")
            self.show_notice((tr("Tarayıcı kapandı. ") + (message or tr("Kaydedilen adımlar taslakta."))) if closed else message)

    def play(self):
        inspector = self.studio.inspector
        if not self.steps or self.running:
            return
        if inspector.mode or inspector.busy():
            self.show_notice(tr("Önce taramayı durdur, sonra taslağı yeniden oynat."))
            return
        self.snapshot = copy.deepcopy(self.steps)
        self.running = True
        self.index = 0
        self.wait_end = None
        self.results.clear()
        self.notes.clear()
        self.notice = ""
        self.refresh()
        browser = next((step.get("params", {}).get("browser") for step in self.snapshot
                        if step["action"] == "web.open"), None)
        inspector.send("replay_begin", {"project": str(self.studio.project.root) if self.studio.project else "",
                                       "browser": browser or inspector.browser.currentData(),
                                       "session": browser_session_options(self.studio, "taslak")})
        inspector.update_buttons()

    def advance(self):
        if not self.running:
            return
        if self.index >= len(self.snapshot):
            self.completed(tr("Taslak başarıyla çalıştı."))
            return
        step = bounded_wait(self.snapshot, self.index)
        self.index += 1
        action = step["action"]
        if action in {"web.open", "comment"} or not step.get("enabled", True):
            self.results[step["id"]] = "passed" if action == "web.open" else "skipped"
            self.timer.start(0)
            return
        self.results[step["id"]] = "running"
        self.refresh(self.index - 1)
        if action == "runtime.wait":
            self.wait_end = time.monotonic() + float(step["params"]["seconds"])
            self.wait_target = step["params"].get("until")
            self.tick()
            return
        self.studio.inspector.send("replay_step", step)

    def tick(self):
        if self.wait_end is None:
            self.advance()
            return
        remaining = self.wait_end - time.monotonic()
        if remaining <= 0:
            self.finish_step()
        elif self.wait_target:
            self.studio.inspector.send("replay_visible", {"target": self.wait_target})
        else:
            self.timer.start(max(1, round(remaining * 1000)))

    def finish_step(self):
        if not self.running:
            return
        self.wait_end = self.wait_target = None
        self.results[self.snapshot[self.index - 1]["id"]] = "passed"
        self.refresh(self.index - 1)
        self.timer.start(0)

    def received(self, command, value=None):
        if not self.running:
            return
        if command == "replay_begin":
            self.advance()
        elif command == "replay_visible" and not value:
            self.timer.start(max(1, min(80, round((self.wait_end - time.monotonic()) * 1000))))
        else:
            self.finish_step()

    def error(self, message):
        if not self.running:
            return
        reason = explain(message)
        if self.index:
            step = self.snapshot[self.index - 1]
            self.results[step["id"]], self.notes[step["id"]] = "error", reason
            self.completed(reason)
        else:
            self.completed(reason)

    def stop(self):
        if self.running:
            if self.index:
                self.results.pop(self.snapshot[self.index - 1]["id"], None)
            self.completed(tr("Taslak durduruldu."))

    def completed(self, message):
        self.timer.stop()
        self.wait_end = self.wait_target = None
        self.running = False
        self.notice = message
        self.refresh(self.index - 1 if self.index else None)

    def transfer(self):
        if not self.steps or self.running or self.recording or not self.studio.ensure_project_for_objects():
            return
        cases = [(relative, data["name"]) for relative, data in self.studio.project.catalog("test_cases")
                 if data.get("mode", "steps") == "steps"]
        dialog = TransferDialog(self, cases)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if self.studio.transfer_steps(self.draft.copies(), dialog.target.currentData(), dialog.name.text().strip()):
            self.draft.transferred = True
            self.notice = ""
            self.save()
            self.update_buttons()

    def open_menu(self):
        menu = Menu(parent=self)
        idle = not self.running and not self.recording
        for label, callback, enabled in (
                (tr("Teste aktar…"), self.transfer, idle and self.steps), (tr("Geri al"), self.undo, idle and self.draft.past),
                (tr("Yinele"), self.redo, idle and self.draft.future), (None, None, None),
                (tr("Python dosyası olarak kaydet…"), self.export, self.steps),
                (tr("Python kodunu kopyala"), self.copy_code, self.steps)):
            if label is None:
                menu.addSeparator()
            else:
                menu.addAction(label, callback).setEnabled(bool(enabled))
        menu.exec(self.menu_btn.mapToGlobal(self.menu_btn.rect().bottomLeft()))

    def script(self):
        return python_script(self.steps, self.studio.inspector.web_catalog)

    def copy_code(self):
        QApplication.clipboard().setText(self.script())
        self.show_notice(tr("Python kodu panoya kopyalandı."))

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Python dosyası oluştur"), "web_kaydi.py", "Python (*.py)")
        if path:
            self.studio.call(lambda: write_text(Path(path), self.script()))
            self.show_notice(tr("Python dosyası kaydedildi: {}", Path(path).name))
