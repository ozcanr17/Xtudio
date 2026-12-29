from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from app.language import tr
from app.ui.shell.footer import ElidedLabel
from app.ui.components.theme import colors, icon, icon_pixmap
from app.ui.components.widgets import Menu, button, glyph_button, muted

HINT = tr("Nesne veya görsel bulunamazsa adım hata vermeden önce bunu dener. Örneğin düğme bulunamazsa düğmenin görseline tıklar.")


class SpareRow(QWidget):
    asked = Signal(str)
    dropped = Signal()
    swapped = Signal()

    def __init__(self):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.add_btn = button(tr("Yedek ekle"), self.open_menu, quiet=True, glyph="add")
        self.add_btn.setToolTip(HINT)
        self.caption = muted(tr("Bulunamazsa:"))
        self.caption.setToolTip(HINT)
        self.glyph = QLabel()
        self.name = ElidedLabel("")
        self.swap_btn = glyph_button("refresh", tr("Sırayı değiştir: önce yedeği, bulunamazsa asıl hedefi dene"), self.swapped.emit)
        self.drop_btn = glyph_button("close", tr("Yedeği kaldır"), self.dropped.emit)
        for control in (self.add_btn, self.caption, self.glyph):
            row.addWidget(control)
        row.addWidget(self.name, 1)
        row.addWidget(self.swap_btn)
        row.addWidget(self.drop_btn)
        row.addStretch()
        self.ways = ()

    def show_spare(self, name="", glyph="target"):
        self.add_btn.setVisible(not name)
        for control in (self.caption, self.glyph, self.name, self.swap_btn, self.drop_btn):
            control.setVisible(bool(name))
        self.name.set_text(name)
        self.glyph.setPixmap(icon_pixmap(glyph, colors()["focus"], 15))

    def open_menu(self):
        menu = Menu(parent=self)
        for key, label, glyph in self.ways:
            menu.addAction(icon(glyph, colors()["muted"]), label, lambda key=key: self.asked.emit(key))
        menu.exec(self.add_btn.mapToGlobal(self.add_btn.rect().bottomLeft()))
