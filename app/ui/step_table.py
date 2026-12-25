from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QStyle, QStyleOptionViewItem, QTableWidget

from .delegates import SelectionDelegate, paint_brackets
from .theme import colors, icon_pixmap, scaled
from .widgets import table_cell

GLYPH, COLOR, STRONG, NOTE = (Qt.ItemDataRole.UserRole + index for index in range(20, 24))


class StepDelegate(SelectionDelegate):
    def paint(self, painter, option, index):
        view, palette = option.widget, colors()
        cell = QStyleOptionViewItem(option)
        self.initStyleOption(cell, index)
        text, color = cell.text, palette[index.data(COLOR) or "text"]
        cell.text, cell.icon = "", QIcon()
        view.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, cell, painter, view)
        top = QRect(option.rect)
        note = index.siblingAtColumn(0).data(NOTE)
        if note:
            top.setHeight(view.base_height)
        inner = top.adjusted(scaled(8), 0, -scaled(6), 0)
        painter.save()
        painter.setClipRect(option.rect)
        glyph = index.data(GLYPH)
        if glyph:
            size = scaled(17)
            painter.drawPixmap(inner.left(), inner.center().y() - size // 2, icon_pixmap(glyph, color, size))
            inner.setLeft(inner.left() + size + scaled(9))
        font = QFont(cell.font)
        font.setWeight(QFont.Weight.Medium if index.data(STRONG) else QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(color))
        text = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, inner.width())
        painter.drawText(inner, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        if note and index.column():
            left = view.columnViewportPosition(1) + scaled(8)
            area = QRect(left, top.bottom() - scaled(6), view.viewport().width() - left - scaled(12), option.rect.height() - top.height())
            painter.setFont(cell.font)
            painter.setPen(QColor(palette["error"]))
            painter.drawText(area, Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, note)
        painter.restore()
        if option.state & QStyle.StateFlag.State_Selected:
            painter.save()
            painter.setClipping(False)
            header = view.horizontalHeader()
            order = [header.logicalIndex(position) for position in range(header.count())]
            order = [column for column in order if not header.isSectionHidden(column)]
            paint_brackets(painter, option.rect, QColor(palette["focus"]), index.column() == order[0], index.column() == order[-1])
            painter.restore()

    def sizeHint(self, option, index):
        return QSize(super().sizeHint(option, index).width(), option.widget.base_height)


class StepTable(QTableWidget):
    moved = Signal(int, int)
    shifted = Signal(int)
    removal = Signal()

    def __init__(self, headers, widths, *, show_header=False):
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
        self.horizontalHeader().setVisible(show_header)
        self.horizontalHeader().setHighlightSections(False)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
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
        return max(scaled(42), self.fontMetrics().height() + scaled(18))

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
        width = max(120, self.viewport().width() - self.columnWidth(0) - scaled(24))
        for row in range(self.rowCount()):
            note = self.item(row, 0).data(NOTE) if self.item(row, 0) else ""
            extra = 0
            if note:
                extra = self.fontMetrics().boundingRect(QRect(0, 0, width, 1000), Qt.TextFlag.TextWordWrap, note).height() + scaled(4)
            self.setRowHeight(row, self.base_height + extra)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_rows()

    def set_rows(self, rows, current=-1):
        self.blockSignals(True)
        self.setRowCount(len(rows))
        for row, (cells, note) in enumerate(rows):
            for column, (text, glyph, color, strong) in enumerate(cells):
                item = self.item(row, column)
                if item is None:
                    item = table_cell(text)
                    self.setItem(row, column, item)
                elif item.text() != str(text):
                    item.setText(str(text))
                    item.setToolTip(str(text))
                for role, value in ((GLYPH, glyph), (COLOR, color), (STRONG, strong), (NOTE, note if not column else None)):
                    if item.data(role) != value:
                        item.setData(role, value)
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
        else:
            super().keyPressEvent(event)
