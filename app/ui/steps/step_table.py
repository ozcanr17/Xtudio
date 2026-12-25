from html import escape

from PySide6.QtCore import QEvent, QItemSelection, QItemSelectionModel, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPen, QTextDocument
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QStyle, QStyleOptionViewItem, QTableWidget

from app.language import tr
from app.ui.components.delegates import SelectionDelegate
from app.ui.components.preview import framed, show_image, thumbnail
from app.ui.components.placement import show_tip
from app.ui.components.theme import colors, icon_pixmap, scaled
from app.ui.components.widgets import table_cell

CELL, NOTE = Qt.ItemDataRole.UserRole + 20, Qt.ItemDataRole.UserRole + 21
STOP_ZONE = 24
STYLES = {"error": "color:{error}", "strong": "font-weight:600", "link": "color:{focus};text-decoration:underline", "text": ""}


class Cell:
    __slots__ = ("text", "glyph", "color", "strong", "sub", "badge", "right", "swatch", "picture", "beside", "tone")

    def __init__(self, text, glyph=None, color="text", strong=False, sub="", badge="", right=False, swatch="", picture="", beside=False, tone=""):
        self.text, self.glyph, self.color, self.strong = str(text), glyph, color, strong
        self.sub, self.badge, self.right = sub, badge, right
        self.swatch, self.picture, self.beside = swatch, picture, beside
        self.tone = tone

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


