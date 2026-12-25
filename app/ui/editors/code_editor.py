import re

from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QHeaderView, QLabel, QPlainTextEdit, QTextEdit, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from app.code_completion import STAGES, Completion
from automation.script import parse
from app.language import tr
from app.ui.components.delegates import RowTree
from app.ui.objects.object_panel import line
from app.ui.components.theme import colors, scaled
from app.ui.components.widgets import CodeEdit, button, muted

NEXT = (tr("Nesneyi seç"), tr("İşlemi seç"), tr("Parametreyi ekle"))
SYNCED = tr("Kod ve adım listesi aynı testi gösterir. Birinde yaptığın değişiklik diğerine yansır.")
DELAY = 250


class CompletionPopup(QFrame):
    accepted = Signal(object)
    stage_requested = Signal(int)

    def __init__(self, parent):
        super().__init__(parent)
        self.setProperty("popup", True)
        self.setObjectName("completionPopup")
        self.setAccessibleName(tr("Kod önerileri"))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.items = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(10, 7, 12, 7)
        top.setSpacing(4)
        self.group = QButtonGroup(self)
        for index, label in enumerate(STAGES):
            control = button(label, lambda _=False, stage=index: self.stage_requested.emit(stage), quiet=True)
            control.setCheckable(True)
            control.setProperty("stage", True)
            control.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.group.addButton(control, index)
            top.addWidget(control)
        top.addStretch()
        top.addWidget(muted(tr("↑ ↓ gez, Enter seç, Esc kapat")))
        layout.addLayout(top)
        layout.addWidget(line())
        body = QHBoxLayout()
        body.setSpacing(0)
        self.list = RowTree()
        self.list.setAccessibleName(tr("Öneriler"))
        self.list.setHeaderHidden(True)
        self.list.setColumnCount(2)
        self.list.setRootIsDecorated(False)
        self.list.setIndentation(0)
        self.list.setUniformRowHeights(True)
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list.setProperty("flat", True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.header().setStretchLastSection(False)
        self.list.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.list.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.list.currentItemChanged.connect(self.describe)
        self.list.itemClicked.connect(lambda *_: self.accept())
        body.addWidget(self.list, 5)
        self.info = QWidget()
        info = QVBoxLayout(self.info)
        info.setContentsMargins(16, 14, 16, 14)
        info.setSpacing(6)
        self.title, self.detail, self.example = QLabel(), muted(""), QLabel()
        self.title.setProperty("strong", True)
        self.example.setProperty("mono", True)
        for label in (self.title, self.detail, self.example):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            info.addWidget(label)
        info.addStretch()
        body.addWidget(self.info, 4)
        layout.addLayout(body, 1)
        self.hide()

    def show_items(self, completion):
        self.items = completion.items
        self.example.setFont(self.parentWidget().font())
        self.group.button(completion.stage).setChecked(True)
        self.list.clear()
        palette, font = colors(), self.parentWidget().font()
        rows = []
        for item in self.items:
            row = QTreeWidgetItem([item.text, item.kind])
            row.setFont(0, font)
            row.setForeground(1, QColor(palette["muted"]))
            row.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            rows.append(row)
        self.list.addTopLevelItems(rows)
        self.list.setCurrentItem(rows[0])

    def current(self):
        row = self.list.indexOfTopLevelItem(self.list.currentItem())
        return self.items[row] if 0 <= row < len(self.items) else None

    def describe(self, *_):
        item = self.current()
        if item:
            self.title.setText(item.title)
            self.detail.setText(item.detail)
            self.example.setText(re.sub(r"([.(,_])", "\\1\u200b", item.example))

    def step(self, offset):
        row = self.list.indexOfTopLevelItem(self.list.currentItem()) + offset
        self.list.setCurrentItem(self.list.topLevelItem(max(0, min(len(self.items) - 1, row))))

    def accept(self):
        if item := self.current():
            self.accepted.emit(item)


class Gutter(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def paintEvent(self, event):
        self.editor.paint_gutter(event)


class ScriptEdit(CodeEdit):
    completion_changed = Signal()

    def __init__(self, text="", completer=None):
        self.gutter = None
        super().__init__(text)
        self.completer_source = completer
        self.found = Completion(0)
        self.issues = []
        self.gutter = Gutter(self)
        self.popup = CompletionPopup(self)
        self.popup.accepted.connect(self.insert_suggestion)
        self.popup.stage_requested.connect(self.go_to_stage)
        self.setProperty("flat", True)
        self.setAccessibleName(tr("Kod düzenleyici"))
        self.blockCountChanged.connect(self.fit_gutter)
        self.updateRequest.connect(self.scroll_gutter)
        self.cursorPositionChanged.connect(self.cursor_moved)
        self.fit_gutter()
        self.decorate()

    def set_source(self, text):
        self.popup.hide()
        if text != self.toPlainText():
            position = self.textCursor().blockNumber()
            self.setPlainText(text)
            self.go_to_line(position + 1)

    def go_to_line(self, number):
        block = self.document().findBlockByNumber(max(0, min(number - 1, self.blockCount() - 1)))
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        self.setTextCursor(cursor)

    def fit_gutter(self, *_):
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def gutter_width(self):
        return self.fontMetrics().horizontalAdvance("9") * max(3, len(str(self.blockCount()))) + scaled(26)

    def scroll_gutter(self, area, offset):
        if offset:
            self.gutter.scroll(0, offset)
            self.place_popup()
        else:
            self.gutter.update(0, area.y(), self.gutter.width(), area.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.gutter:
            area = self.contentsRect()
            self.gutter.setGeometry(QRect(area.left(), area.top(), self.gutter_width(), area.height()))
            self.place_popup()

    def paint_gutter(self, event):
        palette, painter = colors(), QPainter(self.gutter)
        painter.fillRect(event.rect(), QColor(palette["input"]))
        painter.setFont(self.font())
        block, wrong = self.firstVisibleBlock(), {issue.line for issue in self.issues}
        current = self.textCursor().blockNumber()
        while block.isValid():
            area = self.blockBoundingGeometry(block).translated(self.contentOffset())
            if area.top() > event.rect().bottom():
                break
            number = block.blockNumber()
            if number == current:
                painter.fillRect(QRect(0, round(area.top()), self.gutter.width(), round(area.height())), QColor(palette["selection"]))
            painter.setPen(QColor(palette["error" if number + 1 in wrong else "text" if number == current else "muted"]))
            painter.drawText(QRect(0, round(area.top()), self.gutter.width() - scaled(16), round(area.height())),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, ("! " if number + 1 in wrong else "") + str(number + 1))
            block = block.next()
        painter.end()

    def show_issues(self, issues):
        self.issues = issues
        self.decorate()

    def decorate(self):
        palette, shown = colors(), []
        row = QTextEdit.ExtraSelection()
        row.format.setBackground(QColor(palette["selection"]))
        row.format.setProperty(QTextCharFormat.Property.FullWidthSelection, True)
        row.cursor = self.textCursor()
        row.cursor.clearSelection()
        shown.append(row)
        for issue in self.issues:
            block = self.document().findBlockByNumber(issue.line - 1)
            if block.isValid():
                mark = QTextEdit.ExtraSelection()
                mark.format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)
                mark.format.setUnderlineColor(QColor(palette["error"]))
                mark.cursor = QTextCursor(block)
                mark.cursor.movePosition(QTextCursor.MoveOperation.NextWord)
                mark.cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
                shown.append(mark)
        self.setExtraSelections(shown)
        self.gutter.update()

    def apply_colors(self):
        self.highlighter.apply_colors()
        self.close_popup()
        self.decorate()

    def cursor_moved(self):
        self.decorate()
        if self.popup.isVisible() and not self.line_text().strip():
            self.close_popup()
        self.completion_changed.emit()

    def line_text(self):
        cursor = self.textCursor()
        return cursor.block().text()[:cursor.positionInBlock()]

    def suggest(self, *, explicit=False):
        if self.isReadOnly() or self.completer_source is None:
            return
        text = self.line_text()
        self.found = self.completer_source.complete(text)
        if not self.found.items or not explicit and not text.strip():
            self.close_popup()
            return
        self.popup.show_items(self.found)
        self.popup.show()
        self.place_popup()
        self.popup.raise_()
        self.completion_changed.emit()

    def close_popup(self):
        if self.popup.isVisible():
            self.popup.hide()
            self.completion_changed.emit()

    def place_popup(self):
        if not self.popup.isVisible():
            return
        view, box = self.viewport().geometry(), self.cursorRect().translated(self.viewport().geometry().topLeft())
        width = min(scaled(720), view.width() - scaled(24))
        self.popup.info.setVisible(width >= scaled(480))
        below, above = view.bottom() - box.bottom() - scaled(14), box.top() - view.top() - scaled(14)
        height = min(scaled(300), max(below, above, scaled(120)))
        top = box.bottom() + scaled(6) if below >= height or below >= above else box.top() - scaled(6) - height
        left = min(view.left() + self.fontMetrics().horizontalAdvance("    ") + scaled(4), view.right() - width - scaled(8))
        self.popup.setGeometry(max(0, left), max(view.top(), top), width, height)

    def insert_suggestion(self, item):
        cursor = self.textCursor()
        count = len(self.line_text()) - self.found.start
        cursor.beginEditBlock()
        if item.insert == ")":
            text = self.line_text()
            count = len(text) - len(re.sub(r"(?<!\()[,\s]+$", "", text))
        cursor.movePosition(QTextCursor.MoveOperation.PreviousCharacter, QTextCursor.MoveMode.KeepAnchor, count)
        cursor.insertText(item.insert)
        cursor.endEditBlock()
        if item.back:
            cursor.movePosition(QTextCursor.MoveOperation.PreviousCharacter, QTextCursor.MoveMode.MoveAnchor, item.back)
        self.setTextCursor(cursor)
        self.setFocus()
        self.suggest()

    def go_to_stage(self, stage):
        if stage == self.found.stage:
            return
        text = self.line_text()
        body = text[len(text) - len(text.lstrip()):]
        path = body.split("(")[0]
        if stage < 2 and "(" in body:
            path = path.rpartition(".")[0]
            wanted = path + "." if stage == 1 else path.rpartition(".")[0] + ("." if "." in path else "")
        elif stage == 0:
            path = path.rpartition(".")[0]
            wanted = path.rpartition(".")[0] + ("." if "." in path else "")
        elif self.popup.current():
            self.popup.accept()
            return
        else:
            return
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.PreviousCharacter, QTextCursor.MoveMode.KeepAnchor, len(body))
        cursor.insertText(wanted)
        self.setTextCursor(cursor)
        self.suggest(explicit=True)

    def keyPressEvent(self, event):
        key = event.key()
        control = event.modifiers() & Qt.KeyboardModifier.ControlModifier
        if self.popup.isVisible():
            if key in {Qt.Key.Key_Up, Qt.Key.Key_Down}:
                self.popup.step(1 if key == Qt.Key.Key_Down else -1)
                return
            if key in {Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Tab}:
                self.popup.accept()
                return
            if key == Qt.Key.Key_Escape:
                self.close_popup()
                return
        if key == Qt.Key.Key_Space and control:
            self.suggest(explicit=True)
            return
        if self.isReadOnly():
            QPlainTextEdit.keyPressEvent(self, event)
            return
        if key in {Qt.Key.Key_Enter, Qt.Key.Key_Return}:
            text = self.line_text()
            indent = re.match(r"[ \t]*", text).group() + ("    " if text.rstrip().endswith(":") else "")
            self.textCursor().insertText("\n" + indent)
            self.ensureCursorVisible()
            return
        if key == Qt.Key.Key_Tab:
            self.textCursor().insertText("    ")
            return
        QPlainTextEdit.keyPressEvent(self, event)
        if event.text().isprintable() and event.text() and not control or key == Qt.Key.Key_Backspace and self.popup.isVisible():
            self.suggest()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if event.reason() in {Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason}:
            self.close_popup()


class CodeView(QWidget):
    synced = Signal(object)
    convert_requested = Signal()
    discard_requested = Signal()
    line_changed = Signal()

    def __init__(self):
        super().__init__()
        self.names, self.statements, self.issues = None, [], []
        self.pending = False
        self.loading = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 0, 1, 1)
        layout.setSpacing(0)
        self.editor = ScriptEdit()
        self.editor.textChanged.connect(self.typed)
        self.editor.completion_changed.connect(self.line_changed)
        layout.addWidget(self.editor, 1)
        layout.addWidget(line())
        bar = QHBoxLayout()
        bar.setContentsMargins(16, 9, 12, 9)
        bar.setSpacing(8)
        self.note = QLabel(SYNCED)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        self.note.setProperty("muted", True)
        bar.addWidget(self.note, 1)
        self.discard_btn = button(tr("Koddaki değişikliği bırak"), self.discard_requested.emit, quiet=True)
        self.convert_btn = button(tr("Python testine dönüştür"), self.convert_requested.emit)
        for control in (self.discard_btn, self.convert_btn):
            control.hide()
            bar.addWidget(control)
        layout.addLayout(bar)
        self.settled = self.editor.toPlainText()
        self.timer = QTimer(self, singleShot=True, interval=DELAY)
        self.timer.timeout.connect(self.settle)

    @property
    def line(self):
        return self.editor.textCursor().blockNumber() + 1

    def set_names(self, names, completer):
        self.names, self.editor.completer_source = names, completer

    def load(self, source):
        self.timer.stop()
        self.loading = True
        self.editor.set_source(source)
        self.settled = self.editor.toPlainText()
        self.loading = self.pending = False
        self.statements, _ = parse(source, self.names)
        self.show_issues([])

    def typed(self):
        if self.loading:
            return
        self.pending = self.editor.toPlainText() != self.settled
        if self.pending:
            self.timer.start()
        else:
            self.timer.stop()

    def settle(self):
        self.timer.start() if self.editor.popup.isVisible() else self.flush()

    def flush(self):
        self.timer.stop()
        if not self.pending:
            return
        self.pending = False
        self.settled = self.editor.toPlainText()
        statements, issues = parse(self.editor.toPlainText(), self.names)
        if not issues:
            self.statements = statements
            self.show_issues([])
            self.synced.emit(statements)
        else:
            self.show_issues(issues)
            self.synced.emit(None)

    def show_issues(self, issues):
        self.issues = issues
        first = issues[0] if issues else None
        text = tr("{}. satır: {}", first.line, first.message) + (tr(" ({} satır daha)", len(issues) - 1) if len(issues) > 1 else "") if first else SYNCED
        if first:
            text += tr(" Adım listesi son geçerli hâlinde duruyor.")
        self.note.setText(text)
        self.note.setStyleSheet(f"color: {colors()['error']};" if first else "")
        self.convert_btn.setVisible(any(issue.convertible for issue in issues))
        self.discard_btn.setVisible(bool(issues))
        self.editor.show_issues(issues)

    def step_line(self, row):
        return self.statements[row].line if row is not None and 0 <= row < len(self.statements) else 1

    def step_at_cursor(self):
        return next((index for index, statement in enumerate(self.statements) if statement.line == self.line), None)

    def apply_colors(self):
        self.editor.apply_colors()
        self.show_issues(self.issues)
