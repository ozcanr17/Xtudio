import re
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSignalBlocker, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QGridLayout, QHBoxLayout, QLabel, QLayout, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget,
)

from automation.cameras import allowed, cameras
from automation.colors import hex_color
from automation.listing import is_list
from app.language import tr
from app.projects.image_store import region_choices, screen_label
from automation.operations import NUMBERS
from automation.vision import monitor_number
from automation import passwords
from automation.windows import running_programs
from app.ui.components.passwords import new_password, spoken_place
from app.ui.components.color_picker import pick_screen_color, pick_screen_point
from app.ui.components.key_field import KeyField
from app.projects.sites import offered_addresses
from app.ui.components.address_field import AddressCompleter
from app.ui.components.path_field import PathCompleter, browse, into_project
from app.ui.components.sheet import prompt_color
from app.ui.components.theme import colors, icon, scaled
from app.ui.components.widgets import Menu, button, combo, glyph_button, muted, scalar, text_value
from automation.messages import explain

REFERENCE = re.compile(r"\$\{[^}]+\}")
TEXT_OPERATIONS = {"yaz", "tus_gonder", "metni_kontrol_et", "ozniteligi_dogrula", "css_ozelligini_dogrula"}


UNOFFERED = {"name", "shared"}
COPIED = {"file", "pdf", "table", "reference"}
PATHS = {*COPIED, "save", "program", "folder"}
WIDE = {"color", "lines", *PATHS}
RARE = {"endpoint", "profile", "held", "at", "headers", "status"}
POINTS = {"windows.window": {"x": "y"}, "windows.mouse": {"x": "y", "to_x": "to_y"}}
SIGNED = {"x", "y", "to_x", "to_y", "minimum", "maximum", "value"}
BROWSER_KEYS = {"Control+T", "Control+W", "Control+N", "Control+Shift+N", "Control+L", "Control+D", "Control+R", "Control+Tab", "Control+H", "Control+J",
                "Control+P", "Control+F", "Control+S", "F1", "F3", "F5", "F6", "F11", "F12", "Alt+ArrowLeft", "Alt+ArrowRight", "Alt+F4"}
CATALOGS = {"region": ("regions", "path"), "sound": ("sounds", "path"), "destination": ("objects", "id"), "family": ("objects", "id"), "image": ("images", "key"), "shared": ("shared_steps", "case_id")}


def catalog_of(field):
    return field.kind if field.kind in {"image", "family"} else field.param


def read_timeout(text):
    text = text.strip()
    if not text:
        return None
    try:
        value = float(text.replace(",", "."))
    except ValueError:
        value = 0
    if not 0 < value <= 300:
        raise ValueError(tr("En çok bekleme 0 ile 300 saniye arasında olmalı."))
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
                for relative, item in project.catalog(folder) if field.kind != "family" or is_list(item.get("locator"))]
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


class Lines(QPlainTextEdit):
    def __init__(self, rows=3):
        super().__init__()
        self.setTabChangesFocus(True)
        self.setFixedHeight(self.fontMetrics().lineSpacing() * rows + scaled(20))

    def text(self):
        return self.toPlainText().strip()

    def setText(self, text):
        self.setPlainText(text)

    def insert(self, text):
        self.insertPlainText(text)


TYPED = (QLineEdit, Lines)


class Missing(ValueError):
    pass


