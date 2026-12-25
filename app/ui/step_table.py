from html import escape

from PySide6.QtCore import QItemSelection, QItemSelectionModel, QPointF, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QTextDocument
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QStyle, QStyleOptionViewItem, QTableWidget

from .delegates import SelectionDelegate, paint_brackets
from .preview import show_image, thumbnail
from .theme import colors, icon_pixmap, scaled
from .widgets import table_cell

CELL, NOTE = Qt.ItemDataRole.UserRole + 20, Qt.ItemDataRole.UserRole + 21
STYLES = {"error": "color:{error}", "strong": "font-weight:600", "link": "color:{focus};text-decoration:underline", "text": ""}


class Cell:
    __slots__ = ("text", "glyph", "color", "strong", "sub", "badge", "right", "swatch", "picture")

    def __init__(self, text, glyph=None, color="text", strong=False, sub="", badge="", right=False, swatch="", picture=""):
        self.text, self.glyph, self.color, self.strong = str(text), glyph, color, strong
        self.sub, self.badge, self.right = sub, badge, right
        self.swatch, self.picture = swatch, picture

    def data(self):
        return tuple(getattr(self, name) for name in self.__slots__)


def note_document(view, note, width):
    palette, parts = colors(), []
    for text, style in note:
        body = escape(text).replace("\n", "<br>")
        rule = STYLES[style].format(**palette)
        parts.append(f'<a href="open" style="{rule}">{body}</a>' if style == "link" else f'<span style="{rule}">{body}</span>')
    document = QTextDocument()
    document.setDocumentMargin(0)
    document.setDefaultFont(view.font())
    document.setTextWidth(width)
    document.setHtml(f'<div style="color:{palette["text"]}">{"".join(parts)}</div>')
    return document


