import threading

from PySide6.QtCore import QElapsedTimer, QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QSlider, QToolTip, QWidget

from app.language import tr
from app.projects.run_history import drop_films, film_of
from app.ui.components.picture_view import Curtain, ElidedCaption
from app.ui.components.player import Player
from app.ui.components.sheet import ask, notify
from app.ui.components.theme import colors, scaled
from app.ui.components.widgets import button, glyph_button, muted, set_glyph
from automation.hearing import RATE
from automation.messages import explain
from automation.reporting import chapters
from automation.video_writer import sound_of

JUMP, BEAT, NEAR, SPEEDS = 5, 25, 24, (1, 2, 4, .5)
LEAD, FAINT = 1, 1e-3


def whole(seconds):
    return max(1, round(seconds))


def clock(seconds):
    whole = max(0, int(seconds))
    return "{:02d}:{:02d}".format(*divmod(whole, 60))


class FilmReader(QObject):
    opened = Signal(int, float, QSize)
    shown = Signal(int, QImage)
    failed = Signal()

    def __init__(self, path, band=0):
        super().__init__()
        self.band = band
        self.path, self.wanted, self.over, self.room, self.again = path, 0, False, None, False
        self.bell = threading.Condition()
        self.worker = threading.Thread(target=self.work, daemon=True)

    def start(self):
        self.worker.start()

    def ask(self, index):
        with self.bell:
            self.wanted = index
            self.bell.notify()

    def fit(self, size):
        with self.bell:
            self.room, self.again = size, True
            self.bell.notify()

    def close(self):
        with self.bell:
            self.over = True
            self.bell.notify()
        self.worker.join(3)

    def work(self):
        import cv2
        reader = cv2.VideoCapture(self.path)
        try:
            count, pace = int(reader.get(cv2.CAP_PROP_FRAME_COUNT)), reader.get(cv2.CAP_PROP_FPS)
            if not reader.isOpened() or count < 1 or pace <= 0:
                self.failed.emit()
                return
            self.opened.emit(count, pace, QSize(int(reader.get(cv2.CAP_PROP_FRAME_WIDTH)), int(reader.get(cv2.CAP_PROP_FRAME_HEIGHT)) - self.band))
            place, last = 0, -1
            while True:
                with self.bell:
                    self.bell.wait_for(lambda: self.over or self.again or self.wanted != last)
                    if self.over:
                        return
                    self.again, room = False, self.room
                    last = min(self.wanted, count - 1)
                    self.wanted = last
                if not 0 <= last - place <= NEAR:
                    reader.set(cv2.CAP_PROP_POS_FRAMES, last)
                    place = last
                while place < last and reader.grab():
                    place += 1
                ready, image = reader.read()
                place += 1
                if ready:
                    image = image[:image.shape[0] - self.band]
                    if room and room.width() < image.shape[1]:
                        image = cv2.resize(image, (max(1, room.width()), max(1, room.height())), interpolation=cv2.INTER_AREA)
                    height, width = image.shape[:2]
                    self.shown.emit(last, QImage(image.data, width, height, image.strides[0], QImage.Format.Format_BGR888).copy())
        finally:
            reader.release()


class FilmVoice(QObject):
    loaded = Signal(bool)

    def __init__(self, path):
        super().__init__()
        self.player, self.samples, self.wanted = Player(), None, True
        threading.Thread(target=self.load, args=(path,), daemon=True).start()

    def load(self, path):
        samples = sound_of(path)
        self.samples = samples if samples is not None and len(samples) and float(abs(samples).max()) > FAINT else None
        try:
            self.loaded.emit(self.samples is not None)
        except RuntimeError:
            return

    def play(self, seconds):
        self.stop()
        if self.samples is not None and self.wanted and (rest := self.samples[int(seconds * RATE):]).size:
            self.player.play(rest, lift=False)

    def stop(self):
        self.player.stop()


