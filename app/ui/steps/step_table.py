import json
import math

from PySide6.QtCore import (QEvent, QItemSelection, QItemSelectionModel, QPoint, QPointF, QRect, QRectF, QSize, QTimer, QVariantAnimation, Qt,
                            Signal)
from PySide6.QtGui import QColor, QCursor, QDrag, QFont, QFontMetrics, QIcon, QKeySequence, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QStyle, QStyleOptionViewItem, QTableWidget

from app.language import tr
from app.ui.components.delegates import SelectionDelegate
from app.ui.components.picture_view import show_image
from app.ui.components.preview import framed, thumbnail
from app.ui.components.placement import offer_tip, show_tip
from app.ui.components.theme import STRONG, WEIGHT, colors, draw_icon, scaled
from app.ui.components.widgets import table_cell

CELL, NOTE = Qt.ItemDataRole.UserRole + 20, Qt.ItemDataRole.UserRole + 21
LEVEL, FOLD, NARROW, TYPE_LIMIT, CARD_SIDE, CARD_GAP, CARD_FOOT, CARD_ROUND = 22, 20, 56, 250, 8, 7, 5, 10
STOP_ZONE, DIMMED, VEILED, FADE = 24, .38, .14, 170
CARRIED, SEEN, GUIDE, STRIPE, BLUSH = .8, .8, 1.4, 3, 90
EDGE, FASTEST, TICK = 56, 18, 16
TONES = {"warning": "next", "empty": "next", "error": "error"}


FOLDS = {"open": "expand", "closed": "right"}


class Cell:
    __slots__ = ("text", "glyph", "color", "strong", "sub", "badge", "right", "swatch", "picture", "beside", "tone", "dim", "level", "guide", "fold", "marks", "aside", "lead", "wait")

    def __init__(self, text, glyph=None, color="text", strong=False, sub="", badge="", right=False, swatch="", picture="", beside=False, tone="", dim=False, level=0, guide="", fold="", marks=(), aside="", lead="", wait=""):
        self.text, self.glyph, self.color, self.strong = " ".join(str(text).splitlines()), glyph, color, strong
        self.sub, self.badge, self.right = sub, badge, right
        self.swatch, self.picture, self.beside = swatch, picture, beside
        self.tone, self.dim, self.level, self.guide, self.fold, self.marks = tone, dim, level, guide, fold, marks
        self.aside, self.lead, self.wait = aside, lead, wait

    def data(self):
        return tuple(getattr(self, name) for name in self.__slots__)


def strong_font(font):
    result = QFont(font)
    result.setWeight(STRONG)
    return result


def wait_font(font):
    result = QFont(font)
    result.setWeight(QFont.Weight.Medium)
    return result


def points_on(cell):
    return bool(cell.lead) and bool(cell.swatch or cell.picture or cell.text and not cell.text.startswith("→"))


def lead_width(font, cell):
    return QFontMetrics(strong_font(font)).horizontalAdvance(cell.lead) + scaled(28 if points_on(cell) else 10) if cell.lead else 0


def wait_width(font, cell):
    return QFontMetrics(wait_font(font)).horizontalAdvance(cell.wait) + scaled(12) if cell.wait else 0


def note_text(note):
    return "".join(text for text, style in note if style != "link").strip()


