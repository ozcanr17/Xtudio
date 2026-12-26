from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QColorDialog, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QSpinBox, QVBoxLayout, QWidget

from app.language import tr
from app.ui.components.focus import FocusRelease
from app.ui.components.theme import colors, icon_pixmap, scaled
from app.ui.components.widgets import button, combo, glyph_button, heading

SPACE, SMALLEST = 16, 240


class Veil(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.setGeometry(window.rect())
        self.show()
        self.raise_()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 100))
        painter.end()


class Sheet(QDialog):
    def __init__(self, parent, title, width=480, height=0):
        super().__init__(parent.window() if parent else None)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(title)
        FocusRelease(self)
        self.wanted, self.veil = (scaled(width), scaled(height)), None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setProperty("sheet", True)
        outer.addWidget(card)
        column = QVBoxLayout(card)
        column.setContentsMargins(20, 14, 20, 18)
        column.setSpacing(12)
        self.top = QHBoxLayout()
        self.top.setSpacing(10)
        self.top.addWidget(heading(title), 1)
        self.close_btn = glyph_button("close", tr("Kapat"), self.reject)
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

    def buttons(self, *controls):
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch()
        for control in controls:
            row.addWidget(control)
        self.body.addLayout(row)

    def owner(self):
        return self.parentWidget().window() if self.parentWidget() else None

    def showEvent(self, event):
        window = self.owner()
        if window and window.isVisible():
            area = window.frameGeometry()
            width = max(SMALLEST, min(self.wanted[0], area.width() - 2 * SPACE))
            self.setFixedWidth(width)
            height = max(self.wanted[1], self.heightForWidth(width) if self.hasHeightForWidth() else 0, self.minimumSizeHint().height())
            self.setFixedHeight(min(height, area.height() - 2 * SPACE))
            self.move(area.center() - QPoint(self.width() // 2, self.height() // 2))
            if isinstance(window, Sheet) or self.veil is None:
                self.veil = Veil(window)
        super().showEvent(event)

    def hideEvent(self, event):
        if self.veil:
            self.veil.hide()
            self.veil.deleteLater()
            self.veil = None
        super().hideEvent(event)


def text_label(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def choose(parent, title, text, options, *, detail="", glyph="help", role="focus", copied=""):
    sheet, answer = Sheet(parent, title), []
    sheet.sign(glyph, role)
    sheet.body.addWidget(text_label(text))
    if detail:
        note = text_label(detail)
        note.setProperty("muted", True)
        sheet.body.addWidget(note)
    sheet.body.addSpacing(4)

    def pick(key):
        answer.append(key)
        sheet.accept()

    controls = []
    for index, (key, label) in enumerate(options):
        control = button(label, lambda _=False, key=key: pick(key), primary=index == 0)
        control.setAutoDefault(index == 0)
        controls.append(control)
    if copied:
        controls.append(copy_button(copied))
    sheet.buttons(*reversed(controls))
    controls[0].setDefault(True)
    controls[0].setFocus()
    sheet.exec()
    return answer[0] if answer else None


def ask(parent, title, text, accept, refuse, *, detail="", danger=False):
    options = ((False, refuse), (True, accept)) if danger else ((True, accept), (False, refuse))
    return bool(choose(parent, title, text, options, detail=detail, **({"glyph": "warning", "role": "logo"} if danger else {})))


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
    choose(parent, title, text, ((True, tr("Tamam")),), detail=detail, copied="\n".join(filter(None, (text, detail))), glyph="warning" if error else "help", role="error" if error else "focus")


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
