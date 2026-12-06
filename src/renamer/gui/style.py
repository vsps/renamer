"""Flat, no-bevel dark theme for the renamer window: one dark grey
everywhere, chip-like rounded buttons/inputs with light 1px outlines,
Roboto Light UI text (labels upper-cased in code; QSS can't do
text-transform), Roboto Mono for filenames and chips."""
import sys
from pathlib import Path

# Frozen builds (PyInstaller) unpack bundled data under sys._MEIPASS;
# from source, assets/ sits at the repo root.
_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3]))
FONT_DIR = _ROOT / "assets" / "fonts"
FONT_PATH = FONT_DIR / "RobotoMono.ttf"
UI_FONT_PATH = FONT_DIR / "Roboto-Light.ttf"
MONO_FALLBACK = "Consolas"
UI_FALLBACK = "Segoe UI"
_mono_family: str | None = None
_ui_family: str | None = None


def mono_family() -> str:
    """Register the bundled Roboto Mono (once) and return its family
    name, falling back to Consolas if the file can't be loaded. Needs
    a QApplication to exist."""
    global _mono_family
    if _mono_family is None:
        from PySide6.QtGui import QFontDatabase

        fid = QFontDatabase.addApplicationFont(str(FONT_PATH))
        families = QFontDatabase.applicationFontFamilies(fid) if fid != -1 else []
        _mono_family = families[0] if families else MONO_FALLBACK
    return _mono_family


def ui_family() -> str:
    """Register the bundled Roboto Light (once) and return its family
    ("Roboto"), falling back to Segoe UI. Needs a QApplication."""
    global _ui_family
    if _ui_family is None:
        from PySide6.QtGui import QFontDatabase

        fid = QFontDatabase.addApplicationFont(str(UI_FONT_PATH))
        families = QFontDatabase.applicationFontFamilies(fid) if fid != -1 else []
        _ui_family = families[0] if families else UI_FALLBACK
    return _ui_family


COLORS = {
    "bg": "#2d2d2d",  # the one background grey
    "row_alt": "#343434",  # alternating table rows
    "panel": "#2d2d2d",
    "slot": "#404040",  # drag placeholder in the chip bar
    "outline": "#a3a3a3",  # 1px outlines on buttons / inputs
    "outline_hover": "#e8e8e8",
    "border": "#474747",  # quiet dividers
    "selected": "#4a4a4a",
    "text": "#e2e2e2",
    "muted": "#8e8e8e",
    "disabled": "#5e5e5e",
    "accent": "#88C5FF",  # primary button: a blue chip
    "accent_text": "#1c1c1a",
    "check": "#E3FF88",  # ticked boxes: a lime chip
    "token_deleted": "#555555",
    "sep_chip": "#e3e1dc",
    "sep_text": "#5b5954",
    "sep_deleted": "#555555",
    "caret": "#f2f2f2",
    "danger": "#ff7b7b",
    "danger_bg": "#7a1f1f",  # dark red button (RESET)
    "danger_hover": "#962828",
}

# Flat rainbow cycle for the sample-filename tag bar, matching the
# reference tag UI: every chip gets a different flat fill,
# cycling by position (not by kind) with black text, no borders.
TAG_PALETTE = [
    "#FF8888",  # coral
    "#E3FF88",  # lime
    "#88C5FF",  # blue
    "#88FFEB",  # aqua
    "#C788FF",  # purple
    "#FF88C2",  # pink
]
TAG_TEXT_COLOR = "#1c1c1a"
RADIUS = 6  # chips, buttons, inputs

_UI = f'"Roboto", "{UI_FALLBACK}", sans-serif'
_MONO = f'"Roboto Mono", {MONO_FALLBACK}, monospace'

