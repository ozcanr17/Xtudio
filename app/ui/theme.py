"""Offline typography, Studio palettes and toolbar icons."""
import re
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPen, QPixmap

PALETTES = {
    "Dark": {"bg": "#11171d", "panel": "#192229", "surface": "#26363f", "input": "#141c22",
             "line": "#303e48", "text": "#e8eff2", "muted": "#a6b6c1", "accent": "#68d5b6",
             "accent_text": "#092922", "selection": "#20413c", "error": "#ff9aa4"},
    "Light": {"bg": "#eff5f4", "panel": "#ffffff", "surface": "#e5efed", "input": "#f7faf9",
              "line": "#c5d5d2", "text": "#172a2a", "muted": "#48605e", "accent": "#137459",
              "accent_text": "#ffffff", "selection": "#d5eee6", "error": "#a52e3d"},
}

_fonts_loaded = False
SCALES = (85, 100, 110, 125, 150)
DEFAULT_WINDOW = (1280, 720)


def load_typography(app, size=13, scale=100, medium=False):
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
    palette = QPalette()
    for role, key in {
        QPalette.ColorRole.Window: "panel", QPalette.ColorRole.Base: "input",
        QPalette.ColorRole.AlternateBase: "panel", QPalette.ColorRole.WindowText: "text",
        QPalette.ColorRole.Text: "text", QPalette.ColorRole.Button: "surface",
        QPalette.ColorRole.ButtonText: "text", QPalette.ColorRole.PlaceholderText: "muted",
        QPalette.ColorRole.Highlight: "selection", QPalette.ColorRole.HighlightedText: "text",
        QPalette.ColorRole.ToolTipBase: "panel", QPalette.ColorRole.ToolTipText: "text",
        QPalette.ColorRole.Link: "accent",
    }.items():
        palette.setColor(role, QColor(colors[key]))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(colors["muted"]))
    app.setPalette(palette)

ICONS = {
    "project": [[(2,6),(7,6),(9,8),(18,8),(18,16),(2,16),(2,6)],[(3,5),(3,4),(9,4),(11,6)]],
    "open": [[(2,6),(7,6),(9,8),(18,8),(16,16),(2,16),(2,6)],[(2,11),(17,11)]],
    "save": [[(3,3),(15,3),(17,5),(17,17),(3,17),(3,3)],[(6,3),(6,8),(13,8),(13,3)],
             [(6,17),(6,12),(14,12),(14,17)]],
    "add": [[(4,10),(16,10)],[(10,4),(10,16)]],
    "inspect": [[(3,3),(13,8),(9,9),(8,14),(3,3)],[(11,12),(16,17)],[(13,3),(17,3),(17,7)]],
    "capture": [[(3,6),(6,6),(7,4),(13,4),(14,6),(17,6),(17,16),(3,16),(3,6)],
                [(7,11),(8,8),(12,8),(13,11),(12,14),(8,14),(7,11)]],
    "record": [[(10,4),(14,6),(16,10),(14,14),(10,16),(6,14),(4,10),(6,6),(10,4)]],
    "run": [[(6,4),(16,10),(6,16),(6,4)]],
    "debug": [[(6,7),(14,7),(14,13),(10,16),(6,13),(6,7)],[(7,7),(7,4),(13,4),(13,7)],
              [(3,8),(6,10)],[(14,10),(17,8)],[(3,14),(6,12)],[(14,12),(17,14)]],
    "pause": [[(7,4),(7,16)],[(13,4),(13,16)]],
    "stop": [[(5,5),(15,5),(15,15),(5,15),(5,5)]],
    "minimize": [[(5,10),(15,10)]],
    "maximize": [[(5,5),(15,5),(15,15),(5,15),(5,5)]],
    "restore": [[(5,8),(12,8),(12,15),(5,15),(5,8)],[(8,5),(15,5),(15,12)]],
    "close": [[(5,5),(15,15)],[(15,5),(5,15)]],
    "settings": [[(8,3),(12,3),(13,6),(16,6),(17,9),(15,11),(16,14),(13,16),(11,15),
                  (9,17),(6,15),(6,12),(3,11),(4,7),(7,6),(8,3)],
                 [(8,10),(10,8),(12,10),(10,12),(8,10)]],
}


def icon(name, color):
    pixmap = QPixmap(40, 40)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(2)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(color), 1.45, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    for stroke in ICONS[name]:
        painter.drawPolyline([QPointF(x, y) for x, y in stroke])
    painter.end()
    return QIcon(pixmap)


