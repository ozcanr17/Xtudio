from PySide6.QtCore import QPointF, QRectF, QSettings, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QSlider, QToolTip, QWidget

from app.language import tr
from app.ui.components.theme import colors, scaled
from app.ui.components.widgets import glyph_button, set_glyph

VOLUME, SETTLE = "listen_volume", 120


class SlideLine(QSlider):
    def __init__(self, name):
        super().__init__(Qt.Orientation.Horizontal)
        self.hovered = None
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName(name)

    def track(self):
        edge = scaled(8)
        return QRectF(edge, self.height() / 2 - 2, max(1, self.width() - 2 * edge), 4)

    def spot(self, value):
        area = self.track()
        return area.left() + area.width() * min(1, max(0, value) / max(1, self.maximum()))

    def value_at(self, x):
        area = self.track()
        return round(min(1, max(0, (x - area.left()) / area.width())) * self.maximum())

    def paint_marks(self, painter, palette, area):
        return

    def told(self, value):
        return f"%{value}"

    def paintEvent(self, event):
        painter, palette, area = QPainter(self), colors(), self.track()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        now = self.spot(self.value())
        for color, right in ((palette["line"], area.right()), (palette["focus"], now)):
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(QRectF(area.left(), area.top(), max(0, right - area.left()), area.height()), 2, 2)
        self.paint_marks(painter, palette, area)
        size = scaled(7) if self.isSliderDown() or self.hovered is not None or self.hasFocus() else scaled(6)
        painter.setBrush(QColor(palette["text"]))
        painter.drawEllipse(QPointF(now, area.center().y()), size, size)
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(True)
            self.setSliderPosition(self.value_at(event.position().x()))

    def mouseMoveEvent(self, event):
        self.hovered = self.value_at(event.position().x())
        if self.isSliderDown():
            self.setSliderPosition(self.hovered)
        QToolTip.showText(event.globalPosition().toPoint(), self.told(self.hovered), self)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self.setSliderDown(False)
            self.update()

    def leaveEvent(self, event):
        self.hovered = None
        self.update()


class VolumeControl(QWidget):
    def __init__(self, player):
        super().__init__()
        self.player, self.muted = player, False
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.mute_btn = glyph_button("audio", tr("Sesi kapat"), self.toggle)
        self.line = SlideLine(tr("Dinleme sesi"))
        self.line.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.line.setRange(0, 100)
        self.line.setSingleStep(5)
        self.line.setFixedSize(scaled(110), scaled(24))
        row.addWidget(self.mute_btn)
        row.addWidget(self.line)
        self.settle = QTimer(self, singleShot=True, interval=SETTLE, timeout=self.apply)
        self.follow()
        self.line.valueChanged.connect(self.moved)

    def follow(self):
        try:
            value = min(100, max(0, int(QSettings().value(VOLUME, 100))))
        except (TypeError, ValueError):
            value = 100
        self.line.blockSignals(True)
        self.line.setValue(value)
        self.line.blockSignals(False)
        self.show_state()
        self.player.level = self.level()

    def level(self):
        return 0 if self.muted else (self.line.value() / 100) ** 2

    def show_state(self):
        silent = self.muted or not self.line.value()
        set_glyph(self.mute_btn, "mute" if silent else "audio")
        text = tr("Sesi aç") if silent else tr("Sesi kapat")
        self.mute_btn.setToolTip(text)
        self.mute_btn.setAccessibleName(text)

    def moved(self, value):
        self.muted = False
        QSettings().setValue(VOLUME, value)
        self.show_state()
        self.settle.start()

    def toggle(self):
        if not self.line.value():
            self.line.setValue(50)
            return
        self.muted = not self.muted
        self.show_state()
        self.apply()

    def apply(self):
        self.player.tune(self.level())

    def showEvent(self, event):
        super().showEvent(event)
        self.follow()