STYLESHEET = f"""
* {{
    font-family: {_UI};
    font-weight: 300;
    font-size: 13px;
    color: {COLORS['text']};
}}

QWidget, QMainWindow, QDialog, QScrollArea, QAbstractScrollArea > QWidget {{
    background: {COLORS['bg']};
}}

QPushButton {{
    background: {COLORS['bg']};
    border: 1px solid {COLORS['outline']};
    border-radius: {RADIUS}px;
    padding: 7px 18px;
    letter-spacing: 1px;
}}
QPushButton:hover {{
    border-color: {COLORS['outline_hover']};
    color: #ffffff;
}}
QPushButton:pressed {{
    background: {COLORS['selected']};
}}
QPushButton#primary {{
    background: {COLORS['accent']};
    color: {COLORS['accent_text']};
    border: 1px solid {COLORS['accent']};
}}
QPushButton#primary:hover {{
    border-color: #ffffff;
}}
QPushButton#danger {{
    background: {COLORS['danger_bg']};
    color: #ffffff;
    border: 1px solid {COLORS['danger_bg']};
}}
QPushButton#danger:hover {{
    background: {COLORS['danger_hover']};
    border-color: {COLORS['danger_hover']};
}}
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#danger:disabled {{
    background: {COLORS['bg']};
    color: {COLORS['disabled']};
    border-color: {COLORS['disabled']};
}}

QLineEdit {{
    background: {COLORS['bg']};
    border: 1px solid {COLORS['outline']};
    border-radius: {RADIUS}px;
    padding: 6px 10px;
    selection-background-color: {COLORS['accent']};
    selection-color: {COLORS['accent_text']};
}}
QLineEdit:focus {{
    border-color: {COLORS['outline_hover']};
}}

QLabel#sectionLabel {{
    color: {COLORS['muted']};
    font-size: 12px;
    letter-spacing: 1.5px;
    padding-top: 8px;
}}

QLabel#outputName {{
    font-family: {_MONO};
    font-weight: 400;
    font-size: 20px;
    color: #ffffff;
    padding: 6px 0px 10px 0px;
}}

QListWidget {{
    background: {COLORS['bg']};
    border: 1px solid {COLORS['border']};
    border-radius: {RADIUS}px;
    outline: none;
    font-family: {_MONO};
    font-weight: 400;
}}

QTableWidget {{
    background: {COLORS['bg']};
    alternate-background-color: {COLORS['row_alt']};
    border: none;
    outline: none;
    font-family: {_MONO};
    font-weight: 400;
}}
QTableWidget::item {{
    padding: 4px 8px;
    border: none;
}}
QTableWidget::item:selected {{
    background: {COLORS['selected']};
    color: #ffffff;
}}
QTableWidget::indicator, QCheckBox::indicator {{
    width: 13px;
    height: 13px;
    border: 1px solid {COLORS['outline']};
    border-radius: 3px;
    background: {COLORS['bg']};
}}
QTableWidget::indicator:checked, QCheckBox::indicator:checked {{
    background: {COLORS['check']};
    border-color: {COLORS['check']};
}}
QHeaderView, QHeaderView::section {{
    background: {COLORS['bg']};
    border: none;
}}
QHeaderView::section {{
    border-bottom: 1px solid {COLORS['border']};
    padding: 6px 8px;
    color: {COLORS['muted']};
    font-size: 12px;
    letter-spacing: 1.5px;
}}
QTableCornerButton::section {{
    background: {COLORS['bg']};
    border: none;
}}

QStatusBar {{
    background: {COLORS['bg']};
    border-top: 1px solid {COLORS['border']};
    color: {COLORS['muted']};
    font-size: 12px;
    letter-spacing: 1px;
}}
QToolTip {{
    background: {COLORS['bg']};
    color: {COLORS['text']};
    border: 1px solid {COLORS['outline']};
    border-radius: {RADIUS}px;
    padding: 4px 8px;
}}

QScrollBar:vertical, QScrollBar:horizontal {{
    background: {COLORS['bg']};
    border: none;
    width: 10px;
    height: 10px;
}}
QScrollBar::handle {{
    background: {COLORS['selected']};
    border-radius: 4px;
    min-height: 20px;
    min-width: 20px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0px;
    width: 0px;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background: none;
}}
"""


def apply_theme(app) -> None:
    """Fonts + Fusion + dark palette (for bits QSS can't reach, like
    placeholder text and message boxes) + the stylesheet."""
    from PySide6.QtGui import QColor, QPalette

    mono_family()
    ui_family()
    app.setStyle("Fusion")
    pal = QPalette()
    for role, key in [
        (QPalette.Window, "bg"),
        (QPalette.Base, "bg"),
        (QPalette.AlternateBase, "row_alt"),
        (QPalette.Button, "bg"),
        (QPalette.WindowText, "text"),
        (QPalette.Text, "text"),
        (QPalette.ButtonText, "text"),
        (QPalette.ToolTipBase, "bg"),
        (QPalette.ToolTipText, "text"),
        (QPalette.Highlight, "selected"),
        (QPalette.PlaceholderText, "muted"),
    ]:
        pal.setColor(role, QColor(COLORS[key]))
    pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    app.setPalette(pal)
    app.setStyleSheet(STYLESHEET)
