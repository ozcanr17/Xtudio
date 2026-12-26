from PySide6.QtCore import Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QLineEdit

from app.language import tr
from app.projects.sites import site_of
from app.ui.components.theme import colors, icon
from app.ui.components.widgets import Menu


class AddressField(QLineEdit):
    asked = Signal(str)

    def __init__(self, offers, name):
        super().__init__()
        self.offers = offers
        self.setPlaceholderText("https://")
        self.setAccessibleName(name)
        self.sites_action = QAction(icon("expand", colors()["muted"]), tr("Bu projedeki siteler"), self)
        self.sites_action.setToolTip(tr("Bu projedeki sitelerden birini seç"))
        self.sites_action.triggered.connect(self.open_sites)
        self.addAction(self.sites_action, QLineEdit.ActionPosition.TrailingPosition)
        self.textEdited.connect(self.asked)

    def sites_menu(self):
        menu, current = Menu(parent=self), site_of(self.text())
        for site, url in self.offers().items():
            action = menu.addAction(site, lambda url=url: self.pick(url))
            action.setCheckable(True)
            action.setChecked(site == current)
            action.setToolTip(url)
        if menu.isEmpty():
            menu.addAction(tr("Henüz site yok. Adresini yazıp açtığın siteler burada birikir.")).setEnabled(False)
        return menu

    def open_sites(self):
        self.sites_menu().exec(self.mapToGlobal(self.rect().bottomLeft()))

    def pick(self, url):
        self.setText(url)
        self.setCursorPosition(0)
        self.asked.emit(url)

    def show_address(self, url):
        if url != self.text():
            self.setText(url)
            self.setCursorPosition(0)