def stylesheet(theme, scale=100, size=13):
    c = PALETTES[theme]
    style = f"""
    QWidget {{ color: {c['text']}; }}
    QMainWindow, QDialog, QWidget#workspace {{ background: {c['bg']}; }}
    QFrame[panel="true"] {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 9px; }}
    QWidget[strip="true"] {{ background: {c['panel']}; border-bottom: 1px solid {c['line']}; }}
    QMenuBar, QToolBar, QStatusBar, QDockWidget::title {{ background: {c['bg']}; }}
    QMenuBar {{ padding: 2px 4px; }}
    QMenuBar::item {{ padding: 5px 9px; }}
    QToolBar {{ border: 0; border-bottom: 1px solid {c['line']}; spacing: 8px; padding: 6px 10px; }}
    QToolBar::separator {{ background: {c['line']}; width: 1px; margin: 3px 6px; }}
    QToolButton {{ padding: 5px 8px; border: 1px solid transparent; border-radius: 4px; }}
    QWidget#studioCaption {{ background: {c['bg']}; }}
    QWidget#captionDivider {{ background: {c['line']}; }}
    QToolButton[captionButton="true"] {{ min-width: 31px; max-width: 31px; min-height: 27px;
        padding: 0; border-radius: 4px; background: transparent; }}
    QToolButton[captionButton="true"]::menu-indicator {{ image: none; }}
    QToolButton[captionButton="true"]:hover {{ background: {c['surface']}; }}
    QToolButton[captionClose="true"]:hover {{ background: #71323d; border-color: #71323d; }}
    QToolButton:hover, QPushButton:hover {{ background: {c['surface']}; border-color: {c['accent']}; }}
    QToolButton:disabled, QPushButton:disabled, QLabel:disabled {{ color: {c['muted']}; }}
    QMenu {{ background: {c['panel']}; border: 1px solid {c['line']}; padding: 4px; }}
    QMenu::item {{ padding: 5px 26px 5px 11px; }}
    QMenu::item:selected, QMenuBar::item:selected {{ background: {c['selection']}; }}
    QDockWidget {{ titlebar-close-icon: none; }}
    QDockWidget::title {{ color: {c['muted']}; padding: 8px; border: 1px solid {c['line']}; }}
    QMainWindow::separator, QSplitter::handle {{ background: {c['line']}; width: 3px; height: 3px; }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextBrowser {{
        background: {c['input']}; border: 1px solid {c['line']}; padding: 3px 8px; border-radius: 6px;
        selection-background-color: {c['selection']}; }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ min-height: {max(17, size + 3)}px; }}
    QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {c['accent']}; }}
    QTreeWidget, QTableWidget, QListWidget {{ background: {c['input']}; border: 1px solid {c['line']};
        border-radius: 5px; gridline-color: {c['line']}; alternate-background-color: {c['panel']}; outline: 0;
        selection-background-color: {c['selection']}; selection-color: {c['text']}; }}
    QTreeWidget::item, QListWidget::item {{ min-height: {size + 11}px; padding: 2px 5px; }}
    QTableWidget::item {{ padding: 4px; }}
    QHeaderView::section {{ background: {c['surface']}; color: {c['muted']}; border: 0;
        border-right: 1px solid {c['line']}; padding: 6px; }}
    QTabWidget::pane {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 6px; }}
    QTabWidget#mainPages::pane {{ background: {c['bg']}; border: 0; }}
    QFrame#objectEmpty {{ background: {c['input']}; border: 1px solid {c['line']}; border-radius: 7px; }}
    QTreeWidget#objectTree {{ background: {c['panel']}; border-color: transparent; }}
    QTreeWidget#objectTree::item {{ padding: 1px 3px; min-height: {size + 11}px; }}
    QTreeWidget#objectTree QHeaderView::section {{ background: {c['panel']}; padding: 4px 5px;
        border: 0; border-bottom: 1px solid {c['line']}; }}
    QTabBar::tab {{ background: {c['bg']}; color: {c['muted']}; border: 0; padding: 5px 10px;
        font-size: {max(10, size - 1)}px; }}
    QTabBar::tab:selected {{ background: {c['panel']}; color: {c['text']};
        border-bottom: 2px solid {c['accent']}; }}
    QPushButton {{ border: 1px solid {c['line']}; border-radius: 4px; background: {c['panel']};
        min-height: {max(17, size + 2)}px; padding: 3px 9px; font-weight: 600; }}
    QPushButton[primary="true"]:enabled {{ border: 1px solid {c['accent']}; background: {c['accent']};
        color: {c['accent_text']}; font-weight: 650; }}
    QPushButton[primary="true"]:hover, QPushButton[primary="true"]:focus {{ border: 1px solid {c['text']}; }}
    QPushButton:focus, QToolButton:focus, QCheckBox:focus {{ border: 1px solid {c['accent']}; }}
    QPushButton[quiet="true"] {{ background: transparent; border-color: transparent; color: {c['muted']}; }}
    QPushButton[quiet="true"]:hover, QPushButton[quiet="true"]:focus {{ color: {c['text']}; border-color: {c['line']}; }}
    QLabel[heading="true"] {{ font-size: {size + 6}px; font-weight: 700; }}
    QLabel#objectTitle {{ font-size: {size + 9}px; font-weight: 700; }}
    QLabel[hero="true"] {{ font-size: {size + 15}px; font-weight: 700; }}
    QLabel[brand="true"] {{ font-size: {size + 6}px; font-weight: 700; padding: 0 2px; }}
    QLabel[stage="true"] {{ font-weight: 650; color: {c['accent']}; }}
    QLabel[error="true"] {{ color: {c['error']}; }}
    QLabel[muted="true"] {{ color: {c['muted']}; }}
    QStatusBar {{ border-top: 1px solid {c['line']}; }}
    QStatusBar::item {{ border: 0; }}
    QScrollBar:vertical {{ width: 10px; background: {c['bg']}; }}
    QScrollBar:horizontal {{ height: 10px; background: {c['bg']}; }}
    QScrollBar::handle {{ background: {c['line']}; min-height: 18px; min-width: 18px; border-radius: 4px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ background: transparent; width: 0; height: 0; }}
    """
    return re.sub(r"(?<![\w.])(\d+)px", lambda match: f"{round(int(match[1]) * scale / 100)}px", style)
