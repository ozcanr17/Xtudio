"""Offline typography, Studio palettes and toolbar icons."""
import re
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

SHARED = {"next": "#F5C04A", "next_text": "#1D1705", "record": "#FF8C75", "record_text": "#2A0B05"}
PALETTES = {
    "Dark": {**SHARED, "chrome": "#14161D", "bg": "#1A1D26", "panel": "#222632", "surface": "#2C3140",
             "input": "#171A22", "line": "#3D4457", "text": "#EEF0F5", "muted": "#AEB5C6", "faint": "#767E92",
             "focus": "#9CBCFF", "selection": "#2A385C", "error": "#FF8C75", "error_bg": "#46272A",
             "success": "#83D9A8", "success_bg": "#1E3B30", "logo": "#F5C04A", "string": "#F5C04A"},
    "Light": {**SHARED, "chrome": "#DFE3EC", "bg": "#ECEFF5", "panel": "#FFFFFF", "surface": "#F0F2F7",
              "input": "#FFFFFF", "line": "#C3CAD8", "text": "#1A1E2A", "muted": "#525A6C", "faint": "#8C94A5",
              "focus": "#1D51BC", "selection": "#DDE7FD", "error": "#AE2F1B", "error_bg": "#FBE2DD",
              "success": "#19683F", "success_bg": "#DBF1E4", "logo": "#8A5A00", "string": "#7A5200"},
}


def theme_name():
    app = QApplication.instance()
    return (app.property("studio_theme") if app else None) or "Dark"


def colors():
    return PALETTES[theme_name()]


def scaled(value):
    app = QApplication.instance()
    return round(value * ((app.property("studio_scale") if app else None) or 100) / 100)


_fonts_loaded = False
SCALES = (85, 100, 110, 125, 150)
DEFAULT_WINDOW = (1280, 720)


DEFAULT_FONT_SIZE = 14


def load_typography(app, size=DEFAULT_FONT_SIZE, scale=100, medium=False):
    global _fonts_loaded
    if not _fonts_loaded:
        for path in (Path(__file__).resolve().parents[1] / "assets" / "fonts").glob("*.ttf"):
            QFontDatabase.addApplicationFont(str(path))
        _fonts_loaded = True
    family = "Noto Sans" if "Noto Sans" in QFontDatabase.families() else "Segoe UI"
    font = QFont(family)
    font.setWeight(QFont.Weight.Medium if medium else QFont.Weight.Normal)
    font.setPixelSize(round(size * scale / 100))
    app.setFont(font)


def apply_palette(app, theme):
    colors = PALETTES[theme]
    app.setProperty("studio_theme", theme)
    palette = QPalette()
    for role, key in {
        QPalette.ColorRole.Window: "panel", QPalette.ColorRole.Base: "input",
        QPalette.ColorRole.AlternateBase: "panel", QPalette.ColorRole.WindowText: "text",
        QPalette.ColorRole.Text: "text", QPalette.ColorRole.Button: "surface",
        QPalette.ColorRole.ButtonText: "text", QPalette.ColorRole.PlaceholderText: "muted",
        QPalette.ColorRole.Highlight: "selection", QPalette.ColorRole.HighlightedText: "text",
        QPalette.ColorRole.ToolTipBase: "panel", QPalette.ColorRole.ToolTipText: "text",
        QPalette.ColorRole.Link: "focus",
    }.items():
        palette.setColor(role, QColor(colors[key]))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(colors["muted"]))
    app.setPalette(palette)


