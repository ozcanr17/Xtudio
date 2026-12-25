from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPalette
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTreeView

from .theme import colors, icon_pixmap, scaled


def paint_brackets(painter, rect, color, left=True, right=True):
    length, width = scaled(9), max(2, scaled(2))
    for active, x, tail in ((left, rect.left(), rect.left()),
                            (right, rect.right() - width + 1, rect.right() - length + 1)):
        if active:
            for y, stem in ((rect.top(), rect.top()), (rect.bottom() - width + 1, rect.bottom() - length + 1)):
                painter.fillRect(QRect(tail, y, length, width), color)
                painter.fillRect(QRect(x, stem, width, length), color)


class SelectionDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if not option.state & QStyle.StateFlag.State_Selected:
            return
        view = option.widget
        header = view.header() if isinstance(view, QTreeView) else getattr(view, "horizontalHeader", lambda: None)()
        order = [index.column()]
        if header is not None:
            order = [header.logicalIndex(position) for position in range(header.count())]
            order = [column for column in order if not header.isSectionHidden(column)] or order
        rect = QRect(option.rect)
        if isinstance(view, QTreeView) and index.column() == 0:
            rect.setLeft(0)
        painter.save()
        painter.setClipping(False)
        paint_brackets(painter, rect, QColor(colors()["focus"]),
                       index.column() == order[0], index.column() == order[-1])
        painter.restore()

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
