from html import escape

from PySide6.QtCore import (QEvent, QItemSelection, QItemSelectionModel, QPointF, QRect, QRectF, QSize, QVariantAnimation, Qt,
                            Signal)
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QLabel, QStyle, QStyleOptionViewItem, QTableWidget, QVBoxLayout, QWidget

from app.language import tr
from app.ui.components.delegates import SelectionDelegate
from app.ui.components.preview import framed, show_image, thumbnail
from app.ui.components.placement import offer_tip, show_tip
from app.ui.components.theme import colors, icon_pixmap, scaled
from app.ui.components.widgets import table_cell

CELL, NOTE = Qt.ItemDataRole.UserRole + 20, Qt.ItemDataRole.UserRole + 21
STOP_ZONE, END_REACH, DIMMED, VEILED, FADE = 24, 10, .38, .14, 170
STYLES = {"error": "color:{error}", "strong": "font-weight:600", "link": "color:{focus};text-decoration:underline", "text": ""}


class Cell:
    __slots__ = ("text", "glyph", "color", "strong", "sub", "badge", "right", "swatch", "picture", "beside", "tone", "dim")

    def __init__(self, text, glyph=None, color="text", strong=False, sub="", badge="", right=False, swatch="", picture="", beside=False, tone="", dim=False):
        self.text, self.glyph, self.color, self.strong = str(text), glyph, color, strong
        self.sub, self.badge, self.right = sub, badge, right
        self.swatch, self.picture, self.beside = swatch, picture, beside
        self.tone, self.dim = tone, dim

    def data(self):
        return tuple(getattr(self, name) for name in self.__slots__)


def note_html(note):
    palette, parts = colors(), []
    for text, style in note:
        body, rule = escape(text).replace("\n", "<br>"), STYLES[style].format(**palette)
        parts.append(f'<a href="open" style="{rule}">{body}</a>' if style == "link" else f'<span style="{rule}">{body}</span>')
    return "".join(parts)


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
        painter.save()
        painter.setClipRect(option.rect)
        if data:
            cell = Cell(*data)
            painter.setOpacity(DIMMED if cell.dim else 1)
            (self.paint_badge if cell.badge else self.paint_cell)(painter, option.rect.adjusted(scaled(8 if index.column() else view.gutter), 0, -scaled(6), 0), blank.font, cell, palette)
            painter.setOpacity(1)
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


def badge_width(labels):
    return lambda table: max(map(table.fontMetrics().horizontalAdvance, labels)) + scaled(14 + 7 + 18 + 8 + 6 + 4)


