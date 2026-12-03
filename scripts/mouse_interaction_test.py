"""Drives TokenBar's actual mouse event handlers (QTest synthetic
mouse events), not just the EditState model directly, to prove the
drag interactions themselves work: plain drag resize, pad drag,
shift+drag insert, and click-to-delete."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import os
os.environ.pop("QT_QPA_PLATFORM", None)

from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from renamer.gui.token_bar import TokenBar, CHIP_H
from renamer.rename_logic import EditState

app = QApplication(sys.argv)
bar = TokenBar()
bar.resize(800, CHIP_H + 20)
bar.show()
app.processEvents()


def chip_center(i):
    for idx, x0, x1 in bar._rects:
        if idx == i:
            return QPoint((x0 + x1) // 2, CHIP_H // 2 + 10)
    raise KeyError(i)


def chip_edge(i, side):
    for idx, x0, x1 in bar._rects:
        if idx == i:
            x = x0 + 2 if side == "left" else x1 - 2
            return QPoint(x, CHIP_H // 2 + 10)
    raise KeyError(i)


# --- 1. plain drag resizes a text/text boundary ---------------------------
es = EditState.from_name("My File.png")  # "My " | "File." | "png"
bar.set_state(es)
app.processEvents()
start = chip_edge(1, "left")  # near the left edge of "File."
QTest.mousePress(bar, Qt.LeftButton, Qt.NoModifier, start)
QTest.mouseMove(bar, start + QPoint(bar._char_w() * 2, 0))
QTest.mouseRelease(bar, Qt.LeftButton, Qt.NoModifier, start + QPoint(bar._char_w() * 2, 0))
app.processEvents()
print("after plain drag:", repr(es.text_of(0)), repr(es.text_of(1)), "render:", es.render())
assert es.render() == "My File.png"
assert es.text_of(0) == "My Fi"

# --- 2. click (no movement) toggles delete ---------------------------------
target = chip_center(2)  # "png"
QTest.mousePress(bar, Qt.LeftButton, Qt.NoModifier, target)
QTest.mouseRelease(bar, Qt.LeftButton, Qt.NoModifier, target)
app.processEvents()
print("after click-delete:", es.tokens[2].deleted, "render:", es.render())
assert es.tokens[2].deleted is True
assert es.render() == "My File."
# undo it
QTest.mousePress(bar, Qt.LeftButton, Qt.NoModifier, target)
QTest.mouseRelease(bar, Qt.LeftButton, Qt.NoModifier, target)
app.processEvents()
assert es.tokens[2].deleted is False

# --- 3. pad drag stretches a number chip's zero padding --------------------
es2 = EditState.from_name("shot_7.png")  # "shot_" | "7." | "png"
bar.set_state(es2)
app.processEvents()
start = chip_edge(1, "left")
QTest.mousePress(bar, Qt.LeftButton, Qt.NoModifier, start)
QTest.mouseMove(bar, start - QPoint(bar._char_w() * 3, 0))  # drag left = more padding
QTest.mouseRelease(bar, Qt.LeftButton, Qt.NoModifier, start - QPoint(bar._char_w() * 3, 0))
app.processEvents()
print("after pad drag:", es2.render())
assert es2.render() == "shot_0007.png"

# --- 4. shift+drag inserts a new literal token ------------------------------
es3 = EditState.from_name("shot_010.png")  # "shot_" | "010." | "png"
bar.set_state(es3)
app.processEvents()
start = chip_edge(1, "left")  # boundary between shot_ and 010.
QTest.mousePress(bar, Qt.LeftButton, Qt.ShiftModifier, start)
QTest.mouseMove(bar, start + QPoint(bar._char_w() * 3, 0))
QTest.mouseRelease(bar, Qt.LeftButton, Qt.ShiftModifier, start + QPoint(bar._char_w() * 3, 0))
app.processEvents()
print("after shift+drag insert:", repr(es3.render()), "token count:", len(es3.tokens))
assert len(es3.tokens) == 4
assert es3.render() == "shot_   010.png"

# --- 5. shift+drag that never moves leaves nothing behind ------------------
es4 = EditState.from_name("shot_010.png")
bar.set_state(es4)
app.processEvents()
start = chip_edge(1, "left")
QTest.mousePress(bar, Qt.LeftButton, Qt.ShiftModifier, start)
QTest.mouseRelease(bar, Qt.LeftButton, Qt.ShiftModifier, start)
app.processEvents()
print("after no-op shift click:", len(es4.tokens), es4.render())
assert len(es4.tokens) == 3
assert es4.render() == "shot_010.png"

print("ALL MOUSE-DRIVEN INTERACTIONS OK")
