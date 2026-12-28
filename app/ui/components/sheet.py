from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QAbstractButton, QAbstractSpinBox, QColorDialog, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout

from app.language import tr
from app.ui.components.focus import FocusRelease
from app.ui.components.picture_view import client_area
from app.ui.components.theme import colors, icon_pixmap, scaled
from app.ui.components.widgets import button, combo, glyph_button, heading

SPACE, SMALLEST = 16, 240


def field_values(sheet):
    kinds = ((QLineEdit, QLineEdit.text), (QPlainTextEdit, QPlainTextEdit.toPlainText), (QComboBox, QComboBox.currentText),
             (QAbstractSpinBox, QAbstractSpinBox.text), (QAbstractButton, QAbstractButton.isChecked))
    return [read(field) for kind, read in kinds for field in sheet.findChildren(kind) if field.window() is sheet]


LOOSE = {}


def hold(window):
    key = id(window)
    LOOSE[key] = window
    window.finished.connect(window.deleteLater)
    window.destroyed.connect(lambda *_: QTimer.singleShot(0, lambda: LOOSE.pop(key, None)))


class Sheet(QDialog):
    editable, careful = True, False

    def __init__(self, parent, title, width=480, height=0):
        super().__init__(parent.window() if parent else None)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(title)
        FocusRelease(self)
        if parent is None:
            hold(self)
        self.wanted, self.values, self.covering = (scaled(width), scaled(height)), [], False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.card = card = QFrame()
        card.setProperty("sheet", True)
        outer.addWidget(card, 0, Qt.AlignmentFlag.AlignCenter)
        column = QVBoxLayout(card)
        column.setContentsMargins(20, 14, 20, 18)
        column.setSpacing(12)
        self.top = QHBoxLayout()
        self.top.setSpacing(10)
        self.title = heading(title)
        self.top.addWidget(self.title, 1)
        self.close_btn = glyph_button("close", tr("Kapat"), self.leave)
        self.close_btn.setAutoDefault(False)
        self.close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.top.addWidget(self.close_btn)
        column.addLayout(self.top)
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        column.addLayout(self.body, 1)

    def sign(self, glyph, role):
        mark = QLabel()
        mark.setPixmap(icon_pixmap(glyph, colors()[role], scaled(18)))
        self.top.insertWidget(0, mark)

    def buttons(self, *controls, aside=None):
        row = QHBoxLayout()
        row.setSpacing(8)
        if aside:
            row.addWidget(aside)
        row.addStretch()
        for control in controls:
            row.addWidget(control)
        self.body.addLayout(row)

    def owner(self):
        return self.parentWidget().window() if self.parentWidget() else None

    def fit(self):
        area = self.size() if self.covering else self.screen().availableSize()
        layout = self.card.layout()
        layout.activate()
        width = max(SMALLEST, min(self.wanted[0], area.width() - 2 * SPACE))
        height = max(self.wanted[1], layout.totalHeightForWidth(width) if layout.hasHeightForWidth() else 0, self.card.minimumSizeHint().height())
        self.card.setFixedSize(width, min(height, area.height() - 2 * SPACE))

    def showEvent(self, event):
        window = self.owner()
        self.covering = bool(window and window.isVisible())
        if self.covering:
            self.setGeometry(client_area(window))
        self.fit()
        if not self.covering:
            self.adjustSize()
        self.values = field_values(self)
        super().showEvent(event)

    def paintEvent(self, event):
        if self.covering:
            painter = QPainter(self)
            painter.fillRect(event.rect(), QColor(0, 0, 0, 100))
            painter.end()

    def mousePressEvent(self, event):
        if self.card.geometry().contains(event.position().toPoint()):
            return
        self.leave(True)

    def keyPressEvent(self, event):
        self.leave() if event.key() == Qt.Key.Key_Escape else super().keyPressEvent(event)

    def leave(self, strict=False):
        if not self.editable or not (strict or self.careful) or field_values(self) == self.values:
            self.reject()
        elif answer := unsaved(self, tr("Bu pencerede değiştirdiklerin kaydedilmedi.")):
            self.finish() if answer == "save" else self.reject()

    def finish(self):
        ways = [control for control in self.findChildren(QPushButton) if control.property("primary") and control.window() is self and control.isVisibleTo(self)]
        if not ways:
            self.accept()
        elif ways[0].isEnabled():
            ways[0].click()


