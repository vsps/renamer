"""Entry point: `python main.py` launches the renamer GUI."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from PySide6.QtWidgets import QApplication

from renamer.gui.main_window import RenamerWindow
from renamer.gui.style import STYLESHEET


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLESHEET)
    win = RenamerWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
