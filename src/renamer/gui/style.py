"""Flat, no-bevel QSS theme for the renamer window."""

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
# reference tag UI: every chip gets a different flat pastel fill,
# cycling by position (not by kind) with black text, no borders.
TAG_PALETTE = [
    "#F2A49E",  # coral
    "#DCE98E",  # yellow-green
    "#8FC3F2",  # blue
    "#8CEBD8",  # teal/cyan
    "#C79CEC",  # purple
    "#F29FD0",  # pink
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

QLabel#preview {{
    background: {COLORS['panel']};
    border: 1px solid {COLORS['border']};
    padding: 10px 12px;
    font-family: Consolas, monospace;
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
