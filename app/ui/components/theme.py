"""Offline typography, Studio palettes and toolbar icons."""
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer

COLORS = {
    "next": "#F3C875", "next_hover": "#F8D794", "next_text": "#2B2110", "record": "#F4A592", "record_hover": "#F9BBAC", "record_text": "#3A1710",
    "chrome": "#1A1D26", "bg": "#20232D", "panel": "#282C38", "surface": "#333846", "hover": "#3C4252", "input": "#1F222C", "line": "#373C4B",
    "text": "#E8EBF2", "muted": "#B4BCCC", "faint": "#8E96A8", "focus": "#A9C0FA", "ring": "#5F7199", "selection": "#38435F",
    "error": "#F4A592", "error_bg": "#4A3136", "end": "#F2696B", "end_bg": "#5B2529", "success": "#96D9B6", "success_bg": "#28443B", "logo": "#F3C875", "string": "#F3C875",
}
RADIUS = 7
DENSITY = .86
FONT_SIZE = 14
FONT_FAMILIES = ("Roboto", "Noto Sans")
FONT_CHOICES = (("Roboto", "Roboto"), ("Inter", "Inter"), ("Figtree", "Figtree"),
                ("Source Sans 3", "Source Sans 3"), ("Noto Sans", "Noto Sans"), ("Anthropic Sans", "Anthropic Sans"),
                ("Styrene B", "Styrene"))
MONO_FAMILIES = ("Cascadia Mono", "Noto Sans Mono", "Consolas")
DEFAULT_WINDOW = (1280, 720)


def colors():
    return COLORS


def scaled(value):
    return round(value * DENSITY)


def smooth_font(families, size=FONT_SIZE):
    font = QFont()
    font.setFamilies(list(families))
    font.setPixelSize(size)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return font


def font_choices():
    installed = set(QFontDatabase.families())
    return [choice for choice in FONT_CHOICES if choice[0] in installed]


def font_families(chosen=""):
    return (chosen, *(name for name in FONT_FAMILIES if name != chosen)) if chosen in dict(FONT_CHOICES) else FONT_FAMILIES


def load_typography(app, chosen=""):
    if not app.property("studio_fonts"):
        for path in (Path(__file__).resolve().parents[2] / "assets" / "fonts").glob("*.ttf"):
            QFontDatabase.addApplicationFont(str(path))
        app.setProperty("studio_fonts", True)
    app.setFont(smooth_font(font_families(chosen)))