class FilmScreen(QWidget):
    pressed = Signal()
    left_empty = Signal()
    sized = Signal(QSize)

    def __init__(self):
        super().__init__()
        self.image, self.note, self.natural = QImage(), "", QSize(16, 9)
        self.setMinimumSize(scaled(240), scaled(150))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName(tr("Ekran videosu"))
        self.setMouseTracking(True)

    def show_frame(self, image):
        self.image = image
        self.update()

    def say(self, text):
        self.note = text
        self.update()

    def show_size(self, size):
        self.natural = size
        self.resizeEvent(None)

    def resizeEvent(self, event):
        self.sized.emit((self.placed().size() * self.devicePixelRatioF()).toSize())

    def placed(self):
        size = self.natural
        scale = min(self.width() / size.width(), self.height() / size.height())
        if size.width() > 16:
            scale = min(scale, 1)
        width, height = size.width() * scale, size.height() * scale
        return QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)

    def paintEvent(self, event):
        painter, palette, area = QPainter(self), colors(), self.placed()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        outline = QPainterPath()
        outline.addRoundedRect(area, 6, 6)
        painter.save()
        painter.setClipPath(outline)
        if self.image.isNull():
            painter.setPen(QColor(palette["muted"]))
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter, self.note)
        else:
            painter.drawImage(area, self.image)
        painter.restore()
        painter.setPen(QColor(palette["line"]))
        painter.drawPath(outline)
        painter.end()

    def mouseMoveEvent(self, event):
        inside = self.placed().contains(event.position())
        self.setCursor(Qt.CursorShape.PointingHandCursor if inside else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            (self.pressed if self.placed().contains(event.position()) else self.left_empty).emit()


class Timeline(QSlider):
    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.pace, self.chapters, self.hovered = 1, (), None
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMinimumHeight(scaled(24))
        self.setAccessibleName(tr("Videonun neresinde"))

    def track(self):
        edge = scaled(8)
        return QRectF(edge, self.height() / 2 - 2, max(1, self.width() - 2 * edge), 4)

    def spot(self, value):
        area = self.track()
        return area.left() + area.width() * min(1, max(0, value) / max(1, self.maximum()))

    def value_at(self, x):
        area = self.track()
        return round(min(1, max(0, (x - area.left()) / area.width())) * self.maximum())

    def chapter(self, value):
        begun = [item for item in self.chapters if item[0] * self.pace <= value + .5]
        return next((item for item in reversed(begun) if value + .5 < item[3] * self.pace), begun[-1] if begun else None)

    def neighbour(self, value, direction):
        places = sorted({round(item[0] * self.pace) for item in self.chapters})
        if direction > 0:
            return next((place for place in places if place > value), None)
        return next((place for place in reversed(places) if place < value - self.pace), 0)

    def paintEvent(self, event):
        painter, palette, area = QPainter(self), colors(), self.track()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        now = self.spot(self.value())
        for color, right in ((palette["line"], area.right()), (palette["focus"], now)):
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(QRectF(area.left(), area.top(), max(0, right - area.left()), area.height()), 2, 2)
        last = None
        for moment, _, failed, _ in self.chapters:
            x = self.spot(moment * self.pace)
            if not failed and last is not None and x - last < 5:
                continue
            last = x
            painter.setBrush(QColor(palette["error" if failed else "muted"]))
            high = scaled(14) if failed else scaled(8)
            painter.drawRoundedRect(QRectF(x - (1.5 if failed else 1), area.center().y() - high / 2, 3 if failed else 2, high), 1, 1)
        size = scaled(7) if self.isSliderDown() or self.hovered is not None else scaled(6)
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
        found = self.chapter(self.hovered)
        QToolTip.showText(event.globalPosition().toPoint(), "  ·  ".join(filter(None, (clock(self.hovered / self.pace), found[1] if found else ""))), self)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self.setSliderDown(False)
            self.update()

    def leaveEvent(self, event):
        self.hovered = None
        self.update()


class FilmBox(Curtain):
    inset = .04

    def __init__(self, parent, path, title, chapters=(), start=None, band=0):
        self.picture, self.erased = FilmScreen(), False
        self.erase_btn = glyph_button("trash", tr("Videoyu sil"), self.erase)
        super().__init__(parent, title, self.picture, (self.erase_btn,))
        self.count, self.pace, self.speed, self.playing = 0, 1, 1, False
        self.start_at = 0 if start is None else max(0, start - LEAD)
        self.from_frame, self.since, self.beat = 0, QElapsedTimer(), QTimer(self)
        self.beat.setInterval(BEAT)
        self.beat.timeout.connect(self.tick)
        self.line = Timeline()
        self.line.chapters = tuple(sorted(chapters))
        self.play_btn = glyph_button("run", tr("Oynat (Boşluk)"), self.toggle)
        self.back_btn = glyph_button("rewind", tr("{} saniye geri (Sol ok)", JUMP), lambda: self.jump(-JUMP))
        self.next_btn = glyph_button("forward", tr("{} saniye ileri (Sağ ok)", JUMP), lambda: self.jump(JUMP))
        self.voice = FilmVoice(path)
        self.voice.loaded.connect(self.show_voice)
        self.voice_btn = glyph_button("audio", tr("Sesi kapat"), self.toggle_voice)
        self.voice_btn.hide()
        self.speed_btn = button("1×", self.change_speed, quiet=True)
        self.speed_btn.setToolTip(tr("Oynatma hızı"))
        self.speed_btn.setAccessibleName(tr("Oynatma hızı"))
        self.time = muted("00:00 / 00:00")
        self.place = ElidedCaption()
        self.former_btn = glyph_button("left", tr("Önceki adım (Yukarı ok)"), lambda: self.step(-1))
        self.later_btn = glyph_button("right", tr("Sonraki adım (Aşağı ok)"), lambda: self.step(1))
        row = QHBoxLayout()
        row.setSpacing(6)
        for control in (self.back_btn, self.play_btn, self.next_btn):
            row.addWidget(control)
        row.addWidget(self.line, 1)
        row.addWidget(self.time)
        row.addWidget(self.voice_btn)
        row.addWidget(self.speed_btn)
        for control in (self.play_btn, self.back_btn, self.next_btn, self.voice_btn, self.speed_btn, self.erase_btn, self.former_btn, self.later_btn):
            control.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.layout().addLayout(row)
        told = QHBoxLayout()
        told.setSpacing(scaled(10))
        told.addStretch()
        for control in (self.former_btn, self.place, self.later_btn):
            control.setVisible(bool(self.line.chapters))
            told.addWidget(control)
        told.addStretch()
        self.layout().addLayout(told)
        self.place.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.controls = (self.play_btn, self.back_btn, self.next_btn, self.speed_btn, self.former_btn, self.later_btn, self.line)
        for control in self.controls:
            control.setEnabled(False)
        self.picture.pressed.connect(self.toggle)
        self.picture.left_empty.connect(self.reject)
        self.line.sliderPressed.connect(self.hold)
        self.line.sliderReleased.connect(self.resume)
        self.line.valueChanged.connect(self.moved)
        self.finished.connect(self.leave)
        self.reader = FilmReader(path, band if chapters else 0)
        self.reader.opened.connect(self.ready)
        self.picture.sized.connect(self.reader.fit)
        self.reader.shown.connect(lambda _, image: self.picture.show_frame(image))
        self.reader.failed.connect(lambda: self.picture.say(tr("Video açılamadı.")))
        self.setFocus()
        self.reader.start()

    def ready(self, count, pace, size):
        self.picture.show_size(size)
        self.count, self.pace, self.line.pace = count, pace, pace
        self.line.setRange(0, count - 1)
        for control in self.controls:
            control.setEnabled(True)
        self.line.setValue(min(count - 1, round(self.start_at * pace)))
        self.moved(self.line.value())
        self.toggle()

    def moved(self, value):
        self.reader.ask(value)
        length = self.count / self.pace
        self.time.setText(f"{clock(whole(length) if value >= self.count - 1 else value / self.pace)} / {clock(whole(length))}")
        found = self.line.chapter(value)
        self.place.setText(found[1] if found else "")
        self.place.setStyleSheet(f"color: {colors()['error' if found and found[2] else 'text']};")

    def show_playing(self, playing):
        self.playing = playing
        set_glyph(self.play_btn, "pause" if playing else "run")
        text = tr("Duraklat (Boşluk)") if playing else tr("Oynat (Boşluk)")
        self.play_btn.setToolTip(text)
        self.play_btn.setAccessibleName(text)

    def toggle(self):
        if not self.count:
            return
        if not self.playing and self.line.value() >= self.count - 1:
            self.line.setValue(0)
        self.show_playing(not self.playing)
        self.resume()

    def resume(self):
        self.from_frame = self.line.value()
        if self.playing and self.speed == 1:
            self.voice.play(self.from_frame / self.pace)
        else:
            self.voice.stop()
        self.since.start()
        self.beat.start() if self.playing else self.beat.stop()

    def hold(self):
        self.beat.stop()
        self.voice.stop()

    def show_voice(self, present):
        self.voice_btn.setVisible(present)
        if present and self.playing:
            self.resume()

    def toggle_voice(self):
        self.voice.wanted = not self.voice.wanted
        text = tr("Sesi kapat") if self.voice.wanted else tr("Sesi aç")
        set_glyph(self.voice_btn, "audio" if self.voice.wanted else "mute")
        self.voice_btn.setToolTip(text)
        self.voice_btn.setAccessibleName(text)
        self.resume()

    def tick(self):
        wanted = self.from_frame + int(self.since.elapsed() / 1000 * self.pace * self.speed)
        self.line.setValue(wanted)
        if wanted >= self.count - 1:
            self.show_playing(False)
            self.hold()

    def go(self, value):
        if self.count:
            self.line.setValue(value)
            self.resume()

    def step(self, direction):
        place = self.line.neighbour(self.line.value(), direction)
        if place is not None:
            self.go(place)

    def jump(self, seconds):
        self.go(self.line.value() + round(seconds * self.pace))

    def change_speed(self):
        self.speed = SPEEDS[(SPEEDS.index(self.speed) + 1) % len(SPEEDS)]
        self.speed_btn.setText(f"{self.speed:g}×".replace(".", ","))
        self.resume()

    def erase(self):
        if self.playing:
            self.toggle()
        if confirm_erase(self):
            self.erased = True
            self.accept()

    def leave(self):
        self.hold()
        self.reader.close()

    def keyPressEvent(self, event):
        act = {Qt.Key.Key_Space: self.toggle, Qt.Key.Key_Left: lambda: self.jump(-JUMP), Qt.Key.Key_Right: lambda: self.jump(JUMP),
               Qt.Key.Key_Up: lambda: self.step(-1), Qt.Key.Key_Down: lambda: self.step(1),
               Qt.Key.Key_Home: lambda: self.go(0), Qt.Key.Key_End: lambda: self.go(self.count - 1)}.get(event.key())
        act() if act else super().keyPressEvent(event)


def confirm_erase(parent, count=1):
    return ask(parent, tr("Videoyu sil"), tr("Ekran videosu silinsin mi? Sonuç ve ekran görüntüleri kalır.") if count == 1 else tr("{} ekran videosu silinsin mi? Sonuçlar ve ekran görüntüleri kalır.", count),
               tr("Sil"), tr("Vazgeç"), detail=tr("Bu işlem geri alınamaz."), danger=True)


def watch(parent, project, case, title, step=None):
    path = film_of(project, case)
    if not path:
        notify(parent, tr("Ekran videosu"), tr("Video yerinde yok. Silinmiş veya başka bir klasöre taşınmış olabilir."))
        return False
    erased = show_film(parent, path, title or case.get("name") or tr("Ekran videosu"), chapters(case), (step or {}).get("at"), case.get("band") or 0)
    if erased:
        try:
            drop_films(project, [case["video"]])
        except OSError as exc:
            notify(parent, tr("Video silinemedi"), explain(exc))
            return False
    return erased


def film_choice(parent, project, case, title, step):
    ready = step and step.get("at") is not None and film_of(project, case)
    return ((tr("Videoda göster"), lambda: watch(parent, project, case, title, step), "video"),) if ready else ()


def show_film(parent, path, title, chapters=(), start=None, band=0):
    box = FilmBox(parent, path, title, chapters, start, band)
    box.exec()
    box.setParent(None)
    box.deleteLater()
    return box.erased