def cell_picture(path, inner):
    height = inner.height() - 12
    image = thumbnail(path, max(1, min(inner.width(), height * 3)), max(1, height))
    size = image.deviceIndependentSize().toSize()
    return image, QRect(inner.left(), inner.center().y() - size.height() // 2, size.width(), size.height())


def stop_top(view, row):
    return max(scaled(8), view.rowViewportPosition(row))


class StepDelegate(SelectionDelegate):
    def paint(self, painter, option, index):
        view, palette = option.widget, colors()
        blank = QStyleOptionViewItem(option)
        self.initStyleOption(blank, index)
        blank.text, blank.icon = "", QIcon()
        self.paint_row(painter, option, index)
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
            (self.paint_badge if cell.badge else self.paint_cell)(painter, top.adjusted(scaled(8 if index.column() else view.gutter), 0, -scaled(6), 0), blank.font, cell, palette)
        if note and not view.isColumnHidden(index.column()):
            area = view.note_rect(index.row())
            painter.translate(area.topLeft())
            note_document(view, note, area.width()).drawContents(painter)
        painter.restore()

    @staticmethod
    def paint_cell(painter, inner, font, cell, palette):
        painter.setFont(font)
        if cell.swatch:
            width, height = scaled(34), scaled(18)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QColor(palette["line"]))
            painter.setBrush(QColor(cell.swatch))
            painter.drawRoundedRect(QRectF(inner.left() + .5, inner.center().y() - height / 2 + .5, width, height), 4, 4)
            return
        if cell.picture:
            image, box = cell_picture(cell.picture, inner)
            if not image.isNull():
                painter.drawPixmap(box.topLeft(), framed(image))
                if not cell.beside:
                    return
                inner.setLeft(box.right() + scaled(10))
        if cell.glyph:
            size = scaled(17)
            painter.drawPixmap(inner.left(), inner.center().y() - size // 2, icon_pixmap(cell.glyph, palette[cell.tone or cell.color], size))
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
        width = painter.fontMetrics().horizontalAdvance(cell.text) + size + gap + scaled(18)
        text = cell.text if width <= inner.width() else ""
        if not text:
            width = size + scaled(18)
        box = QRect(inner.right() - width + 1, inner.center().y() - height // 2, width, height)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(palette[cell.badge]))
        painter.drawRoundedRect(box, scaled(4), scaled(4))
        painter.drawPixmap(box.left() + scaled(9), box.center().y() - size // 2 + 1, icon_pixmap(cell.glyph, palette[cell.color], size))
        painter.setPen(QColor(palette[cell.color]))
        painter.drawText(box.adjusted(scaled(9) + size + gap, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)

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
    stop_toggled = Signal(int)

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
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionsClickable(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setFixedHeight(scaled(29))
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
        self.locked, self.gutter = False, 26
        self.source = self.drop_line = None
        self.pointed = -1
        self.stops, self.ends, self.stop_hover, self.waiting, self.pressed_stop = set(), set(), None, None, False
        self.verticalScrollBar().valueChanged.connect(lambda *_: self.hover_stop(None))
        self.fit()

    @property
    def base_height(self):
        return self.fontMetrics().height() * self.lines + (scaled(20) if self.lines == 1 else scaled(24))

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
        return found[1] if cell_picture(found[1], area.adjusted(scaled(8), 0, -scaled(6), 0))[1].contains(point) else ""

    def set_stops(self, steps, waiting=None):
        self.ends = {index + 1 for index, step in enumerate(steps[:-1]) if step.get("finish")}
        self.stops = {index for index, step in enumerate(steps) if step.get("breakpoint")} - self.ends
        self.waiting = waiting
        self.viewport().update()

    def stop_at(self, point):
        if self.locked or point.x() >= scaled(STOP_ZONE) or self.rowAt(point.y()) < 0:
            return None
        row = self.target_row(point.y())
        if row in self.stops | self.ends:
            return row
        row = min(max(1, row), self.rowCount() - 1)
        return row if row and row < self.end else None

    @property
    def end(self):
        return min(self.ends, default=self.rowCount())

    def point_at(self, row):
        if row != self.pointed:
            self.pointed = row
            if self.ends or self.waiting is not None:
                self.viewport().update()

    def hover_stop(self, row):
        if row != self.stop_hover:
            self.stop_hover = row
            self.viewport().update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.point_at(-1)
        self.hover_stop(None)

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.ToolTip:
            row, item = self.stop_at(event.pos()), self.itemAt(event.pos())
            text = item.toolTip() if item else ""
            if row is not None:
                text = tr("Test buraya ulaşmadan bitiyor. Kaldırmak için tıkla.") if row > self.end else tr("Bitişi kaldır") if row in self.ends else tr("Durağı kaldır") if row in self.stops else tr(
                    "Durak koy: test {}. adımdan önce bekler. Tamamen bitirmek için {}. adıma sağ tıkla.", row + 1, row)
            show_tip(self.viewport(), event.globalPos(), text)
            return True
        return super().viewportEvent(event)

    def mousePressEvent(self, event):
        row = self.stop_at(event.position().toPoint()) if event.button() == Qt.MouseButton.LeftButton else None
        self.pressed_stop = row is not None
        if self.pressed_stop:
            self.stop_toggled.emit(row)
        else:
            super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.stop_at(event.position().toPoint()) is not None:
            self.mousePressEvent(event)
        else:
            super().mouseDoubleClickEvent(event)

    def paint_stop(self, painter, row, *, faint=False):
        palette = colors()
        ending = row in self.ends
        tone, back = ("end", "end_bg") if ending else ("error", "error_bg")
        color, y, radius = QColor(palette[tone]), stop_top(self, row), scaled(6)
        idle = row > self.end
        if idle:
            color.setAlpha(110)
        line = QColor(color)
        line.setAlpha(90 if faint or idle else 235)
        painter.setPen(QPen(line, 1.6))
        painter.drawLine(QPointF(scaled(12) + radius, y), QPointF(self.viewport().width(), y))
        if faint:
            color.setAlpha(130)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        if ending:
            painter.drawRoundedRect(QRectF(scaled(12) - radius, y - radius, 2 * radius, 2 * radius), 2, 2)
        else:
            painter.drawEllipse(QPointF(scaled(12), y), radius, radius)
        if row == self.stop_hover:
            painter.setPen(QPen(QColor("#FFFFFF"), 1.6))
            painter.drawLine(QPointF(scaled(12) - 3, y), QPointF(scaled(12) + 3, y))
            if faint:
                painter.drawLine(QPointF(scaled(12), y - 3), QPointF(scaled(12), y + 3))
        if ending and not idle or row == self.waiting:
            text = tr("Test burada biter") if ending else tr("Burada bekliyor")
            painter.setOpacity(.16 if self.pointed in (row - 1, row) else 1)
            box = QRectF(0, 0, painter.fontMetrics().horizontalAdvance(text) + scaled(16), painter.fontMetrics().height() + scaled(4))
            box.moveCenter(QPointF(self.viewport().width() / 2, max(y, box.height() / 2)))
            painter.setPen(QPen(QColor(palette[tone]), 1))
            painter.setBrush(QColor(palette[back]))
            painter.drawRoundedRect(box, scaled(4), scaled(4))
            painter.setPen(QColor(palette[tone]))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
            painter.setOpacity(1)

    def show_picture(self, row=None):
        if found := self.picture_of(self.currentRow() if row is None else row):
            show_image(self, found[1], tr("Görsel önizleme"))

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
        self.point_at(self.rowAt(point.y()))
        self.hover_stop(None if event.buttons() else self.stop_at(point))
        over = self.stop_hover is not None or not event.buttons() and (self.link_at(point) >= 0 or bool(self.picture_at(point)))
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if self.pressed_stop:
            self.pressed_stop = False
            return
        super().mouseReleaseEvent(event)
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = event.position().toPoint()
        row = self.link_at(point)
        if row >= 0:
            self.opened.emit(row)
        elif path := self.picture_at(point):
            show_image(self, path, tr("Görsel önizleme"))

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
        if self.stops or self.ends or self.stop_hover is not None:
            painter = QPainter(self.viewport())
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            for row in sorted(row for row in self.stops | self.ends if row < self.rowCount()):
                self.paint_stop(painter, row)
            if self.stop_hover is not None and self.stop_hover not in self.stops | self.ends:
                self.paint_stop(painter, self.stop_hover, faint=True)
            painter.end()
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
