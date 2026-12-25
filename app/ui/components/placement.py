from PySide6.QtCore import QEvent, QPoint
from PySide6.QtGui import QFontMetricsF
from PySide6.QtWidgets import QApplication, QMenu, QToolTip

TIP_WIDTH, TIP_LINES, MARGIN = 380, 6, 6


def owner_window(widget):
    window = widget.window()
    while isinstance(window, QMenu) and window.parentWidget():
        window = window.parentWidget().window()
    return window


def inside(area, size, corner):
    x = max(area.left() + MARGIN, min(corner.x(), area.right() - size.width() - MARGIN))
    y = max(area.top() + MARGIN, min(corner.y(), area.bottom() - size.height() - MARGIN))
    return QPoint(x, y)


def keep_inside(popup, owner):
    window = owner_window(owner)
    if popup is not window:
        popup.move(inside(window.frameGeometry(), popup.size(), popup.pos()))


def broken_lines(text, metrics, width=TIP_WIDTH, limit=TIP_LINES):
    lines = []
    for paragraph in str(text).splitlines():
        line = ""
        for word in paragraph.split(" "):
            candidate = f"{line} {word}" if line else word
            if metrics.horizontalAdvance(candidate) <= width:
                line = candidate
                continue
            if line:
                lines.append(line)
            while metrics.horizontalAdvance(word) > width:
                cut = next(size for size in range(len(word), 0, -1) if size == 1 or metrics.horizontalAdvance(word[:size]) <= width)
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        lines.append(line)
    return [*lines[:limit - 1], lines[limit - 1] + " …"] if len(lines) > limit else lines


def show_tip(widget, position, text):
    if not text:
        QToolTip.hideText()
        return
    QToolTip.showText(position, "\n".join(broken_lines(text, QFontMetricsF(QToolTip.font()))), widget)
    label = next((item for item in QApplication.topLevelWidgets() if item.inherits("QTipLabel") and item.isVisible()), None)
    if label:
        area, corner = owner_window(widget).frameGeometry(), label.pos()
        if corner.y() + label.height() > area.bottom() - MARGIN:
            corner.setY(position.y() - label.height() - 4)
        label.move(inside(area, label.size(), corner))


class Tipped:
    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            show_tip(self, event.globalPos(), self.toolTip())
            return True
        return super().event(event)