def apply_palette(app):
    for effect in (Qt.UIEffect.UI_FadeTooltip, Qt.UIEffect.UI_AnimateTooltip, Qt.UIEffect.UI_AnimateCombo):
        app.setEffectEnabled(effect, False)
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    palette = QPalette()
    for role, key in {
        QPalette.ColorRole.Window: "panel", QPalette.ColorRole.Base: "input",
        QPalette.ColorRole.AlternateBase: "panel", QPalette.ColorRole.WindowText: "text",
        QPalette.ColorRole.Text: "text", QPalette.ColorRole.Button: "surface",
        QPalette.ColorRole.ButtonText: "text", QPalette.ColorRole.PlaceholderText: "faint",
        QPalette.ColorRole.Highlight: "selection", QPalette.ColorRole.HighlightedText: "text",
        QPalette.ColorRole.ToolTipBase: "panel", QPalette.ColorRole.ToolTipText: "text",
        QPalette.ColorRole.Link: "focus",
    }.items():
        palette.setColor(role, QColor(COLORS[key]))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(COLORS["muted"]))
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
    "menu": "M4 7h16M4 12h16M4 17h16", "tabs": "M3 5h18v14H3zM3 9h18M10 5v4M15 5v4",
    "copy": "M8 8h12v12H8zM16 8V4H4v12h4", "paste": "M8 5H5v16h14V5h-3M9 3h6v4H9z",
    "drop": "M14 5l5 5M12.5 6.5l5 5M15 9l-8 8-3 3-1-1 3-3 8-8M16.500 7.500l2-2a1.800 1.800 0 0 0-2.500-2.500l-2 2",
    "more": "M4 12a1 1 0 1 0 2 0a1 1 0 1 0-2 0M11 12a1 1 0 1 0 2 0a1 1 0 1 0-2 0M18 12a1 1 0 1 0 2 0a1 1 0 1 0-2 0",
    "undo": "M8.5 13.500L4 9l4.500-4.500M4 9h10a5.500 5.500 0 0 1 0 11h-3", "redo": "M15.500 13.500L20 9l-4.500-4.500M20 9H10a5.500 5.500 0 0 0 0 11h3",
    "trash": "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13M10.500 11v5M13.500 11v5", "warning": "M12 4l9 16H3zM12 10v5M12 17.500h.1",
    "help": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M9.500 9.500a2.500 2.500 0 1 1 3.600 2.200c-.8.400-1.100.9-1.100 1.800M12 16.700h.1",
    "clock": "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16M12 8v4l3 2",
    "collapse": "M5 15l7-7 7 7", "right": "M9 5l7 7-7 7", "left": "M15 5l-7 7 7 7", "expand": "M5 9l7 7 7-7",
    "settings": "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6M10 3h4l.6 2.6 2 1.2 2.6-.8 2 3.4-2 1.9v2.4l2 1.9-2 3.4-2.6-.8"
                "-2 1.2L14 21h-4l-.6-2.6-2-1.2-2.6.8-2-3.4 2-1.9v-2.4l-2-1.9 2-3.4 2.6.8 2-1.2z",
    "site": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M3 12h18M12 3c4 4 4 14 0 18M12 3c-4 4-4 14 0 18",
    "page": "M6 3h8l4 4v14H6zM14 3v4h4", "dialog": "M3 4h18v16H3zM8 9h8v7H8z", "group": "M3 6h6l2 3h10v10H3z",
    "textbox": FIELD + "M7 10v4", "button": FIELD + "M9 12h6", "combobox": FIELD + "M13 11l2 2 2-2",
    "link": "M10 14l4-4M9 9l-3 3a3.6 3.6 0 0 0 5 5l3-3M15 15l3-3a3.6 3.6 0 0 0-5-5l-3 3",
    "image": "M3 5h18v14H3zM3 17l6-6 4 4 3-3 5 5", "video": "M3 5h18v14H3zM10 9l5 3-5 3z", "text": "M5 6h14M12 6v13",
    "project": "M3 6h6l2 3h10v10H3z", "open": "M3 6h6l2 3h10v10H3zM3 13h18", "save": "M4 4h13l3 3v13H4zM8 4v5h7V4M8 20v-6h8v6",
    "capture": "M3 7h4l2-3h6l2 3h4v12H3zM12 10a3 3 0 1 0 0 6 3 3 0 0 0 0-6",
    "windows": "M4 6l7-1v6.500H4zM13 4.700L20 4v7.500h-7zM4 13.500h7V20l-7-1zM13 13.500h7V21l-7-.8z", "resize": "M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7", "flag": "M6 21V4h12l-3 4.500 3 4.500H6",
    "keyboard": "M3 6h18v12H3zM7 10h.1M11 10h.1M15 10h.1M17.500 10h.1M8 14h8",
    "debug": "M8 8h8v7l-4 4-4-4zM9 8V5h6v3M4 9l4 2M20 9l-4 2M4 18l4-3M20 18l-4-3",
}
ICONS["inspect"] = ICONS["pick"]


@lru_cache(maxsize=512)
def icon_pixmap(name, color, size=16, weight=1.75):
    ratio = 2
    pixmap = QPixmap(size * ratio, size * ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    edge, joint = ("square", "miter") if name == "logo" else ("round", "round")
    source = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{ICONS[name]}" fill="none" '
              f'stroke="{color}" stroke-width="{weight}" stroke-linecap="{edge}" stroke-linejoin="{joint}"/></svg>')
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(source.encode("ascii"))).render(painter, QRectF(pixmap.rect()))
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def icon(name, color, disabled=None, size=16):
    result = QIcon(icon_pixmap(name, color, size))
    result.addPixmap(icon_pixmap(name, disabled or color, size), QIcon.Mode.Disabled)
    return result


