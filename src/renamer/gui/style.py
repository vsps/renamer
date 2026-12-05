"""Flat, no-bevel QSS theme for the renamer window."""
from pathlib import Path

FONT_PATH = Path(__file__).resolve().parents[3] / "assets" / "fonts" / "RobotoMono.ttf"
MONO_FALLBACK = "Consolas"
_mono_family: str | None = None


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


COLORS = {
    "bg": "#f4f3f1",
    "panel": "#ffffff",
    "border": "#d8d6d2",
    "text": "#2b2a28",
    "muted": "#8a8780",
    "accent": "#2f6fed",
    "accent_text": "#ffffff",
    "token_deleted": "#eeeeee",
    "danger": "#d64545",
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

STYLESHEET = f"""
* {{
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
    color: {COLORS['text']};
}}

QWidget {{
    background: {COLORS['bg']};
}}

QMainWindow, QDialog {{
    background: {COLORS['bg']};
}}

QPushButton {{
    background: {COLORS['panel']};
    border: 1px solid {COLORS['border']};
    border-radius: 0px;
    padding: 6px 14px;
}}
QPushButton:hover {{
    border-color: {COLORS['accent']};
}}
QPushButton:pressed {{
    background: {COLORS['border']};
}}
QPushButton#primary {{
    background: {COLORS['accent']};
    color: {COLORS['accent_text']};
    border: 1px solid {COLORS['accent']};
    font-weight: 600;
}}
QPushButton#primary:hover {{
    background: #2a62d1;
}}
QPushButton:disabled {{
    color: {COLORS['muted']};
    border-color: {COLORS['border']};
    background: {COLORS['panel']};
}}

QLineEdit {{
    background: {COLORS['panel']};
    border: 1px solid {COLORS['border']};
    border-radius: 0px;
    padding: 5px 8px;
}}

QListWidget {{
    background: {COLORS['panel']};
    border: 1px solid {COLORS['border']};
    border-radius: 0px;
    outline: none;
}}
QListWidget::item {{
    padding: 4px 6px;
    border: none;
}}
QListWidget::item:selected {{
    background: {COLORS['accent']};
    color: {COLORS['accent_text']};
}}

QLabel#sectionLabel {{
    color: {COLORS['muted']};
    font-weight: 600;
    letter-spacing: 0.5px;
    text-transform: uppercase;
    padding-top: 6px;
}}

QListWidget {{
    font-family: "Roboto Mono", {MONO_FALLBACK}, monospace;
}}

QTableWidget {{
    background: {COLORS['panel']};
    border: 1px solid {COLORS['border']};
    border-radius: 0px;
    outline: none;
    font-family: "Roboto Mono", {MONO_FALLBACK}, monospace;
}}
QTableWidget::item {{
    padding: 4px 8px;
    border: none;
}}
QTableWidget::item:selected {{
    background: {COLORS['accent']};
    color: {COLORS['accent_text']};
}}
QHeaderView::section {{
    background: {COLORS['bg']};
    border: none;
    border-bottom: 1px solid {COLORS['border']};
    padding: 6px 8px;
    color: {COLORS['muted']};
    font-weight: 600;
    text-align: left;
}}

QLabel#preview {{
    background: {COLORS['panel']};
    border: 1px solid {COLORS['border']};
    padding: 10px 12px;
    font-family: "Roboto Mono", Consolas, monospace;
    font-size: 14px;
}}

QStatusBar {{
    background: {COLORS['bg']};
    border-top: 1px solid {COLORS['border']};
}}

QScrollBar:vertical, QScrollBar:horizontal {{
    background: {COLORS['bg']};
    border: none;
    width: 10px;
    height: 10px;
}}
QScrollBar::handle {{
    background: {COLORS['border']};
    border-radius: 0px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0px;
    width: 0px;
}}
"""
