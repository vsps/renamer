"""Generates the screenshot used in README.md. Run with a real
display (not QT_QPA_PLATFORM=offscreen, which has no font backend).

The folder is a throwaway dummy render sequence; the path shown in the
bar and the status line are dressed up so the shot reads like a real
session. Your saved "last folder" setting is put back afterwards.
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import os
os.environ.pop("QT_QPA_PLATFORM", None)

from PySide6.QtWidgets import QApplication

from renamer.gui.main_window import RenamerWindow
from renamer.gui.style import apply_theme

SAMPLE_STEM = "sh010_sampleShot-test_v001_cryptomatte.{frame:04d}.exr"
FIRST_FRAME = 1035
FOLDER = "D:\\projects\\heckler\\hf_sh010\\renders\\exr"

app = QApplication(sys.argv)
apply_theme(app)  # fonts, Fusion, dark palette, QSS

win = RenamerWindow(restore_last=False)
win.resize(1100, 820)
win.show()

previous_folder = win.settings.value("last_folder", "", type=str)

scratch = Path(tempfile.mkdtemp(prefix="renamer_readme_"))
for frame in range(FIRST_FRAME, FIRST_FRAME + 8):  # 8 files
    name = SAMPLE_STEM.format(frame=frame)
    (scratch / name).write_text("x")

win.load_folder(str(scratch))
app.processEvents()
win.select_sample(SAMPLE_STEM.format(frame=FIRST_FRAME))
app.processEvents()

es = win.sample_state
es.toggle_deleted(next(h for h in es.chips() if es.display_text(h) == "test"))
es.set_text(next(h for h in es.chips() if es.display_text(h) == "v001"), "v002")
win.on_token_bar_changed()
app.processEvents()

# dress the chrome: a real-looking folder instead of the scratch dir
win.path_edit.setText(FOLDER)
win._status(f"{len(win.row_names())} files in {FOLDER}")
app.processEvents()

out = Path(__file__).resolve().parent.parent / "docs" / "screenshot.png"
win.grab().save(str(out))
print("saved:", out, "-> sample now renders as", es.render())

win.settings.setValue("last_folder", previous_folder)
