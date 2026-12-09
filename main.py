"""Entry point: `python main.py` launches the renamer GUI."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from PySide6.QtWidgets import QApplication

from renamer.gui.main_window import RenamerWindow
from renamer.gui.style import apply_theme


def main():
    app = QApplication(sys.argv)
    apply_theme(app)  # fonts, Fusion, dark palette, QSS
    win = RenamerWindow()
    win.show()
    win.update_banner.start_check()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