FRAME = "M3 8V3h5M16 3h5v5M21 16v5h-5M8 21H3v-5"
FIELD = "M3 7h18v10H3z"
ICONS = {
    "logo": FRAME + "M8.5 8.5l7 7M15.5 8.5l-7 7", "arrow": "M5 12h13M13 7l5 5-5 5",
    "scan": FRAME + "M3 12h18", "target": FRAME + "M12 11a1 1 0 1 0 0 2 1 1 0 0 0 0-2",
    "live": "M12 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4M7 7a7 7 0 0 0 0 10M17 7a7 7 0 0 1 0 10",
    "pick": "M6 4l13 7-6 2-2 6z", "up": "M12 19V6M7 11l5-5 5 5", "down": "M12 5v13M7 13l5 5 5-5",
    "check": "M5 12l5 5 9-10", "close": "M6 6l12 12M18 6L6 18", "minimize": "M6 12h12",
    "maximize": "M6 6h12v12H6z", "restore": "M5 9h10v10H5zM9 9V5h10v10h-4", "add": "M12 5v14M5 12h14",
    "run": "M8 5l11 7-11 7z", "stop": "M7 7h10v10H7z", "pause": "M8 5v14M16 5v14",
    "record": "M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10",
    "more": "M5 12h.1M12 12h.1M19 12h.1",
    "clock": "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16M12 8v4l3 2",
    "right": "M9 5l7 7-7 7", "expand": "M5 9l7 7 7-7",
    "settings": "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6M10 3h4l.6 2.6 2 1.2 2.6-.8 2 3.4-2 1.9v2.4l2 1.9-2 3.4-2.6-.8"
                "-2 1.2L14 21h-4l-.6-2.6-2-1.2-2.6.8-2-3.4 2-1.9v-2.4l-2-1.9 2-3.4 2.6.8 2-1.2z",
    "site": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M3 12h18M12 3c4 4 4 14 0 18M12 3c-4 4-4 14 0 18",
    "page": "M6 3h8l4 4v14H6zM14 3v4h4", "dialog": "M3 4h18v16H3zM8 9h8v7H8z", "group": "M3 6h6l2 3h10v10H3z",
    "textbox": FIELD + "M7 10v4", "button": FIELD + "M9 12h6", "combobox": FIELD + "M13 11l2 2 2-2",
    "link": "M10 14l4-4M9 9l-3 3a3.6 3.6 0 0 0 5 5l3-3M15 15l3-3a3.6 3.6 0 0 0-5-5l-3 3",
    "image": "M3 5h18v14H3zM3 17l6-6 4 4 3-3 5 5", "video": "M3 5h18v14H3zM10 9l5 3-5 3z", "text": "M5 6h14M12 6v13",
    "project": "M3 6h6l2 3h10v10H3z", "open": "M3 6h6l2 3h10v10H3zM3 13h18", "save": "M4 4h13l3 3v13H4zM8 4v5h7V4M8 20v-6h8v6",
    "capture": "M3 7h4l2-3h6l2 3h4v12H3zM12 10a3 3 0 1 0 0 6 3 3 0 0 0 0-6",
    "debug": "M8 8h8v7l-4 4-4-4zM9 8V5h6v3M4 9l4 2M20 9l-4 2M4 18l4-3M20 18l-4-3",
}
ICONS["inspect"] = ICONS["pick"]


@lru_cache(maxsize=512)
def icon_pixmap(name, color, size=18, weight=1.75):
    ratio = 2
    pixmap = QPixmap(size * ratio, size * ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    source = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{ICONS[name]}" fill="none" '
              f'stroke="{color}" stroke-width="{weight}" stroke-linecap="square" stroke-linejoin="miter"/></svg>')
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(source.encode("ascii"))).render(painter, QRectF(pixmap.rect()))
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def icon(name, color, disabled=None, size=18):
    result = QIcon(icon_pixmap(name, color, size))
    result.addPixmap(icon_pixmap(name, disabled or color, size), QIcon.Mode.Disabled)
    return result


