import re
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QGridLayout, QHBoxLayout, QLabel, QLayout, QLineEdit, QVBoxLayout, QWidget,
)

from automation.colors import hex_color
from app.language import tr
from app.projects.image_store import region_choices, screen_label
from automation.vision import monitor_number
from app.ui.components.color_picker import pick_screen_color
from app.ui.components.path_field import PathCompleter, browse, into_project
from app.ui.components.sheet import prompt_color
from app.ui.components.theme import colors
from app.ui.components.widgets import Menu, button, combo, glyph_button, muted, scalar, text_value

REFERENCE = re.compile(r"\$\{[^}]+\}")
TEXT_OPERATIONS = {"yaz", "tus_gonder", "metni_kontrol_et", "ozniteligi_dogrula", "css_ozelligini_dogrula"}


PATHS = {"file", "reference", "save", "program", "folder"}
WIDE = {"color", *PATHS}
RARE = {"endpoint", "profile"}
CATALOGS = {"region": ("regions", "path"), "destination": ("objects", "id"), "image": ("images", "key"), "shared": ("shared_steps", "case_id")}


def catalog_of(field):
    return "image" if field.kind == "image" else field.param


def read_timeout(text):
    text = text.strip()
    if not text:
        return None
    try:
        value = float(text.replace(",", "."))
    except ValueError:
        value = 0
    if not 0 < value <= 300:
        raise ValueError(tr("Zaman aşımı 0 ile 300 saniye arasında olmalı."))
    return int(value) if value.is_integer() else value


def swatch_icon(color):
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QColor(colors()["muted"]))
    if color.isValid():
        painter.setBrush(color)
    painter.drawRoundedRect(1, 1, 30, 30, 9, 9)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


def resource_choices(field, project):
    if catalog_of(field) == "region":
        return region_choices(project)
    if project is None or catalog_of(field) not in CATALOGS:
        return []
    folder, key = CATALOGS[catalog_of(field)]
    try:
        return [(relative if key == "path" else "images." + item["key"] if key == "key" else item[key], item.get("name") or item.get("key") or relative)
                for relative, item in project.catalog(folder)]
    except ValueError:
        return []