def stylesheet(chosen=""):
    c, size, control = COLORS, FONT_SIZE, 26
    small = size - 1
    mono = ", ".join(f'"{family}"' for family in MONO_FAMILIES)
    text = ", ".join(f'"{family}"' for family in font_families(chosen))
    style = f"""
    QWidget {{ color: {c['text']}; font-family: {text}; font-size: {size}px; }}
    QPlainTextEdit[mono="true"] {{ font-family: {mono}; font-size: {small}px; }}
    QMainWindow, QDialog, QWidget#studioShell {{ background: {c['bg']}; }}
    QFrame[panel="true"] {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 14px; }}
    QWidget#studioCaption, QWidget#studioFooter {{ background: {c['chrome']}; }}
    QWidget[bar="true"] {{ border-bottom: 1px solid {c['line']}; }}
    QToolButton {{ padding: 0 8px; min-height: {control - 2}px; border: 1px solid transparent; border-radius: {RADIUS}px;
        background: transparent; color: {c['muted']}; font-weight: 500; }}
    QToolButton:hover {{ background: {c['surface']}; color: {c['text']}; }}
    QToolButton:checked {{ background: {c['selection']}; border-color: {c['focus']}; color: {c['text']}; }}
    QToolButton::menu-indicator {{ image: none; width: 0; }}
    QToolButton[captionButton="true"] {{ min-width: 42px; max-width: 42px; min-height: 40px; max-height: 40px;
        padding: 0; border: 0; border-radius: 0; }}
    QToolButton[captionClose="true"]:hover {{ background: {c['error_bg']}; }}
    QToolButton[nav="true"] {{ min-height: 26px; max-height: 26px; padding: 0 13px; margin: 6px 2px; border: 1px solid transparent; }}
    QToolButton[nav="true"]:hover {{ background: {c['panel']}; }}
    QToolButton[nav="true"]:checked {{ background: {c['selection']}; border-color: transparent; font-weight: 600; }}
    QToolButton#projectName {{ font-size: {small}px; font-weight: 400; min-height: 24px; }}
    QToolButton:focus {{ border: 1px solid {c['focus']}; }}
    QToolButton[captionButton="true"]:focus {{ border: 1px solid {c['ring']}; }}
    QToolButton[nav="true"]:focus {{ border-color: {c['focus']}; }}
    QMenu {{ background: {c['panel']}; border: 1px solid {c['line']}; padding: 6px; border-radius: 12px; }}
    QMenu::item {{ padding: 6px 14px 6px 10px; border-radius: 7px; }}
    QMenu::item:selected {{ background: {c['selection']}; }}
    QMenu::item:disabled {{ color: {c['muted']}; }}
    QMenu::separator {{ height: 1px; background: {c['line']}; margin: 4px 6px; }}
    QToolTip {{ background: {c['panel']}; color: {c['text']}; border: 1px solid {c['line']}; padding: 5px 7px; }}
    QDockWidget::title {{ background: {c['bg']}; color: {c['muted']}; padding: 8px; border: 1px solid {c['line']}; }}
    QMainWindow::separator {{ background: {c['line']}; width: 3px; height: 3px; }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {c['input']}; border: 1px solid {c['line']};
        border-radius: {RADIUS}px; padding: 0 10px; min-height: {control}px; selection-background-color: {c['selection']};
        selection-color: {c['text']}; }}
    QPlainTextEdit, QTextBrowser {{ background: {c['input']}; border: 1px solid {c['line']}; border-radius: 10px;
        padding: 7px 10px; selection-background-color: {c['selection']}; selection-color: {c['text']}; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {{
        border-color: {c['focus']}; }}
    QLineEdit[invalid="true"] {{ border-color: {c['error']}; }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {c['faint']}; background: transparent; }}
    QComboBox::drop-down {{ border: 0; width: 24px; }}
    QComboBox::down-arrow {{ image: url(ICONS/expand.svg); width: 11px; height: 11px; }}
    QSpinBox::up-button, QSpinBox::down-button {{ width: 22px; border: 0; background: transparent; subcontrol-origin: border; }}
    QSpinBox::up-button {{ subcontrol-position: top right; }}
    QSpinBox::down-button {{ subcontrol-position: bottom right; }}
    QSpinBox::up-arrow {{ image: url(ICONS/collapse.svg); width: 9px; height: 9px; }}
    QSpinBox::down-arrow {{ image: url(ICONS/expand.svg); width: 9px; height: 9px; }}
    QComboBox QLineEdit {{ border: 0; padding: 0; background: transparent; }}
    QComboBox {{ combobox-popup: 0; }}
    QComboBoxPrivateContainer {{ background: transparent; border: 0; }}
    QComboBox QAbstractItemView::item {{ min-height: 28px; padding: 0 8px; border-radius: 5px; }}
    QComboBox QAbstractItemView::item:selected {{ background: {c['selection']}; color: {c['text']}; }}
    QComboBox QAbstractItemView {{ background: {c['panel']}; border: 1px solid {c['ring']}; border-radius: 10px; padding: 5px; outline: 0;
        selection-background-color: {c['selection']}; selection-color: {c['text']}; }}
    QTreeWidget, QTableWidget, QListWidget {{ background: transparent; border: 0; gridline-color: {c['line']};
        alternate-background-color: transparent; outline: 0; selection-background-color: transparent;
        selection-color: {c['text']}; }}
    QTreeWidget::item, QListWidget::item {{ min-height: 28px; padding: 0 6px; border: 0; }}
    QListWidget::item:hover:!selected {{ background: {c['surface']}; border-radius: {RADIUS}px; }}
    QTreeWidget::item:selected, QListWidget::item:selected, QTableWidget::item:selected {{
        background: transparent; color: {c['text']}; }}
    QTreeWidget[roomy="true"]::item {{ min-height: 29px; padding: 0 6px; }}
    QFrame[popup="true"] {{ background: {c['panel']}; border: 1px solid {c['ring']}; border-radius: 12px; }}
    QTreeWidget::branch {{ background: transparent; }}
    QTreeWidget::branch:selected {{ background: transparent; }}
    QWidget[toolrow="true"] {{ border-top: 1px solid {c['line']}; }}
    QFrame[divider="true"] {{ background: {c['line']}; border: 0; }}
    QFrame[sheet="true"] {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 14px; }}
    QFrame[sheet="true"] QColorDialog {{ background: {c['panel']}; }}
    QFrame[card="true"] {{ background: {c['surface']}; border: 0; border-radius: 12px; }}
    QFrame[card="true"] QPushButton {{ background: {c['hover']}; }}
    QFrame[card="true"] QPushButton[quiet="true"] {{ background: transparent; }}
    QWidget[badge="success"] {{ background: {c['success_bg']}; border-radius: 4px; }}
    QWidget[badge="error"] {{ background: {c['error_bg']}; border-radius: 4px; }}
    QWidget[badge="running"] {{ background: {c['selection']}; border-radius: 4px; }}
    QLabel[badge="success"], QLabel[badge="error"], QLabel[badge="muted"], QLabel[badge="running"] {{ padding: 3px 9px; font-weight: 500; }}
    QLabel#caseTitle {{ font-size: {size + 3}px; font-weight: 700; }}
    QPushButton[segment="first"] {{ border-top-right-radius: 0; border-bottom-right-radius: 0; }}
    QPushButton[segment="last"] {{ border-top-left-radius: 0; border-bottom-left-radius: 0; }}
    QPushButton[chip="true"] {{ min-height: {control - 3}px; padding: 0 9px; }}
    QTreeWidget[framed="true"] {{ border: 1px solid {c['line']}; border-radius: 10px; }}
    QListWidget[inset="true"] {{ padding: 4px; }}
    QPushButton[stage="true"] {{ min-height: {control - 3}px; padding: 0 10px; }}
    QPushButton[stage="true"]:checked {{ background: {c['selection']}; border: 1px solid {c['ring']}; color: {c['text']}; }}
    #completionPopup {{ background: {c['surface']}; border: 1px solid {c['line']}; border-radius: 12px; }}
    #completionPopup QTreeWidget {{ background: transparent; border: 0; }}
    #completionPopup QTreeWidget::item {{ min-height: {control - 1}px; padding: 0 10px; }}
    QPlainTextEdit[flat="true"] {{ border: 0; border-radius: 0; }}
    QWidget[badge="muted"] {{ background: {c['surface']}; border-radius: 4px; }}
    QLabel[number="true"] {{ background: {c['surface']}; color: {c['muted']}; border-radius: 5px; font-weight: 600; }}
    QLabel[number="true"][current="true"] {{ background: {c['selection']}; color: {c['focus']}; }}
    QLabel[lead="true"] {{ color: {c['muted']}; font-size: {size + 1}px; }}
    QPushButton[disclosure="true"] {{ text-align: left; min-height: 32px; border-radius: 0; color: {c['text']}; }}
    QTableWidget[steps="true"]::item {{ padding: 0; }}
    QWidget[recording="true"] {{ background: {c['error_bg']}; }}
    QPushButton[danger="true"] {{ color: {c['error']}; }}
    QWidget#studioFooter QPushButton[danger="true"] {{ background: {c['error_bg']}; }}
    QTableWidget::item {{ padding: 4px 8px; border-bottom: 1px solid {c['line']}; }}
    QHeaderView::section {{ background: {c['panel']}; color: {c['muted']}; border: 0;
        border-bottom: 1px solid {c['line']}; padding: 4px 8px; font-size: {small}px; }}
    QTabWidget::pane {{ border: 0; border-top: 1px solid {c['line']}; }}
    QTabWidget#editors::pane {{ border: 0; }}
    QListWidget::item:disabled {{ color: {c['muted']}; background: transparent; }}
    QTabBar::tab {{ color: {c['muted']}; border: 0; border-radius: {RADIUS}px; padding: 5px 12px; margin: 6px 2px; }}
    QTabWidget::tab-bar {{ left: 14px; }}
    QTabBar::tab:hover {{ background: {c['panel']}; }}
    QTabBar::tab:selected {{ color: {c['text']}; background: {c['selection']}; }}
    QPushButton {{ border: 1px solid transparent; border-radius: {RADIUS}px; background: {c['surface']};
        min-height: {control}px; padding: 0 11px; font-weight: 500; }}
    QPushButton:hover, QFrame[card="true"] QPushButton:hover {{ background: {c['hover']}; }}
    QFrame[card="true"] QPushButton:hover {{ border-color: {c['ring']}; }}
    QPushButton:checked, QPushButton[active="true"] {{ background: {c['selection']}; border-color: {c['ring']}; }}
    QPushButton[live="true"] {{ background: {c['success_bg']}; border-color: {c['success']}; color: {c['success']}; }}
    QPushButton[outline="true"] {{ background: {c['selection']}; color: {c['focus']}; }}
    QPushButton[quiet="true"] {{ background: transparent; border-color: transparent; color: {c['muted']}; }}
    QPushButton[quiet="true"]:hover {{ background: {c['surface']}; color: {c['text']}; }}
    QPushButton[quiet="true"][active="true"] {{ background: {c['selection']}; border-color: {c['ring']}; }}
    QPushButton[primary="true"] {{ background: {c['next']}; border-color: {c['next']}; color: {c['next_text']};
        font-weight: 600; }}
    QPushButton[record="true"] {{ background: {c['record']}; border-color: {c['record']}; color: {c['record_text']};
        font-weight: 600; }}
    QPushButton[primary="true"]:hover {{ background: {c['next_hover']}; border-color: {c['next_hover']}; }}
    QPushButton[record="true"]:hover {{ background: {c['record_hover']}; border-color: {c['record_hover']}; }}
    QPushButton:disabled {{ color: {c['faint']}; background: {c['panel']}; border: 1px solid {c['line']}; }}
    QPushButton[quiet="true"]:disabled {{ background: transparent; border-color: transparent; }}
    QPushButton:focus {{ border-color: {c['focus']}; }}
    QPushButton[glyph="true"] {{ min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px; padding: 0; }}
    QPushButton[tool="true"] {{ background: {c['surface']}; min-width: 28px; max-width: 28px; }}
    QPushButton[tool="true"]:hover {{ background: {c['hover']}; }}
    QPushButton[tool="true"]:disabled {{ background: transparent; border-color: transparent; }}
    QPushButton[tool="true"][active="true"] {{ background: {c['selection']}; border-color: {c['focus']}; }}
    QCheckBox {{ spacing: 8px; min-height: 24px; }}
    QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {c['muted']}; border-radius: 3px;
        background: {c['input']}; }}
    QCheckBox::indicator:checked {{ background: {c['focus']}; border-color: {c['focus']}; image: url(ICONS/check.svg); }}
    QCheckBox:disabled {{ color: {c['muted']}; }}
    QCheckBox::indicator:disabled {{ background: transparent; border: 1px solid {c['line']}; }}
    QCheckBox:focus {{ color: {c['focus']}; }}
    QLabel[heading="true"] {{ font-size: {size}px; font-weight: 600; }}
    QLabel#objectTitle, QLabel[title="true"] {{ font-size: {size + 5}px; font-weight: 700; }}
    QLabel[hero="true"] {{ font-size: {size + 9}px; font-weight: 700; }}
    QLabel[brand="true"] {{ font-size: {size + 1}px; font-weight: 600; }}
    QLabel[stage="true"], QLabel[strong="true"] {{ font-weight: 500; }}
    QLabel[error="true"] {{ color: {c['error']}; }}
    QLabel[muted="true"] {{ color: {c['muted']}; font-size: {small}px; }}
    QScrollArea, QScrollArea > QWidget > QWidget[scrollBody="true"] {{ background: transparent; border: 0; }}
    QScrollBar:vertical {{ width: 14px; background: transparent; border: 0; margin: 4px 0; }}
    QScrollBar:horizontal {{ height: 14px; background: transparent; border: 0; margin: 0 4px; }}
    QScrollBar::handle {{ background: {c['hover']}; border-radius: 3px; }}
    QScrollBar::handle:vertical {{ min-height: 36px; margin: 0 4px; }}
    QScrollBar::handle:horizontal {{ min-width: 36px; margin: 4px 0; }}
    QScrollBar::handle:hover, QScrollBar::handle:pressed {{ background: {c['ring']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    """
    style = style.replace("ICONS/", (Path(__file__).resolve().parents[2] / "assets" / "icons").as_posix() + "/")
    return style
