"""Entry point: `python main.py` launches the renamer GUI.

Also accepts an optional folder path argument, which is how the
Explorer "Rename here" context-menu entry (`src/renamer/context_menu.py`)
opens Renamer already pointed at the folder you right-clicked.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from PySide6.QtWidgets import QApplication

from renamer.gui.main_window import RenamerWindow
from renamer.gui.style import apply_theme


def main():
    app = QApplication(sys.argv)
    apply_theme(app)  # fonts, Fusion, dark palette, QSS

    cli_folder = next(
        (a for a in sys.argv[1:] if not a.startswith("-") and os.path.isdir(a)), None
    )
    win = RenamerWindow(restore_last=cli_folder is None)
    if cli_folder:
        win.load_folder(cli_folder)
    win.show()
    win.update_banner.start_check()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
