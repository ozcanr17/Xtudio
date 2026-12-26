from PySide6.QtCore import QElapsedTimer, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QWidget

from app.ui.components.theme import colors, scaled

TONES = ("focus", "record", "next", "focus")
SPEED, WAVE = 350, 640


class LiveStrip(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(3)
        self.shift, self.clock = 0.0, QElapsedTimer()
        self.timer = QTimer(self, interval=16)
        self.timer.timeout.connect(self.advance)

    def run(self, active):
        if active != self.timer.isActive():
            self.clock.start()
            self.timer.start() if active else self.timer.stop()
            self.update()

    def advance(self):
        self.shift = (self.shift + self.clock.restart() * scaled(SPEED) / 1000) % scaled(WAVE)
        self.update()

    def paintEvent(self, event):
        if not self.timer.isActive():
            return
        painter, gradient = QPainter(self), QLinearGradient(self.shift, 0, self.shift + scaled(WAVE), 0)
        gradient.setSpread(QLinearGradient.Spread.RepeatSpread)
        for index, name in enumerate(TONES):
            gradient.setColorAt(index / (len(TONES) - 1), QColor(colors()[name]))
        painter.fillRect(self.rect(), gradient)
        painter.end()