class StepTable(QTableWidget):
    moved = Signal(int, int)
    shifted = Signal(int)
    removal = Signal()
    opened = Signal(int)
    copied = Signal()
    cut = Signal()
    pasted = Signal()
    mark_toggled = Signal(str, int)
    filled = Signal()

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
        self.fading, self.fade = {}, QVariantAnimation(self, duration=FADE, startValue=0.0, endValue=1.0)
        self.fade.valueChanged.connect(lambda *_: self.viewport().update())
        self.verticalScrollBar().valueChanged.connect(lambda *_: self.hover_stop(None))
        self.fit()

    @property
    def base_height(self):
        return self.fontMetrics().height() * self.lines + (scaled(20) if self.lines == 1 else scaled(24))

    def note(self, row):
        item = self.item(row, 0) if 0 <= row < self.rowCount() else None
        return item.data(NOTE) if item else None

    def noted_row(self):
        chosen = self.rows()
        return next((row for row in (*chosen, *range(self.rowCount())) if self.note(row)), -1)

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
        return found[1] if cell_picture(found[1], area.adjusted(scaled(8), 0, -scaled(6), 0))[1].contains(point) else ""

    def set_stops(self, steps, waiting=None):
        self.ends = {index + 1 for index, step in enumerate(steps[:-1]) if step.get("finish")}
        self.stops = {index for index, step in enumerate(steps) if step.get("breakpoint")} - self.ends
        self.waiting = waiting
        self.viewport().update()

    def marks(self, key):
        return self.ends if key == "finish" else self.stops

    def markable(self, row, key):
        return row in self.marks(key) or 0 < row < self.rowCount() and row < self.end

    def end_spot(self):
        return self.columnViewportPosition(0) + self.columnWidth(0) - scaled(10)

    def mark_at(self, point):
        if self.locked or self.rowAt(point.y()) < 0:
            return None
        row = self.target_row(point.y())
        if point.x() < scaled(STOP_ZONE):
            key = "breakpoint"
            if row not in self.stops:
                row = min(max(1, row), self.rowCount() - 1)
        elif abs(point.x() - self.end_spot()) <= scaled(END_REACH) and row < self.rowCount() and abs(point.y() - stop_top(self, row)) <= scaled(END_REACH):
            key = "finish"
        else:
            return None
        return (row, key) if self.markable(row, key) else None

    @property
    def end(self):
        return min(self.ends, default=self.rowCount())

    def label_opacity(self, row):
        goal = VEILED if self.pointed in (row - 1, row) else 1
        share = self.fade.currentValue() if self.fade.state() == QVariantAnimation.State.Running else 1
        return goal * share + self.fading.get(row, goal) * (1 - share)

    def point_at(self, row):
        if row == self.pointed:
            return
        labelled = {*self.ends, *(() if self.waiting is None else (self.waiting,))}
        self.fading = {item: self.label_opacity(item) for item in labelled}
        self.pointed = row
        if any(self.fading[item] != (VEILED if row in (item - 1, item) else 1) for item in labelled):
            self.fade.stop()
            self.fade.start()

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
            mark, item = self.mark_at(event.pos()), self.itemAt(event.pos())
            if mark is None:
                offer_tip(self.viewport(), event.globalPos(), item.toolTip() if item else "")
            else:
                row, key = mark
                texts = ((tr("Bitişi kaldır"), tr("Testi {}. adımdan sonra bitir", row)) if key == "finish" else
                         (tr("Durağı kaldır"), tr("Durak koy: test {}. adımdan sonra bekler", row)))
                show_tip(self.viewport(), event.globalPos(), texts[row not in self.marks(key)])
            return True
        return super().viewportEvent(event)

    def mousePressEvent(self, event):
        mark = self.mark_at(event.position().toPoint()) if event.button() == Qt.MouseButton.LeftButton else None
        self.pressed_stop = mark is not None
        if self.pressed_stop:
            self.mark_toggled.emit(mark[1], mark[0])
        else:
            super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.mark_at(event.position().toPoint()) is not None:
            self.mousePressEvent(event)
        else:
            super().mouseDoubleClickEvent(event)

    def paint_mark(self, painter, row, key, *, faint=False):
        palette, ending = colors(), key == "finish"
        tone, back = ("end", "end_bg") if ending else ("error", "error_bg")
        color, y, radius = QColor(palette[tone]), stop_top(self, row), scaled(6)
        x, idle, pointed = self.end_spot() if ending else scaled(12), row > self.end, (row, key) == self.stop_hover
        if idle:
            color.setAlpha(110)
        if not faint or pointed:
            line = QColor(color)
            line.setAlpha(90 if faint or idle else 235)
            painter.setPen(QPen(line, 1.6))
            painter.drawLine(QPointF(x + radius, y), QPointF(self.viewport().width(), y))
        if faint:
            color.setAlpha(150 if pointed else 70)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        if ending:
            painter.drawRoundedRect(QRectF(x - radius, y - radius, 2 * radius, 2 * radius), 2, 2)
        else:
            painter.drawEllipse(QPointF(x, y), radius, radius)
        if pointed:
            painter.setPen(QPen(QColor("#FFFFFF"), 1.6))
            painter.drawLine(QPointF(x - 3, y), QPointF(x + 3, y))
            if faint:
                painter.drawLine(QPointF(x, y - 3), QPointF(x, y + 3))
        if ending and not idle and not faint or row == self.waiting:
            text = tr("Test burada biter") if ending else tr("Burada bekliyor")
            painter.setOpacity(self.label_opacity(row))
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
        self.hover_stop(None if event.buttons() else self.mark_at(point))
        over = self.stop_hover is not None or not event.buttons() and bool(self.picture_at(point))
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if self.pressed_stop:
            self.pressed_stop = False
            return
        super().mouseReleaseEvent(event)
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = event.position().toPoint()
        if path := self.picture_at(point):
            show_image(self, path, tr("Görsel önizleme"))

    def fit(self):
        header = self.horizontalHeader()
        for column, width in enumerate(self.widths):
            if width:
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
                self.setColumnWidth(column, width(self) if callable(width) else scaled(width))
            else:
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        self.fit_rows()

    def fit_rows(self):
        for row in range(self.rowCount()):
            self.setRowHeight(row, self.base_height)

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
                if cell.badge:
                    item.setToolTip("\n".join((cell.text, *(("".join(part for part, style in note if style != "link").strip(),) if note else ()))))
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
        self.filled.emit()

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
            shown = sorted((row, key) for key in ("breakpoint", "finish") for row in self.marks(key) if row < self.rowCount())
            for row, key in shown:
                self.paint_mark(painter, row, key)
            if self.stop_hover is not None:
                for key in ("breakpoint", "finish"):
                    if (self.stop_hover[0], key) not in shown and self.markable(self.stop_hover[0], key):
                        self.paint_mark(painter, self.stop_hover[0], key, faint=True)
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


class NoteBar(QLabel):
    def __init__(self, table):
        super().__init__()
        self.table = table
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setContentsMargins(14, 9, 14, 10)
        self.setAccessibleName(tr("Adımın hata açıklaması"))
        self.linkActivated.connect(self.follow)
        table.filled.connect(self.refresh)
        table.itemSelectionChanged.connect(self.refresh)
        self.hide()

    def refresh(self):
        self.row = self.table.noted_row()
        note = self.table.note(self.row)
        name = self.table.item(self.row, 0).text() if note else ""
        head = f'<a href="row" style="{STYLES["link"].format(**colors())}">{escape(tr("{}. adım", name))}</a>&nbsp;&nbsp; ' if name else ""
        self.setText(head + note_html(note) if note else "")
        self.setVisible(bool(note))

    def follow(self, link):
        if link == "open":
            self.table.opened.emit(self.row)
        else:
            self.table.selectRow(self.row)
            self.table.scrollToItem(self.table.item(self.row, 0))


def with_notes(table):
    holder = QWidget()
    column = QVBoxLayout(holder)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(0)
    column.addWidget(table, 1)
    column.addWidget(NoteBar(table))
    return holder
