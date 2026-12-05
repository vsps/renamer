"""Smoke test: build the window headlessly, drive a few interactions,
and dump a screenshot so we can eyeball the flat UI without a display."""
import sys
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
win.resize(1040, 760)
win.show()

import tempfile, shutil

scratch = Path(tempfile.mkdtemp(prefix="renamer_smoke_"))
names = [f"shot_{i:03d}_final.png" for i in range(1, 6)] + ["readme.txt"]
for n in names:
    (scratch / n).write_text("x")

win.load_folder(str(scratch))
app.processEvents()

# click the shot_001 sequence member as the sample
win.select_sample("shot_001_final.png")
app.processEvents()
print("sample:", win.sample_name)
print("new column:", [(o, win.new_name_for(o)) for o in win.row_names()])
print("targets:", win.target_count_label.text())
assert win.new_name_for("shot_003_final.png") == "shot_003_final.png"
assert win.new_name_for("readme.txt") == ""

# delete the "final." chip entirely, then stretch the number pad
es = win.sample_state
final_idx = [i for i in range(len(es.tokens)) if es.text_of(i) == "final."][0]
es.toggle_deleted(final_idx)
num_idx = [i for i in range(len(es.tokens)) if es.kind_of(i) == "number"][0]
es.set_pad_width(num_idx, 5)
win.on_token_bar_changed()
app.processEvents()
print("after delete+pad:", win.new_name_for("shot_003_final.png"))
assert win.new_name_for("shot_003_final.png") == "shot_00003_png"

# shift+drag equivalent: insert a literal token and grow it
pos = es.insert_synthetic(1)
es.resize_synthetic(pos, 3)
win.on_token_bar_changed()
app.processEvents()
print("after insert:", win.new_name_for("shot_003_final.png"))
assert win.new_name_for("shot_003_final.png") == "shot_   00003_png"

pix = win.grab()
out = Path(os.environ.get("TMPDIR", tempfile.gettempdir())) / "renamer_screenshot.png"
pix.save(str(out))
print("screenshot:", out)

from PySide6.QtCore import Qt

print("checked targets:", win.checked_names())

shutil.rmtree(scratch, ignore_errors=True)
print("OK")
