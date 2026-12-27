"""Shared editor widgets and local screen selection."""
from __future__ import annotations

import json
import re

from PySide6.QtCore import QEasingCurve, QEvent, QRect, QRectF, QSize, QVariantAnimation, Signal, Qt, QStringListModel
from PySide6.QtGui import QAction, QColor, QKeyEvent, QPainter, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication, QComboBox, QCompleter, QHBoxLayout, QLabel, QMenu, QPlainTextEdit, QSizePolicy, QSplitter,
    QSplitterHandle, QStyledItemDelegate, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from shiboken6 import isValid

from automation.actions import ACTIONS
from app.language import tr
from app.ui.components.buttons import Button
from app.ui.components.delegates import SelectionDelegate
from app.ui.components.placement import Tipped, keep_inside, offer_tip
from app.ui.components.keys import key_text
from app.ui.components.theme import FONT_SIZE, MONO_FAMILIES, colors, icon, scaled, smooth_font

GLIDE = 170


def clearable(field):
    field.setClearButtonEnabled(True)
    field.findChild(QAction, "_q_qlineeditclearaction").setIcon(icon("close", colors()["muted"]))


class Menu(QMenu):
    def __init__(self, title="", parent=None):
        super().__init__(title, parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)

    def addMenu(self, content):
        menu = content if isinstance(content, QMenu) else Menu(content, self)
        super().addMenu(menu)
        return menu

    def showEvent(self, event):
        super().showEvent(event)
        if self.parentWidget():
            keep_inside(self, self.parentWidget())

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip and self.toolTipsVisible():
            action = self.actionAt(event.pos())
            offer_tip(self, event.globalPos(), action.toolTip() if action else "")
            return True
        return super().event(event)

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
                                 key_text(action.shortcut()))
        painter.end()


class SplitHandle(QSplitterHandle):
    def paintEvent(self, event):
        if not self.underMouse() and not self.held:
            return
        across = self.orientation() == Qt.Orientation.Horizontal
        length = min(48, (self.height() if across else self.width()) - 8)
        grip = QRectF(0, 0, 3, length) if across else QRectF(0, 0, length, 3)
        grip.moveCenter(QRectF(self.rect()).center())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors()["focus" if self.held else "ring"]))
        painter.drawRoundedRect(grip, 1.5, 1.5)
        painter.end()

    held = False

    def hold(self, held):
        self.held = held
        self.update()

    def mousePressEvent(self, event):
        self.hold(True)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.hold(False)
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()


class Splitter(QSplitter):
    def __init__(self, orientation=Qt.Orientation.Horizontal):
        super().__init__(orientation)
        self.setChildrenCollapsible(False)
        self.setHandleWidth(12)

    def createHandle(self):
        return SplitHandle(self.orientation(), self)


class GlideRow(QHBoxLayout):
    def __init__(self, *parent):
        super().__init__(*parent)
        self.placed, self.area, self.route = {}, None, []
        self.glide = QVariantAnimation(self, duration=GLIDE, startValue=0.0, endValue=1.0, easingCurve=QEasingCurve.Type.OutCubic)
        self.glide.valueChanged.connect(self.advance)

    def controls(self, layout=None):
        layout = layout or self
        for index in range(layout.count()):
            item = layout.itemAt(index)
            if item.layout():
                yield from self.controls(item.layout())
            elif item.widget() and not item.widget().isHidden():
                yield item.widget()

    def setGeometry(self, area):
        holder, controls = self.parentWidget(), list(self.controls())
        former = {control: control.geometry() for control in controls if control in self.placed}
        steady, self.area = area == self.area and holder is not None and holder.isVisible(), QRect(area)
        self.glide.stop()
        super().setGeometry(area)
        self.placed = {control: control.pos() for control in controls}
        self.route = [(control, former[control].topLeft(), control.pos()) for control in controls
                      if steady and control in former and former[control].left() != control.x() and former[control].size() == control.size()]
        if self.route:
            self.advance(0.0)
            self.glide.start()

    def advance(self, share):
        for control, start, end in self.route:
            if isValid(control):
                control.move(start + (end - start) * share)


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
        widget.setIcon(icon(glyph, palette[role]))
        widget.setIconSize(QSize(16, 16))


