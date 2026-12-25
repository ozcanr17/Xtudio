from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QWidget

from app.ui.components.theme import colors

TONES = ("success", "focus", "record", "next", "success")


class LiveStrip(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(4)
        self.shift = 0
        self.timer = QTimer(self, interval=40)
        self.timer.timeout.connect(self.advance)

    def run(self, active):
        if active != self.timer.isActive():
            self.timer.start() if active else self.timer.stop()
            self.update()

    def advance(self):
        self.shift = (self.shift + 6) % max(1, self.width())
        self.update()

    def paintEvent(self, event):
        if not self.timer.isActive():
            return
        painter, gradient = QPainter(self), QLinearGradient(self.shift, 0, self.shift + self.width(), 0)
        gradient.setSpread(QLinearGradient.Spread.RepeatSpread)
        for index, name in enumerate(TONES):
            gradient.setColorAt(index / (len(TONES) - 1), QColor(colors()[name]))
        painter.fillRect(self.rect(), gradient)
        painter.end()
