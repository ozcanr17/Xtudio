import math
import tempfile
import time
from collections import deque
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

from app.language import tr
from app.ui.components.placement import explain_with
from app.ui.components.sheet import Sheet
from app.ui.components.theme import colors, scaled
from app.ui.components.widgets import button, muted
from automation.hearing import LONGEST, RATE, Listener, write_sound

BAR, GAP, EDGE, GRIP, BEAT, SHORTEST, HUSH = 3, 2, 14, 12, 60, .1, 3
SPACE = 24


def clock(value):
    minutes, rest = divmod(max(0, value), 60)
    return f"{int(minutes)}:{rest:04.1f}"


def paint_bars(painter, levels, area, tone):
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(tone))
    for place, level in levels:
        tall = max(2.0, level * area.height())
        painter.drawRoundedRect(QRectF(place, area.center().y() - tall / 2, scaled(BAR), tall), 1.5, 1.5)


class LevelMeter(QWidget):
    def __init__(self):
        super().__init__()
        self.levels = deque(maxlen=400)
        self.setFixedHeight(scaled(52))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(tr("Gelen sesin düzeyi"))

    def add(self, level):
        self.levels.append(min(1.0, max(0.0, 1 + math.log10(max(level, 1e-4)) / 3)))
        self.update()

    def paintEvent(self, event):
        painter, palette, pace = QPainter(self), colors(), scaled(BAR + GAP)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        room = self.width() // pace
        shown = list(self.levels)[-room:]
        paint_bars(painter, [(index * pace, 0) for index in range(room - len(shown))], QRectF(self.rect()), palette["line"])
        paint_bars(painter, [((room - len(shown) + index) * pace, level) for index, level in enumerate(shown)], QRectF(self.rect()), palette["record"])
        painter.end()


