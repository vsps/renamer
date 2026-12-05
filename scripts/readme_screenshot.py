"""Generates the screenshot used in README.md. Run with a real
display (not QT_QPA_PLATFORM=offscreen, which has no font backend)."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import os
os.environ.pop("QT_QPA_PLATFORM", None)

from PySide6.QtWidgets import QApplication

from renamer.gui.main_window import RenamerWindow
from renamer.gui.style import STYLESHEET, mono_family

app = QApplication(sys.argv)
mono_family()
app.setStyle("Fusion")
app.setStyleSheet(STYLESHEET)

win = RenamerWindow(restore_last=False)
win.resize(1100, 820)
win.show()

scratch = Path(tempfile.mkdtemp(prefix="renamer_readme_"))
for i in range(1, 7):
    (scratch / f"elula_v6_052.{i:04d}.cryptomatte.exr").write_text("x")

win.load_folder(str(scratch))
app.processEvents()
win.select_sample("elula_v6_052.0003.cryptomatte.exr")
app.processEvents()

es = win.sample_state
final_idx = [i for i in range(len(es.tokens)) if es.text_of(i) == "cryptomatte."][0]
es.toggle_deleted(final_idx)  # show the delete/strikethrough affordance
win.on_token_bar_changed()
app.processEvents()

out = Path(__file__).resolve().parent.parent / "docs" / "screenshot.png"
win.grab().save(str(out))
print("saved:", out)
