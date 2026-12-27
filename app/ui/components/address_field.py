from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QCompleter, QLineEdit

from app.language import folded
from app.projects.sites import site_of

SHOWN = 9


def matching(urls, text):
    text = folded(text)
    found = [url for url in urls if text in folded(url)]
    return sorted(found, key=lambda url: not site_of(url).removeprefix("www.").startswith(text)) if text else found


class AddressCompleter(QCompleter):
    def __init__(self, field, offers):
        super().__init__(QStandardItemModel(field), field)
        self.field, self.offers = field, offers
        self.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self.setMaxVisibleItems(SHOWN)
        listing = self.popup()
        listing.setObjectName("addresses")
        listing.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        listing.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        field.setCompleter(self)
        field.textEdited.connect(self.suggest)
        field.installEventFilter(self)

    def suggest(self, text=""):
        model = self.model()
        model.clear()
        for url in matching([url for urls in self.offers() for url in urls], text):
            item = QStandardItem(url)
            item.setToolTip(url)
            model.appendRow(item)
        return model.rowCount()

    def show_all(self):
        if self.suggest() and not self.field.isReadOnly():
            self.setCompletionPrefix("")
            self.complete()

    def eventFilter(self, watched, event):
        if watched is self.field and self.field.isEnabled() and not self.popup().isVisible():
            if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Down:
                self.show_all()
                return True
            if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton and not self.field.hasSelectedText():
                self.show_all()
        return super().eventFilter(watched, event)


class AddressField(QLineEdit):
    asked = Signal(str)

    def __init__(self, offers, name):
        super().__init__()
        self.setPlaceholderText("https://")
        self.setAccessibleName(name)
        self.offered = AddressCompleter(self, offers)
        self.offered.activated.connect(self.pick)
        self.textEdited.connect(self.asked)

    def pick(self, url):
        self.show_address(url)
        self.asked.emit(url)

    def show_address(self, url):
        if url != self.text():
            self.setText(url)
            self.setCursorPosition(0)
