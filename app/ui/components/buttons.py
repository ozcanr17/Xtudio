from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QIcon, QPainter, QPen
from PySide6.QtWidgets import QPushButton, QStyle, QStyleOptionButton, QStyleOptionToolButton, QToolButton

from app.ui.components.placement import Tipped
from app.ui.components.theme import colors, draw_icon, icon_pixmap

ICON, GAP, SIDE = 16, 7, 11
STEADY = {"right", "expand"}
ROLES = (("live", "success"), ("primary", "next_text"), ("remove", "remove_text"), ("record", "record_text"), ("danger", "error"), ("caution", "next"), ("outline", "focus"))


@lru_cache(maxsize=None)
def ink(name):
    image = icon_pixmap(name, "#FFFFFF", 48).toImage()
    size = image.width()
    dots = [(x, y) for y in range(size) for x in range(size) if image.pixelColor(x, y).alpha() > 60]
    left, right = min(x for x, _ in dots), max(x for x, _ in dots) + 1
    top, bottom = min(y for _, y in dots), max(y for _, y in dots) + 1
    return left / size, top / size, (right - left) / size, (bottom - top) / size


class CenteredContent(Tipped):
    def glyph_size(self):
        return 18 if self.property("tool") else min(ICON, self.iconSize().width())

    def slot(self):
        name = self.property("glyphName")
        if name:
            return self.glyph_size() * (.6 if name in STEADY else ink(name)[2])
        return 0 if self.icon().isNull() else self.glyph_size()

    def caption(self):
        return "" if self.property("iconOnly") else self.text().replace("&&", "&")

    def content_width(self):
        text = self.caption()
        width = QFontMetricsF(self.font()).horizontalAdvance(text) if text else 0
        return width + self.slot() + (GAP if width and self.slot() else 0)

    def ink_role(self):
        if not self.isEnabled():
            return "faint"
        role = next((color for flag, color in ROLES if self.property(flag)), None)
        if role:
            return role
        return "muted" if self.calm() and not self.property("tool") and not self.property("group") and not (self.isChecked() or self.underMouse()) else "text"

    def content_rects(self):
        metrics = QFontMetricsF(self.font())
        ratio = self.devicePixelRatioF()
        slot, text = self.slot(), self.caption()
        room = self.width() - 2 * (4 if not text else 8) - slot - (GAP if slot and text else 0)
        text = metrics.elidedText(text, Qt.TextElideMode.ElideRight, max(0, room) + .5) if text else ""
        advance = metrics.horizontalAdvance(text) if text else 0
        total = advance + slot + (GAP if slot and text else 0)
        left = float(SIDE) if self.property("disclosure") else (self.width() - total) / 2
        middle = self.height() / 2
        baseline = round((middle + metrics.capHeight() / 2) * ratio) / ratio
        icon_box = QRectF(left, middle - self.glyph_size() / 2, slot, self.glyph_size())
        return icon_box, QPointF(left + total - advance, baseline), text

    def paint_content(self, painter):
        color = colors()[self.ink_role()]
        box, origin, text = self.content_rects()
        name, size = self.property("glyphName"), self.glyph_size()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if name:
            left, top, width, height = ink(name)
            draw_icon(painter, name, color, box.center().x() - (left + width / 2) * size,
                      box.translated(0, (.5 - top - height / 2) * size), size)
        elif not self.icon().isNull():
            mode = QIcon.Mode.Normal if self.isEnabled() else QIcon.Mode.Disabled
            painter.drawPixmap(box.topLeft(), self.icon().pixmap(QSize(size, size), self.devicePixelRatioF(), mode))
        if text:
            painter.setFont(self.font())
            painter.setPen(QPen(QColor(color)))
            painter.drawText(origin, text)


class Button(CenteredContent, QPushButton):
    def calm(self):
        return bool(self.property("quiet"))

    def sizeHint(self):
        size = super().sizeHint()
        if self.property("glyph"):
            return size
        return QSize(round(self.content_width() + 2 * SIDE + 2), size.height())

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, event):
        option, painter = QStyleOptionButton(), QPainter(self)
        self.initStyleOption(option)
        option.text, option.icon = "", QIcon()
        self.style().drawControl(QStyle.ControlElement.CE_PushButton, option, painter, self)
        self.paint_content(painter)
        painter.end()


class ToolButton(CenteredContent, QToolButton):
    def calm(self):
        return True

    def caption(self):
        if self.property("nav") or self.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon:
            return self.text().replace("&&", "&")
        return "" if self.slot() else self.text()

    def sizeHint(self):
        size = super().sizeHint()
        if self.property("captionButton") or not self.caption():
            return size
        return QSize(round(self.content_width() + 2 * SIDE + 2), size.height())

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, event):
        option, painter = QStyleOptionToolButton(), QPainter(self)
        self.initStyleOption(option)
        option.text, option.icon = "", QIcon()
        option.features &= ~QStyleOptionToolButton.ToolButtonFeature.HasMenu
        self.style().drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option, painter, self)
        self.paint_content(painter)
        painter.end()