def stylesheet(theme, scale=100, size=DEFAULT_FONT_SIZE):
    c = PALETTES[theme]
    small, control = max(10, size - 1), size + 22
    style = f"""
    QWidget {{ color: {c['text']}; font-family: "Noto Sans", "Segoe UI"; font-size: {size}px; }}
    QPlainTextEdit[mono="true"] {{ font-family: "Noto Sans Mono", "Consolas"; font-size: {small}px; }}
    QMainWindow, QDialog, QWidget#studioShell {{ background: {c['bg']}; }}
    QFrame[panel="true"] {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 6px; }}
    QWidget#studioCaption, QWidget#studioFooter {{ background: {c['chrome']}; }}
    QWidget[bar="true"] {{ border-bottom: 1px solid {c['line']}; }}
    QToolButton {{ padding: 0 10px; min-height: {control - 4}px; border: 1px solid transparent; border-radius: 5px;
        background: transparent; color: {c['muted']}; font-weight: 500; }}
    QToolButton:hover {{ background: {c['surface']}; color: {c['text']}; }}
    QToolButton:checked {{ background: {c['selection']}; border-color: {c['focus']}; color: {c['text']}; }}
    QToolButton::menu-indicator {{ image: none; width: 0; }}
    QToolButton[captionButton="true"] {{ min-width: 48px; max-width: 48px; min-height: 52px; max-height: 52px;
        padding: 0; border: 0; border-radius: 0; }}
    QToolButton[captionClose="true"]:hover {{ background: {c['error_bg']}; }}
    QToolButton[nav="true"] {{ min-height: 46px; max-height: 46px; padding: 0 18px; border: 0; border-radius: 0;
        border-top: 3px solid transparent; border-bottom: 3px solid transparent; }}
    QToolButton[nav="true"]:hover {{ background: transparent; }}
    QToolButton[nav="true"]:checked {{ background: {c['bg']}; border-top: 3px solid {c['focus']};
        border-bottom: 3px solid {c['bg']}; font-weight: 600; }}
    QToolButton#projectMenu {{ font-size: {small}px; font-weight: 400; }}
    QToolButton:focus {{ border: 1px solid {c['focus']}; }}
    QToolButton[captionButton="true"]:focus, QToolButton[nav="true"]:focus {{ border: 2px solid {c['focus']}; }}
    QMenu {{ background: {c['panel']}; border: 1px solid {c['line']}; padding: 4px; }}
    QMenu::item {{ padding: 7px 28px 7px 12px; border-radius: 4px; }}
    QMenu::item:selected {{ background: {c['selection']}; }}
    QMenu::item:disabled {{ color: {c['muted']}; }}
    QMenu::separator {{ height: 1px; background: {c['line']}; margin: 4px 8px; }}
    QToolTip {{ background: {c['panel']}; color: {c['text']}; border: 1px solid {c['line']}; padding: 4px; }}
    QDockWidget::title {{ background: {c['bg']}; color: {c['muted']}; padding: 8px; border: 1px solid {c['line']}; }}
    QMainWindow::separator {{ background: {c['line']}; width: 3px; height: 3px; }}
    QSplitter::handle {{ background: transparent; }}
    QSplitter::handle:hover {{ background: {c['focus']}; }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {c['input']}; border: 1px solid {c['line']};
        border-radius: 5px; padding: 0 11px; min-height: {control}px; selection-background-color: {c['selection']};
        selection-color: {c['text']}; }}
    QPlainTextEdit, QTextBrowser {{ background: {c['input']}; border: 1px solid {c['line']}; border-radius: 5px;
        padding: 6px 8px; selection-background-color: {c['selection']}; selection-color: {c['text']}; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {{
        border-color: {c['focus']}; }}
    QLineEdit[invalid="true"] {{ border-color: {c['error']}; }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {c['muted']}; border-style: dashed; }}
    QComboBox::drop-down {{ border: 0; width: 28px; }}
    QComboBox::down-arrow {{ image: url(ICONS/expand-{theme.lower()}.svg); width: 14px; height: 14px; }}
    QComboBox QLineEdit {{ border: 0; padding: 0; background: transparent; }}
    QComboBox QAbstractItemView {{ background: {c['panel']}; border: 1px solid {c['line']}; outline: 0;
        selection-background-color: {c['selection']}; selection-color: {c['text']}; }}
    QTreeWidget, QTableWidget, QListWidget {{ background: transparent; border: 0; gridline-color: {c['line']};
        alternate-background-color: transparent; outline: 0; selection-background-color: {c['selection']};
        selection-color: {c['text']}; }}
    QTreeWidget::item, QListWidget::item {{ min-height: 31px; padding: 0 4px; }}
    QTreeWidget::item:hover, QListWidget::item:hover, QTableWidget::item:hover {{ background: {c['surface']}; }}
    QTreeWidget::item:selected, QListWidget::item:selected, QTableWidget::item:selected {{
        background: {c['selection']}; color: {c['text']}; }}
    QTreeWidget::branch {{ background: transparent; }}
    QTreeWidget::branch:selected {{ background: {c['selection']}; }}
    QTreeWidget::branch:has-children:open {{ image: url(ICONS/expand-{theme.lower()}.svg); padding: 4px; }}
    QTreeWidget::branch:has-children:closed {{ image: url(ICONS/right-{theme.lower()}.svg); padding: 4px; }}
    QWidget[toolrow="true"] {{ border-top: 1px solid {c['line']}; }}
    QFrame[divider="true"] {{ background: {c['line']}; border: 0; }}
    QFrame[card="true"] {{ background: {c['surface']}; border: 0; border-radius: 6px; }}
    QFrame[card="true"] QPushButton {{ border-color: {c['muted']}; }}
    QFrame[card="true"] QPushButton[quiet="true"] {{ border-color: transparent; }}
    QWidget[badge="success"] {{ background: {c['success_bg']}; border-radius: 4px; }}
    QWidget[badge="error"] {{ background: {c['error_bg']}; border-radius: 4px; }}
    QWidget[badge="running"] {{ background: {c['selection']}; border-radius: 4px; }}
    QLabel[badge="success"], QLabel[badge="error"], QLabel[badge="muted"], QLabel[badge="running"] {{ padding: 5px 12px; font-weight: 500; }}
    QLabel#caseTitle {{ font-size: {size + 6}px; font-weight: 700; }}
    QPushButton[segment="first"] {{ border-top-right-radius: 0; border-bottom-right-radius: 0; }}
    QPushButton[segment="last"] {{ border-top-left-radius: 0; border-bottom-left-radius: 0; }}
    QPushButton[chip="true"] {{ min-height: {control - 4}px; padding: 0 11px; }}
    QPushButton[chip="true"]:focus {{ padding: 0 10px; }}
    QTreeWidget[framed="true"] {{ border: 1px solid {c['line']}; border-radius: 4px; }}
    QListWidget[inset="true"] {{ padding: 6px; }}
    QPushButton[stage="true"] {{ min-height: {control - 6}px; padding: 0 12px; }}
    QPushButton[stage="true"]:checked {{ background: {c['selection']}; border: 1px solid {c['focus']}; color: {c['text']}; }}
    #completionPopup {{ background: {c['surface']}; border: 1px solid {c['line']}; border-radius: 5px; }}
    #completionPopup QTreeWidget {{ background: transparent; border: 0; }}
    #completionPopup QTreeWidget::item {{ min-height: {control - 4}px; padding: 0 12px; }}
    QPlainTextEdit[flat="true"] {{ border: 0; border-radius: 0; }}
    QWidget[badge="muted"] {{ background: {c['surface']}; border-radius: 4px; }}
    QLabel[number="true"] {{ background: {c['surface']}; color: {c['muted']}; border-radius: 4px; font-weight: 600; }}
    QLabel[number="true"][current="true"] {{ background: {c['selection']}; color: {c['focus']}; }}
    QLabel[lead="true"] {{ color: {c['muted']}; font-size: {size + 1}px; }}
    QLineEdit[mono="true"], QListWidget[mono="true"] {{ font-family: "Noto Sans Mono", "Consolas"; }}
    QPushButton[disclosure="true"] {{ text-align: left; min-height: 44px; border-radius: 0; color: {c['text']}; }}
    QTableWidget[steps="true"]::item {{ padding: 0; }}
    QWidget[recording="true"] {{ background: {c['error_bg']}; }}
    QPushButton[danger="true"] {{ color: {c['error']}; }}
    QTableWidget::item {{ padding: 4px 8px; border-bottom: 1px solid {c['line']}; }}
    QHeaderView::section {{ background: {c['panel']}; color: {c['muted']}; border: 0;
        border-bottom: 1px solid {c['line']}; padding: 6px 8px; font-size: {small}px; }}
    QTabWidget::pane {{ border: 0; border-top: 1px solid {c['line']}; }}
    QTabWidget#editors::pane {{ border: 0; }}
    QListWidget::item:disabled {{ color: {c['muted']}; background: transparent; }}
    QTabBar::tab {{ color: {c['muted']}; border: 0; border-bottom: 2px solid transparent; padding: 8px 12px; }}
    QTabBar::tab:selected {{ color: {c['text']}; border-bottom: 2px solid {c['focus']}; }}
    QPushButton {{ border: 1px solid {c['line']}; border-radius: 5px; background: {c['surface']};
        min-height: {control}px; padding: 0 13px; font-weight: 500; }}
    QPushButton:hover {{ border-color: {c['muted']}; }}
    QPushButton:checked, QPushButton[active="true"] {{ background: {c['selection']}; border-color: {c['focus']}; }}
    QPushButton[outline="true"] {{ border-color: {c['focus']}; color: {c['focus']}; }}
    QPushButton[quiet="true"] {{ background: transparent; border-color: transparent; color: {c['muted']}; }}
    QPushButton[quiet="true"]:hover {{ background: {c['surface']}; color: {c['text']}; }}
    QPushButton[primary="true"] {{ background: {c['next']}; border-color: {c['next']}; color: {c['next_text']};
        font-weight: 600; }}
    QPushButton[record="true"] {{ background: {c['record']}; border-color: {c['record']}; color: {c['record_text']};
        font-weight: 600; }}
    QPushButton[primary="true"]:hover, QPushButton[record="true"]:hover {{ border-color: {c['text']}; }}
    QPushButton:disabled {{ color: {c['muted']}; background: transparent; border: 1px dashed {c['line']}; }}
    QPushButton[quiet="true"]:disabled {{ border-color: transparent; color: {c['faint']}; }}
    QPushButton:focus {{ border: 2px solid {c['focus']}; padding: 0 12px; }}
    QPushButton[glyph="true"] {{ min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px; padding: 0; }}
    QCheckBox {{ spacing: 10px; min-height: 32px; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {c['muted']}; border-radius: 3px;
        background: {c['input']}; }}
    QCheckBox::indicator:checked {{ background: {c['focus']}; border-color: {c['focus']}; image: url(ICONS/check-{theme.lower()}.svg); }}
    QCheckBox:disabled {{ color: {c['muted']}; }}
    QCheckBox::indicator:disabled {{ background: transparent; border: 1px dashed {c['muted']}; }}
    QCheckBox:focus {{ color: {c['focus']}; }}
    QLabel[heading="true"] {{ font-size: {size + 1}px; font-weight: 600; }}
    QLabel#objectTitle, QLabel[title="true"] {{ font-size: {size + 10}px; font-weight: 700; }}
    QLabel[hero="true"] {{ font-size: {size + 16}px; font-weight: 700; }}
    QLabel[brand="true"] {{ font-size: {size + 1}px; font-weight: 600; }}
    QLabel[stage="true"], QLabel[strong="true"] {{ font-weight: 500; }}
    QLabel[error="true"] {{ color: {c['error']}; }}
    QLabel[muted="true"] {{ color: {c['muted']}; font-size: {small}px; }}
    QScrollArea, QScrollArea > QWidget > QWidget[scrollBody="true"] {{ background: transparent; border: 0; }}
    QScrollBar:vertical {{ width: 10px; background: transparent; }}
    QScrollBar:horizontal {{ height: 10px; background: transparent; }}
    QScrollBar::handle {{ background: {c['line']}; min-height: 24px; min-width: 24px; border-radius: 4px; margin: 1px; }}
    QScrollBar::handle:hover {{ background: {c['muted']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    """
    style = style.replace("ICONS/", (Path(__file__).resolve().parents[1] / "assets" / "icons").as_posix() + "/")
    return re.sub(r"(?<![\w.])(\d+)px", lambda match: f"{round(int(match[1]) * scale / 100)}px", style)
