from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QHBoxLayout, QListWidget, QListWidgetItem, QSplitter, QVBoxLayout, QWidget

from app.ui.components.delegates import SelectionDelegate
from app.ui.components.theme import colors, icon, scaled
from app.ui.components.widgets import glyph_button, heading

ROLE = Qt.ItemDataRole.UserRole


class SidePage(QWidget):
    opened = Signal(str)

    def __init__(self, title, closing, choices):
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 8)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(12)
        outer.addWidget(split)
        side = QFrame()
        side.setProperty("panel", True)
        side.setMinimumWidth(210)
        self.menu = QVBoxLayout(side)
        self.menu.setContentsMargins(1, 1, 1, 1)
        self.menu.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(15, 9, 8, 6)
        top.addWidget(heading(title), 1)
        self.close_btn = glyph_button("close", closing, self.leave)
        top.addWidget(self.close_btn)
        self.menu.addLayout(top)
        self.list = QListWidget()
        self.list.setProperty("inset", True)
        self.list.setIconSize(QSize(scaled(16), scaled(16)))
        self.list.setAccessibleName(choices)
        self.list.setItemDelegate(SelectionDelegate(self.list))
        self.menu.addWidget(self.list, 1)
        split.addWidget(side)
        self.panel = QFrame()
        self.panel.setProperty("panel", True)
        self.content = QVBoxLayout(self.panel)
        self.content.setContentsMargins(1, 1, 1, 1)
        self.content.setSpacing(0)
        split.addWidget(self.panel)
        split.setStretchFactor(1, 1)
        split.setSizes([260, 940])
        QShortcut(QKeySequence("Escape"), self, self.leave, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)

    def leave(self):
        self.opened.emit("")

    def add_choice(self, glyph, title, value):
        item = QListWidgetItem(icon(glyph, colors()["muted"]), title)
        item.setData(ROLE, value)
        self.list.addItem(item)
