import ctypes
import sys
import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from app.browser.browser_session import flag, screen
from app.browser.browser_targets import monitors
from app.journal import LOG
from app.language import tr
from app.ui.components.screen_overlay import HIDDEN, UNSEEN, target_screens
from app.ui.components.theme import colors, draw_icon, scaled
from automation.labels import span, status_label
from automation.messages import explain
from automation.step_aside import come_back, put_away, stamp

WIDTH, SIDE, TOP, LONGEST, PATIENCE, BEAT = 400, 14, 11, 300, 1, 250
LINGER, LINGER_FAILED = 3000, 8000
FAILED = {"FAIL", "ERROR", "BLOCKED"}
ALIVE = {}


def one_line(text):
    return " ".join(str(text or "")[:LONGEST * 4].split())[:LONGEST]


def unseen(handle):
    if sys.platform != "win32":
        return False
    try:
        user, found, window = ctypes.windll.user32, ctypes.c_uint32(), ctypes.c_void_p(int(handle))
        user.SetWindowTextW(window, None)
        return bool(user.SetWindowDisplayAffinity(window, HIDDEN) and user.GetWindowDisplayAffinity(window, ctypes.byref(found)) and found.value == HIDDEN)
    except (AttributeError, OSError):
        return False


def chosen_screen(device):
    screens = target_screens()
    work = next((item["work"] for item in monitors() if device and item["device"] == device), None)
    wanted = next((item for item in screens if work and item.geometry().contains(work[0], work[1])), None)
    primary = QGuiApplication.primaryScreen()
    return wanted or (primary if primary in screens else screens[0])


