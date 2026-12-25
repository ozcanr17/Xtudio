import re
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLayout, QLineEdit, QVBoxLayout, QWidget,
)

from automation.colors import hex_color
from .theme import colors
from .widgets import button, combo, muted, scalar, text_value

REFERENCE = re.compile(r"\$\{[^}]+\}")
TEXT_OPERATIONS = {"yaz", "tus_gonder", "metni_kontrol_et", "ozniteligi_dogrula", "css_ozelligini_dogrula"}


WIDE = {"color", "file", "reference", "save"}


def read_timeout(text):
    text = text.strip()
    if not text:
        return None
    try:
        value = float(text.replace(",", "."))
    except ValueError:
        value = 0
    if not 0 < value <= 300:
        raise ValueError("Zaman aşımı 0 ile 300 saniye arasında olmalı.")
    return int(value) if value.is_integer() else value


class FlowLayout(QLayout):
    def __init__(self, spacing=8):
        super().__init__()
        self.entries, self.gap = [], spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self.entries.append(item)

    def count(self):
        return len(self.entries)

    def itemAt(self, index):
        return self.entries[index] if 0 <= index < len(self.entries) else None

    def takeAt(self, index):
        return self.entries.pop(index) if 0 <= index < len(self.entries) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self.place(QRect(0, 0, width, 0), False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self.place(rect, True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize(1, 0)
        for item in self.entries:
            size = size.expandedTo(item.minimumSize())
        return size

    def place(self, rect, apply):
        x, y, line = rect.x(), rect.y(), 0
        for item in self.entries:
            if not item.widget().isVisibleTo(item.widget().parentWidget()):
                continue
            hint = item.sizeHint()
            if x > rect.x() and x + hint.width() > rect.right() + 1:
                x, y, line = rect.x(), y + line + self.gap, 0
            if apply:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self.gap
            line = max(line, hint.height())
        return y + line - rect.y()

    def clear(self):
        while self.entries:
            widget = self.entries.pop().widget()
            widget.hide()
            widget.deleteLater()


class FieldEditor(QWidget):
    changed = Signal()

    def __init__(self, field, operation, *, options=(), secret=False, project=None, capture=None):
        super().__init__()
        self.field, self.operation, self.project = field, operation, project
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        caption = muted(field.label)
        layout.addWidget(caption)
        self.flag = {choice[0] for choice in field.choices} == {True, False}
        caption.setVisible(not self.flag)
        row = QHBoxLayout()
        row.setSpacing(6)
        layout.addLayout(row)
        self.choices = list(field.choices) or [(option["label"], option["label"], option["label"]) for option in options]
        if self.flag:
            self.editor = QCheckBox(field.label)
            self.editor.toggled.connect(lambda *_: self.edited())
        elif field.kind in {"choice", "editable", "options"} or field.kind == "advanced" and self.choices:
            self.editor = combo(editable=field.kind in {"editable", "options"})
            for value, label, _ in self.choices:
                self.editor.addItem(label, value)
            self.editor.setCurrentIndex(-1)
            self.editor.currentTextChanged.connect(lambda *_: self.edited())
        else:
            self.editor = QLineEdit()
            self.editor.setPlaceholderText(field.hint)
            if secret and field.param == "value":
                self.editor.setEchoMode(QLineEdit.EchoMode.Password)
            self.editor.textEdited.connect(lambda *_: self.edited())
        self.editor.setAccessibleName(field.label)
        caption.setBuddy(self.editor)
        row.addWidget(self.editor, 1)
        if field.kind == "color":
            self.pick_btn = button("Renk seç", self.pick_color)
            row.addWidget(self.pick_btn)
        elif field.kind in {"file", "reference"}:
            row.addWidget(button("Seç…", self.pick_file))
        if field.kind == "reference" and capture:
            layout.addWidget(button("Şu anki hâlini referans yap", capture), 0, Qt.AlignmentFlag.AlignLeft)
        self.error = QLabel()
        self.error.setProperty("error", True)
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)

    def edited(self):
        self.show_error("")
        self.changed.emit()

    def show_error(self, message):
        self.error.setText(message)
        self.error.setVisible(bool(message))
        self.editor.setProperty("invalid", bool(message))
        self.editor.style().unpolish(self.editor)
        self.editor.style().polish(self.editor)

    def set(self, value):
        self.editor.blockSignals(True)
        if self.flag:
            self.editor.setChecked(bool(value))
        elif isinstance(self.editor, QLineEdit):
            self.editor.setText("" if value is None else text_value(value))
        else:
            index = next((row for row, choice in enumerate(self.choices)
                          if choice[0] == value and type(choice[0]) is type(value)), -1)
            self.editor.setCurrentIndex(index)
            if index < 0 and self.editor.isEditable():
                self.editor.setEditText("" if value is None else text_value(value))
        self.editor.blockSignals(False)

    def value(self):
        field = self.field
        if self.flag:
            return self.editor.isChecked()
        if not isinstance(self.editor, QLineEdit):
            index = self.editor.currentIndex()
            if index >= 0 and self.editor.currentText() == self.editor.itemText(index):
                return self.editor.itemData(index)
            text = self.editor.currentText().strip()
        else:
            text = self.editor.text()
        if not text and not field.blank:
            if field.required:
                raise ValueError(f"{field.label} alanını doldur.")
            return None
        if REFERENCE.search(text):
            return text
        if field.kind == "number":
            try:
                number = float(text.replace(",", "."))
            except ValueError:
                raise ValueError(f"{field.label} için bir sayı yaz. Örnek: 10") from None
            if number < 0 and field.param not in {"x", "y", "minimum", "maximum"}:
                raise ValueError(f"{field.label} sıfırdan küçük olamaz.")
            return int(number) if number.is_integer() else number
        if field.kind == "options" and text.startswith("["):
            return scalar(text)
        if field.kind == "color":
            return hex_color(text)
        if field.kind == "auto" and self.operation.name not in TEXT_OPERATIONS:
            return scalar(text)
        return text

    def pick_color(self):
        initial = QColor(self.editor.text()) if self.editor.text() else QColor(colors()["text"])
        color = QColorDialog.getColor(initial, self, self.field.label)
        if color.isValid():
            self.editor.setText(color.name().upper())
            self.edited()

    def pick_file(self):
        if self.project is None:
            self.show_error("Dosya seçmek için önce bir proje aç.")
            return
        path, _ = QFileDialog.getOpenFileName(self, self.field.label, str(self.project.root))
        if path:
            try:
                self.editor.setText(self.project.relative(Path(path)))
            except ValueError:
                self.show_error("Proje klasöründeki bir dosyayı seç.")
                return
            self.edited()


class OperationForm(QWidget):
    changed = Signal()

    def __init__(self, columns=1, tail=None):
        super().__init__()
        self.operation = None
        self.tail = tail
        self.columns = columns
        self.fields = {}
        self.extra = {}
        self.body = QGridLayout(self)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setVerticalSpacing(9)
        self.body.setHorizontalSpacing(12)
        for column in range(columns):
            self.body.setColumnStretch(column, 1)
        self.place = 0

    def show_operation(self, operation, values=None, *, options=(), secret=False, project=None, capture=None):
        while self.body.count():
            widget = self.body.takeAt(0).widget()
            if widget is not self.tail:
                widget.hide()
                widget.deleteLater()
        self.operation, self.fields = operation, {}
        self.extra = {}
        self.place = 0
        if operation is None:
            self.finish()
            return
        supplied = dict(values) if values is not None else {}
        shown = {**operation.defaults(), **supplied}
        for field in operation.fields:
            if field.kind == "advanced" and field.name not in supplied:
                continue
            editor = FieldEditor(field, operation, options=options if field.kind == "options" else (), secret=secret,
                                 project=project, capture=capture)
            editor.set(shown.get(field.name))
            editor.changed.connect(self.changed)
            self.fields[field.name] = editor
            self.arrange(editor, editor.flag or field.kind in WIDE)
        self.extra = {key: value for key, value in supplied.items() if key not in self.fields}
        self.finish()

    def finish(self):
        if self.tail:
            self.arrange(self.tail)

    def arrange(self, widget, wide=False):
        if wide and self.place % self.columns:
            self.place += self.columns - self.place % self.columns
        self.body.addWidget(widget, self.place // self.columns, self.place % self.columns, 1, self.columns if wide else 1,
                            Qt.AlignmentFlag.AlignTop)
        self.place += self.columns if wide else 1

    def values(self, *, focus=True):
        result, failure = dict(self.extra), None
        for name, editor in self.fields.items():
            try:
                value = editor.value()
                editor.show_error("")
            except ValueError as exc:
                editor.show_error(str(exc))
                failure = failure or (exc, editor)
                continue
            if value is not None:
                result[name] = value
        if failure:
            if focus:
                failure[1].editor.setFocus()
            raise failure[0]
        return result

    def build(self):
        if self.operation is None:
            raise ValueError("Önce bir işlem seç.")
        return self.operation.build(self.values())
