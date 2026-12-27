from PySide6.QtCore import QEvent, QPersistentModelIndex, QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTreeView, QTreeWidget

from app.ui.components.placement import offer_tip
from app.ui.components.theme import RADIUS, STRONG, WEIGHT, colors, draw_icon, icon, scaled


def paint_brackets(painter, rect, color):
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(color, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    size = 14
    for x, y, start in ((rect.right() - size, rect.top(), 0), (rect.left(), rect.top(), 90),
                        (rect.left(), rect.bottom() - size, 180), (rect.right() - size, rect.bottom() - size, 270)):
        painter.drawArc(QRectF(x, y, size, size), start * 16, 90 * 16)
    painter.restore()


def paint_selection(painter, rect, view, left=True, right=True):
    palette, shape = colors(), QRectF(rect).adjusted(1, 1, -1, -1)
    painter.save()
    painter.setClipRect(rect)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(palette["ring"]), 1) if view.hasFocus() else Qt.PenStyle.NoPen)
    painter.setBrush(QColor(palette["selection"]))
    painter.drawRoundedRect(shape.adjusted(.5 if left else -20, .5, -.5 if right else 20, -.5), RADIUS, RADIUS)
    painter.restore()


class RowTree(QTreeWidget):
    lineage = ()

    def drawRow(self, painter, option, index):
        if self.selectionModel().isSelected(index):
            paint_selection(painter, QRect(0, option.rect.top(), self.viewport().width(), option.rect.height()), self)
        plain = QStyleOptionViewItem(option)
        plain.state &= ~QStyle.StateFlag.State_MouseOver
        super().drawRow(painter, plain, index)

    def drawBranches(self, painter, rect, index):
        if self.selectionModel().isSelected(index) and rect.width() > 0:
            paint_selection(painter, rect, self, right=False)
        if self.model().hasChildren(index):
            size, step = scaled(12), self.indentation()
            color = colors()["focus" if index in self.lineage else "muted"]
            draw_icon(painter, "expand" if self.isExpanded(index) else "right", color, rect.right() - (step + size) // 2, rect, size)

    def currentChanged(self, current, previous):
        super().currentChanged(current, previous)
        self.lineage, above = [], current.siblingAtColumn(0).parent()
        while above.isValid():
            self.lineage.append(QPersistentModelIndex(above))
            above = above.parent()
        self.viewport().update()


class DropTree(RowTree):
    drop_line = None

    def clear_line(self):
        self.drop_line = None
        self.viewport().update()

    def dragLeaveEvent(self, event):
        self.clear_line()
        super().dragLeaveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.drop_line:
            y, left = self.drop_line
            painter = QPainter(self.viewport())
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor(colors()["next"]), scaled(3)))
            painter.drawLine(left, y, self.viewport().width() - 8, y)
            painter.setBrush(QColor(colors()["panel"]))
            painter.drawEllipse(QPoint(left + 2, y), scaled(4), scaled(4))
            painter.end()


class SelectionDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        self.paint_row(painter, option, index)
        super().paint(painter, option, index)

    def helpEvent(self, event, view, option, index):
        if event.type() != QEvent.Type.ToolTip:
            return super().helpEvent(event, view, option, index)
        offer_tip(view.viewport(), event.globalPos(), index.data(Qt.ItemDataRole.ToolTipRole))
        return True

    @staticmethod
    def paint_row(painter, option, index):
        view = option.widget
        if isinstance(view, QTreeView) or not option.state & QStyle.StateFlag.State_Selected:
            return
        header = getattr(view, "horizontalHeader", lambda: None)()
        order = [index.column()]
        if header is not None:
            order = [header.logicalIndex(position) for position in range(header.count())]
            order = [column for column in order if not header.isSectionHidden(column)] or order
        paint_selection(painter, option.rect, view, index.column() == order[0], index.column() == order[-1])

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.state &= ~QStyle.StateFlag.State_HasFocus
        option.textElideMode = Qt.TextElideMode.ElideMiddle if " · " in option.text else Qt.TextElideMode.ElideRight
        if 0 < option.decorationSize.width() <= scaled(24) and option.features & QStyleOptionViewItem.ViewItemFeature.HasDecoration:
            option.decorationSize = QSize(option.decorationSize.width() + scaled(5), option.decorationSize.height())
            option.decorationAlignment = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter


class TreeDelegate(SelectionDelegate):
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        palette, group = colors(), bool(index.siblingAtColumn(1).data(Qt.ItemDataRole.UserRole))
        if index.column():
            option.displayAlignment = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            for role in (QPalette.ColorRole.Text, QPalette.ColorRole.HighlightedText):
                option.palette.setColor(role, QColor(palette["muted"]))
            return
        option.font.setWeight(STRONG if group else WEIGHT)
        inside = index in getattr(option.widget, "lineage", ())
        if inside:
            option.palette.setColor(QPalette.ColorRole.Text, QColor(palette["focus"]))
        glyph = index.data(Qt.ItemDataRole.UserRole + 5)
        if glyph:
            option.features |= QStyleOptionViewItem.ViewItemFeature.HasDecoration
            option.icon = icon(glyph, palette["focus" if inside else "muted"], size=scaled(17))
            option.decorationSize = QSize(scaled(22), scaled(17))