class RecordSheet(Sheet):
    editable = False

    def __init__(self, studio):
        super().__init__(None, tr("Bilgisayarın sesi kaydediliyor"), 380)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.studio, self.blocks, self.level, self.loud, self.listener = studio, [], 0.0, False, None
        self.time = QLabel(clock(0))
        self.time.setProperty("title", True)
        self.meter = LevelMeter()
        self.note = muted(tr("Şimdi sesi çal, bitince Bitir düğmesine bas. Mikrofon dinlenmez."))
        self.note.setWordWrap(True)
        for control in (self.time, self.meter, self.note):
            self.body.addWidget(control)
        self.stop_btn = button(tr("Bitir"), self.accept, primary=True, glyph="stop")
        self.buttons(button(tr("Vazgeç"), self.reject), self.stop_btn)
        self.timer = QTimer(self, interval=BEAT, timeout=self.beat)

    def receive(self, samples):
        self.blocks.append(samples)
        self.level = max(self.level, float(np.abs(samples).max())) if len(samples) else self.level

    def record(self):
        self.listener = Listener(self.receive).listen()
        self.timer.start()
        try:
            kept = self.exec() == self.DialogCode.Accepted
        finally:
            self.timer.stop()
            self.listener.stop()
        return np.concatenate(self.blocks) if kept and self.blocks else None

    def beat(self):
        spent, level, self.level = time.perf_counter() - self.listener.began, self.level, 0.0
        self.time.setText(clock(spent))
        self.meter.add(level)
        if level > .001 and not self.loud:
            self.loud = True
            self.note.setText(tr("Ses geliyor. Bitince Bitir düğmesine bas."))
        elif not self.loud and spent > HUSH:
            self.note.setText(tr("Henüz ses gelmedi. Sesi çal, sayfanın veya uygulamanın sesi kapalı mı diye bak."))
        if spent >= LONGEST:
            self.accept()

    def mousePressEvent(self, event):
        if self.windowHandle():
            self.windowHandle().startSystemMove()

    def showEvent(self, event):
        super().showEvent(event)
        area = (self.studio.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        self.move(area.right() - self.width() - SPACE, area.bottom() - self.height() - SPACE)


class Player:
    def __init__(self):
        self.folder, self.began, self.length = None, None, 0

    def play(self, samples):
        import winsound
        self.stop()
        self.folder = self.folder or tempfile.TemporaryDirectory(prefix="rpa-sound-", ignore_cleanup_errors=True)
        path = Path(self.folder.name) / "ses.wav"
        write_sound(path, samples)
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        self.began, self.length = time.perf_counter(), len(samples) / RATE

    def stop(self):
        if self.began is not None:
            import winsound
            winsound.PlaySound(None, 0)
            self.began = None

    def place(self):
        return None if self.began is None or time.perf_counter() - self.began >= self.length else time.perf_counter() - self.began


class SoundWave(QWidget):
    trimmed = Signal(float, float)

    def __init__(self):
        super().__init__()
        self.levels, self.length, self.start, self.end, self.place, self.held = None, 0, 0, 0, None, ""
        self.setMinimumSize(scaled(220), scaled(150))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setAccessibleName(tr("Sesin görünümü"))
        explain_with(self, tr("Baştaki ve sondaki çizgiyi sürükleyerek yalnız aranacak bölümü bırak."))

    def show_sound(self, samples, start, end):
        self.length = 0 if samples is None else len(samples) / RATE
        self.start, self.end, self.place, self.held = start, min(end, self.length), None, ""
        self.levels = None
        if self.length:
            parts = np.array_split(np.abs(samples), min(len(samples), 1200))
            self.levels = np.array([part.max() for part in parts])
            self.levels /= max(self.levels.max(), 1e-6)
        self.update()

    def area(self):
        return QRectF(self.rect()).adjusted(EDGE, EDGE, -EDGE, -EDGE)

    def spot(self, moment):
        area = self.area()
        return area.left() + area.width() * moment / max(self.length, .001)

    def paintEvent(self, event):
        palette, painter, area = colors(), QPainter(self), self.area()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(palette["line"]), 1))
        painter.setBrush(QColor(palette["input"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 10, 10)
        if self.levels is None:
            painter.setPen(QColor(palette["muted"]))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("Ses dosyası bulunamadı"))
            painter.end()
            return
        pace = scaled(BAR + GAP)
        count = max(1, int(area.width() // pace))
        levels = [float(part.max()) if len(part) else 0 for part in np.array_split(self.levels, count)]
        inside = [self.start <= (index + .5) / count * self.length <= self.end for index in range(count)]
        for kept, tone in ((False, "line"), (True, "focus")):
            paint_bars(painter, [(area.left() + index * pace, level) for index, level in enumerate(levels) if inside[index] == kept], area, palette[tone])
        for moment in (self.start, self.end):
            place = self.spot(moment)
            painter.setPen(QPen(QColor(palette["text"]), 2))
            painter.drawLine(QPointF(place, area.top()), QPointF(place, area.bottom()))
            painter.setBrush(QColor(palette["text"]))
            painter.drawEllipse(QPointF(place, area.top()), scaled(4), scaled(4))
        if self.place is not None:
            painter.setPen(QPen(QColor(palette["next"]), 2))
            place = self.spot(self.start + self.place)
            painter.drawLine(QPointF(place, area.top()), QPointF(place, area.bottom()))
        painter.end()

    def near(self, x):
        far = {"start": abs(x - self.spot(self.start)), "end": abs(x - self.spot(self.end))}
        name = min(far, key=far.get)
        return name if self.levels is not None and far[name] <= scaled(GRIP) else ""

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.held = self.near(event.position().x())

    def mouseMoveEvent(self, event):
        x = event.position().x()
        if not self.held:
            self.setCursor(Qt.CursorShape.SizeHorCursor if self.near(x) else Qt.CursorShape.ArrowCursor)
            return
        area = self.area()
        moment = max(0, min(self.length, (x - area.left()) / area.width() * self.length))
        if self.held == "start":
            self.start = min(moment, self.end - SHORTEST)
        else:
            self.end = max(moment, self.start + SHORTEST)
        self.update()

    def mouseReleaseEvent(self, event):
        if self.held:
            self.held = ""
            self.trimmed.emit(round(max(0, self.start), 2), round(min(self.length, self.end), 2))