def text_label(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def choose(parent, title, text, options, *, detail="", glyph="help", role="focus", copied="", risky=None, extra=None):
    sheet, answer = Sheet(parent, title), []
    sheet.sign(glyph, role)
    sheet.body.addWidget(text_label(text))
    if detail:
        note = text_label(detail)
        note.setProperty("muted", True)
        sheet.body.addWidget(note)
    if extra:
        sheet.body.addWidget(extra)
    sheet.body.addSpacing(4)

    def pick(key):
        answer.append(key)
        sheet.accept()

    controls = []
    safe = 0 if risky is None else next(index for index, (key, _) in enumerate(options) if not key)
    for index, (key, label) in enumerate(options):
        control = button(label, lambda _=False, key=key: pick(key), primary=index == 0 and (risky is None or bool(key) and key != risky))
        if risky is not None and key == risky:
            control.setProperty("remove", True)
        control.setAutoDefault(index == safe)
        controls.append(control)
    if copied:
        controls.append(copy_button(copied))
    sheet.buttons(*reversed(controls))
    controls[safe].setDefault(True)
    controls[safe].setFocus()
    sheet.exec()
    return answer[0] if answer else None


def unsaved(parent, text):
    return choose(parent, tr("Kaydedilmemiş değişiklikler var"), text, (("save", tr("Kaydet")), ("drop", tr("Kaydetmeden çık")), ("", tr("Vazgeç"))))


def ask(parent, title, text, accept, refuse, *, detail="", danger=False, extra=None):
    options = ((False, refuse), (True, accept)) if danger else ((True, accept), (False, refuse))
    return bool(choose(parent, title, text, options, detail=detail, extra=extra, **({"glyph": "warning", "role": "logo", "risky": True} if danger else {})))


def copy_button(text):
    control = button(tr("Kopyala"), lambda: None, glyph="copy")

    def copy():
        QGuiApplication.clipboard().setText(text)
        control.setText(tr("Kopyalandı"))
        QTimer.singleShot(1500, control, lambda: control.setText(tr("Kopyala")))

    control.clicked.connect(copy)
    control.setAutoDefault(False)
    return control


def notify(parent, title, text, *, error=False, detail=""):
    choose(parent, title, text, ((True, tr("Tamam")),), detail=detail, copied="\n".join((text, detail)) if detail else "", glyph="warning" if error else "help", role="error" if error else "focus")


def prompt(parent, title, label, field, value):
    sheet = Sheet(parent, title)
    caption = QLabel(label)
    caption.setProperty("muted", True)
    caption.setBuddy(field)
    field.setAccessibleName(label)
    sheet.body.addWidget(caption)
    sheet.body.addWidget(field)
    sheet.body.addSpacing(4)
    done = button(tr("Tamam"), sheet.accept, primary=True)
    done.setDefault(True)
    leave = button(tr("Vazgeç"), sheet.reject)
    leave.setAutoDefault(False)
    sheet.buttons(leave, done)
    field.setFocus()
    return (value(), True) if sheet.exec() == QDialog.DialogCode.Accepted else (value(), False)


def prompt_text(parent, title, label, text=""):
    field = QLineEdit(text)
    field.selectAll()
    return prompt(parent, title, label, field, field.text)


def prompt_item(parent, title, label, items):
    field = combo(items)
    return prompt(parent, title, label, field, field.currentText)


def prompt_number(parent, title, label, value, smallest, largest):
    field = QSpinBox()
    field.setRange(smallest, largest)
    field.setValue(value)
    field.selectAll()
    return prompt(parent, title, label, field, field.value)


def prompt_color(parent, title, initial):
    sheet = Sheet(parent, title, 700)
    picker = QColorDialog(initial)
    picker.setWindowFlags(Qt.WindowType.Widget)
    picker.setOptions(QColorDialog.ColorDialogOption.NoButtons | QColorDialog.ColorDialogOption.DontUseNativeDialog)
    sheet.body.addWidget(picker)
    done = button(tr("Tamam"), sheet.accept, primary=True)
    done.setDefault(True)
    sheet.buttons(button(tr("Vazgeç"), sheet.reject), done)
    return picker.currentColor() if sheet.exec() == QDialog.DialogCode.Accepted else QColor()
