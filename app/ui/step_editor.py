from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from automation.operations import describe
from automation.steps import following_target
from app.language import tr
from .object_panel import line, scroll_area
from .operation_form import OperationForm, read_timeout
from .step_view import decimal, kind
from .theme import scaled
from .widgets import button, heading, muted, set_flag


class StepEditor(QFrame):
    changed = Signal(object)
    shifted = Signal(int)
    removal = Signal()

    def __init__(self):
        super().__init__()
        self.setProperty("panel", True)
        self.step = self.operation = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        title = heading(tr("Adımı düzenle"))
        title.setContentsMargins(15, 14, 15, 14)
        outer.addWidget(title)
        outer.addWidget(line())
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 18, 18, 12)
        layout.setSpacing(8)
        self.name = QLabel()
        self.name.setProperty("title", True)
        self.name.setTextFormat(Qt.TextFormat.PlainText)
        self.name.setWordWrap(True)
        self.detail = muted("")
        self.detail.setWordWrap(True)
        layout.addWidget(self.name)
        layout.addWidget(self.detail)
        layout.addSpacing(6)
        self.form = OperationForm()
        self.form.changed.connect(self.commit)
        layout.addWidget(self.form)
        self.note = muted("")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.limits = QWidget()
        limits = QVBoxLayout(self.limits)
        limits.setContentsMargins(0, 0, 0, 0)
        limits.setSpacing(5)
        limits.addWidget(muted(tr("Zaman aşımı (saniye)")))
        self.timeout = QLineEdit()
        self.timeout.setAccessibleName(tr("Zaman aşımı (saniye)"))
        self.timeout.setPlaceholderText(tr("Varsayılan"))
        self.timeout.textEdited.connect(lambda *_: self.commit())
        limits.addWidget(self.timeout)
        self.timeout_error = QLabel()
        self.timeout_error.setProperty("error", True)
        self.timeout_error.setWordWrap(True)
        self.timeout_error.hide()
        limits.addWidget(self.timeout_error)
        layout.addWidget(self.limits)
        layout.addSpacing(8)
        self.order = QWidget()
        order = QVBoxLayout(self.order)
        order.setContentsMargins(0, 0, 0, 0)
        order.setSpacing(5)
        order.addWidget(muted(tr("Sıra")))
        moves = QHBoxLayout()
        self.up_btn = button(tr("Yukarı taşı"), lambda: self.shifted.emit(-1), glyph="up")
        self.down_btn = button(tr("Aşağı taşı"), lambda: self.shifted.emit(1), glyph="down")
        moves.addWidget(self.up_btn, 1)
        moves.addWidget(self.down_btn, 1)
        order.addLayout(moves)
        layout.addWidget(self.order)
        layout.addStretch()
        outer.addWidget(scroll_area(content), 1)
        self.bottom = QWidget()
        bottom = QVBoxLayout(self.bottom)
        bottom.setContentsMargins(18, 0, 18, 16)
        bottom.addWidget(line())
        row = QHBoxLayout()
        row.setContentsMargins(0, 8, 0, 0)
        note = muted(tr("Değişiklikler taslağa hemen işlenir."))
        note.setWordWrap(True)
        row.addWidget(note, 1)
        self.remove_btn = button(tr("Adımı sil"), self.removal.emit)
        self.remove_btn.setProperty("danger", True)
        row.addWidget(self.remove_btn)
        bottom.addLayout(row)
        outer.addWidget(self.bottom)

    def event(self, event):
        if event.type() in {QEvent.Type.Polish, QEvent.Type.StyleChange}:
            self.setMinimumWidth(scaled(290))
        return super().event(event)

    def show_step(self, steps, index, names, project, locked):
        step = steps[index] if 0 <= index < len(steps) else None
        self.step = step
        for widget in (self.order, self.bottom):
            widget.setVisible(step is not None)
        self.limits.setVisible(step is not None and step["action"].startswith("object."))
        if step is None:
            self.operation = None
            self.form.show_operation(None)
            self.name.setText(tr("Adım seçilmedi"))
            self.detail.setText(tr("Düzenlemek için listeden bir adım seç.") if steps else tr("Kaydettiğin adımlar burada düzenlenir."))
            self.note.clear()
            return
        page = names.page(steps, index)
        self.name.setText(f"{index + 1}. {names.object(step)}")
        self.detail.setText(kind(step)[0] + (tr(", sayfa: {}", page) if page else ""))
        self.operation, values = describe(step["action"], step.get("params"))
        item = names.objects.get(step.get("catalog_id"), {})
        self.form.show_operation(self.operation, values, secret=bool(item.get("sensitive")), project=project)
        if self.operation is None and step["action"] != "comment":
            self.note.show()
            self.note.setText(tr("Bu adımın ayarları teste aktarınca Testler ekranında düzenlenebilir."))
        else:
            self.show_note(steps, index)
        self.timeout.setText("" if step.get("timeout") is None else decimal(step["timeout"]))
        self.timeout_error.hide()
        set_flag(self.timeout, "invalid", False)
        self.form.setEnabled(not locked)
        self.timeout.setEnabled(not locked)
        self.up_btn.setEnabled(not locked and index > 0)
        self.down_btn.setEnabled(not locked and index + 1 < len(steps))
        self.remove_btn.setEnabled(not locked)

    def show_note(self, steps, index):
        step, notes = steps[index], []
        if step["action"] == "runtime.wait":
            if step.get("measured") is not None:
                notes.append(tr("Kayıtta {} saniye ölçüldü.", decimal(step['measured'])))
            if step["params"].get("until_next") and not following_target(steps, index):
                notes.append(tr("Sonraki adımın nesnesi yok, sürenin tamamı beklenir."))
        elif step["action"] == "comment":
            notes.append(tr("Kayıtta bu nesne için benzersiz seçici bulunamadı. Adım oynatılırken atlanır."))
        elif str((step.get("params") or {}).get("value", "")).startswith("${env:"):
            notes.append(tr("Gizli değer kaydedilmez, çalışırken ortam değişkeninden okunur."))
        self.note.setText(" ".join(notes))
        self.note.setVisible(bool(notes))

    def commit(self):
        if self.step is None or self.operation is None:
            return
        step = dict(self.step)
        try:
            step["action"], step["params"] = self.operation.build(self.form.values(focus=False))
            if step["action"] == "runtime.wait" and isinstance(step["params"]["seconds"], (int, float)) and step["params"]["seconds"] > 86400:
                self.form.fields["sure"].show_error(tr("Bekleme 0 ile 86400 saniye arasında olmalı."))
                return
        except ValueError:
            return
        if not self.limits.isHidden():
            message = ""
            step.pop("timeout", None)
            try:
                if (timeout := read_timeout(self.timeout.text())) is not None:
                    step["timeout"] = timeout
            except ValueError as exc:
                message = str(exc)
            self.timeout_error.setText(message)
            self.timeout_error.setVisible(bool(message))
            set_flag(self.timeout, "invalid", bool(message))
            if message:
                return
        self.step = step
        self.changed.emit(step)