def picture_rect(inner):
    height = inner.height() - 6
    return QRect(inner.left(), inner.top() + 3, min(inner.width(), height * 3 // 2), height)


class StepDelegate(SelectionDelegate):
    def paint(self, painter, option, index):
        view, palette = option.widget, colors()
        blank = QStyleOptionViewItem(option)
        self.initStyleOption(blank, index)
        blank.text, blank.icon = "", QIcon()
        view.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, blank, painter, view)
        data = index.data(CELL)
        note = index.siblingAtColumn(0).data(NOTE)
        top = QRect(option.rect)
        if note:
            top.setHeight(view.base_height)
        painter.save()
        painter.setClipRect(option.rect)
        if data:
            cell = Cell(*data)
            (self.paint_badge if cell.badge else self.paint_cell)(painter, top.adjusted(scaled(8), 0, -scaled(6), 0), blank.font, cell, palette)
        if note and not view.isColumnHidden(index.column()):
            area = view.note_rect(index.row())
            painter.translate(area.topLeft())
            note_document(view, note, area.width()).drawContents(painter)
        painter.restore()
        if option.state & QStyle.StateFlag.State_Selected:
            painter.save()
            painter.setClipping(False)
            header = view.horizontalHeader()
            order = [header.logicalIndex(position) for position in range(header.count())]
            order = [column for column in order if not header.isSectionHidden(column)]
            paint_brackets(painter, option.rect, QColor(palette["focus"]), index.column() == order[0], index.column() == order[-1])
            painter.restore()

    @staticmethod
    def paint_cell(painter, inner, font, cell, palette):
        painter.setFont(font)
        if cell.swatch:
            fill = QColor(cell.swatch)
            text, height = cell.swatch.upper(), painter.fontMetrics().height() + 3
            box = QRect(inner.left(), inner.center().y() - height // 2, min(inner.width(), painter.fontMetrics().horizontalAdvance(text) + 16), height)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QColor(palette["muted"]))
            painter.setBrush(fill)
            painter.drawRoundedRect(box, 6, 6)
            painter.setPen(QColor("#11141C" if fill.lightnessF() > .55 or fill.green() > 170 else "#FFFFFF"))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
            inner.setLeft(box.right() + 9)
        if cell.picture:
            box = picture_rect(inner)
            image = thumbnail(cell.picture, box.width(), box.height())
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QColor(palette["line"]))
            painter.setBrush(QColor(palette["input"]))
            painter.drawRoundedRect(box, 5, 5)
            if not image.isNull():
                size = image.deviceIndependentSize()
                painter.drawPixmap(QPointF(box.x() + (box.width() - size.width()) / 2, box.y() + (box.height() - size.height()) / 2), image)
            inner.setLeft(box.right() + 9)
        if cell.glyph:
            size = scaled(17)
            painter.drawPixmap(inner.left(), inner.center().y() - size // 2, icon_pixmap(cell.glyph, palette[cell.color], size))
            inner.setLeft(inner.left() + size + scaled(9))
        lines = [(cell.text, cell.color, cell.strong)] + ([(cell.sub, "muted", False)] if cell.sub else [])
        height = painter.fontMetrics().height() + 2
        y = inner.center().y() - height * len(lines) // 2 + 1
        for text, color, strong in lines:
            line = QFont(font)
            line.setWeight(QFont.Weight.DemiBold if strong else QFont.Weight.Normal)
            painter.setFont(line)
            painter.setPen(QColor(palette[color]))
            text = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, inner.width())
            side = Qt.AlignmentFlag.AlignRight if cell.right else Qt.AlignmentFlag.AlignLeft
            painter.drawText(QRect(inner.left(), y, inner.width(), height), Qt.AlignmentFlag.AlignVCenter | side, text)
            y += height

    @staticmethod
    def paint_badge(painter, inner, font, cell, palette):
        painter.setFont(font)
        size, gap = scaled(14), scaled(7)
        height = painter.fontMetrics().height() + scaled(5)
        width = min(inner.width(), painter.fontMetrics().horizontalAdvance(cell.text) + size + gap + scaled(18))
        box = QRect(inner.right() - width + 1, inner.center().y() - height // 2, width, height)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(palette[cell.badge]))
        painter.drawRoundedRect(box, scaled(4), scaled(4))
        painter.drawPixmap(box.left() + scaled(9), box.center().y() - size // 2 + 1, icon_pixmap(cell.glyph, palette[cell.color], size))
        painter.setPen(QColor(palette[cell.color]))
        painter.drawText(box.adjusted(scaled(9) + size + gap, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, cell.text)

    def sizeHint(self, option, index):
        return QSize(super().sizeHint(option, index).width(), option.widget.base_height)


class StepTable(QTableWidget):
    moved = Signal(int, int)
    shifted = Signal(int)
    removal = Signal()
    opened = Signal(int)
    copied = Signal()
    cut = Signal()
    pasted = Signal()

    def __init__(self, headers, widths, *, lines=1):
        super().__init__(0, len(headers))
        self.setHorizontalHeaderLabels(headers)
        self.setItemDelegate(StepDelegate(self))
        self.setSelectionBehavior(self.SelectionBehavior.SelectRows)
        self.setSelectionMode(self.SelectionMode.SingleSelection)
        self.setEditTriggers(self.EditTrigger.NoEditTriggers)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setProperty("steps", True)
        self.verticalHeader().hide()
        self.horizontalHeader().hide()
        self.lines = lines
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.widths = widths
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(self.DragDropMode.InternalMove)
        self.setDropIndicatorShown(False)
        self.setTabKeyNavigation(False)
        self.locked = False
        self.source = self.drop_line = None
        self.fit()

    @property
    def base_height(self):
        return self.fontMetrics().height() * self.lines + (16 if self.lines == 1 else 17)

    def note_rect(self, row):
        left = self.columnViewportPosition(1) + scaled(8)
        return QRect(left, self.rowViewportPosition(row) + self.base_height - scaled(6),
                     max(120, self.viewport().width() - left - scaled(12)), 10000)

    def link_at(self, point):
        row = self.rowAt(point.y())
        note = self.item(row, 0).data(NOTE) if row >= 0 else None
        if not note:
            return -1
        area = self.note_rect(row)
        document = note_document(self, note, area.width())
        found = document.documentLayout().anchorAt(QPointF(point - area.topLeft()))
        return row if found else -1

    def picture_of(self, row):
        for column in range(self.columnCount()):
            item = self.item(row, column)
            if item and item.data(CELL) and (path := Cell(*item.data(CELL)).picture):
                return column, path
        return None

    def picture_at(self, point):
        row = self.rowAt(point.y())
        found = self.picture_of(row) if row >= 0 else None
        if not found or found[0] != self.columnAt(point.x()):
            return ""
        area = self.visualRect(self.model().index(row, found[0]))
        area.setHeight(self.base_height)
        return found[1] if picture_rect(area.adjusted(scaled(8), 0, -scaled(6), 0)).contains(point) else ""

    def show_picture(self, row=None):
        if found := self.picture_of(self.currentRow() if row is None else row):
            show_image(self, found[1], "Görsel önizleme")

    def select_rows(self, first, last):
        chosen = QItemSelection(self.model().index(first, 0), self.model().index(last, self.columnCount() - 1))
        self.selectionModel().select(chosen, QItemSelectionModel.SelectionFlag.ClearAndSelect)

    def selectRow(self, row):
        if 0 <= row < self.rowCount():
            self.setCurrentCell(row, 0, QItemSelectionModel.SelectionFlag.NoUpdate)
            self.select_rows(row, row)

    def rows(self):
        return sorted({index.row() for index in self.selectedIndexes()})

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        point = event.position().toPoint()
        over = not event.buttons() and (self.link_at(point) >= 0 or bool(self.picture_at(point)))
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = event.position().toPoint()
        row = self.link_at(point)
        if row >= 0:
            self.opened.emit(row)
        elif path := self.picture_at(point):
            show_image(self, path, "Görsel önizleme")

    def fit(self):
        header = self.horizontalHeader()
        for column, width in enumerate(self.widths):
            if width:
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
                self.setColumnWidth(column, scaled(width))
            else:
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        self.fit_rows()

    def fit_rows(self):
        for row in range(self.rowCount()):
            note = self.item(row, 0).data(NOTE) if self.item(row, 0) else None
            extra = 0
            if note:
                extra = round(note_document(self, note, self.note_rect(row).width()).size().height()) + scaled(6)
            self.setRowHeight(row, self.base_height + extra)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_rows()

    def set_rows(self, rows, current=-1):
        self.blockSignals(True)
        self.setRowCount(len(rows))
        for row, (cells, note) in enumerate(rows):
            for column, cell in enumerate(cells):
                item, data = self.item(row, column), cell.data()
                if item is None:
                    item = table_cell(cell.text)
                    self.setItem(row, column, item)
                if item.data(CELL) != data:
                    item.setData(CELL, data)
                    item.setText(cell.text)
                    text = "\n".join(part for part in (cell.swatch, cell.text, cell.sub) if part)
                    item.setToolTip(text)
                    item.setData(Qt.ItemDataRole.AccessibleTextRole, text.replace("\n", ", "))
                if not column and item.data(NOTE) != note:
                    item.setData(NOTE, note)
        if 0 <= current < len(rows):
            if self.currentRow() != current or not self.selectedIndexes():
                self.selectRow(current)
            self.scrollToItem(self.item(current, 0))
        elif current < 0:
            self.clearSelection()
            self.setCurrentCell(-1, -1)
        self.blockSignals(False)
        self.fit_rows()
        self.viewport().update()

    def startDrag(self, actions):
        if not self.locked:
            self.source = self.currentRow()
            super().startDrag(Qt.DropAction.MoveAction)
            self.source = self.drop_line = None
            self.viewport().update()

    def target_row(self, y):
        row = self.rowAt(y)
        if row < 0:
            return self.rowCount()
        return row + (y > self.rowViewportPosition(row) + self.rowHeight(row) // 2)

    def dragMoveEvent(self, event):
        if event.source() is not self or self.source is None or self.locked:
            event.ignore()
            return
        self.drop_line = self.target_row(event.position().toPoint().y())
        self.viewport().update()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self.drop_line = None
        self.viewport().update()

    def dropEvent(self, event):
        if event.source() is not self or self.source is None or self.locked:
            event.ignore()
            return
        source, target = self.source, self.target_row(event.position().toPoint().y())
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()
        self.drop(source, target)

    def drop(self, source, target):
        target -= target > source
        if target != source:
            self.moved.emit(source, target)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.drop_line is None:
            return
        if self.drop_line < self.rowCount():
            y = self.rowViewportPosition(self.drop_line)
        else:
            y = self.rowViewportPosition(self.rowCount() - 1) + self.rowHeight(self.rowCount() - 1)
        painter = QPainter(self.viewport())
        painter.fillRect(QRect(0, y - 1, self.viewport().width(), max(2, scaled(3))), QColor(colors()["focus"]))
        painter.end()

    def keyPressEvent(self, event):
        alt = event.modifiers() == Qt.KeyboardModifier.AltModifier
        if alt and event.key() in {Qt.Key.Key_Up, Qt.Key.Key_Down}:
            self.shifted.emit(-1 if event.key() == Qt.Key.Key_Up else 1)
        elif event.key() == Qt.Key.Key_Delete:
            self.removal.emit()
        elif action := next((signal for sequence, signal in (
                (QKeySequence.StandardKey.Copy, self.copied), (QKeySequence.StandardKey.Cut, self.cut),
                (QKeySequence.StandardKey.Paste, self.pasted)) if event.matches(sequence)), None):
            action.emit()
        elif event.key() == Qt.Key.Key_Space and self.picture_of(self.currentRow()):
            self.show_picture()
        else:
            super().keyPressEvent(event)
