"""Object hierarchy with explicit between-row drop feedback."""
from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QPainter, QPen
from PySide6.QtWidgets import QAbstractItemView, QTreeWidget

from .delegates import SelectionDelegate
from .theme import colors, scaled


class CatalogTree(QTreeWidget):
    moved = Signal(str, str, bool)

    def __init__(self):
        super().__init__()
        self.setObjectName("objectTree")
        self.setHeaderLabels(["Nesne", "Tür"])
        self.setUniformRowHeights(True)
        self.setIndentation(18)
        self.setItemDelegate(SelectionDelegate(self))
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDropIndicatorShown(False)
        self.source_id = None
        self.drop_line = None

    def startDrag(self, supported_actions):
        item = self.currentItem()
        self.source_id = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if self.source_id:
            drag = QDrag(self)
            drag.setMimeData(self.mimeData([item]))
            drag.exec(Qt.DropAction.MoveAction)
        self.source_id = None
        self.clear_line()

    def clear_line(self):
        self.drop_line = None
        self.viewport().update()

    def drop_target(self, event):
        if event.source() is not self or not self.source_id:
            return None
        point = event.position().toPoint()
        target = self.itemAt(point)
        key = target.data(0, Qt.ItemDataRole.UserRole) if target else None
        if not key or key == self.source_id:
            return None
        rect = self.visualItemRect(target)
        after = point.y() >= rect.center().y()
        return key, after, rect.bottom() if after else rect.top(), rect.left()

    def dragEnterEvent(self, event):
        if event.source() is self and self.source_id:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        target = self.drop_target(event)
        if target:
            self.drop_line = (target[2], target[3])
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        else:
            self.drop_line = None
            event.ignore()
        self.viewport().update()

    def dragLeaveEvent(self, event):
        self.clear_line()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        target = self.drop_target(event)
        self.clear_line()
        if target:
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
            self.moved.emit(self.source_id, target[0], target[1])
        else:
            event.ignore()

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
