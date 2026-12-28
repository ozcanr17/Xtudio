import json
import re
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer

COLORS = {
    "next": "#F3C875", "next_hover": "#F8D794", "next_text": "#2B2110", "record": "#F4A592", "record_hover": "#F9BBAC", "record_text": "#3A1710",
    "remove": "#DB8A84", "remove_hover": "#E69D97", "remove_text": "#2E1412",
    "chrome": "#1A1D26", "bg": "#20232D", "panel": "#282C38", "surface": "#333846", "hover": "#3C4252", "input": "#1F222C", "line": "#373C4B",
    "text": "#E8EBF2", "muted": "#CBD2E0", "faint": "#98A1B3", "focus": "#A9C0FA", "ring": "#5F7199", "selection": "#38435F",
    "error": "#F4A592", "error_bg": "#4A3136", "end": "#F2696B", "end_bg": "#5B2529", "success": "#96D9B6", "success_bg": "#28443B", "logo": "#F3C875", "string": "#F3C875",
}
RADIUS = 7
DENSITY = .86
FONT_SIZE, FONT_REACH = 14, 4
FONT_SIZES = tuple(range(FONT_SIZE - FONT_REACH, FONT_SIZE + FONT_REACH + 1))
CHOSEN = {"size": FONT_SIZE}
MEASURES = re.compile(r"((?:min|max)-(?:height|width): )(\d+)px")
WEIGHT, STRONG = QFont.Weight.DemiBold, QFont.Weight.Bold
PLATFORM = ("-platform", "windows:fontengine=freetype")
FONT_FAMILIES = ("Figtree", "Noto Sans")
FONT_CHOICES = (("Figtree", "Figtree"), ("Inter", "Inter"), ("Roboto", "Roboto"),
                ("Source Sans 3", "Source Sans 3"), ("Noto Sans", "Noto Sans"), ("Anthropic Sans", "Anthropic Sans"),
                ("Styrene B", "Styrene"))
MONO_FAMILIES = ("Cascadia Mono", "Noto Sans Mono", "Consolas")
DEFAULT_WINDOW = (1280, 720)


def colors():
    return COLORS


def font_size():
    return CHOSEN["size"]


def choose_font_size(value):
    try:
        CHOSEN["size"] = min(FONT_SIZES[-1], max(FONT_SIZES[0], int(value)))
    except (TypeError, ValueError):
        CHOSEN["size"] = FONT_SIZE


def scaled(value):
    return round(value * DENSITY * font_size() / FONT_SIZE)


def smooth_font(families):
    font = QFont()
    font.setFamilies(list(families))
    font.setPixelSize(font_size())
    font.setWeight(WEIGHT)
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


ICON_FOLDER = Path(__file__).resolve().parents[2] / "assets" / "icons"
ICONS = json.loads((ICON_FOLDER / "icons.json").read_text(encoding="ascii"))
NEUTRAL = {COLORS["text"], COLORS["muted"]}


def icon_source(name, color):
    shape, accent = ICONS[name], COLORS["next"] if color in NEUTRAL else color
    cap = shape.get("cap", "round")
    paths = "".join(f'<path d="{shape[part]}" stroke="{ink}" fill="{ink if part in "bf" else "none"}"/>'
                    for part, ink in (("l", color), ("b", color), ("a", accent), ("f", accent)) if part in shape)
    left, top = shape.get("at", (0, 0))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g transform="translate({left} {top})" stroke-width="{shape.get("w", 1.7)}" '
            f'stroke-linecap="{cap}" stroke-linejoin="{"miter" if cap == "square" else "round"}">{paths}</g></svg>')


@lru_cache(maxsize=1024)
def icon_pixmap(name, color, size=16, ratio=2.0):
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(icon_source(name, color).encode("ascii"))).render(painter, QRectF(pixmap.rect()))
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def draw_icon(painter, name, color, left, box, size):
    ratio = painter.device().devicePixelRatioF()
    top = box.top() + (box.height() - size) / 2
    painter.drawPixmap(QPointF(round(left * ratio) / ratio, round(top * ratio) / ratio), icon_pixmap(name, color, size, ratio))


