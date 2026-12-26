import re
import unittest

from app.bootstrap import ROOT, prepare
prepare()

from PySide6.QtWidgets import QApplication, QWidget

from app.ui.components.buttons import ToolButton
from app.ui.components.theme import COLORS, ICONS, icon_source, load_typography, stylesheet
from app.ui.components.widgets import button, glyph_button


def margins(widget):
    image = widget.grab().toImage()
    ratio, edge = image.devicePixelRatio(), round(4 * image.devicePixelRatio())
    ground = image.pixelColor(edge, image.height() // 2)
    dots = [(x, y) for y in range(edge, image.height() - edge) for x in range(edge, image.width() - edge)
            if sum(abs(a - b) for a, b in zip(image.pixelColor(x, y).getRgb()[:3], ground.getRgb()[:3])) > 70]
    columns, rows = [x for x, _ in dots], [y for _, y in dots]
    return [value / ratio for value in (min(columns), image.width() - 1 - max(columns), min(rows), image.height() - 1 - max(rows))]


class IconTests(unittest.TestCase):
    def test_every_named_icon_exists(self):
        from app.ui.steps.operation_picker import GLYPHS
        from automation.operations import SECTIONS
        used = {*GLYPHS.values(), *(glyph for _, glyph in SECTIONS.values())}
        for path in (ROOT / "app/ui").rglob("*.py"):
            used.update(re.findall(r"""(?:(?<!\[)glyph=|icon\(|icon_pixmap\(|set_glyph\([\w.]+, )"([a-z_]+)\"""", path.read_text(encoding="utf-8")))
        self.assertEqual(sorted(used - set(ICONS)), [])


class ButtonTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        load_typography(self.app)
        self.host = QWidget()
        self.host.setStyleSheet(stylesheet())
        self.addCleanup(self.host.close)

    def place(self, widget, width=0):
        widget.setParent(self.host)
        widget.ensurePolished()
        widget.resize(width or widget.sizeHint().width(), widget.sizeHint().height())
        return widget

    def assertCentered(self, widget, *, vertical=True):
        left, right, top, bottom = margins(widget)
        self.assertLessEqual(abs(left - right), 2, (widget.text(), left, right))
        if vertical:
            self.assertLessEqual(abs(top - bottom), 1.5, (widget.text(), top, bottom))

    def test_text_and_glyphs_sit_in_the_middle(self):
        for flags in ({}, {"primary": True}, {"quiet": True}, {"outline": True}):
            for width in (0, 220):
                self.assertCentered(self.place(button("HEH", lambda: None, **flags), width))
                for glyph in ("arrow", "run", "pick", "target", "add", "close"):
                    self.assertCentered(self.place(button("HEH", lambda: None, glyph=glyph, **flags), width))
        for glyph in ("settings", "more", "add", "close", "tabs", "up", "run"):
            self.assertCentered(self.place(glyph_button(glyph, glyph, lambda: None)))

    def test_tabs_are_centered_and_long_text_never_touches_the_edge(self):
        tab = ToolButton()
        tab.setText("HEH")
        tab.setProperty("nav", True)
        self.assertCentered(self.place(tab))
        narrow = self.place(button("Uzun bir düğme yazısı", lambda: None, glyph="add"), 90)
        self.assertTrue(narrow.content_rects()[2].endswith("…"))
        self.assertGreaterEqual(min(margins(narrow)[:2]), 7)

    def test_every_glyph_can_be_measured(self):
        from app.ui.components.buttons import ink
        for name in ICONS:
            left, top, width, height = ink(name)
            self.assertGreater(width, 0, name)
            self.assertLess(abs(left + width / 2 - .5), .035, name)
            self.assertLess(abs(top + height / 2 - .5), .035, name)

    def test_grey_icons_carry_the_accent_and_coloured_ones_stay_plain(self):
        self.assertIn(COLORS["next"], icon_source("scan", COLORS["muted"]))
        self.assertNotIn(COLORS["next"], icon_source("scan", COLORS["focus"]))
        self.assertNotIn(COLORS["next"], icon_source("scan", COLORS["faint"]))
