"""Flat, no-bevel QSS theme for the renamer window."""

COLORS = {
    "bg": "#f4f3f1",
    "panel": "#ffffff",
    "border": "#d8d6d2",
    "text": "#2b2a28",
    "muted": "#8a8780",
    "accent": "#2f6fed",
    "accent_text": "#ffffff",
    "token_text": "#e7e4de",
    "token_text_border": "#c9c6bf",
    "token_sep": "#cfd6e4",
    "token_sep_border": "#aeb9d2",
    "token_num": "#2f6fed",
    "token_num_border": "#2558c4",
    "token_deleted": "#eeeeee",
    "danger": "#d64545",
}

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
