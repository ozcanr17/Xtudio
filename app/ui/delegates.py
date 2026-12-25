from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTreeView, QTreeWidget

from .theme import RADIUS, colors, icon_pixmap, scaled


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
    def drawRow(self, painter, option, index):
        if self.selectionModel().isSelected(index):
            paint_selection(painter, QRect(0, option.rect.top(), self.viewport().width(), option.rect.height()), self)
        super().drawRow(painter, option, index)


class SelectionDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        self.paint_row(painter, option, index)
        super().paint(painter, option, index)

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
        option.textElideMode = Qt.TextElideMode.ElideRight


class TreeDelegate(SelectionDelegate):
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        palette, group = colors(), bool(index.siblingAtColumn(1).data(Qt.ItemDataRole.UserRole))
        if index.column():
            option.displayAlignment = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            for role in (QPalette.ColorRole.Text, QPalette.ColorRole.HighlightedText):
                option.palette.setColor(role, QColor(palette["muted"]))
            return
        option.font.setWeight(QFont.Weight.DemiBold if group else QFont.Weight.Normal)
        glyph = index.data(Qt.ItemDataRole.UserRole + 5)
        if glyph:
            option.features |= QStyleOptionViewItem.ViewItemFeature.HasDecoration
            option.icon = QIcon(icon_pixmap(glyph, palette["muted"], scaled(17)))
            option.decorationSize = QSize(scaled(22), scaled(17))
