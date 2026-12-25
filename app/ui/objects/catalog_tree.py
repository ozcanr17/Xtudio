"""Object hierarchy with explicit drop feedback and row-level updates."""
from PySide6.QtCore import QPoint, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QPainter, QPen
from PySide6.QtWidgets import QAbstractItemView, QTreeWidgetItem

from app.language import tr
from app.ui.components.delegates import RowTree, TreeDelegate
from app.ui.components.theme import colors, scaled

NODE = Qt.ItemDataRole.UserRole
GLYPH = NODE + 5
MOVES = {Qt.Key.Key_Up: "up", Qt.Key.Key_Down: "down", Qt.Key.Key_Left: "outdent", Qt.Key.Key_Right: "indent"}


class CatalogTree(RowTree):
    moved = Signal(str, str, str)
    renamed = Signal(str, str)
    removal = Signal(str)
    shifted = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.setObjectName("objectTree")
        self.setHeaderLabels([tr("Nesne"), tr("Tür")])
        self.setUniformRowHeights(True)
        self.setIndentation(18)
        self.setItemDelegate(TreeDelegate(self))
        self.setEditTriggers(QAbstractItemView.EditTrigger.EditKeyPressed | QAbstractItemView.EditTrigger.DoubleClicked)
        self.setExpandsOnDoubleClick(False)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDropIndicatorShown(False)
        self.setAutoExpandDelay(700)
        self.can_drop = lambda source, target, where: True
        self.nodes = {}
        self.collapsed = set()
        self.source_id = None
        self.drop_line = None
        self.itemChanged.connect(self.name_edited)
        self.itemCollapsed.connect(lambda item: self.collapsed.add(self.key(item)))
        self.itemExpanded.connect(lambda item: self.collapsed.discard(self.key(item)))

    @staticmethod
    def key(item):
        return item.data(0, NODE) if item else None

    def forget(self):
        with QSignalBlocker(self):
            self.nodes.clear()
            self.collapsed.clear()
            self.clear()

    def sync(self, branches, describe):
        with QSignalBlocker(self):
            alive = {node["id"] for nodes in branches.values() for node in nodes}
            for identifier in self.nodes.keys() - alive:
                self.detach(self.nodes[identifier])
            self.nodes = {identifier: item for identifier, item in self.nodes.items() if identifier in alive}
            self.fill(self.invisibleRootItem(), None, branches, describe)

    @staticmethod
    def detach(item):
        parent = item.parent() or item.treeWidget() and item.treeWidget().invisibleRootItem()
        if parent:
            parent.removeChild(item)

    def fill(self, parent, identifier, branches, describe):
        for position, node in enumerate(branches.get(identifier, ())):
            item = self.nodes.get(node["id"])
            if item is None:
                item = self.nodes[node["id"]] = QTreeWidgetItem()
                item.setData(0, NODE, node["id"])
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            if parent.child(position) is not item:
                self.detach(item)
                parent.insertChild(position, item)
                self.restore(item)
            name, kind, hint, glyph, container = describe(node)
            if item.data(0, GLYPH) != glyph:
                item.setData(0, GLYPH, glyph)
            if item.data(1, NODE) != container:
                item.setData(1, NODE, container)
            for column, value in enumerate((name, kind)):
                if item.text(column) != value:
                    item.setText(column, value)
            if item.toolTip(0) != hint:
                item.setToolTip(0, hint)
            self.fill(item, node["id"], branches, describe)
            if item.childCount():
                item.setExpanded(node["id"] not in self.collapsed)

    def restore(self, item):
        item.setExpanded(self.key(item) not in self.collapsed)
        for index in range(item.childCount()):
            self.restore(item.child(index))

    def edit(self, index, trigger=None, event=None):
        if trigger is None:
            return super().edit(index)
        if index.column():
            index = index.siblingAtColumn(0)
        return super().edit(index, trigger, event)

    def rename_current(self):
        if self.key(self.currentItem()):
            self.editItem(self.currentItem(), 0)

    def name_edited(self, item, column):
        if column == 0 and self.key(item):
            self.renamed.emit(self.key(item), item.text(0))

    def keyPressEvent(self, event):
        identifier = self.key(self.currentItem()) if self.selectedItems() else None
        if identifier and event.key() == Qt.Key.Key_Delete:
            self.removal.emit(identifier)
        elif identifier and event.modifiers() & Qt.KeyboardModifier.AltModifier and event.key() in MOVES:
            self.shifted.emit(identifier, MOVES[event.key()])
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    def startDrag(self, supported_actions):
        item = self.currentItem()
        self.source_id = self.key(item)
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
        return self.target_at(event.position().toPoint())

    def target_at(self, point):
        item = self.itemAt(point)
        if item is None:
            bottom = max((self.visualItemRect(node).bottom() for node in self.nodes.values() if not node.isHidden()), default=0)
            return ("", "into", bottom, 0) if self.can_drop(self.source_id, "", "into") else None
        rect, key, step = self.visualItemRect(item), self.key(item), self.indentation()
        portion = (point.y() - rect.top()) / max(1, rect.height())
        if item.data(1, NODE) and .25 <= portion < .75:
            target = (key, "into", rect.bottom(), rect.left() + step)
        elif portion < .5:
            target = (key, "before", rect.top(), rect.left())
        elif item.isExpanded() and item.childCount():
            target = (self.key(item.child(0)), "before", rect.bottom(), rect.left() + step)
        else:
            target = (key, "after", rect.bottom(), rect.left())
        return target if self.can_drop(self.source_id, *target[:2]) else None

    def dragEnterEvent(self, event):
        if event.source() is self and self.source_id:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        super().dragMoveEvent(event)
        target = self.drop_target(event)
        self.drop_line = target[2:] if target else None
        if target:
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        else:
            event.ignore()
        self.viewport().update()

    def dragLeaveEvent(self, event):
        self.clear_line()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        target = self.drop_target(event)
        self.clear_line()
        if target:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.moved.emit(self.source_id, *target[:2])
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