def set_glyph(widget, glyph):
    widget.setProperty("glyphName", glyph)
    paint_glyph(widget)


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


def least_width(row, sizes=None):
    margins, items, sizes = row.contentsMargins(), [row.itemAt(index) for index in range(row.count())], sizes or {}
    shown = [sizes.get(item.widget(), (item.widget() or item).sizeHint().width()) for item in items if not item.widget() or not item.widget().isHidden()]
    return margins.left() + margins.right() + sum(shown) + len(shown) * row.spacing()


def show_fold(control, opened, usable):
    label = tr("Hepsini kapat") if opened or not usable else tr("Hepsini aç")
    set_glyph(control, "close_all" if opened or not usable else "open_all")
    control.setToolTip(label)
    control.setAccessibleName(label)
    control.setEnabled(usable)


def way_button(glyph, label, hint, callback):
    item = QToolButton()
    item.setText(label)
    item.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
    item.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    item.setProperty("way", True)
    item.setMinimumWidth(1)
    item.setToolTip(hint)
    set_glyph(item, glyph)
    item.setIconSize(QSize(18, 18))
    item.clicked.connect(lambda *_: callback())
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


def blank_page(title="", note="", page=None):
    page = page or QWidget()
    layout = QVBoxLayout(page)
    layout.setContentsMargins(28, 26, 28, 28)
    layout.setSpacing(8)
    name, text = QLabel(title), muted(note)
    name.setTextFormat(Qt.TextFormat.PlainText)
    name.setProperty("title", True)
    text.setMaximumWidth(scaled(640))
    for label in (name, text):
        label.setWordWrap(True)
        layout.addWidget(label)
    return page, layout, name, text


def format_json(data):
    return json.dumps(data, ensure_ascii=False, indent=2)


def scalar(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def text_value(data):
    return data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)


class Combo(Tipped, QComboBox):
    def open_anywhere(self):
        self.lineEdit().installEventFilter(self)
        self.view().installEventFilter(self)

    before_popup = None

    def showPopup(self):
        if self.before_popup:
            self.before_popup()
        if self.count():
            super().showPopup()
            keep_inside(self.view().window(), self)

    def eventFilter(self, watched, event):
        field = self.lineEdit()
        if field is None:
            return super().eventFilter(watched, event)
        if watched is field and event.type() == QEvent.Type.MouseButtonRelease:
            if event.button() == Qt.MouseButton.LeftButton and not field.hasSelectedText() and self.isEnabled():
                self.showPopup()
        elif watched is self.view() and event.type() == QEvent.Type.KeyPress:
            typed = event.text().isprintable() and event.text().strip()
            if typed or event.key() in {Qt.Key.Key_Backspace, Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Home}:
                self.hidePopup()
                field.setFocus()
                if typed:
                    field.selectAll()
                QApplication.sendEvent(field, QKeyEvent(event.type(), event.key(), event.modifiers(), event.text()))
                return True
        return super().eventFilter(watched, event)


def combo(values=(), editable=False):
    result = Combo()
    result.setEditable(editable)
    result.addItems(list(values))
    result.view().setItemDelegate(QStyledItemDelegate(result.view()))
    popup = result.view().window()
    popup.setWindowFlags(Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
    popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    if editable:
        result.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        result.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        result.open_anywhere()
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
    content_changed = Signal()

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
        self.known = self.toPlainText()
        self.textChanged.connect(self.compare)

    def compare(self):
        text = self.toPlainText()
        if text != self.known:
            self.known = text
            self.content_changed.emit()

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