class RunCard(QWidget):
    gone = Signal()

    def __init__(self, settings):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        for attribute in (Qt.WidgetAttribute.WA_TranslucentBackground, Qt.WidgetAttribute.WA_ShowWithoutActivating, Qt.WidgetAttribute.WA_TransparentForMouseEvents):
            self.setAttribute(attribute)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setProperty(UNSEEN, True)
        key = id(self)
        ALIVE[key] = self
        self.destroyed.connect(lambda *_: QTimer.singleShot(0, lambda: ALIVE.pop(key, None)))
        self.settings, self.off, self.area = settings, True, None
        self.beat = QTimer(self, interval=BEAT)
        self.beat.timeout.connect(self.tick)
        self.returning = QTimer(self, interval=120)
        self.returning.timeout.connect(lambda: come_back(int(self.winId())))
        self.leaving = QTimer(self, singleShot=True)
        self.leaving.timeout.connect(self.leave)
        self.reset()

    def reset(self):
        self.order, self.total, self.steps, self.step, self.name = 1, 1, 0, 0, ""
        self.main, self.note, self.tone, self.glyph, self.awaits, self.limit = "", "", "focus", "run", "", 0
        self.since, self.begun, self.count, self.ended = None, time.monotonic(), "", False
        self.failure, self.outcomes = "", []

    def begin(self):
        self.leave()
        self.reset()
        self.off = not flag(self.settings, "run_card")

    def follow(self, event):
        if self.off:
            return
        try:
            if change := getattr(self, f"on_{event.get('type')}", None):
                change(event)
                self.present()
        except Exception:
            LOG.exception("Run card")
            self.off = True
            self.leave()

    def on_case_start(self, event):
        self.order, self.total, self.steps = int(event.get("order") or 1), int(event.get("total") or 1), int(event.get("size") or 0)
        self.name, self.step, self.begun, self.failure = one_line(event.get("name")), 0, time.monotonic(), ""
        self.count, self.area = "", None
        self.doing(tr("Test başlıyor"))

    def on_step_start(self, event):
        index = event.get("index")
        self.step = index if isinstance(index, int) else self.step
        self.doing(one_line(event.get("description")), event.get("awaits"), event.get("limit"))

    def doing(self, text, awaits="", limit=0):
        self.main, self.note, self.tone, self.glyph, self.ended = text, "", "focus", "run", False
        self.awaits, self.limit, self.since = one_line(awaits), float(limit or 0), time.monotonic()
        self.leaving.stop()
        self.beat.start()

    def on_waiting(self, event):
        if self.ended or not self.name:
            return
        self.awaits = one_line(event.get("awaits"))
        self.since = self.since or time.monotonic()
        self.tick()

    def on_step_end(self, event):
        self.since, self.awaits, self.limit, self.note = None, "", 0, ""
        self.tone, self.glyph = "focus", "run"
        if event.get("status") in FAILED and not self.failure:
            self.failure = one_line(explain(event.get("message") or ""))

    def on_state(self, event):
        if not self.name or self.ended:
            return
        if event.get("state") == "PAUSED":
            self.beat.stop()
            self.note, self.tone, self.glyph = tr("Durakta bekliyor"), "next", "pause"
        elif self.glyph == "pause":
            self.note, self.tone, self.glyph = "", "focus", "run"
            self.since = time.monotonic()
            self.beat.start()

    def on_case_end(self, event):
        status = event.get("status")
        self.outcomes.append(status)
        self.name = one_line(event.get("name")) or self.name
        self.conclude(status, {"PASS": tr("Test geçti"), "CANCELLED": tr("Test durduruldu")}.get(status, tr("Test kaldı") if status in FAILED else status_label(status)))
        if status in FAILED:
            self.note = self.failure or one_line(explain(event.get("message") or ""))
        else:
            self.count = span(event.get("duration") or time.monotonic() - self.begun)

    def conclude(self, status, text):
        self.beat.stop()
        self.main, self.note, self.since, self.awaits, self.ended = text, "", None, "", True
        self.tone, self.glyph = {"PASS": ("success", "check")}.get(status, ("error", "close") if status in FAILED else ("muted", "stop"))

    def on_finished(self, event):
        status = event.get("status")
        if len(self.outcomes) > 1:
            passed, failed = self.outcomes.count("PASS"), sum(item in FAILED for item in self.outcomes)
            self.name, self.step, self.count = tr("{} test bitti", len(self.outcomes)), 0, span(event.get("duration") or 0)
            self.conclude(status, " · ".join(filter(None, (passed and tr("{} geçti", passed), failed and tr("{} kaldı", failed)))) or status_label(status))
        elif not self.outcomes:
            self.conclude(status, tr("Test durduruldu") if status == "CANCELLED" else tr("Test kaldı"))
        if event.get("message"):
            self.note = one_line(explain(event["message"]))
        self.leaving.start(LINGER_FAILED if status in FAILED else LINGER)

    def tick(self):
        if self.since is None or self.ended or self.glyph == "pause":
            return
        passed = time.monotonic() - self.since
        if passed < PATIENCE:
            return
        clock = f"{int(passed)} / {span(self.limit)}" if 0 < passed <= self.limit else span(passed)
        note = f"{self.awaits or tr('Sürüyor')} · {clock}"
        if note != self.note:
            self.note, self.tone, self.glyph = note, "next" if self.awaits else "focus", "clock" if self.awaits else "run"
            self.present()

    def steps_aside(self):
        if sys.platform != "win32" or not stamp(int(self.winId())):
            return False
        self.returning.start()
        return True

    def stay_gone(self):
        if not self.isVisible():
            put_away(int(self.winId()))

    def leave(self):
        self.beat.stop()
        if self.returning.isActive():
            self.returning.stop()
            for delay in (150, 600):
                QTimer.singleShot(delay, self, self.stay_gone)
        self.leaving.stop()
        self.hide()
        self.gone.emit()

    def dismiss(self):
        if isValid(self):
            self.off = True
            self.leave()
            self.deleteLater()

    def finish(self):
        if not self.leaving.isActive():
            self.leave()

    def heading(self):
        return " · ".join(filter(None, (tr("Test {} / {}", self.order, self.total) if self.total > 1 and not self.count else "", self.name)))

    def place(self):
        if self.count or not self.step:
            return self.count
        return tr("Adım {} / {}", self.step, self.steps) if self.step <= self.steps else tr("Adım {}", self.step)

    def share(self):
        return min(1, self.step / self.steps) if self.steps and self.step and not self.ended else None

    def fonts(self):
        small, strong = QFont(self.font()), QFont(self.font())
        small.setPixelSize(max(10, scaled(14)))
        strong.setPixelSize(max(11, scaled(16)))
        strong.setWeight(QFont.Weight.Bold)
        return small, strong

    def present(self):
        if not self.name:
            return
        small, strong = map(QFontMetricsF, self.fonts())
        height = 2 * TOP + small.height() + strong.height() + 4 + (small.height() + 2 if self.note else 0) + (10 if self.share() is not None else 0)
        area = self.area = self.area or chosen_screen(screen(self.settings)).availableGeometry()
        width = min(scaled(WIDTH), area.width() - 40)
        self.setGeometry(area.x() + (area.width() - width) // 2, area.bottom() - round(height) - 14, width, round(height))
        if not self.isVisible():
            if not unseen(self.winId()) and not self.steps_aside():
                self.off = True
                return
            self.show()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            self.draw(painter)
        except Exception:
            LOG.exception("Run card")
            self.off = True
            QTimer.singleShot(0, self, self.leave)
        finally:
            painter.end()

    def draw(self, painter):
        palette, (small, strong) = colors(), self.fonts()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(palette["ring"]), 1))
        painter.setBrush(QColor(palette["panel"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 11, 11)
        inside, top = self.width() - 2 * SIDE, float(TOP)
        lines, tone = QFontMetricsF(small), QColor(palette[self.tone])
        icon = round(lines.height())
        draw_icon(painter, self.glyph, palette[self.tone], SIDE, QRectF(SIDE, top, icon, icon), icon)
        place, left = self.place(), SIDE + icon + 7
        taken = lines.horizontalAdvance(place) + 10 if place else 0

        def write(text, font, color, x, width, align=Qt.AlignmentFlag.AlignLeft):
            metrics = QFontMetricsF(font)
            painter.setFont(font)
            painter.setPen(QColor(color))
            painter.drawText(QRectF(x, top, width, metrics.height()), align | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine,
                             metrics.elidedText(text, Qt.TextElideMode.ElideRight, width))
            return metrics.height()

        write(place, small, palette["muted"], self.width() - SIDE - taken, taken, Qt.AlignmentFlag.AlignRight)
        top += write(self.heading(), small, palette["muted"], left, max(0, self.width() - SIDE - left - taken)) + 4
        top += write(self.main, strong, tone if self.ended else palette["text"], SIDE, inside)
        if self.note:
            top += 2
            text, dot, clock = self.note.rpartition(" · ") if self.since is not None else (self.note, "", "")
            tail = dot + clock
            text = lines.elidedText(text, Qt.TextElideMode.ElideRight, inside - lines.horizontalAdvance(tail) - 2) if tail else text
            top += write(text + tail, small, palette["muted"] if self.ended else tone, SIDE, inside)
        if (share := self.share()) is not None:
            painter.setPen(Qt.PenStyle.NoPen)
            for color, width in ((palette["surface"], inside), (tone, inside * share)):
                painter.setBrush(QColor(color))
                painter.drawRoundedRect(QRectF(SIDE, top + 7, max(3, width), 3), 1.5, 1.5)