def icon(name, color, disabled=None, size=16):
    result = QIcon()
    for ratio in (1.0, 1.25, 1.5, 2.0):
        for mode in (QIcon.Mode.Normal, QIcon.Mode.Selected):
            result.addPixmap(icon_pixmap(name, color, size, ratio), mode)
        result.addPixmap(icon_pixmap(name, disabled or COLORS["faint"], size, ratio), QIcon.Mode.Disabled)
    return result


def stylesheet(chosen=""):
    c, size, control = COLORS, font_size(), 26
    small = size - 1
    mono = ", ".join(f'"{family}"' for family in MONO_FAMILIES)
    text = ", ".join(f'"{family}"' for family in font_families(chosen))
    style = f"""
    QWidget {{ color: {c['text']}; font-family: {text}; font-size: {size}px; font-weight: {int(WEIGHT)}; }}
    QPlainTextEdit[mono="true"] {{ font-family: {mono}; font-size: {small}px; }}
    QMainWindow, QDialog, QWidget#studioShell {{ background: {c['bg']}; }}
    QFrame[panel="true"] {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 14px; }}
    QWidget#studioCaption, QWidget#studioFooter {{ background: {c['chrome']}; }}
    QWidget[bar="true"] {{ border-bottom: 1px solid {c['line']}; }}
    QToolButton {{ padding: 0 8px; min-height: {control - 2}px; border: 1px solid transparent; border-radius: {RADIUS}px;
        background: transparent; color: {c['muted']}; font-weight: {int(WEIGHT)}; }}
    QToolButton:hover {{ background: {c['surface']}; color: {c['text']}; }}
    QToolButton:checked {{ background: {c['selection']}; border-color: {c['focus']}; color: {c['text']}; }}
    QToolButton[way="true"] {{ min-height: {scaled(44)}px; padding: 3px 0 2px; background: {c['surface']}; color: {c['text']}; font-size: {size - 2}px; }}
    QToolButton[way="true"]:hover {{ background: {c['hover']}; }}
    QToolButton[way="true"][active="true"] {{ background: {c['selection']}; border-color: {c['ring']}; }}
    QToolButton::menu-indicator {{ image: none; width: 0; }}
    QToolButton[captionButton="true"] {{ min-width: 42px; max-width: 42px; min-height: 40px; max-height: 40px;
        padding: 0; border: 0; border-radius: 0; }}
    QToolButton[captionClose="true"]:hover {{ background: {c['error_bg']}; }}
    QToolButton[nav="true"] {{ min-height: 26px; max-height: 26px; padding: 0 13px; margin: 6px 2px; border: 1px solid transparent; }}
    QToolButton[nav="true"]:hover {{ background: {c['panel']}; }}
    QToolButton[nav="true"]:checked {{ background: {c['selection']}; border-color: transparent; font-weight: 700; }}
    QToolButton#projectName {{ min-height: 24px; padding-top: 1px; color: {c['text']}; font-weight: {int(STRONG)}; }}
    QLabel#savedNote {{ font-size: {small}px; }}
    QToolButton:focus {{ border: 1px solid {c['focus']}; }}
    QToolButton[captionButton="true"]:focus {{ border: 1px solid {c['ring']}; }}
    QToolButton[nav="true"]:focus {{ border-color: {c['focus']}; }}
    QMenu {{ background: {c['panel']}; border: 1px solid {c['line']}; padding: 6px; border-radius: 12px; }}
    QMenu::item {{ padding: 6px 14px 6px 14px; border-radius: 7px; }}
    QMenu::icon {{ left: 9px; }}
    QMenu::item:selected {{ background: {c['selection']}; }}
    QMenu::item:disabled {{ color: {c['muted']}; }}
    QMenu::separator {{ height: 1px; background: {c['line']}; margin: 4px 6px; }}
    QToolTip {{ background: {c['panel']}; color: {c['text']}; border: 1px solid {c['line']}; padding: 5px 7px; }}
    QDockWidget::title {{ background: {c['bg']}; color: {c['muted']}; padding: 8px; border: 1px solid {c['line']}; }}
    QMainWindow::separator {{ background: {c['line']}; width: 3px; height: 3px; }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTimeEdit, QDateEdit {{ background: {c['input']}; border: 1px solid {c['line']};
        border-radius: {RADIUS}px; padding: 0 10px; min-height: {control}px; selection-background-color: {c['selection']};
        selection-color: {c['text']}; }}
    QPlainTextEdit, QTextBrowser {{ background: {c['input']}; border: 1px solid {c['line']}; border-radius: 10px;
        padding: 7px 10px; selection-background-color: {c['selection']}; selection-color: {c['text']}; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus, QDateEdit:focus, QPlainTextEdit:focus {{
        border-color: {c['focus']}; }}
    QComboBox {{ padding-left: 12px; }}
    QSpinBox, QDoubleSpinBox, QTimeEdit, QDateEdit {{ padding-left: 6px; }}
    QLineEdit QToolButton {{ min-height: 0; padding: 0; margin: 0; border: 0; background: transparent; }}
    QLineEdit[listening="true"] {{ border-color: {c['next']}; }}
    QLineEdit[invalid="true"] {{ border-color: {c['error']}; }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {c['faint']}; background: transparent; }}
    QComboBox::drop-down {{ border: 0; width: 24px; }}
    QComboBox::down-arrow {{ image: url(ICONS/expand.svg); width: 11px; height: 11px; }}
    QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 22px; border: 0; background: transparent; subcontrol-origin: border; }}
    QAbstractSpinBox::up-button {{ subcontrol-position: top right; }}
    QAbstractSpinBox::down-button {{ subcontrol-position: bottom right; }}
    QAbstractSpinBox::up-arrow {{ image: url(ICONS/collapse.svg); width: 9px; height: 9px; }}
    QAbstractSpinBox::down-arrow {{ image: url(ICONS/expand.svg); width: 9px; height: 9px; }}
    QComboBox QLineEdit {{ border: 0; padding: 0; background: transparent; }}
    QComboBox {{ combobox-popup: 0; }}
    QComboBoxPrivateContainer {{ background: transparent; border: 0; }}
    QListView#addresses {{ background: {c['panel']}; border: 1px solid {c['ring']}; border-radius: 10px; padding: 5px; outline: 0; }}
    QListView#addresses::item {{ min-height: 28px; padding: 0 8px; border-radius: 5px; }}
    QListView#addresses::item:selected, QListView#addresses::item:hover {{ background: {c['selection']}; color: {c['text']}; }}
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
    QFrame[naming="true"] {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 12px; }}
    QFrame[group="plain"] {{ background: {c['bg']}; border: 0; border-radius: 10px; }}
    QFrame[group="error"] {{ background: {c['error_bg']}; border: 0; border-radius: 10px; }}
    QFrame[group="success"] {{ background: {c['success_bg']}; border: 0; border-radius: 10px; }}
    QFrame[divider="true"] {{ background: {c['line']}; border: 0; }}
    QPushButton[day="true"] {{ padding: 5px 0; min-width: 0; color: {c['muted']}; }}
    QPushButton[day="true"]:checked {{ background: {c['selection']}; color: {c['text']}; border: 1px solid {c['ring']}; }}
    QWidget[section="true"] {{ background: {c['surface']}; }}
    QFrame[strip="true"] {{ background: {c['chrome']}; border: 1px solid {c['error']}; border-radius: 8px; }}
    QFrame[card="true"] {{ background: {c['surface']}; border: 0; border-radius: 12px; }}
    QFrame[card="true"] QPushButton {{ background: {c['hover']}; }}
    QFrame[card="true"] QPushButton[quiet="true"] {{ background: transparent; }}
    QWidget[badge="success"] {{ background: {c['success_bg']}; border-radius: 4px; }}
    QWidget[badge="error"] {{ background: {c['error_bg']}; border-radius: 4px; }}
    QWidget[badge="running"] {{ background: {c['selection']}; border-radius: 4px; }}
    QLabel[badge="success"], QLabel[badge="error"], QLabel[badge="muted"], QLabel[badge="running"] {{ padding: 3px 9px; font-weight: {int(WEIGHT)}; }}
    QLabel#caseTitle {{ font-size: {size + 3}px; font-weight: 700; }}
    QPushButton[segment="first"] {{ border-top-right-radius: 0; border-bottom-right-radius: 0; }}
    QPushButton[segment="middle"] {{ border-radius: 0; }}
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
    QLabel[number="true"] {{ background: {c['surface']}; color: {c['muted']}; border-radius: 5px; font-weight: 700; }}
    QLabel[number="true"][current="true"] {{ background: {c['selection']}; color: {c['focus']}; }}
    QLabel[lead="true"] {{ color: {c['muted']}; font-size: {size + 1}px; }}
    QPushButton[disclosure="true"] {{ text-align: left; min-height: 32px; border-radius: 0; color: {c['text']}; }}
    QTableWidget[steps="true"]::item {{ padding: 0; }}
    QWidget[recording="true"] {{ background: {c['error_bg']}; }}
    QPushButton[danger="true"] {{ color: {c['error']}; }}
    QWidget#studioFooter QPushButton[danger="true"] {{ background: {c['error_bg']}; }}
    QTableWidget::item {{ padding: 4px 8px; border-bottom: 1px solid {c['line']}; }}
    QTableWidget[soft="true"]::item {{ padding: 0; border: 0; }}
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
        min-height: {control}px; padding: 0 11px; font-weight: {int(WEIGHT)}; }}
    QPushButton:hover, QFrame[card="true"] QPushButton:hover {{ background: {c['hover']}; }}
    QFrame[card="true"] QPushButton:hover {{ border-color: {c['ring']}; }}
    QPushButton:checked, QPushButton[active="true"] {{ background: {c['selection']}; border-color: {c['ring']}; }}
    QPushButton[live="true"] {{ background: {c['success_bg']}; border-color: {c['success']}; color: {c['success']}; }}
    QPushButton[outline="true"] {{ background: {c['selection']}; color: {c['focus']}; }}
    QPushButton[quiet="true"] {{ background: transparent; border-color: transparent; color: {c['muted']}; }}
    QPushButton[group="true"] {{ color: {c['text']}; font-weight: 700; }}
    QPushButton[quiet="true"]:hover {{ background: {c['surface']}; color: {c['text']}; }}
    QPushButton[quiet="true"][active="true"] {{ background: {c['selection']}; border-color: {c['ring']}; }}
    QPushButton[primary="true"] {{ background: {c['next']}; border-color: {c['next']}; color: {c['next_text']};
        font-weight: 700; }}
    QPushButton[record="true"] {{ background: {c['record']}; border-color: {c['record']}; color: {c['record_text']};
        font-weight: 700; }}
    QPushButton[remove="true"] {{ background: {c['remove']}; border-color: {c['remove']}; color: {c['remove_text']};
        font-weight: 700; }}
    QPushButton[remove="true"]:hover {{ background: {c['remove_hover']}; border-color: {c['remove_hover']}; }}
    QPushButton[primary="true"]:hover {{ background: {c['next_hover']}; border-color: {c['next_hover']}; }}
    QPushButton[record="true"]:hover {{ background: {c['record_hover']}; border-color: {c['record_hover']}; }}
    QPushButton:disabled {{ color: {c['faint']}; background: {c['panel']}; border: 1px solid {c['line']}; }}
    QPushButton[quiet="true"]:disabled {{ background: transparent; border-color: transparent; }}
    QPushButton:focus {{ border-color: {c['focus']}; }}
    QPushButton[glyph="true"] {{ min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px; padding: 0; }}
    QPushButton[side="true"] {{ background: {c['surface']}; min-width: 34px; max-width: 34px; min-height: 44px; max-height: 2000px; }}
    QPushButton[side="true"]:hover {{ background: {c['hover']}; }}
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
    QLabel[heading="true"] {{ font-size: {size}px; font-weight: 700; }}
    QLabel#objectTitle, QLabel[title="true"] {{ font-size: {size + 5}px; font-weight: 700; }}
    QLabel[hero="true"] {{ font-size: {size + 9}px; font-weight: 700; }}
    QLabel[brand="true"] {{ font-size: {size + 1}px; font-weight: 700; }}
    QLabel[stage="true"], QLabel[strong="true"] {{ font-weight: {int(WEIGHT)}; }}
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
    return MEASURES.sub(lambda found: f"{found[1]}{round(int(found[2]) * size / FONT_SIZE)}px", style)