class FlowLayout(QLayout):
    def __init__(self, spacing=8, columns=0):
        super().__init__()
        self.entries, self.gap, self.columns = [], spacing, columns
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
            if self.columns:
                cell = (rect.width() - self.gap * (self.columns - 1)) // self.columns
                full = item.widget().property("fullRow") or hint.width() > cell
                hint.setWidth(rect.width() if full else cell)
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

    def __init__(self, field, operation, *, options=(), secret=False, project=None, capture=None, offers=()):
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
        resources = resource_choices(field, project)
        listed = bool(resources) or catalog_of(field) in CATALOGS
        self.choices = self.choices or [(value, label, value) for value, label in resources]
        if self.flag:
            self.editor = QCheckBox(field.label)
            self.editor.toggled.connect(lambda *_: self.edited())
        elif field.kind in {"choice", "editable", "options"} or listed or field.kind == "advanced" and self.choices:
            self.editor = combo(editable=listed or field.kind in {"editable", "options"} or field.param == "threshold")
            for value, label, _ in self.choices:
                self.editor.addItem(label, value)
            self.editor.setCurrentIndex(-1)
            self.editor.setToolTip(field.hint)
            if self.editor.isEditable() and field.param != "threshold":
                self.editor.lineEdit().setPlaceholderText(field.hint)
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
            self.drop_btn = button(tr("Ekrandan al"), self.drop_color, glyph="drop")
            self.drop_btn.setToolTip(tr("Xtudio küçülür, büyüteçle gösterdiğin noktanın rengi alınır. Vazgeçmek için Esc."))
            self.pick_btn = glyph_button("", tr("Renk paletini aç"), self.pick_color)
            row.addWidget(self.pick_btn)
            row.addWidget(self.drop_btn)
            self.editor.textChanged.connect(self.show_color)
            self.show_color()
        elif field.kind in PATHS:
            PathCompleter(self.editor, project.root if project else None)
            row.addWidget(glyph_button("open", tr("Klasör seç") if field.kind == "folder" else tr("Dosya gezgininde seç"), self.pick_file))
        elif offers and not secret and isinstance(self.editor, QLineEdit) and field.kind != "advanced":
            self.offer_btn = glyph_button("table", tr("Satırdan veya saklanan değerlerden birini ekle"), lambda: self.show_offers(offers))
            row.addWidget(self.offer_btn)
        if field.kind == "reference" and capture:
            layout.addWidget(button(tr("Şu anki hâlini referans yap"), capture), 0, Qt.AlignmentFlag.AlignLeft)
        if field.param == "region" or field.kind == "reference" and not capture and operation.target_kind != "object":
            self.area_btn = button(tr("Ekranda çiz") if field.param == "region" else tr("Ekrandan al"), self.take_area, glyph="resize" if field.param == "region" else "capture")
            row.addWidget(self.area_btn)
        self.info = muted("")
        self.info.setWordWrap(True)
        self.info.hide()
        layout.addWidget(self.info)
        if field.param == "threshold":
            self.info.setText(field.hint)
            self.info.show()
        self.error = QLabel()
        self.error.setProperty("error", True)
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)

    def show_offers(self, offers):
        menu = Menu(parent=self)
        for label, reference in offers:
            menu.addAction(label, lambda reference=reference: self.insert(reference))
        menu.exec(self.offer_btn.mapToGlobal(self.offer_btn.rect().bottomLeft()))

    def insert(self, reference):
        self.editor.insert(reference)
        self.edited()
        self.editor.setFocus()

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
        if self.field.param == "region" and monitor_number(value) and value not in [choice[0] for choice in self.choices]:
            label = screen_label(monitor_number(value))
            self.choices.append((value, label, value))
            self.editor.addItem(label, value)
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
        if self.field.kind == "color":
            self.show_color()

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
                raise ValueError(tr("{} alanını doldur.", field.label))
            return None
        if REFERENCE.search(text):
            return text
        if field.kind == "number" or field.param == "threshold":
            try:
                number = float(text.replace(",", "."))
            except ValueError:
                raise ValueError(tr("{} için bir sayı yaz. Örnek: 10", field.label)) from None
            if field.param == "similarity" and not 1 <= number <= 100:
                raise ValueError(tr("{} 1 ile 100 arasında olmalı.", field.label))
            if number < 0 and field.param not in {"x", "y", "minimum", "maximum"}:
                raise ValueError(tr("{} sıfırdan küçük olamaz.", field.label))
            return int(number) if number.is_integer() else number
        if field.kind == "options" and text.startswith("["):
            return scalar(text)
        if field.kind == "color":
            return hex_color(text)
        if field.param == "source":
            return scalar(text)
        if field.kind == "auto" and self.operation.name not in TEXT_OPERATIONS:
            return scalar(text)
        return text

    def pick_color(self):
        initial = QColor(self.editor.text()) if self.editor.text() else QColor(colors()["text"])
        color = prompt_color(self, self.field.label, initial)
        if color.isValid():
            self.editor.setText(color.name().upper())
            self.edited()

    def show_color(self, *_):
        self.pick_btn.setIcon(swatch_icon(QColor(self.editor.text())))

    def drop_color(self):
        if color := pick_screen_color(self.window()):
            self.editor.setText(color)
            self.edited()

    def take_area(self):
        studio = self
        while studio and not hasattr(studio, "take_region"):
            studio = studio.parent()
        if studio is None:
            return
        if self.field.param != "region":
            if path := studio.take_reference():
                self.editor.setText(path)
                self.edited()
        elif chosen := studio.take_region():
            self.choices.append((chosen[0], chosen[1], chosen[0]))
            self.editor.addItem(chosen[1], chosen[0])
            self.editor.setCurrentIndex(self.editor.count() - 1)

    def pick_file(self):
        kind = self.field.kind
        if self.project is None and kind != "program":
            self.show_error(tr("Dosya seçmek için önce bir proje aç."))
            return
        path = browse(self, self.field.label, kind, self.project, self.editor.text())
        if path:
            self.use_file(path)

    def use_file(self, path):
        kind, copied = self.field.kind, False
        self.info.hide()
        try:
            if kind == "program":
                path = self.program_path(path)
            elif kind in {"save", "folder"}:
                path = self.project.relative(Path(path))
            else:
                path, copied = into_project(self.project, path, "images" if kind == "reference" else "resources/documents")
        except ValueError:
            self.show_error(tr("Proje klasörünün içinde bir yer seç."))
            return
        except OSError as exc:
            self.show_error(tr("Dosya projeye kopyalanamadı: {}", exc))
            return
        self.editor.setText(path)
        self.edited()
        if copied:
            self.info.setText(tr("Dosya proje klasörüne kopyalandı. Proje başka bilgisayarda da çalışır."))
            self.info.show()

    def program_path(self, path):
        try:
            return "project:" + self.project.relative(Path(path))
        except (AttributeError, ValueError):
            return str(Path(path))


class OperationForm(QWidget):
    changed = Signal()

    def __init__(self, columns=1, tail=None):
        super().__init__()
        self.operation = None
        self.tail = tail
        self.columns = columns
        self.fields = {}
        self.extra, self.offers = {}, ()
        self.body = QGridLayout(self)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setVerticalSpacing(13)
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
            if field.kind == "hidden" or field.kind == "advanced" and field.name not in supplied or field.param in RARE and not supplied.get(field.name):
                continue
            editor = FieldEditor(field, operation, options=options if field.kind == "options" else (), secret=secret,
                                 project=project, capture=capture, offers=self.offers)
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
            raise ValueError(tr("Önce bir işlem seç."))
        return self.operation.build(self.values())
