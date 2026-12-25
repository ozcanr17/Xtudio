"""Shared editor widgets and local screen selection."""
from __future__ import annotations

import json
import re

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal, QStringListModel
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPen, QPixmap, QSyntaxHighlighter, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QCompleter, QDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit, QMenu, QMessageBox, QPlainTextEdit, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from automation.actions import ACTIONS
from app.language import tr
from .buttons import Button
from .delegates import SelectionDelegate
from .theme import FONT_SIZE, MONO_FAMILIES, colors, icon, scaled, smooth_font


class Menu(QMenu):
    def __init__(self, title="", parent=None):
        super().__init__(title, parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)

    def addMenu(self, content):
        menu = content if isinstance(content, QMenu) else Menu(content, self)
        super().addMenu(menu)
        return menu

    def initStyleOption(self, option, action):
        super().initStyleOption(option, action)
        option.text = option.text.partition("\t")[0]

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        font = self.font()
        font.setPixelSize(FONT_SIZE - 2)
        painter.setFont(font)
        painter.setPen(QColor(colors()["faint"]))
        for action in self.actions():
            if action.isVisible() and not action.shortcut().isEmpty():
                rect = self.actionGeometry(action).adjusted(0, 0, -12, 0)
                painter.drawText(rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                                 action.shortcut().toString(QKeySequence.SequenceFormat.NativeText))
        painter.end()


def set_flag(widget, name, value):
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        paint_glyph(widget)


def paint_glyph(widget):
    glyph = widget.property("glyphName")
    if glyph:
        palette = colors()
        role = next((key for flag, key in (("primary", "next_text"), ("record", "record_text"),
                                           ("outline", "focus"), ("quiet", "muted")) if widget.property(flag)), "text")
        widget.setIcon(icon(glyph, palette[role], palette["muted"]))
        widget.setIconSize(QSize(16, 16))


def set_glyph(widget, glyph):
    widget.setProperty("glyphName", glyph)
    paint_glyph(widget)


def ask(parent, title, text, accept, refuse):
    box = QMessageBox(QMessageBox.Icon.Question, title, text, parent=parent)
    chosen = box.addButton(accept, QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(box.addButton(refuse, QMessageBox.ButtonRole.RejectRole))
    box.exec()
    return box.clickedButton() is chosen


def button(label, callback, *, primary=False, quiet=False, outline=False, glyph=""):
    item = Button(label)
    for name, value in (("primary", primary), ("quiet", quiet), ("outline", outline)):
        if value:
            item.setProperty(name, True)
    if glyph:
        set_glyph(item, glyph)
    item.clicked.connect(callback)
    return item


def glyph_button(glyph, label, callback):
    item = button("", callback, quiet=True, glyph=glyph)
    item.setProperty("glyph", True)
    item.setAccessibleName(label)
    item.setToolTip(label)
    return item


def heading(text):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setProperty("heading", True)
    return label


def muted(text):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setProperty("muted", True)
    return label


def format_json(data):
    return json.dumps(data, ensure_ascii=False, indent=2)


def scalar(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def text_value(data):
    return data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)


def combo(values=(), editable=False):
    result = QComboBox()
    result.setEditable(editable)
    result.addItems(list(values))
    if editable:
        result.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        result.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    return result


def table(headers):
    result = QTableWidget(0, len(headers))
    result.setHorizontalHeaderLabels(headers)
    result.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    result.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    result.setShowGrid(False)
    result.setItemDelegate(SelectionDelegate(result))
    result.verticalHeader().hide()
    fit_table_rows(result)
    return result


def fit_table_rows(widget):
    widget.verticalHeader().setDefaultSectionSize(max(25, widget.fontMetrics().height() + 8))


def table_cell(value):
    item = QTableWidgetItem(str(value))
    item.setToolTip(str(value))
    return item


class CodeHighlighter(QSyntaxHighlighter):
    def __init__(self, document, kind):
        super().__init__(document)
        self.rules = []
        self.definitions = [(r"\b(?:True|False|None|true|false|null|\d+(?:\.\d+)?)\b", "focus")]
        if kind == "python":
            self.definitions += [
                (r"\b(?:from|import|with|as|def|class|return|raise|try|except|for|in|if|else|elif|pass|while|and|or|not|await|async|yield|finally)\b",
                 "focus")]
        self.definitions.append((r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'', "string"))
        if kind == "python":
            self.definitions.append((r"""^(?:[^"'#]|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')*?(#.*)$""", "muted"))
        self.build_rules()

    def build_rules(self):
        palette = colors()
        self.rules = []
        for pattern, color in self.definitions:
            style = QTextCharFormat()
            style.setForeground(QColor(palette[color]))
            self.rules.append((re.compile(pattern), style))

    def apply_colors(self):
        self.build_rules()
        self.rehighlight()

    def highlightBlock(self, line):
        for pattern, style in self.rules:
            for match in pattern.finditer(line):
                group = match.re.groups
                self.setFormat(match.start(group), len(match.group(group)), style)


class CodeEdit(QPlainTextEdit):
    def __init__(self, text="", language="python", completions=()):
        super().__init__()
        self.setPlainText(text)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.apply_scale()
        self.highlighter = CodeHighlighter(self.document(), language)
        self.completion = QCompleter(self)
        self.completion.setModel(QStringListModel(self.completion))
        self.set_completions(completions)
        self.completion.setWidget(self)
        self.completion.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completion.activated.connect(self.insert_completion)

    def set_completions(self, completions):
        self.completions = sorted(set(completions))
        self.completion.model().setStringList(self.completions)

    def apply_scale(self):
        self.setProperty("mono", True)
        self.setFont(smooth_font(MONO_FAMILIES))
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance("    "))

    def insert_completion(self, value):
        cursor = self.textCursor()
        suffix = value[len(self.completion.completionPrefix()):]
        cursor.insertText(suffix)

    def keyPressEvent(self, event):
        if self.completion.popup().isVisible() and event.key() in {
            Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Escape, Qt.Key.Key_Tab, Qt.Key.Key_Backtab,
        }:
            event.ignore()
            return
        request = event.key() == Qt.Key.Key_Space and event.modifiers() & Qt.KeyboardModifier.ControlModifier
        if not request:
            super().keyPressEvent(event)
        cursor = self.textCursor()
        line = cursor.block().text()[:cursor.positionInBlock()]
        fragment = re.search(r"[\w.]+$", line)
        prefix = fragment.group() if fragment else ""
        if not request and (len(prefix) < 2 or not (event.text().isalnum() or event.text() in {".", "_"})):
            self.completion.popup().hide()
            return
        call = re.search(r"\baction\(\s*(['\"])([\w.]+)\1\s*,(.*)$", line)
        options = self.completions
        if call and call[2] in ACTIONS and "," in call[3]:
            named = (*ACTIONS[call[2]].params, "timeout")
            options = [f"{name}=" for name in named if not re.search(rf"\b{name}\s*=", call[3])]
        if self.completion.model().stringList() != options:
            self.completion.model().setStringList(options)
        self.completion.setCompletionPrefix(prefix)
        box = self.cursorRect()
        box.setWidth(max(220, self.completion.popup().sizeHintForColumn(0) + 20))
        self.completion.complete(box)


