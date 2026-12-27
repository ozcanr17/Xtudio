import numpy as np
from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from app.language import tr
from app.ui.components.placement import explain_with
from app.ui.components.preview import read_pixmap
from app.ui.components.theme import colors, scaled
from app.ui.components.widgets import glyph_button, muted
from automation.aim import read_mark

CLOSEST, STEP, WHEEL, INSET = 8, 1.25, 1.0015, .1
CHIP, LABEL, SMALL, RINGS, CALM = 215, .014, 8, 14, 3
MARKS = {"found": ("logo", ""), "expected": ("end", tr("Burada aranıyordu"))}


class PictureView(QWidget):
    opened = Signal()
    left_empty = Signal()

    def __init__(self, path, free=False):
        super().__init__()
        self.free = free
        self.load(path)
        self.setMinimumSize(scaled(240), scaled(150))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(tr("Ekran görüntüsü"))
        self.setCursor(Qt.CursorShape.ArrowCursor if free else Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(free)
        if not free:
            explain_with(self, tr("Büyütmek için tıkla"))

    def load(self, path):
        self.path, self.mark, self.levels = path, read_mark(path), [read_pixmap(path)]
        self.note = None
        self.zoom, self.center, self.held = 0, QPointF(), None
        self.update()

    @property
    def size_of(self):
        return QSize(max(1, self.levels[0].width()), max(1, self.levels[0].height()))

    @property
    def actual(self):
        return 1 / self.devicePixelRatioF()

    @property
    def fitting(self):
        size = self.size_of
        whole = min(self.width() / size.width(), self.height() / size.height())
        return min(whole, max(1, self.actual)) if self.free else whole

    @property
    def scale(self):
        return self.zoom or self.fitting

    def sizeHint(self):
        return QSize(scaled(640), scaled(380))

    def level(self, scale):
        wanted = 0
        while scale * self.devicePixelRatioF() * 2 ** (wanted + 1) <= 1 and wanted < 3:
            wanted += 1
        while len(self.levels) <= wanted:
            last = self.levels[-1]
            self.levels.append(last.scaled(max(1, last.width() // 2), max(1, last.height() // 2), Qt.AspectRatioMode.IgnoreAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation))
        return self.levels[wanted]

    def placed(self):
        size, scale = self.size_of, self.scale
        width, height = size.width() * scale, size.height() * scale
        center = self.center if self.zoom else QPointF(size.width() / 2, size.height() / 2)
        left = (self.width() - width) / 2 if width <= self.width() else min(0, max(self.width() - width, self.width() / 2 - center.x() * scale))
        slack = self.height() - height
        top = (0 if slack < scaled(40) else slack / 2) if height <= self.height() else min(0, max(self.height() - height, self.height() / 2 - center.y() * scale))
        return QRectF(left, top, width, height)

    def look(self, scale, anchor=None):
        anchor = anchor or QPointF(self.width() / 2, self.height() / 2)
        area = self.placed()
        point = (anchor - area.topLeft()) / self.scale
        scale = min(CLOSEST, scale)
        self.zoom = 0 if scale <= self.fitting else scale
        self.center = point - (anchor - QPointF(self.width() / 2, self.height() / 2)) / self.scale
        self.settle()

    def settle(self):
        area = self.placed()
        self.center = (QPointF(self.width() / 2, self.height() / 2) - area.topLeft()) / self.scale
        self.update()

    def fit(self):
        self.zoom = 0
        self.settle()

    def marked(self):
        size, (x, y, width, height) = self.size_of, self.mark["box"]
        return QRectF(x * size.width(), y * size.height(), width * size.width(), height * size.height())

    def paintEvent(self, event):
        painter, palette, area = QPainter(self), colors(), self.placed()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        outline = QPainterPath()
        outline.addRoundedRect(QRectF(self.rect()).intersected(area), 6, 6)
        painter.save()
        painter.setClipPath(outline)
        pixmap = self.level(self.scale)
        if pixmap.isNull():
            painter.restore()
            painter.setPen(QColor(palette["muted"]))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("Görsel açılamadı."))
            painter.end()
            return
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.scale < self.actual * 3)
        painter.drawPixmap(area, pixmap, QRectF(pixmap.rect()))
        if self.mark:
            self.paint_mark(painter, palette, area)
        painter.restore()
        painter.setPen(QColor(palette["line"]))
        painter.drawPath(outline)
        painter.end()

    def paint_mark(self, painter, palette, area):
        tone, label = MARKS[self.mark["kind"]]
        box, scale = self.marked(), self.scale
        shown = QRectF(area.left() + box.left() * scale, area.top() + box.top() * scale, box.width() * scale, box.height() * scale).adjusted(-3, -3, 3, 3)
        shown = shown.intersected(area.adjusted(1.5, 1.5, -1.5, -1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for color, width in ((QColor(0, 0, 0, 130), 4.5), (QColor(palette[tone]), 2)):
            pen = QPen(color, width)
            if self.mark["kind"] == "expected" and width == 2:
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawRoundedRect(shown, 4, 4)
        if label:
            self.paint_label(painter, palette, area, label, tone)

    def paint_label(self, painter, palette, area, label, tone):
        font = painter.font()
        if self.note is None:
            size = max(SMALL, round((area.width() * area.height()) ** .5 * LABEL))
            font.setPixelSize(size)
            metrics = QFontMetricsF(font)
            self.note = size / self.scale, self.calmest((metrics.horizontalAdvance(label) + size) / self.scale, metrics.height() * 1.3 / self.scale)
        size, spot = self.note
        scale = self.scale
        chip = QRectF(area.left() + spot.left() * scale, area.top() + spot.top() * scale, spot.width() * scale, spot.height() * scale)
        font.setPixelSize(max(1, round(size * scale)))
        painter.setFont(font)
        shade = QColor(palette[tone]).darker(145)
        shade.setAlpha(CHIP)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shade)
        painter.drawRoundedRect(chip, chip.height() / 4, chip.height() / 4)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, label)

    def calmest(self, width, height):
        size, box, gap = self.size_of, self.marked(), height * .4
        image = self.levels[0].toImage().convertToFormat(QImage.Format.Format_Grayscale8)
        gray = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())[:, :image.width()]
        whole, spots = QRectF(gap, gap, size.width() - 2 * gap, size.height() - 2 * gap), []
        for ring in range(RINGS):
            far = gap + ring * height * .75
            for x in (box.left(), box.right() - width, box.center().x() - width / 2):
                spots += [(ring, x, box.bottom() + far), (ring, x, box.top() - far - height)]
            for y in (box.center().y() - height / 2, box.top(), box.bottom() - height):
                spots += [(ring, box.right() + far, y), (ring, box.left() - far - width, y)]
        best = None
        for ring, x, y in spots:
            spot = QRectF(x, y, width, height)
            if not whole.contains(spot):
                continue
            patch = gray[int(y - gap / 2):int(y + height + gap / 2) + 1, int(x - gap / 2):int(x + width + gap / 2) + 1]
            busy = float(patch.std())
            if busy < CALM:
                return spot
            if best is None or busy < best[0]:
                best = busy, spot
        return best[1] if best else QRectF(gap, gap, width, height)

    def wheelEvent(self, event):
        if not self.free:
            event.ignore()
            return
        self.look(self.scale * WHEEL ** event.angleDelta().y(), event.position())
        event.accept()

    def show_cursor(self, point):
        inside = self.free and self.placed().contains(point)
        self.setCursor(Qt.CursorShape.PointingHandCursor if not self.free else Qt.CursorShape.ArrowCursor if not inside else
                       Qt.CursorShape.ClosedHandCursor if self.held is not None else Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if not self.free:
            self.opened.emit()
        elif self.placed().contains(event.position()):
            self.held = event.position()
            self.show_cursor(event.position())
        else:
            self.left_empty.emit()

    def mouseMoveEvent(self, event):
        if self.held is not None and self.zoom:
            self.center -= (event.position() - self.held) / self.scale
            self.held = event.position()
            self.settle()
        self.show_cursor(event.position())

    def mouseReleaseEvent(self, event):
        self.held = None
        self.show_cursor(event.position())

    def mouseDoubleClickEvent(self, event):
        if self.free and self.placed().contains(event.position()):
            self.fit() if self.zoom else self.look(max(self.actual, self.fitting * 2), event.position())

    def keyPressEvent(self, event):
        act = {Qt.Key.Key_Return: self.opened.emit, Qt.Key.Key_Space: self.opened.emit}.get(event.key()) if not self.free else {Qt.Key.Key_Plus: lambda: self.look(self.scale * STEP), Qt.Key.Key_Minus: lambda: self.look(self.scale / STEP), Qt.Key.Key_0: self.fit}.get(event.key())
        act() if act else super().keyPressEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.note = None
        self.settle()


class ElidedCaption(QLabel):
    def __init__(self):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setProperty("strong", True)
        self.setMinimumWidth(1)


class Curtain(QDialog):
    inset = INSET

    def __init__(self, parent, title, view, controls=()):
        super().__init__(parent.window())
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(title)
        layout, row = QVBoxLayout(self), QHBoxLayout()
        self.caption = ElidedCaption()
        self.caption.setText(title)
        row.addWidget(self.caption, 1)
        for control in (*controls, glyph_button("close", tr("Kapat"), self.reject)):
            row.addWidget(control)
        layout.addLayout(row)
        layout.addWidget(view, 1)

    def showEvent(self, event):
        area = client_area(self.parentWidget())
        self.setGeometry(area)
        across, down = round(area.width() * self.inset), round(area.height() * self.inset)
        self.layout().setContentsMargins(across + 28, down + 10, across + 28, down + 12)
        super().showEvent(event)

    def paintEvent(self, event):
        painter, shade = QPainter(self), QColor(colors()["chrome"])
        shade.setAlpha(238)
        painter.fillRect(event.rect(), shade)
        painter.end()

    def mousePressEvent(self, event):
        self.reject()


class Lightbox(Curtain):
    def __init__(self, parent, path, title, shots=()):
        self.shots = list(shots) or [(path, title)]
        self.place = next((index for index, shot in enumerate(self.shots) if shot[0] == path), 0)
        many = len(self.shots) > 1
        self.view = PictureView(path, True)
        self.back_btn = glyph_button("left", tr("Önceki adımın görüntüsü (Sol ok)"), lambda: self.go(-1))
        self.next_btn = glyph_button("right", tr("Sonraki adımın görüntüsü (Sağ ok)"), lambda: self.go(1))
        super().__init__(parent, title, self.view, (self.back_btn, self.next_btn))
        for control in (self.back_btn, self.next_btn):
            control.setVisible(many)
        self.view.left_empty.connect(self.reject)
        self.hint = muted(tr("Sol ve sağ okla adımlar arasında gez. Tekerlekle yakınlaştır, kapatmak için Esc’ye bas.") if many else tr("Tekerlekle yakınlaştır, sürükleyerek gezin. Kapatmak için dışına tıkla veya Esc’ye bas."))
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.layout().addWidget(self.hint)
        self.view.setFocus()
        self.go(0)

    def go(self, change):
        self.place = max(0, min(self.place + change, len(self.shots) - 1))
        path, title = self.shots[self.place]
        if path != self.view.path:
            self.view.load(path)
        self.setWindowTitle(title)
        self.caption.setText(title + (f"   {self.place + 1} / {len(self.shots)}" if len(self.shots) > 1 else ""))
        self.back_btn.setEnabled(self.place > 0)
        self.next_btn.setEnabled(self.place < len(self.shots) - 1)

    def keyPressEvent(self, event):
        change = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        self.go(change) if change else super().keyPressEvent(event)


def client_area(window):
    return QRect(window.mapToGlobal(QPoint(0, 0)), window.size())


def show_image(parent, path, title, shots=()):
    box = Lightbox(parent, path, title, shots)
    box.exec()
    box.setParent(None)
    box.deleteLater()