class FieldEditor(QWidget):
    changed = Signal()
    touched = False
    reading = Signal()
    located = Signal(int, int)

    def __init__(self, field, operation, *, options=(), secret=False, project=None, capture=None, offers=None, address=""):
        super().__init__()
        self.field, self.operation, self.project = field, operation, project
        self.address, self.sealing = address, secret and field.param == "value"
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
        if field.kind == "process":
            self.choices.insert(0, (None, tr("Bütün bilgisayar"), None))
        if self.sealing:
            self.editor = combo(editable=True)
            self.editor.setCompleter(None)
            self.editor.setMaxVisibleItems(12)
            self.editor.setSizeAdjustPolicy(self.editor.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            self.editor.lineEdit().setPlaceholderText(tr("Kayıtlı parola seç"))
            self.editor.currentTextChanged.connect(lambda *_: (self.mask(), self.edited()))
            self.editor.before_popup = self.fill_passwords
            self.fill_passwords()
        elif self.flag:
            self.editor = QCheckBox(field.label)
            self.editor.toggled.connect(lambda *_: self.edited())
        elif field.kind == "shortcut":
            self.editor = KeyField()
            self.editor.captured.connect(lambda *_: self.edited())
        elif field.kind in {"choice", "editable", "options", "point", "process"} or listed or field.kind == "advanced" and self.choices:
            self.editor = combo(editable=listed or field.kind in {"editable", "options", "point", "process"} or field.param == "threshold")
            for value, label, _ in self.choices:
                self.editor.addItem(label, value)
            self.editor.setCurrentIndex(-1)
            self.editor.setToolTip(field.hint)
            if self.editor.isEditable() and field.param != "threshold":
                self.editor.lineEdit().setPlaceholderText(field.hint)
            self.editor.currentTextChanged.connect(lambda *_: self.edited())
            if field.kind == "process":
                self.fill_programs()
                self.editor.before_popup = self.fill_programs
        elif field.kind == "lines":
            self.editor = Lines()
            self.editor.setPlaceholderText(field.hint)
            self.editor.textChanged.connect(self.edited)
        else:
            self.editor = QLineEdit()
            self.editor.setPlaceholderText(field.hint)
            self.editor.textEdited.connect(lambda *_: self.edited())
            if field.param == "url" and project:
                AddressCompleter(self.editor, lambda: offered_addresses(project)).activated.connect(self.use_address)
        self.editor.setAccessibleName(field.label)
        caption.setBuddy(self.editor)
        row.addWidget(self.editor, 1)
        if self.sealing:
            self.new_btn = button(tr("Yeni parola"), self.add_password, glyph="lock")
            layout.addWidget(self.new_btn, 0, Qt.AlignmentFlag.AlignLeft)
        elif field.kind == "color":
            self.drop_btn = button(tr("Ekrandan al"), self.drop_color, glyph="drop")
            self.drop_btn.setToolTip(tr("Xtudio küçülür, büyüteçle gösterdiğin noktanın rengi alınır. Vazgeçmek için Esc."))
            self.pick_btn = glyph_button("", tr("Renk paletini aç"), self.pick_color)
            row.addWidget(self.pick_btn)
            row.addWidget(self.drop_btn)
            self.editor.textChanged.connect(self.show_color)
            self.show_color()
        elif field.kind in PATHS:
            PathCompleter(self.editor, project.root if project else None)
            self.editor.editingFinished.connect(self.settle)
            row.addWidget(glyph_button("open", tr("Klasör seç") if field.kind == "folder" else tr("Dosya gezgininde seç"), self.pick_file))
            if field.param == "source":
                self.camera_btn = glyph_button("video", tr("Bağlı kameralardan seç"), self.show_cameras)
                row.addWidget(self.camera_btn)
        elif field.kind == "shortcut":
            self.list_btn = glyph_button("expand", tr("Hazır kısayollardan seç"), self.show_shortcuts)
            row.addWidget(self.list_btn)
        elif offers is not None and not secret and field.kind != "advanced" and field.param not in UNOFFERED and (
                isinstance(self.editor, TYPED) or field.kind in {"editable", "options"}):
            self.offer_btn = glyph_button("variable", tr("Önceki adımlarda oluşan değişkenlerden seç") if field.kind == "variable" else tr("Değişken ekle: önceki adımların okuduğu değeri burada kullan"), lambda: self.show_offers(offers))
            row.addWidget(self.offer_btn)
        if field.kind == "reference" and capture:
            layout.addWidget(button(tr("Şu anki hâlini referans yap"), capture), 0, Qt.AlignmentFlag.AlignLeft)
        if field.param == "region" or field.kind == "reference" and not capture and operation.target_kind != "object":
            self.area_btn = button(tr("Ekranda çiz") if field.param == "region" else tr("Ekrandan al"), self.take_area, glyph="resize" if field.param == "region" else "capture")
            row.addWidget(self.area_btn)
        if field.param == "sound":
            self.area_btn = button(tr("Ses kaydet"), self.take_area, glyph="audio")
            row.addWidget(self.area_btn)
        if field.param in POINTS.get(operation.actions.get(None), ()):
            self.point_btn = button(tr("Ekranda göster"), self.take_point, glyph="target")
            self.point_btn.setToolTip(tr("Xtudio küçülür, büyüteçle gösterdiğin noktanın yeri alınır. Vazgeçmek için Esc."))
            row.addWidget(self.point_btn)
        self.info = muted("")
        self.info.setWordWrap(True)
        self.info.hide()
        layout.addWidget(self.info)
        if field.param == "threshold" or self.flag and field.hint:
            self.info.setText(field.hint)
            self.info.show()
        self.error = QLabel()
        self.error.setProperty("error", True)
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)

    def fill_passwords(self, value=None):
        value, near = self.typed() if value is None else value, passwords.fitting(self.address)
        found = sorted(passwords.records().items(), key=lambda item: item[0] not in near)
        self.choices = [(passwords.reference(name), f"{name}  ·  {spoken_place(record['place'])}", None) for name, record in found]
        if (name := passwords.asked(value)) and value not in [choice[0] for choice in self.choices]:
            self.choices.append((value, name, None))
        with QSignalBlocker(self.editor):
            self.editor.clear()
            for reference, label, _ in self.choices:
                self.editor.addItem(label, reference)
            index = self.editor.findData(value) if value else -1
            self.editor.setCurrentIndex(index)
            if index < 0:
                self.editor.setEditText("" if value in {None, passwords.UNSET} else value)
        self.unset = value == passwords.UNSET
        self.mask()

    def typed(self):
        index, text = self.editor.currentIndex(), self.editor.currentText()
        if index >= 0 and text == self.editor.itemText(index):
            return self.editor.itemData(index)
        return passwords.UNSET if not text and getattr(self, "unset", False) else text

    def mask(self):
        text = self.editor.currentText()
        plain = not text or text.startswith("$") or self.editor.findText(text, Qt.MatchFlag.MatchExactly) >= 0
        self.editor.lineEdit().setEchoMode(QLineEdit.EchoMode.Normal if plain else QLineEdit.EchoMode.Password)

    def add_password(self):
        value = self.typed() or ""
        name, wrote = passwords.asked(value), "" if value.startswith("$") else value
        taken = name if name in passwords.records() else ""
        if saved := new_password(self, "" if taken else name, self.address, wrote):
            self.fill_passwords(passwords.reference(saved))
            self.edited()
            if inspector := getattr(self.window(), "inspector", None):
                QTimer.singleShot(0, inspector.resources_changed.emit)

    def use_address(self, url):
        self.editor.setText(url)
        self.edited()

    def fill_programs(self):
        text = self.editor.currentText()
        with QSignalBlocker(self.editor):
            self.editor.clear()
            for value, label, _ in self.choices:
                self.editor.addItem(label, value)
            for name in running_programs():
                self.editor.addItem(name, name)
            place = self.editor.findText(text) if text else 0
            self.editor.setCurrentIndex(place)
            if place < 0:
                self.editor.setEditText(text)

    def show_cameras(self):
        menu, names = Menu(parent=self), cameras()
        for index, name in enumerate(names):
            label = name or tr("{}. kamera", index + 1)
            menu.addAction(label, lambda index=index, label=label: self.use_camera(index, label))
        if not names:
            menu.addAction(tr("Bağlı kamera bulunamadı")).setEnabled(False)
        if not allowed():
            menu.addSeparator()
            menu.addAction(tr("Windows kamera iznini aç…"), lambda: QDesktopServices.openUrl(QUrl("ms-settings:privacy-webcam")))
        menu.exec(self.camera_btn.mapToGlobal(self.camera_btn.rect().bottomLeft()))

    def use_camera(self, index, label):
        self.editor.setText(str(index))
        self.info.setText(tr("{} kullanılacak.", label))
        self.info.show()
        self.edited()

    def show_shortcuts(self):
        menu = Menu(parent=self)
        for value, label, _ in self.choices:
            menu.addAction(label, lambda value=value: self.use_keys(value))
        menu.exec(self.list_btn.mapToGlobal(self.list_btn.rect().bottomLeft()))

    def use_keys(self, keys):
        self.editor.set_keys(keys)
        self.edited()

    def warn_keys(self):
        useless = self.operation.actions.get(None) in {"web.press", "object.press"} and self.editor.keys in BROWSER_KEYS
        self.info.setText(tr("Bu, tarayıcının kendi kısayolu olabilir. Adım tuşu sayfaya gönderir, tarayıcının menüsünü çalıştırmaz.") if useless else "")
        self.info.setVisible(useless)

    def take_point(self):
        if chosen := pick_screen_point(self.window()):
            self.located.emit(*chosen)

    def show_offers(self, offers):
        menu = Menu(parent=self)
        for label, reference in offers:
            menu.addAction(icon("variable", colors()["muted"]), label, lambda reference=reference: self.insert(reference))
        if not offers:
            menu.addAction(tr("Henüz değişken yok")).setEnabled(False)
        menu.addSeparator()
        menu.addAction(icon("add", colors()["muted"]), tr("Önce bir yazı oku ve sakla…"), self.reading.emit)
        menu.exec(self.offer_btn.mapToGlobal(self.offer_btn.rect().bottomLeft()))

    def insert(self, reference):
        if self.field.kind == "variable":
            self.editor.setText(self.field.to_param(reference))
            self.edited()
            return
        (self.editor if isinstance(self.editor, TYPED) else self.editor.lineEdit()).insert(reference)
        self.edited()
        self.editor.setFocus()

    def edited(self):
        if self.field.kind == "shortcut":
            self.warn_keys()
        self.touched = True
        self.show_error("")
        self.changed.emit()

    def show_error(self, message):
        self.error.setText(message)
        self.error.setVisible(bool(message))
        self.editor.setProperty("invalid", bool(message))
        self.editor.style().unpolish(self.editor)
        self.editor.style().polish(self.editor)

    def set(self, value):
        if self.sealing:
            self.fill_passwords(text_value(value) if value else value)
            return
        self.editor.blockSignals(True)
        if self.field.param == "region" and monitor_number(value) and value not in [choice[0] for choice in self.choices]:
            label = screen_label(monitor_number(value))
            self.choices.append((value, label, value))
            self.editor.addItem(label, value)
        if self.flag:
            self.editor.setChecked(bool(value))
        elif self.field.kind == "shortcut":
            self.editor.set_keys("" if value is None else text_value(value))
            self.warn_keys()
        elif self.field.kind == "point" and isinstance(value, list):
            self.editor.setCurrentIndex(-1)
            self.editor.setEditText(", ".join(map(text_value, value)))
        elif isinstance(self.editor, TYPED):
            self.editor.setText("" if value is None else text_value(value))
        else:
            index = next((row for row, choice in enumerate(self.choices)
                          if choice[0] == value and type(choice[0]) is type(value)), -1)
            self.editor.setCurrentIndex(index)
            if index < 0 and value is None and self.field.required and self.field.kind == "choice" and self.choices:
                self.editor.setCurrentIndex(0)
            elif index < 0 and self.editor.isEditable():
                self.editor.setEditText("" if value is None else text_value(value))
        self.editor.blockSignals(False)
        if self.field.kind == "color":
            self.show_color()

    def value(self):
        field = self.field
        if self.sealing:
            return self.typed()
        if self.flag:
            return self.editor.isChecked()
        if not isinstance(self.editor, TYPED):
            index = self.editor.currentIndex()
            if index >= 0 and self.editor.currentText() == self.editor.itemText(index):
                return self.editor.itemData(index)
            text = self.editor.currentText().strip()
        elif field.kind == "shortcut":
            text = self.editor.keys
        else:
            text = self.editor.text()
        if not text and not field.blank:
            if field.required:
                raise Missing(tr("{} alanını doldur.", field.label))
            return None
        if REFERENCE.search(text):
            return text
        if (path := self.outside()) and not path.is_file():
            raise ValueError(tr("Bu dosya bulunamadı. Projedeki bir dosyayı yaz veya yandaki düğmeyle seç."))
        if field.kind == "point":
            parts = [part.strip() for part in text.strip("[]").split(",")]
            if len(parts) != 2 or not all(part.lstrip("-").isdigit() for part in parts):
                raise ValueError(tr("İki sayıyı virgülle ayırarak yaz. Örnek: 0, 600"))
            return [int(part) for part in parts]
        if field.kind == "number" or field.param == "threshold" or field.kind == "advanced" and field.param in NUMBERS:
            try:
                number = float(text.replace(",", "."))
            except ValueError:
                raise ValueError(tr("{} için bir sayı yaz. Örnek: 10", field.label)) from None
            if field.param == "similarity" and not 1 <= number <= 100:
                raise ValueError(tr("{} 1 ile 100 arasında olmalı.", field.label))
            if number < 0 and field.param not in SIGNED:
                raise ValueError(tr("{} sıfırdan küçük olamaz.", field.label))
            return int(number) if number.is_integer() else number
        if field.kind == "options" and text.startswith("["):
            return scalar(text)
        if field.kind == "color":
            return hex_color(text)
        if field.param == "source" or field.kind == "process":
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
        if self.field.param not in {"region", "sound"}:
            if path := studio.take_reference():
                self.editor.setText(path)
                self.edited()
        elif chosen := studio.take_sound() if self.field.param == "sound" else studio.take_region():
            self.choices.append((chosen[0], chosen[1], chosen[0]))
            self.editor.addItem(chosen[1], chosen[0])
            self.editor.setCurrentIndex(self.editor.count() - 1)

    def outside(self):
        if self.project is None or self.field.kind not in COPIED or self.field.param == "source":
            return None
        path = Path(self.editor.text().strip().strip('"'))
        return path if path.is_absolute() else None

    def settle(self):
        if (path := self.outside()) and path.is_file():
            self.use_file(path)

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
    reading = Signal()

    def __init__(self, columns=1, tail=None):
        super().__init__()
        self.operation = None
        self.tail = tail
        self.columns = columns
        self.fields = {}
        self.extra, self.offers, self.address = {}, None, ""
        self.body = QGridLayout(self)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setVerticalSpacing(13)
        self.body.setHorizontalSpacing(12)
        for column in range(columns):
            self.body.setColumnStretch(column, 1)
        self.place = 0

    def show_operation(self, operation, values=None, *, options=(), secret=False, project=None, capture=None, complete=False, hidden=()):
        while self.body.count():
            self.body.takeAt(0)
        for editor in self.fields.values():
            editor.hide()
            editor.deleteLater()
        self.operation, self.fields = operation, {}
        self.extra = {}
        self.place = 0
        if operation is None:
            self.finish()
            return
        supplied = dict(values) if values is not None else {}
        shown = {**operation.defaults(), **supplied}
        for field in sorted(operation.fields, key=lambda field: bool(field.when)):
            if field.name in hidden or field.kind == "spare" or not complete and (field.kind == "hidden" or field.kind == "advanced" and field.name not in supplied
                                                         or field.param in RARE and not supplied.get(field.name)):
                continue
            editor = FieldEditor(field, operation, options=options if field.kind == "options" else (), secret=secret,
                                 project=project, capture=capture, offers=self.offers, address=self.address)
            editor.setParent(self)
            editor.set(shown.get(field.name))
            editor.changed.connect(self.field_changed)
            editor.reading.connect(self.reading)
            editor.located.connect(lambda x, y, param=field.param: self.locate(param, x, y))
            self.fields[field.name] = editor
        self.extra = {key: value for key, value in supplied.items() if key not in self.fields}
        self.arrange_fields()

    def chosen(self):
        return {name: self.fields[name].editor.currentData() for field in self.operation.fields for name in field.when if name in self.fields}

    def is_active(self, name):
        field = self.operation.field(name)
        return self.operation.active(field, {**self.extra, **self.chosen()})

    def arrange_fields(self):
        while self.body.count():
            self.body.takeAt(0)
        self.place = 0
        for name, editor in self.fields.items():
            editor.setVisible(self.is_active(name))
            if self.is_active(name):
                self.arrange(editor, editor.flag or editor.field.kind in WIDE or hasattr(editor, "point_btn"))
        self.finish()

    def field_changed(self):
        if self.operation and any(field.when for field in self.operation.fields) and any(
                self.is_active(name) == editor.isHidden() for name, editor in self.fields.items()):
            self.arrange_fields()
        self.changed.emit()

    def locate(self, param, x, y):
        pair = {param: x, POINTS[self.operation.actions[None]][param]: y}
        for editor in self.fields.values():
            if editor.field.param in pair:
                editor.set(pair[editor.field.param])
                editor.edited()

    def finish(self):
        if self.tail:
            self.arrange(self.tail)

    def arrange(self, widget, wide=False):
        if wide and self.place % self.columns:
            self.place += self.columns - self.place % self.columns
        self.body.addWidget(widget, self.place // self.columns, self.place % self.columns, 1, self.columns if wide else 1,
                            Qt.AlignmentFlag.AlignTop)
        self.place += self.columns if wide else 1

    def focus_first(self):
        first = next((field for name, field in self.fields.items() if self.is_active(name)), None)
        if first and type(first.editor) is QLineEdit:
            first.editor.setFocus()

    def values(self, *, focus=True):
        result, failure = dict(self.extra), None
        for name, editor in self.fields.items():
            if not self.is_active(name):
                continue
            try:
                value = editor.value()
                editor.show_error("")
            except ValueError as exc:
                editor.touched = editor.touched or focus
                editor.show_error(explain(exc) if editor.touched or not isinstance(exc, Missing) else "")
                failure = failure or (exc, editor)
                continue
            if value is not None:
                result[name] = value
        if failure:
            if focus:
                failure[1].editor.setFocus()
            raise failure[0]
        return result

    def settle(self):
        for editor in self.fields.values():
            editor.settle()

    def build(self):
        if self.operation is None:
            raise ValueError(tr("Önce bir işlem seç."))
        self.settle()
        return self.operation.build(self.values())
