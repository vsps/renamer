"""Drives TokenBar's actual mouse handlers (QTest synthetic mouse and
key events), not just the EditState model, to prove the interactions
themselves work: handle merge/split, alt-click glue, click-to-delete
with delimiter collapse, locked extension, pad grip, shift+drag insert,
anchored rearrange, double-click edits and counters."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import os
os.environ.pop("QT_QPA_PLATFORM", None)

from PySide6.QtCore import QRect, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from renamer.gui.style import mono_family
from renamer.gui.token_bar import CHIP_H, TokenBar
from renamer.rename_logic import EditState

app = QApplication(sys.argv)
mono_family()
bar = TokenBar()
bar.resize(1400, bar.minimumHeight())
bar.show()
app.processEvents()

L, NOMOD = Qt.LeftButton, Qt.NoModifier


def load(name):
    es = EditState.from_name(name)
    bar.set_state(es)
    app.processEvents()
    return es


def y():
    return bar._y0() + CHIP_H // 2


def chip(text):
    """Centre of the first chip showing `text`."""
    for h, x0, x1 in bar._rects:
        if bar.state.display_text(h) == text:
            return QPoint((x0 + x1) // 2, y())
    raise KeyError(text)


def head(text):
    return next(h for h in bar.state.chips() if bar.state.display_text(h) == text)


def handle_after(text):
    k = next(k for k, (h, _, _) in enumerate(bar._rects) if bar.state.display_text(h) == text)
    return QPoint(bar._seam_x(k + 1), y())


def drag(start, end, mod=NOMOD):
    QTest.mousePress(bar, L, mod, start)
    QTest.mouseMove(bar, QPoint((start.x() + end.x()) // 2, start.y()))
    QTest.mouseMove(bar, end)
    QTest.mouseRelease(bar, L, mod, end)
    app.processEvents()


def temp_y():
    return bar._ty() + 10


def to_temp(point):
    """Drag a main-row chip down into the TEMP row."""
    drag(point, QPoint(point.x(), temp_y()))


def temp_chip(text):
    for h, x0, x1 in bar._trects:
        if bar.state.display_text(h) == text:
            return QPoint((x0 + x1) // 2, temp_y())
    raise KeyError(text)


def temp_texts():
    return [bar.state.display_text(h) for h, _, _ in bar._trects]


def live():
    return [bar.state.display_text(h) for h in bar.state.live_chips()]


def chips():
    return [bar.state.display_text(h) for h in bar.state.chips()]


def edit(point, typed, mod=NOMOD, key=Qt.Key_Return):
    QTest.mouseDClick(bar, L, mod, point)
    app.processEvents()
    assert bar._editor is not None, "double-click should open the editor"
    QTest.keyClicks(bar._editor, typed)
    QTest.keyClick(bar._editor, key)
    app.processEvents()


# --- 1. word chips have no stretch handle: dragging next to them does nothing
es = load("my_file_v2.png")  # my _ file _ v2 . png
assert bar._handle_at(bar._seam_x(1), y()) is None
drag(QPoint(bar._seam_x(1), y()), QPoint(chip("file").x() + 40, y()))
assert chips() == ["my", "_", "file", "_", "v2", ".", "png"], chips()

# --- 2. alt-click a delimiter glues its neighbours; alt-click again splits ---
QTest.mouseClick(bar, L, Qt.AltModifier, chip("_"))
app.processEvents()
assert chips()[0] == "my_file", chips()
assert bar.state.separator_runs(head("my_file")) == [(2, 3)]
QTest.mouseClick(bar, L, Qt.AltModifier, chip("my_file"))
app.processEvents()
assert chips()[0] == "my"
print("alt-click glue/split ok")

# --- 2b. double-clicking the delimiter stripe inside a chip splits it -----------
QTest.mouseClick(bar, L, Qt.AltModifier, chip("_"))
app.processEvents()
x0, _ = bar._rect_of(head("my_file"))
stripe = QPoint(x0 + int(2.5 * bar._char_w()), y())
assert bar._stripe_at(stripe.x(), stripe.y()) is not None
QTest.mouseDClick(bar, L, NOMOD, stripe)
app.processEvents()
print("after stripe split:", chips())
assert chips()[:3] == ["my", "_", "file"] and bar._editor is None
assert not es.tokens[0].deleted

# --- 3. drag into TEMP leaves a chip out; drag back restores; bin discards ----
es = load("shot_final_v2.png")  # shot _ final _ v2 . png
QTest.mouseClick(bar, L, NOMOD, chip("final"))
app.processEvents()
assert es.render() == "shot_final_v2.png", "a plain click does nothing"
to_temp(chip("final"))
print("after final -> TEMP:", es.render(), live(), temp_texts())
assert es.render() == "shot_v2.png"
assert live() == ["shot", "_", "v2", ".", "png"], "main row closes up"
assert temp_texts() == ["final", "_"], temp_texts()  # with the delimiter it took along
to_temp(chip("png"))
to_temp(chip("."))
assert es.render() == "shot_v2.png", "extension is locked"

# drag back up: lands where dropped (here: in front of "shot")
drag(temp_chip("final"), QPoint(chip("shot").x() - 30, y()))
print("after final back to the front:", es.render(), live())
assert es.render() == "final_shot_v2.png", es.render()
assert temp_texts() == []

# a TEMP delimiter dragged back to a gap
es = load("a_b.txt")
to_temp(chip("_"))
assert es.render() == "ab.txt" and temp_texts() == ["_"]
drag(temp_chip("_"), QPoint(bar._seam_x(1), y()))
assert es.render() == "a_b.txt"

# the bin, from TEMP and straight from the main row
es = load("shot_final_v2.png")
to_temp(chip("final"))
bin_pt = bar._bin_rect().center()
drag(temp_chip("final"), bin_pt)
print("after bin:", es.chips() and [es.display_text(h) for h in es.chips()], es.render())
assert "final" not in [es.display_text(h) for h in es.chips()] and es.render() == "shot_v2.png"
assert es.replay_on("shot_final_v3.png") == "shot_v3.png"
drag(chip("v2"), bin_pt)
assert "v2" not in [es.display_text(h) for h in es.chips()], es.render()

# --- 3b. the + badge on the top edge joins chips left with nothing between ---
es = load("shot_final.png")  # shot _ final . png
assert bar._join_gaps() == [], "a live delimiter leaves nothing to join"
to_temp(chip("_"))
assert es.render() == "shotfinal.png" and temp_texts() == ["_"]
gaps = bar._join_gaps()
assert len(gaps) == 1, gaps
k, jx = gaps[0]
badge = QPoint(jx, bar._y0())  # straddles the top edge, between the chips
assert bar._join_at(badge.x(), badge.y()) == (k, jx)
assert bar._join_at(badge.x(), y()) is None, "the badge sits on the top edge only"
QTest.mouseClick(bar, L, NOMOD, badge)
app.processEvents()
print("after + join:", chips(), es.render(), temp_texts())
assert chips() == ["shotfinal", ".", "png"], chips()
assert es.render() == "shotfinal.png" and es.replay_on("plate_final.png") == "platefinal.png"
assert bar._join_gaps() == [], "one chip left: nothing more to join"
# alt-click splits it back; the delimiter it swallowed stays out of the name
QTest.mouseClick(bar, L, Qt.AltModifier, chip("shotfinal"))
app.processEvents()
assert chips() == ["shot", "_", "final", ".", "png"], chips()
assert es.render() == "shotfinal.png"

# a delimiter binned for good leaves the + behind too
es = load("my_file_v2.png")
drag(chip("_"), bar._bin_rect().center())
assert es.render() == "myfile_v2.png"
k, jx = bar._join_gaps()[0]
QTest.mouseClick(bar, L, NOMOD, QPoint(jx, bar._y0()))
app.processEvents()
print("after bin + join:", chips(), es.render())
assert chips() == ["myfile", "_", "v2", ".", "png"], chips()
assert es.render() == "myfile_v2.png"

# --- 4. the handle left of a number chip stretches zero-padding ---------------
es = load("shot_7.png")  # shot _ 7 . png
k = bar.state.chips().index(head("7"))
start = QPoint(bar._seam_x(k), y())
assert bar._handle_at(start.x(), start.y()) == head("7")
drag(start, start - QPoint(bar._char_w() * 3, 0))
print("after pad drag:", es.render())
assert es.render() == "shot_0007.png"

# ...and of a counter chip
es = load("shot_7.png")
edit(QPoint(bar._seam_x(0), y()), "####")
assert es.render() == "0001shot_7.png"
start = QPoint(bar._seam_x(0), y())
drag(start, start - QPoint(bar._char_w() * 2, 0))
print("after counter pad drag:", es.render())
assert es.render() == "000001shot_7.png"

# --- 6. dragging a word swaps it between fixed delimiter slots ---------------
es = load("first_second-third.txt")  # first _ second - third . txt
drag(chip("first"), QPoint(chip("third").x() + 10, y()))
print("after rearrange:", es.render())
assert es.render() == "second_third-first.txt"

# --- 6b. delimiters drag anywhere: to any gap... --------------------------------
es = load("shot_final_v2.png")  # shot _ final _ v2 . png
drag(chip("_"), QPoint(bar._seam_x(0), y()))  # to the very front
print("after sep to front:", es.render())
assert es.render() == "_shotfinal_v2.png" and not any(t.deleted for t in es.tokens)

# ...or between the letters of a text chip (becomes a stripe)
es = load("myfile_v2.png")  # myfile _ v2 . png
x0, _ = bar._rect_of(head("myfile"))
drag(chip("_"), QPoint(x0 + 2 * bar._char_w(), y()))
print("after sep between letters:", chips())
assert chips() == ["my_file", "v2", ".", "png"]
assert bar.state.separator_runs(head("my_file")) == [(2, 3)]

# never into a number, and the locked dot doesn't move
es = load("shot_010.png")
x0, _ = bar._rect_of(head("010"))
drag(chip("_"), QPoint(x0 + bar._char_w(), y()))
assert es.render() in ("shot_010.png", "shot010_.png"), es.render()
assert "0_1" not in es.render()
es = load("shot_010.png")
drag(chip("."), QPoint(bar._seam_x(0), y()))
assert es.render() == "shot_010.png"

# a delimiter goes to TEMP too
es = load("a_b.txt")
to_temp(chip("_"))
assert es.render() == "ab.txt"

# words still only land between chips (never inside one)
es = load("ab_cd_ef.txt")
x0, _ = bar._rect_of(head("cd"))
drag(chip("ab"), QPoint(x0 + bar._char_w(), y()))
assert sorted(chips()) == sorted(["ab", "_", "cd", "_", "ef", ".", "txt"]), chips()

# --- 7. double-click edits text; double-click a gap adds a chip ---------------
es = load("shot_010.png")
edit(chip("shot"), "plate")
assert es.render() == "plate_010.png" and not es.tokens[0].deleted
edit(QPoint(bar._seam_x(1), y()), "X")  # gap between plate and _
print("after edit + add:", es.render())
assert es.render() == "plateX_010.png"
QTest.mouseDClick(bar, L, NOMOD, QPoint(bar._seam_x(1), y()))
QTest.keyClick(bar._editor, Qt.Key_Escape)
app.processEvents()
assert es.render() == "plateX_010.png"

# --- 8. typing a counter into a new chip --------------------------------------
es = load("shot_010.png")
edit(QPoint(bar._seam_x(2), y()), "1001:####")
print("after counter chip:", es.render(), es.render(3))
assert es.render() == "shot_1001010.png" and es.render(3) == "shot_1004010.png"

# --- 9. editing a delimiter changes all matching ones; ctrl = just this one ----
es = load("a_b_c.txt")
edit(chip("_"), "-")
assert es.render() == "a-b-c.txt", es.render()
second = bar._rects[3]
edit(QPoint((second[1] + second[2]) // 2, y()), "+", mod=Qt.ControlModifier)
print("after delimiter edits:", es.render())
assert es.render() == "a-b+c.txt"

# --- 10. rapid repeated double-clicks never stack editors or empty chips -----
from PySide6.QtWidgets import QLineEdit


def open_editors():
    app.processEvents()
    return [e for e in bar.findChildren(QLineEdit) if e.isVisible()]


for target in ("gap", "chip"):
    es = load("shot_010_v003.exr")
    before = chips()
    for _ in range(4):
        p = QPoint(bar._seam_x(1), y()) if target == "gap" else chip("010")
        QTest.mouseClick(bar, L, NOMOD, p)
        QTest.mouseDClick(bar, L, NOMOD, p)
        assert len(open_editors()) <= 1, (target, len(open_editors()))
    if bar._editor is not None:
        QTest.keyClick(bar._editor, Qt.Key_Escape)
    assert not open_editors() and chips() == before, (target, chips())
    assert es.render() == "shot_010_v003.exr", es.render()
# an editor left open is dropped when the bar gets a new state (file switch / reset)
QTest.mouseDClick(bar, L, NOMOD, chip("010"))
load("a_b.txt")
assert bar._editor is None and not open_editors()
print("rapid double-clicks ok")

print("ALL MOUSE-DRIVEN INTERACTIONS OK")
