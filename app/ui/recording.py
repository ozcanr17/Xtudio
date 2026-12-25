"""A scratch recording can be edited, played and exported without a project."""
from __future__ import annotations

import copy
import math
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QSignalBlocker
from PySide6.QtWidgets import (QDialog, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
                               QLineEdit, QTabWidget, QVBoxLayout, QWidget)

from app.project import new_step, write_text
from app.web_recording import python_script
from .labels import action_label, field_label
from .step_dialog import field_value
from .widgets import CodeEdit, button, heading, muted, set_glyph, table, table_cell, text_value


class RecordingPage(QWidget):
    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.steps = []
        self.results = {}
        self.running = False
        self.snapshot = []
        self.index = 0
        self.waiting = False
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.tick)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        top = QHBoxLayout()
        record = studio.inspector.record_btn
        record.setProperty("record", True)
        set_glyph(record, "record")
        top.addWidget(record)
        top.addWidget(heading("Web kaydı"), 1)
        self.play_btn = button("Taslağı çalıştır", self.play, glyph="run")
        self.stop_btn = button("Durdur", self.stop)
        self.transfer_btn = button("Teste aktar", self.transfer)
        self.export_btn = button("Python dosyası", self.export)
        for control in (self.play_btn, self.stop_btn, self.transfer_btn, self.export_btn):
            top.addWidget(control)
        layout.addLayout(top)
        self.feedback = muted("Kayıt ile başladığınızda işlemler ve beklemeler burada görünür.")
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)
        self.tabs = QTabWidget()
        editor = QWidget()
        editor_layout = QVBoxLayout(editor)
        self.grid = table(["#", "İşlem", "Nesne", "Değer", "Sonuç"])
        self.grid.setColumnWidth(0, 45)
        self.grid.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.grid.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.grid.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.grid.itemDoubleClicked.connect(self.edit_selected)
        self.grid.itemSelectionChanged.connect(self.update_buttons)
        editor_layout.addWidget(self.grid, 1)
        buttons = QHBoxLayout()
        self.edit_btn = button("Düzenle", self.edit_selected)
        self.up_btn = button("Yukarı", lambda: self.move(-1))
        self.down_btn = button("Aşağı", lambda: self.move(1))
        self.remove_btn = button("Sil", self.remove)
        self.wait_btn = button("Bekleme ekle", self.insert_wait)
        for control in (self.edit_btn, self.up_btn, self.down_btn, self.remove_btn, self.wait_btn):
            buttons.addWidget(control)
        buttons.addStretch()
        editor_layout.addLayout(buttons)
        self.tabs.addTab(editor, "Adımlar")
        self.code = CodeEdit()
        self.code.setReadOnly(True)
        self.tabs.addTab(self.code, "Python")
        self.tabs.currentChanged.connect(lambda _: self.refresh_code())
        layout.addWidget(self.tabs, 1)
        self.update_buttons()

    def set_steps(self, steps):
        self.steps = steps
        self.results.clear()
        self.feedback.setText(f"{len(steps)} adım. Beklemeyi veya değeri değiştirmek için bir satıra çift tıklayın.")
        self.tabs.setCurrentIndex(0)
        self.refresh()

    def append_step(self, step, browser, url):
        if not self.steps:
            self.steps.extend([new_step("web.open", params={"browser": browser}), new_step("web.navigate", params={"url": url})])
        self.steps.append(step)
        self.set_steps(self.steps)

    def update_buttons(self):
        row = self.grid.currentRow()
        have_row = 0 <= row < len(self.steps)
        for control in (self.edit_btn, self.remove_btn):
            control.setEnabled(have_row and not self.running)
        self.up_btn.setEnabled(have_row and row > 0 and not self.running)
        self.down_btn.setEnabled(have_row and row + 1 < len(self.steps) and not self.running)
        self.wait_btn.setEnabled(bool(self.steps) and not self.running)
        self.play_btn.setEnabled(bool(self.steps) and not self.running)
        self.transfer_btn.setEnabled(bool(self.steps) and not self.running)
        self.export_btn.setEnabled(bool(self.steps))
        self.stop_btn.setVisible(self.running)
        self.studio.update_guide()

    def refresh_code(self):
        self.code.setPlainText(python_script(self.steps, self.studio.inspector.catalog))

    def refresh(self, current=None):
        if current is None:
            current = self.grid.currentRow()
        aliases = self.studio.inspector.catalog.aliases()
        with QSignalBlocker(self.grid):
            self.grid.setRowCount(len(self.steps))
            for index, step in enumerate(self.steps):
                fields = step.get("params", {})
                values = " · ".join(text_value(value) for value in fields.values())
                label = step.get("description") or action_label(step.get("action", ""))
                name = aliases.get(step.get("catalog_id"), step.get("object_name", ""))
                for column, value in enumerate((index + 1, label, name, values, self.results.get(step["id"], ""))):
                    self.grid.setItem(index, column, table_cell(value))
            if 0 <= current < len(self.steps):
                self.grid.selectRow(current)
                self.grid.scrollToItem(self.grid.item(current, 0))
        self.refresh_code()
        self.update_buttons()

    def edit_selected(self, *_):
        index = self.grid.currentRow()
        if self.running or not 0 <= index < len(self.steps):
            return
        step = self.steps[index]
        dialog = QDialog(self)
        dialog.setWindowTitle("Kayıt adımını düzenle")
        dialog.resize(510, 240)
        layout = QVBoxLayout(dialog)
        layout.addWidget(heading(action_label(step["action"])))
        form = QFormLayout()
        params = step.get("params", {})
        fields = {}
        for key, value in params.items():
            field = QLineEdit(text_value(value))
            fields[key] = field
            form.addRow(field_label(key, step["action"]), field)
        timeout = QLineEdit(str(step.get("timeout", "")))
        if step["action"].startswith("object."):
            form.addRow("Zaman aşımı (sn)", timeout)
        layout.addLayout(form)
        note = muted("")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        bar = QHBoxLayout()
        bar.addStretch()
        bar.addWidget(button("Vazgeç", dialog.reject))

        def commit():
            try:
                updated = {key: field_value(step["action"], key, field.text()) for key, field in fields.items()}
                if step["action"] == "runtime.wait":
                    delay = float(fields["seconds"].text().replace(",", "."))
                    if not math.isfinite(delay) or not 0 <= delay <= 86400:
                        raise ValueError("Bekleme 0 ile 86400 saniye arasında olmalıdır.")
                    updated["seconds"] = delay
                if step["action"].startswith("object."):
                    value = timeout.text().strip()
                    if value:
                        seconds = float(value.replace(",", "."))
                        if not math.isfinite(seconds) or not 0 < seconds <= 300:
                            raise ValueError("Zaman aşımı 0 ile 300 saniye arasında olmalıdır.")
                        step["timeout"] = seconds
                    else:
                        step.pop("timeout", None)
                step["params"] = updated
            except (TypeError, ValueError) as exc:
                note.setText(str(exc))
                return
            dialog.accept()

        save = button("Uygula", commit, primary=True)
        save.setDefault(True)
        bar.addWidget(save)
        layout.addLayout(bar)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh(index)

    def insert_wait(self):
        if self.running:
            return
        index = min(len(self.steps), self.grid.currentRow() + 1) if self.grid.currentRow() >= 0 else len(self.steps)
        self.steps.insert(index, new_step("runtime.wait", params={"seconds":1.0}))
        self.refresh(index)
        self.edit_selected()

    def remove(self):
        row = self.grid.currentRow()
        if not self.running and 0 <= row < len(self.steps):
            self.steps.pop(row)
            self.refresh(min(row, len(self.steps) - 1))

    def move(self, direction):
        row = self.grid.currentRow()
        if not self.running and 0 <= row < len(self.steps) and 0 <= row + direction < len(self.steps):
            self.steps.insert(row + direction, self.steps.pop(row))
            self.refresh(row + direction)

    def play(self):
        inspector = self.studio.inspector
        if not self.steps or self.running:
            return
        if inspector.mode or inspector.pending:
            self.feedback.setText("Önce tarama veya kaydı durdurun ve hedef bağlantısının hazır olmasını bekleyin.")
            return
        self.snapshot = copy.deepcopy(self.steps)
        self.running = True
        self.index = 0
        self.waiting = False
        self.results.clear()
        self.feedback.setText("Taslak ayrı bir tarayıcı bağlamında başlatılıyor…")
        self.refresh()
        inspector.update_buttons()
        browser = next((step.get("params", {}).get("browser") for step in self.snapshot
                        if step["action"] == "web.open"), None)
        inspector.send("replay_begin", {"project": str(self.studio.project.root) if self.studio.project else "",
                                       "browser": browser or inspector.browser.currentData(),
                                       "right_monitor": self.studio.settings.value("web_right_monitor", False, type=bool),
                                       **inspector.browser_prompt_options()})

    def advance(self):
        if not self.running:
            return
        if self.index >= len(self.snapshot):
            self.completed("Taslak başarıyla çalıştı.")
            return
        step = self.snapshot[self.index]
        self.index += 1
        action = step["action"]
        if action in {"web.open", "comment"} or not step.get("enabled", True):
            self.results[step["id"]] = "Hazır" if action == "web.open" else "Atlandı"
            self.timer.start(0)
            return
        self.results[step["id"]] = "Çalışıyor"
        self.refresh(self.index - 1)
        if action == "runtime.wait":
            ms = round(float(step["params"]["seconds"]) * 1000)
            self.feedback.setText(f"Bekliyor · {ms / 1000:g} sn")
            self.waiting = True
            self.timer.start(ms)
            return
        self.feedback.setText(f"{self.index}. adım · {action_label(action)}")
        self.studio.inspector.send("replay_step", step)

    def tick(self):
        if self.waiting:
            self.waiting = False
            self.finish_step()
        else:
            self.advance()

    def finish_step(self):
        if not self.running:
            return
        self.results[self.snapshot[self.index - 1]["id"]] = "Başarılı"
        self.refresh(self.index - 1)
        self.timer.start(0)

    def received(self, command):
        if command == "replay_begin":
            self.advance()
        else:
            self.finish_step()

    def error(self, message):
        if self.index:
            self.results[self.snapshot[self.index - 1]["id"]] = "Hata"
        self.completed(str(message))
        self.refresh()

    def stop(self):
        if not self.running:
            return
        self.completed("Taslak durduruldu.")

    def completed(self, message):
        self.timer.stop()
        self.waiting = False
        self.running = False
        self.feedback.setText(message)
        self.update_buttons()
        self.studio.inspector.update_buttons()

    def transfer(self):
        inspector = self.studio.inspector
        if self.steps and self.studio.ensure_project_for_objects():
            self.studio.add_steps(copy.deepcopy(self.steps), None)
            inspector.status.setText("Kayıt test adımlarına aktarıldı.")

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Python dosyası oluştur", "web_kaydi.py", "Python (*.py)")
        if path:
            self.studio.call(lambda: write_text(Path(path), python_script(self.steps, self.studio.inspector.catalog)))