class ScreenshotSelector(QWidget):
    changed = Signal(object)

    def __init__(self, pixels, origin):
        super().__init__()
        height, width, _ = pixels.shape
        self.image = QImage(pixels.data, width, height, pixels.strides[0], QImage.Format.Format_BGR888).copy()
        self.origin = origin
        self.start = self.end = None
        self.setMinimumSize(400, 230)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def image_rect(self):
        size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRect(QPoint((self.width() - size.width()) // 2, (self.height() - size.height()) // 2), size)

    def paintEvent(self, event):
        painter = QPainter(self)
        target = self.image_rect()
        painter.drawImage(target, self.image)
        if self.start is not None and self.end is not None:
            selection = QRect(self.start, self.end).normalized().intersected(target)
            painter.setPen(QPen(QColor(colors()["focus"]), 2))
            painter.drawRect(selection)
        painter.end()

    def mousePressEvent(self, event):
        if self.image_rect().contains(event.position().toPoint()):
            self.start = self.end = event.position().toPoint()
            self.update()

    def mouseMoveEvent(self, event):
        if self.start is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.end = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        if self.start is None:
            return
        self.end = event.position().toPoint()
        selection = QRect(self.start, self.end).normalized().intersected(self.image_rect())
        frame = self.image_rect()
        w, h = self.image.width() / frame.width(), self.image.height() / frame.height()
        x, y = round((selection.left() - frame.left()) * w), round((selection.top() - frame.top()) * h)
        width = min(self.image.width() - x, max(1, round(selection.width() * w)))
        height = min(self.image.height() - y, max(1, round(selection.height() * h)))
        self.changed.emit((x + self.origin[0], y + self.origin[1], width, height))
        self.update()


def choose_screenshot(parent, pixels, bounds, for_region):
    dialog = QDialog(parent)
    dialog.setWindowTitle(tr("Ekran bölgesi seç") if for_region else tr("Görsel seç"))
    dialog.resize(980, 625)
    layout = QVBoxLayout(dialog)
    selector = ScreenshotSelector(pixels, (bounds.x, bounds.y))
    layout.addWidget(selector, 1)
    actions = QHBoxLayout()
    prompt = muted(tr("Alanı seçmek için ekran görüntüsünün üzerinde sürükle."))
    actions.addWidget(prompt, 1)
    chosen = []
    accept = button(tr("Bölgeyi kaydet") if for_region else tr("Görseli kaydet"), dialog.accept, primary=True)
    accept.setEnabled(False)

    def selected(rect):
        chosen[:] = rect
        prompt.setText(tr("{} × {} piksel · konum {}, {}", rect[2], rect[3], rect[0], rect[1]))
        accept.setEnabled(rect[2] >= 2 and rect[3] >= 2)

    selector.changed.connect(selected)
    actions.addWidget(button(tr("Vazgeç"), dialog.reject))
    actions.addWidget(accept)
    layout.addLayout(actions)
    return chosen if dialog.exec() == QDialog.DialogCode.Accepted else None
