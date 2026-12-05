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
bar.resize(1200, CHIP_H + 60)
bar.show()
app.processEvents()


def chip_center(i):
    for idx, x0, x1 in bar._rects:
        if idx == i:
            return QPoint((x0 + x1) // 2, bar._y0() + CHIP_H // 2)
    raise KeyError(i)


def chip_edge(i, side):
    for idx, x0, x1 in bar._rects:
        if idx == i:
            x = bar._seam_x(bar._rects.index((idx, x0, x1)) + (0 if side == "left" else 1))
            return QPoint(x, bar._y0() + CHIP_H // 2)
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

# --- 6. dragging a chip's middle rearranges it ------------------------------
es5 = EditState.from_name("first_second.txt")  # "first_" | "second." | "txt"
bar.set_state(es5)
app.processEvents()
start = chip_center(0)
end = QPoint(bar._rects[2][2] - 4, start.y())  # drop past the right end
QTest.mousePress(bar, Qt.LeftButton, Qt.NoModifier, start)
QTest.mouseMove(bar, QPoint((start.x() + end.x()) // 2, start.y()))
QTest.mouseMove(bar, end)
QTest.mouseRelease(bar, Qt.LeftButton, Qt.NoModifier, end)
app.processEvents()
print("after chip reorder:", es5.output_order, es5.render())
assert es5.output_order == [1, 2, 0]
assert es5.render() == "second.txtfirst_"
assert [r[0] for r in bar._rects] == [1, 2, 0]  # bar displays output order

# a reorder drag that returns to its start is a plain click -> delete toggle
es6 = EditState.from_name("first_second.txt")
bar.set_state(es6)
app.processEvents()
c = chip_center(1)
QTest.mousePress(bar, Qt.LeftButton, Qt.NoModifier, c)
QTest.mouseRelease(bar, Qt.LeftButton, Qt.NoModifier, c)
assert es6.tokens[1].deleted and es6.output_order == [0, 1, 2]

# --- 7. double-click edits a chip's text; double-click a gap adds a chip ----
es7 = EditState.from_name("shot_010.png")  # shot_ | 010. | png
bar.set_state(es7)
app.processEvents()
QTest.mouseDClick(bar, Qt.LeftButton, Qt.NoModifier, chip_center(0))
app.processEvents()
assert bar._editor is not None, "double-click should open the editor"
QTest.keyClicks(bar._editor, "plate_")
QTest.keyClick(bar._editor, Qt.Key_Return)
app.processEvents()
print("after chip edit:", es7.render(), "deleted:", es7.tokens[0].deleted)
assert es7.render() == "plate_010.png" and not es7.tokens[0].deleted

gap = QPoint(bar._seam_x(1), bar._y0() + CHIP_H // 2)
QTest.mouseDClick(bar, Qt.LeftButton, Qt.NoModifier, gap)
app.processEvents()
assert bar._editor is not None
QTest.keyClicks(bar._editor, "X")
QTest.keyClick(bar._editor, Qt.Key_Return)
app.processEvents()
print("after gap add:", es7.render(), "chips:", len(es7.tokens))
assert es7.render() == "plate_X010.png" and len(es7.tokens) == 4

gap = QPoint(bar._seam_x(1), bar._y0() + CHIP_H // 2)
QTest.mouseDClick(bar, Qt.LeftButton, Qt.NoModifier, gap)
app.processEvents()
QTest.keyClick(bar._editor, Qt.Key_Escape)
app.processEvents()
assert len(es7.tokens) == 4 and es7.render() == "plate_X010.png"

# --- 8. typing #### / 1001:#### into a new chip makes a counter ---------------
es8 = EditState.from_name("shot_010.png")
bar.set_state(es8)
app.processEvents()
QTest.mouseDClick(bar, Qt.LeftButton, Qt.NoModifier, QPoint(bar._seam_x(1), bar._y0() + CHIP_H // 2))
QTest.keyClicks(bar._editor, "1001:####")
QTest.keyClick(bar._editor, Qt.Key_Return)
app.processEvents()
print("after counter chip:", es8.render(), es8.render(3))
assert es8.render() == "shot_1001010.png" and es8.render(3) == "shot_1004010.png"
print("COUNTER OK")
print("ALL MOUSE-DRIVEN INTERACTIONS OK")