def cell_picture(path, inner):
    height = inner.height() - 12
    image = thumbnail(path, max(1, min(inner.width(), height * 3)), max(1, height))
    size = image.deviceIndependentSize().toSize()
    return image, QRect(inner.left(), inner.center().y() - size.height() // 2, size.width(), size.height())


def badge_box(metrics, inner, text):
    height, width = metrics.height() + scaled(5), metrics.horizontalAdvance(text) + scaled(14) + scaled(7) + scaled(18)
    if width > inner.width():
        text, width = "", scaled(14) + scaled(18)
    return QRect(inner.left(), inner.center().y() - height // 2, width, height), text


def stop_top(view, row):
    return max(scaled(8), view.rowViewportPosition(row))


def carried_shared(event):
    return getattr(event.source(), "shared_keys", list)()


class StepDelegate(SelectionDelegate):
    def paint(self, painter, option, index):
        view, palette = option.widget, colors()
        blank = QStyleOptionViewItem(option)
        self.initStyleOption(blank, index)
        blank.text, blank.icon = "", QIcon()
        card = QStyleOptionViewItem(option)
        card.rect = view.content_rect(index.row(), option.rect)
        self.paint_row(painter, card, index)
        tone = view.tone(index.row())
        if tone == "error":
            shade = QColor(palette["error_bg"])
            shade.setAlpha(BLUSH)
            painter.fillRect(option.rect.adjusted(0, 1, 0, -1), shade)
        if not view.soft:
            view.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, blank, painter, view)
        data, whole = index.data(CELL), option.rect
        option = QStyleOptionViewItem(option)
        option.rect = view.base_rect(view.content_rect(index.row(), whole))
        painter.save()
        painter.setClipRect(whole)
        for place, cells in enumerate(view.inner.get(index.row(), ()), 1):
            line = option.rect.translated(0, place * view.base_height)
            self.paint_cell(painter, line.adjusted(scaled(8 if index.column() else view.gutter), 0, -scaled(6), 0), blank.font, view.placed(cells[index.column()], index.column()), palette)
        if data:
            cell = view.placed(Cell(*data), index.column())
            if view.asks(index.row()) and cell.color == "faint" or tone == "next" and index.column() == view.tree_column:
                cell.color = "next"
            painter.setOpacity(DIMMED if cell.dim else 1)
            (self.paint_badge if cell.badge else self.paint_cell)(painter, option.rect.adjusted(scaled(8 if index.column() else view.gutter), 0, -scaled(6), 0), blank.font, cell, palette)
            painter.setOpacity(1)
        if tone and not index.column():
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(palette[tone]))
            painter.drawRoundedRect(QRectF(option.rect).adjusted(scaled(3), scaled(6), 0, -scaled(6)).intersected(QRectF(option.rect.left(), option.rect.top(), scaled(3) + STRIPE, option.rect.height())), 1.5, 1.5)
            size = scaled(15)
            place = option.rect.right() - size - scaled(3)
            if not data or option.rect.left() + scaled(view.gutter) + cell.level * scaled(LEVEL) + QFontMetrics(blank.font).horizontalAdvance(cell.text) <= place:
                draw_icon(painter, "warning", palette[tone], place, option.rect, size)
        painter.restore()

    @staticmethod
    def paint_guide(painter, inner, cell, palette):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(palette["ring"]), GUIDE, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        middle, bend, own = inner.top() + inner.height() / 2, scaled(6), len(cell.guide) - 1
        for depth, mark in enumerate(cell.guide):
            gap = scaled(10) if depth == own and cell.fold in FOLDS else 0
            x, line = inner.left() + depth * scaled(LEVEL) + scaled(6) + .5, QPainterPath()
            if mark in "|+'":
                line.moveTo(x, inner.top())
                line.lineTo(x, middle - gap)
            if mark in "|+,":
                line.moveTo(x, middle + gap)
                line.lineTo(x, inner.bottom() + 1)
            if mark == "L":
                line.moveTo(x, inner.top())
                line.lineTo(x, middle - bend)
                line.quadTo(x, middle, x + bend, middle)
                line.lineTo(x + bend + scaled(3), middle)
            painter.drawPath(line)
        painter.restore()

    @staticmethod
    def paint_cell(painter, inner, font, cell, palette):
        painter.setFont(font)
        if cell.guide:
            StepDelegate.paint_guide(painter, inner, cell, palette)
        inner.setLeft(inner.left() + cell.level * scaled(LEVEL))
        if cell.fold:
            if cell.fold in FOLDS:
                draw_icon(painter, FOLDS[cell.fold], palette["text"], inner.left() - scaled(2), inner, scaled(16))
            inner.setLeft(inner.left() + scaled(FOLD))
        if cell.lead:
            painter.setFont(strong_font(font) if cell.strong else font)
            painter.setPen(QColor(palette[cell.color]))
            painter.drawText(inner, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, painter.fontMetrics().elidedText(cell.lead, Qt.TextElideMode.ElideRight, inner.width()))
            painter.setFont(font)
            start = inner.left() + lead_width(font, cell)
            if points_on(cell) and start < inner.right():
                draw_icon(painter, "right", palette["muted"], start - scaled(20), inner, scaled(12))
            inner.setLeft(start)
            if inner.width() < scaled(18):
                return
        if cell.wait:
            width, used = wait_width(font, cell), QFontMetrics(strong_font(font) if cell.strong and not cell.lead else font).horizontalAdvance(cell.text)
            left = min(inner.left() + (used + scaled(12) if cell.text else 0), max(inner.left(), inner.right() - width + scaled(12)))
            painter.setFont(wait_font(font))
            painter.setPen(QColor(palette["next"]))
            painter.drawText(QRect(left, inner.top(), inner.right() - left, inner.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                             painter.fontMetrics().elidedText(cell.wait, Qt.TextElideMode.ElideRight, max(0, inner.right() - left)))
            painter.setFont(font)
            inner.setRight(left - (scaled(8) if cell.text else 0))
            if not cell.text and not cell.swatch and not cell.picture:
                return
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
            draw_icon(painter, cell.glyph, palette[cell.tone or cell.color], inner.left(), inner, size)
            inner.setLeft(inner.left() + size + scaled(9))
        if cell.aside:
            width = painter.fontMetrics().horizontalAdvance(cell.aside)
            painter.setPen(QColor(palette["faint"]))
            painter.drawText(inner.adjusted(0, 0, -scaled(6), 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, cell.aside)
            inner.setRight(inner.right() - width - scaled(14))
        for mark in cell.marks:
            size = scaled(15)
            draw_icon(painter, mark, palette["muted"], inner.right() - size - scaled(4), inner, size)
            inner.setRight(inner.right() - size - scaled(12))
        lines = [(cell.text, cell.color, cell.strong and not cell.lead)] + ([(cell.sub, "muted", False)] if cell.sub else [])
        height = painter.fontMetrics().height() + 2
        y = inner.center().y() - height * len(lines) // 2 + 1
        for text, color, strong in lines:
            line = QFont(font)
            line.setWeight(STRONG if strong else WEIGHT)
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
        box, text = badge_box(painter.fontMetrics(), inner, cell.text)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(palette[cell.badge]))
        painter.drawRoundedRect(box, scaled(4), scaled(4))
        draw_icon(painter, cell.glyph, palette[cell.color], box.left() + scaled(9), box, size)
        painter.setPen(QColor(palette[cell.color]))
        painter.drawText(box.adjusted(scaled(9) + size + gap, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)

    def sizeHint(self, option, index):
        return QSize(super().sizeHint(option, index).width(), option.widget.base_height)


def note_style(note):
    return note[0][1] if note[0][1] in TONES else "error"


class Problem:
    __slots__ = ("grid", "row", "number", "text", "style", "warning", "pictured")

    def __init__(self, grid, row, number, note):
        self.grid, self.row, self.number, self.text = grid, row, number, note_text(note)
        self.style = note_style(note)
        self.warning, self.pictured = self.style == "warning", any(style == "link" for _, style in note)

    @property
    def title(self):
        return tr("{}. adım: {}", self.number, self.text) if self.number else self.text

    def reveal(self):
        self.grid.selectRow(self.row)
        self.grid.scrollToItem(self.grid.item(self.row, 0))
        self.grid.setFocus()

    def show_picture(self):
        self.grid.opened.emit(self.row)


def badge_width(labels):
    return lambda table: max(map(table.fontMetrics().horizontalAdvance, labels)) + scaled(14 + 7 + 18 + 8 + 6 + 4)


class StepTable(QTableWidget):
    moved = Signal(int, int)
    shifted = Signal(int)
    nested = Signal(int)
    removal = Signal()
    opened = Signal(int)
    copied = Signal()
    cut = Signal()
    pasted = Signal()
    mark_toggled = Signal(int)
    filled = Signal()
    inspected = Signal(int)
    followed = Signal(int)
    menu_asked = Signal(int, QPoint)
    folded = Signal(int)
    buried = Signal(int)
    brought = Signal(list, int)
    chosen = {}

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
        header.setMinimumSectionSize(scaled(30))
        header.sectionResized.connect(self.resize_column)
        header.sectionHandleDoubleClicked.connect(lambda _: self.reset_columns())
        for column in range(len(headers)):
            self.horizontalHeaderItem(column).setToolTip(tr("Sütunu genişletmek için kenarından sürükle. Kenarına çift tıklarsan sütunlar ilk hâline döner."))
        self.key, self.sharing, self.tree_column = "|".join(headers), False, None
        self.needs, self.sizes = [0] * len(headers), {}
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
        self.stoppable = True
        self.locked, self.gutter, self.inspectable, self.shot_column = False, 26, False, None
        self.links, self.offers_menu = lambda row: False, False
        self.source = self.drop_line = None
        self.edge = QTimer(self, interval=TICK, timeout=self.roll)
        self.inner, self.cards, self.soft = {}, (), False
        self.pointed = -1
        self.stops, self.ends, self.stop_hover, self.waiting, self.pressed_stop = set(), set(), None, None, False
        self.fading, self.fade = {}, QVariantAnimation(self, duration=FADE, startValue=0.0, endValue=1.0)
        self.fade.valueChanged.connect(lambda *_: self.viewport().update())
        self.asked, self.flash = False, QVariantAnimation(self, duration=1400, startValue=0.0, endValue=0.0)
        self.flash.setKeyValueAt(.2, 1.0)
        self.flash.valueChanged.connect(lambda *_: self.viewport().update())
        self.verticalScrollBar().valueChanged.connect(lambda *_: self.hover_stop(None))
        self.fit()

    @property
    def base_height(self):
        return self.fontMetrics().height() * self.lines + (scaled(20) if self.lines == 1 else scaled(24))

    def base_rect(self, rect):
        return QRect(rect.left(), rect.top(), rect.width(), min(rect.height(), self.base_height))

    def note(self, row):
        item = self.item(row, 0) if 0 <= row < self.rowCount() else None
        return item.data(NOTE) if item else None

    def tone(self, row):
        note = self.note(row)
        return TONES[note_style(note)] if note else ""

    def asks(self, row):
        note = self.note(row) if self.asked else None
        return bool(note) and note_style(note) == "empty"

    def ask(self):
        self.asked = True
        self.flash.stop()
        self.flash.start()

    def problems(self):
        return [Problem(self, row, self.item(row, 0).text(), note) for row in range(self.rowCount()) if (note := self.note(row))]

    def picture_of(self, row):
        for column in range(self.columnCount()):
            item = self.item(row, column)
            if column != self.shot_column and item and item.data(CELL) and (path := Cell(*item.data(CELL)).picture):
                return column, path
        return None

    def picture_at(self, point):
        cell, inner = self.cell_at(point)
        if cell:
            inner.setLeft(inner.left() + lead_width(self.font(), cell))
        return cell.picture if cell and cell.picture and cell_picture(cell.picture, inner)[1].contains(point) else ""

    def cell_at(self, point):
        index = self.indexAt(point)
        data = index.data(CELL) if index.isValid() else None
        inner = self.base_rect(self.visualRect(index)).adjusted(scaled(8 if index.column() else self.gutter), 0, -scaled(6), 0)
        return (self.placed(Cell(*data), index.column()) if data else None), inner

    def placed(self, cell, column):
        if self.tree_column not in (None, column):
            cell.level, cell.guide, cell.fold = 0, "", ""
        return cell

    def set_fold(self, row, fold, guide):
        for column in (1, 2):
            item = self.item(row, column)
            cell = Cell(*item.data(CELL))
            if cell.fold in FOLDS and cell.fold != fold or cell.guide[:len(guide)] != guide:
                cell.fold, cell.guide = fold if cell.fold in FOLDS else cell.fold, guide + cell.guide[len(guide):]
                item.setData(CELL, cell.data())

    def fold_of(self, row):
        item = self.item(row, self.tree_column) if self.tree_column is not None and 0 <= row < self.rowCount() else None
        return Cell(*item.data(CELL)).fold if item and item.data(CELL) else ""

    def fold_at(self, point):
        cell, inner = self.cell_at(point)
        left = inner.left() + cell.level * scaled(LEVEL) - scaled(6) if cell else 0
        return cell is not None and cell.fold in FOLDS and left <= point.x() < left + scaled(FOLD + 8)

    def badge_at(self, point):
        cell, inner = self.cell_at(point) if self.inspectable else (None, None)
        return bool(cell and cell.badge) and badge_box(self.fontMetrics(), inner, cell.text)[0].contains(point)

    def link_at(self, point):
        cell, inner = self.cell_at(point)
        if not cell or self.indexAt(point).column() != 1 or not self.links(self.rowAt(point.y())):
            return False
        inner.setWidth(min(inner.width(), lead_width(self.font(), cell) + self.fontMetrics().horizontalAdvance(cell.text) + scaled(8)))
        return inner.contains(point)

    def contextMenuEvent(self, event):
        row = self.rowAt(event.pos().y())
        if row >= 0 and self.offers_menu:
            self.selectRow(row)
            self.menu_asked.emit(row, event.globalPos())
        else:
            super().contextMenuEvent(event)

    def set_stops(self, steps, waiting=None):
        self.ends = {index + 1 for index, step in enumerate(steps[:-1]) if step.get("finish")}
        self.stops = {index for index, step in enumerate(steps) if step.get("breakpoint")} - self.ends
        self.waiting = waiting
        self.viewport().update()

    def marks(self, key):
        return self.ends if key == "finish" else self.stops

    def markable(self, row, key):
        return row in self.marks(key) or 0 < row < self.rowCount() and row < self.end

    def mark_at(self, point):
        if self.locked or not self.stoppable or self.rowAt(point.y()) < 0 or point.x() >= scaled(STOP_ZONE):
            return None
        row = self.target_row(point.y())
        if row not in self.stops:
            row = min(max(1, row), self.rowCount() - 1)
        return row if row not in self.ends and self.markable(row, "breakpoint") else None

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
                text = (tr("Test {}. adımdan sonra bekler. Kaldırmak için tıkla.", mark) if mark in self.stops else
                        tr("Durak koy: test {}. adımdan sonra bekler", mark))
                show_tip(self.viewport(), event.globalPos(), text)
            return True
        return super().viewportEvent(event)

    def mousePressEvent(self, event):
        mark = self.mark_at(event.position().toPoint()) if event.button() == Qt.MouseButton.LeftButton else None
        self.pressed_stop = mark is not None
        if self.pressed_stop:
            self.mark_toggled.emit(mark)
        elif event.button() == Qt.MouseButton.LeftButton and self.fold_at(event.position().toPoint()):
            self.pressed_stop = True
            self.folded.emit(self.rowAt(event.position().toPoint().y()))
        else:
            super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.mark_at(event.position().toPoint()) is not None or self.fold_at(event.position().toPoint()):
            self.mousePressEvent(event)
        else:
            super().mouseDoubleClickEvent(event)

    def paint_mark(self, painter, row, key, *, faint=False):
        palette, ending = colors(), key == "finish"
        tone, back = ("end", "end_bg") if ending else ("error", "error_bg")
        color, y, radius = QColor(palette[tone]), stop_top(self, row), scaled(6)
        x, idle, pointed = scaled(12), row > self.end, row == self.stop_hover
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
            if ending or faint:
                painter.drawLine(QPointF(x - 3, y), QPointF(x + 3, y))
            else:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#FFFFFF"))
                painter.drawRect(QRectF(x - 2.5, y - 2.5, 5, 5))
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
            if self.isRowHidden(row):
                self.buried.emit(row)
            self.setCurrentCell(row, 0, QItemSelectionModel.SelectionFlag.NoUpdate)
            self.select_rows(row, row)

    def rows(self):
        return sorted({index.row() for index in self.selectedIndexes()})

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        point = event.position().toPoint()
        self.point_at(self.rowAt(point.y()))
        self.hover_stop(None if event.buttons() else self.mark_at(point))
        over = self.stop_hover is not None or not event.buttons() and (self.badge_at(point) or self.fold_at(point) or bool(self.picture_at(point)) or self.link_at(point))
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
        elif self.badge_at(point):
            self.inspected.emit(self.rowAt(point.y()))
        elif self.link_at(point) and not event.modifiers():
            self.followed.emit(self.rowAt(point.y()))

    def fit(self):
        self.measure()
        self.fit_rows()

    def need(self, cell, column):
        if cell.badge or cell.swatch or not (cell.text or cell.glyph or cell.lead or cell.wait):
            return 0
        cell = self.placed(cell, column)
        font = QFont(self.font())
        font.setWeight(STRONG if cell.strong else WEIGHT)
        width = QFontMetrics(font).horizontalAdvance(cell.text) + lead_width(font, cell) + wait_width(font, cell) + scaled(8 if column else self.gutter) + scaled(10)
        width += cell.level * scaled(LEVEL) + (scaled(FOLD) if cell.fold else 0) + (scaled(26) if cell.glyph else 0)
        return width + (scaled(44) if cell.picture and cell.beside else 0)

    def measure(self):
        for column in range(self.columnCount()):
            title = QFontMetrics(self.font()).horizontalAdvance(self.horizontalHeaderItem(column).text()) + scaled(18)
            cells = (item.data(CELL) for row in range(self.rowCount()) if (item := self.item(row, column)))
            inner = [self.need(cells[column], column) for lines in self.inner.values() for cells in lines]
            self.needs[column] = max([title, *inner, *(self.need(Cell(*data), column) for data in cells if data)])
        self.share()

    def plain_width(self, column):
        width = self.widths[column]
        return width(self) if callable(width) else scaled(width)

    def share(self):
        columns = [column for column in range(self.columnCount()) if not self.isColumnHidden(column)]
        loose = [column for column in columns if not self.widths[column]]
        if self.sharing or not loose:
            return
        chosen, room = self.chosen.get(self.key, {}), self.viewport().width()
        sizes = {column: chosen.get(column) or (self.plain_width(column) if callable(self.widths[column]) else max(self.plain_width(column), min(self.needs[column], scaled(TYPE_LIMIT))))
                 for column in columns if self.widths[column]}
        for column in sizes:
            extra = sizes[column] - min(sizes[column], self.plain_width(column))
            sizes[column] -= min(extra, max(0, sum(sizes.values()) + scaled(NARROW * 2) * len(loose) - room))
        free = max(scaled(NARROW) * len(loose), room - sum(sizes.values()))
        if any(column in chosen for column in loose):
            total = sum(chosen.get(column, 1) for column in loose)
            sizes.update({column: max(scaled(NARROW), int(free * chosen.get(column, 1) / total)) for column in loose})
        else:
            equal = free / len(loose)
            spare = sum(max(0, equal - self.needs[column]) for column in loose)
            lacking = sum(max(0, self.needs[column] - equal) for column in loose)
            given = min(spare, lacking)
            sizes.update({column: int(equal + (given * (self.needs[column] - equal) / lacking if self.needs[column] > equal else
                                               -given * (equal - self.needs[column]) / spare if spare else 0)) for column in loose})
        sizes[loose[-1]] += max(0, room - sum(sizes.values()))
        header, self.sharing = self.horizontalHeader(), True
        for column in columns:
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed if column == columns[-1] else QHeaderView.ResizeMode.Interactive)
            header.resizeSection(column, sizes[column])
        self.sharing = False
        self.sizes = sizes

    def resize_column(self, column, _, width):
        columns = [item for item in range(self.columnCount()) if not self.isColumnHidden(item)]
        if self.sharing or column not in columns[:-1]:
            return
        other, chosen = columns[columns.index(column) + 1], self.chosen.setdefault(self.key, {})
        total = self.sizes[column] + self.sizes[other]
        width = max(scaled(NARROW), min(width, total - scaled(NARROW)))
        chosen.update({item: self.sizes[item] for item in columns if not self.widths[item]})
        chosen.update({column: width, other: total - width})
        self.share()

    @classmethod
    def remember(cls, text):
        try:
            cls.chosen.update({key: {int(column): float(width) for column, width in sizes.items()} for key, sizes in json.loads(text or "{}").items()})
        except (AttributeError, TypeError, ValueError):
            return

    def reset_columns(self):
        self.chosen.pop(self.key, None)
        self.share()

    def setColumnHidden(self, column, hidden):
        if hidden != self.isColumnHidden(column):
            sharing, self.sharing = self.sharing, True
            super().setColumnHidden(column, hidden)
            self.sharing = sharing
            self.share()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.share()

    def showEvent(self, event):
        super().showEvent(event)
        self.share()

    def fit_rows(self):
        for row in range(self.rowCount()):
            self.fit_row(row)

    def fit_row(self, row):
        self.setRowHeight(row, self.soft_height(row) if self.soft else self.base_height * (1 + len(self.inner.get(row, ()))))

    def fill_row(self, row, cells, note):
        for column, cell in enumerate(cells):
            item, data = self.item(row, column), cell.data()
            text = "\n".join(part for part in (cell.lead, cell.swatch, cell.text, cell.wait, cell.sub) if part)
            if item is None:
                item = table_cell(cell.text)
                self.setItem(row, column, item)
            if item.data(CELL) != data:
                item.setData(CELL, data)
                item.setText(cell.text)
                item.setToolTip(text)
                item.setData(Qt.ItemDataRole.AccessibleTextRole, text.replace("\n", ", "))
            if cell.badge or not column:
                item.setToolTip("\n".join((*((text,) if column or not note else ()), *((note_text(note),) if note else ()),
                                           *((tr("Ayrıntısı için tıkla"),) if cell.badge and self.inspectable else ()))))
            if not column and item.data(NOTE) != note:
                item.setData(NOTE, note)

    def update_row(self, row, cells, note, follow):
        told = self.item(row, 0).data(NOTE)
        self.blockSignals(True)
        self.fill_row(row, cells, note)
        if follow:
            self.selectRow(row)
            self.scrollToItem(self.item(row, 0))
        self.blockSignals(False)
        needs = [max(former, self.need(cell, column)) for column, (former, cell) in enumerate(zip(self.needs, cells))]
        if needs != list(self.needs):
            self.needs[:] = needs
            self.share()
        self.fit_row(row)
        self.viewport().update()
        if note or told:
            self.filled.emit()

    def set_rows(self, rows, current=-1):
        self.blockSignals(True)
        self.setRowCount(len(rows))
        for row, (cells, note) in enumerate(rows):
            self.fill_row(row, cells, note)
        if 0 <= current < len(rows):
            if self.currentRow() != current or not self.selectedIndexes():
                self.selectRow(current)
            self.scrollToItem(self.item(current, 0))
        elif current < 0:
            self.clearSelection()
            self.setCurrentCell(-1, -1)
        self.asked = self.asked and any(map(self.asks, range(len(rows))))
        self.blockSignals(False)
        self.fit()
        self.viewport().update()
        self.filled.emit()

    def startDrag(self, actions):
        if not self.locked:
            self.source = self.currentRow()
            drag, place = QDrag(self), self.viewport().mapFromGlobal(QCursor.pos())
            drag.setMimeData(self.model().mimeData(self.selectedIndexes()))
            drag.setPixmap(self.carried(self.source))
            drag.setHotSpot(QPoint(round(max(0, min(place.x(), self.viewport().width())) * CARRIED), -scaled(4)))
            self.edge.start()
            drag.exec(Qt.DropAction.MoveAction)
            self.edge.stop()
            self.source = self.drop_line = None
            self.viewport().update()

    def carried(self, row):
        ratio, width, height = self.devicePixelRatioF(), self.viewport().width(), self.rowHeight(row)
        result = QPixmap(round(width * CARRIED * ratio), round(height * CARRIED * ratio))
        result.setDevicePixelRatio(ratio)
        result.fill(Qt.GlobalColor.transparent)
        painter, palette, shape = QPainter(result), colors(), QPainterPath()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.TextAntialiasing)
        painter.scale(CARRIED, CARRIED)
        shape.addRoundedRect(QRectF(1, 1, width - 2, height - 2), scaled(8), scaled(8))
        painter.setPen(QPen(QColor(palette["focus"]), 1.4))
        painter.setBrush(QColor(palette["selection"]))
        painter.drawPath(shape)
        option = QStyleOptionViewItem()
        self.initViewItemOption(option)
        option.state &= ~QStyle.StateFlag.State_Selected
        for column in range(self.columnCount()):
            if not self.isColumnHidden(column):
                option.rect = QRect(self.columnViewportPosition(column), 0, self.columnWidth(column), height)
                self.itemDelegate().paint(painter, option, self.model().index(row, column))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        painter.fillRect(QRectF(0, 0, width, height), QColor(0, 0, 0, round(255 * SEEN)))
        painter.end()
        return result

    def target_row(self, y):
        row = self.rowAt(y)
        if row < 0:
            return self.rowCount()
        if y > self.rowViewportPosition(row) + self.rowHeight(row) // 2:
            row += 1
            while row < self.rowCount() and self.isRowHidden(row):
                row += 1
        return row

    def pointer(self):
        return self.viewport().mapFromGlobal(QCursor.pos())

    def roll(self):
        place, bar, height = self.pointer().y(), self.verticalScrollBar(), self.viewport().height()
        zone, before = min(scaled(EDGE), height // 3), bar.value()
        depth = max(0, place - height + zone) - max(0, zone - place)
        if depth and zone:
            bar.setValue(before + (math.ceil if depth > 0 else math.floor)(max(-1, min(1, depth / zone)) * scaled(FASTEST)))
        if bar.value() != before and self.drop_line is not None:
            self.drop_line = self.target_row(max(0, min(place, height - 1)))
            self.viewport().update()

    def drop_indent(self):
        above = self.drop_line - 1
        if above < 0 or above in self.inner or self.isRowHidden(above) or self.fold_of(above) not in ("open", "empty"):
            return 0
        return self.columnViewportPosition(self.tree_column) + scaled(8 + FOLD) + (Cell(*self.item(above, self.tree_column).data(CELL)).level) * scaled(LEVEL)

    def guests(self, event):
        return [] if self.locked or event.source() is self else carried_shared(event)

    def dragEnterEvent(self, event):
        if self.guests(event):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if not self.guests(event) and (event.source() is not self or self.source is None or self.locked):
            event.ignore()
            return
        self.drop_line = self.target_row(event.position().toPoint().y())
        if not self.edge.isActive():
            self.edge.start()
        self.viewport().update()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self.drop_line = None
        if self.source is None:
            self.edge.stop()
        self.viewport().update()

    def dropEvent(self, event):
        self.edge.stop()
        if keys := self.guests(event):
            self.drop_line = None
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.viewport().update()
            self.brought.emit(keys, self.target_row(event.position().toPoint().y()))
            return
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

    def soften(self):
        self.soft = True
        self.setProperty("soft", True)

    def card_of(self, row):
        return next(((first, last) for first, last in self.cards if first <= row <= last), (row, row))

    def soft_height(self, row):
        first, last = self.card_of(row)
        return (self.base_height if row == first else self.fontMetrics().height() + scaled(14)) + (scaled(CARD_GAP) if row == last else 0) + (scaled(CARD_FOOT) if first < row == last else 0)

    def content_rect(self, row, rect):
        if not self.soft:
            return rect
        first, last = self.card_of(row)
        foot = scaled(CARD_GAP) + (scaled(CARD_FOOT) if first < last else 0)
        return rect.adjusted(scaled(CARD_SIDE), 0, -scaled(CARD_SIDE), -foot if row == last else 0)

    def paint_cards(self):
        painter, palette = QPainter(self.viewport()), colors()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(palette["hover"]), 1))
        painter.setBrush(QColor(palette["surface"]))
        for first, last in self.cards:
            top, side = self.rowViewportPosition(first), scaled(CARD_SIDE)
            height = self.rowViewportPosition(last) + self.rowHeight(last) - scaled(CARD_GAP) - top
            painter.drawRoundedRect(QRectF(side + .5, top + .5, self.viewport().width() - 2 * side - 1, height - 1), CARD_ROUND, CARD_ROUND)
        painter.end()

    def paintEvent(self, event):
        if self.cards:
            self.paint_cards()
        super().paintEvent(event)
        if self.stops or self.ends or self.stop_hover is not None:
            painter = QPainter(self.viewport())
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            shown = sorted((row, key) for key in ("breakpoint", "finish") for row in self.marks(key) if row < self.rowCount())
            for row, key in shown:
                self.paint_mark(painter, row, key)
            if self.stop_hover is not None and self.stop_hover not in self.stops | self.ends:
                self.paint_mark(painter, self.stop_hover, "breakpoint", faint=True)
            painter.end()
        if self.flash.state() == QVariantAnimation.State.Running:
            self.paint_flash()
        if self.drop_line is None:
            return
        if self.drop_line < self.rowCount():
            y = self.rowViewportPosition(self.drop_line)
        else:
            y = self.rowViewportPosition(self.rowCount() - 1) + self.rowHeight(self.rowCount() - 1)
        painter = QPainter(self.viewport())
        left = self.drop_indent()
        painter.fillRect(QRect(left, y - 1, self.viewport().width() - left, max(2, scaled(3))), QColor(colors()["focus"]))
        painter.end()

    def paint_flash(self):
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self.flash.currentValue())
        painter.setPen(QPen(QColor(colors()["next"]), 1.6))
        for row in filter(self.asks, range(self.rowCount())):
            painter.drawRoundedRect(QRectF(1, self.rowViewportPosition(row) + 1.5, self.viewport().width() - 3, self.rowHeight(row) - 3), scaled(6), scaled(6))
        painter.end()

    def keyPressEvent(self, event):
        alt = event.modifiers() == Qt.KeyboardModifier.AltModifier
        if alt and event.key() in {Qt.Key.Key_Up, Qt.Key.Key_Down}:
            self.shifted.emit(-1 if event.key() == Qt.Key.Key_Up else 1)
        elif alt and event.key() in {Qt.Key.Key_Left, Qt.Key.Key_Right}:
            self.nested.emit(-1 if event.key() == Qt.Key.Key_Left else 1)
        elif {Qt.Key.Key_Left: "open", Qt.Key.Key_Right: "closed"}.get(event.key(), " ") == self.fold_of(self.currentRow()):
            self.folded.emit(self.currentRow())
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
