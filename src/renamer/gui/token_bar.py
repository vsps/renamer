"""TokenBar: the flat, drag-editable visualisation of one filename's
chips, styled like the reference tag UI (flat rounded colour chips,
mono text). Two rows:

  - the main row: the chips that make up the new name, centred
  - TEMP: chips left out of the name (deleted), smaller, centred, with a
    bin on the right

Interactions:
  - drag a chip down into TEMP           -> leave it out of the name (a
                                             word takes its doubled-up
                                             delimiter with it); the main
                                             row closes up
  - drag a TEMP chip back up             -> put it back, where you drop it
  - drag any chip onto the bin           -> remove it for good
  - drag a word chip along the main row  -> rearrange between chips;
                                             delimiters and the extension
                                             stay in their slots
  - drag a delimiter chip                -> move it to any gap, or drop it
                                             between the letters of a text
                                             chip (it becomes a stripe)
  - drag the handle left of a number
    or counter chip                      -> stretch zero-padding
  - click a delimiter chip               -> toggle it off: merge into its
                                             left neighbour as a stripe when
                                             that neighbour can absorb it,
                                             else just drop its character
                                             from the name (click again to
                                             restore it)
  - click a stripe inside a chip         -> split it back out into its own
                                             delimiter chip
  - alt-click a delimiter                -> glue its two neighbours
  - alt-click a merged chip              -> split it back
  - click the + badge between two chips  -> glue them into one (it shows
                                             when nothing separates them
                                             any more: their delimiter was
                                             deleted or dragged to TEMP)
  - double-click a delimiter stripe      -> split the chip there
  - double-click a chip                  -> edit its text in place (on a
                                             delimiter: every matching
                                             delimiter; ctrl+double-click
                                             for just that one)
  - double-click a gap / empty bar       -> add a new chip with your text
"""
from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRect, QRectF, QRegularExpression, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
    QRegularExpressionValidator,
)
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget

from ..rename_logic import EditState, parse_sequence_pattern
from .style import COLORS, TAG_PALETTE, TAG_TEXT_COLOR, mono_family, ui_family

CHIP_H = 84
CHIP_RADIUS = 6
FONT_PX = 26
TOP_PAD = 22  # above the main row
GAP = 12  # space between chips, where the drag handle lives
SEP_PAD = 7  # delimiter chips get a little side padding so they're grabbable
HANDLE_HIT = 9  # px either side of a seam that grabs its handle
HANDLE_W = 6
HANDLE_H = 32
# the + badge that joins two chips which nothing separates any more: a
# small circle straddling their top edge, centred on the gap between them
JOIN_R = 9
JOIN_ARM = 4.0  # half-length of the plus sign's arms
JOIN_HIT = JOIN_R + 2
CLICK_SLOP = 4
# TEMP row: same chips drawn at TEMP_SCALE, with a label and a bin
TEMP_SCALE = 0.6
TCHIP_H = round(CHIP_H * TEMP_SCALE)
TGAP = round(GAP * TEMP_SCALE)
LABEL_GAP = 20  # main row -> "TEMP" label
LABEL_H = 16
TEMP_PAD = 10  # padding inside the TEMP drop zone
BOTTOM_PAD = 8
BIN_W = 34
TOTAL_H = TOP_PAD + CHIP_H + LABEL_GAP + LABEL_H + TCHIP_H + 2 * TEMP_PAD + BOTTOM_PAD
# ':' is allowed while typing so "1001:####" works; _finish_edit strips it
# from anything that isn't a counter pattern.
BAD_FILENAME_CHARS = r'[^\\/*?"<>|]*'


class _ChipEditor(QLineEdit):
    """In-place text editor laid over a chip. Enter/focus-out commits
    (editingFinished), Escape cancels."""

    cancelled = Signal()

    def __init__(self, text: str, parent, head: int, new: bool, all_matching: bool):
        super().__init__(text, parent)
        self.head = head  # chip being edited
        self.new = new  # a chip inserted just for this edit (removed on cancel)
        self.all_matching = all_matching  # delimiter edit applies to every matching one

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.cancelled.emit()
            return
        super().keyPressEvent(event)


@dataclass
class _Gesture:
    """One press-move-release on the bar; exists from press to release.

    mode: "move" (word chip), "sep" (delimiter chip), "temp" (TEMP chip),
    "pad" (zero-pad handle) or "alt" (alt-click)."""

    mode: str
    head: int
    press: QPointF
    grab_fx: float = 0.5  # where the chip was grabbed, as fractions of its size
    grab_fy: float = 0.5
    grab_dx: int = 0  # cursor x minus the chip's left edge
    pad_start: int = 0  # "pad": padding at press
    display: list[int] = field(default_factory=list)  # "move": live chips at press
    slots: list[int] = field(default_factory=list)  # "move": x centres of movable slots
    # the live drag, once the cursor has passed CLICK_SLOP
    moving: bool = False
    x: int = 0
    y: int = 0
    target: str | None = None  # "main" / "temp" / "bin"
    sep_target: tuple | None = None  # ("gap", slot, x) | ("into", head, index, x)
    order: list[int] | None = None  # main row display order while dragging

    @property
    def from_temp(self) -> bool:
        return self.mode == "temp"


class TokenBar(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state: EditState | None = None
        self.setMouseTracking(True)
        self.setMinimumHeight(TOTAL_H)
        self._font = QFont(mono_family())
        self._font.setPixelSize(FONT_PX)
        self._metrics = QFontMetrics(self._font)
        self._label_font = QFont(ui_family())
        self._label_font.setPixelSize(12)
        self._label_font.setWeight(QFont.Light)
        self._label_font.setLetterSpacing(QFont.AbsoluteSpacing, 1.5)
        self._rects: list[tuple[int, int, int]] = []  # main row: (head, x0, x1)
        self._trects: list[tuple[int, int, int]] = []  # TEMP row: (head, x0, x1)
        self._total_w = 0
        self._hover_slot: int | None = None  # padding handle under the cursor
        self._hover_join: int | None = None  # x of the join badge under the cursor

        # interaction state, at most one of each at a time; all of it holds
        # chip indices into self.state, so _reset_interaction() drops it
        self._g: _Gesture | None = None  # press-move-release in progress
        self._editor: _ChipEditor | None = None  # in-place text editor
        self._pending_click: tuple | None = None  # click waiting out a double-click
        self._swallow_dclick = False  # this click closed the editor
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.timeout.connect(self._fire_pending_click)

    # -- state ---------------------------------------------------------

    def set_state(self, state: EditState | None):
        self._reset_interaction()
        self.state = state
        self.refresh()

    def _reset_interaction(self):
        """Drop any gesture, pending click or open editor without applying
        it (they point at chips of the state being replaced)."""
        self._g = None
        self._click_timer.stop()
        self._pending_click = None
        self._swallow_dclick = False
        self._discard_editor()

    def refresh(self):
        """Re-sync layout/size with the current EditState. Call after
        any edit that didn't originate from this widget's own mouse
        handlers (which already do this internally)."""
        self._hover_join = None  # badges move with the chips
        self._relayout()
        self._resize_to_content()
        self.update()

    def _resize_to_content(self):
        self.setMinimumWidth(max(self._total_w, 1))
        self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout()

    def _char_w(self) -> int:
        return self._metrics.horizontalAdvance("0")

    def _is_sep(self, head: int) -> bool:
        return self.state.chip_kind(head) == "sep"

    def _text_offset(self, head: int) -> int:
        return SEP_PAD if self._is_sep(head) else 0

    def _chip_w(self, head: int) -> int:
        text_w = len(self.state.display_text(head)) * self._char_w()
        if self._is_sep(head):
            return max(text_w, self._char_w() // 2) + 2 * SEP_PAD
        return max(text_w, self._char_w()) + self._text_offset(head)

    def _y0(self) -> int:
        """Top of the main row."""
        return max(0, (self.height() - TOTAL_H) // 2) + TOP_PAD

    def _label_y(self) -> int:
        return self._y0() + CHIP_H + LABEL_GAP

    def _zone(self) -> QRect:
        """The TEMP drop zone."""
        top = self._label_y() + LABEL_H
        return QRect(1, top, self.width() - 2, TCHIP_H + 2 * TEMP_PAD)

    def _ty(self) -> int:
        """Top of the TEMP chips."""
        return self._zone().top() + TEMP_PAD

    def _mid_y(self) -> int:
        """Drags below this line target TEMP."""
        return self._y0() + CHIP_H + LABEL_GAP // 2

    def _bin_rect(self) -> QRect:
        z = self._zone()
        return QRect(z.right() - BIN_W - 8, z.center().y() - BIN_W // 2, BIN_W, BIN_W)

    def _drag(self) -> _Gesture | None:
        """The gesture, if it has turned into a drag."""
        return self._g if self._g is not None and self._g.moving else None

    def _display(self) -> list[int]:
        g = self._drag()
        if g is not None and g.order is not None:
            return g.order
        return self.state.live_chips()

    def _temp_display(self) -> list[int]:
        return [h for h in self.state.chips() if self.state.tokens[h].deleted]

    def _relayout(self):
        self._rects, self._trects = [], []
        if not self.state:
            self._total_w = 0
            return
        widths = [(h, self._chip_w(h)) for h in self._display()]
        main_w = sum(w for _, w in widths) + GAP * (len(widths) + 1)
        x = max(0, (self.width() - main_w) // 2) + GAP
        for h, w in widths:
            self._rects.append((h, x, x + w))
            x += w + GAP

        twidths = [(h, round(self._chip_w(h) * TEMP_SCALE)) for h in self._temp_display()]
        temp_w = sum(w for _, w in twidths) + TGAP * max(0, len(twidths) - 1)
        x = max(BIN_W + 24, (self.width() - temp_w) // 2)
        for h, w in twidths:
            self._trects.append((h, x, x + w))
            x += w + TGAP
        self._total_w = max(main_w, temp_w + 2 * (BIN_W + 24))

    def sizeHint(self):
        self._relayout()
        return QSize(max(self._total_w, 400), TOTAL_H)

    def _rect_of(self, head: int):
        for h, x0, x1 in self._rects:
            if h == head:
                return x0, x1
        return None

    def _index_of(self, head: int | None) -> int | None:
        """Main-row display index of `head` (also its padding handle's gap)."""
        for k, (h, _, _) in enumerate(self._rects):
            if h == head:
                return k
        return None

    # -- painting --------------------------------------------------------

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QColor(COLORS["bg"]))
        if not self.state:
            p.end()
            return
        y0 = self._y0()
        g = self._drag()
        dragged = g.head if g is not None else None

        # main row
        p.setFont(self._font)
        for h, x0, x1 in self._rects:
            rect = QRect(x0, y0, x1 - x0, CHIP_H)
            if h == dragged:
                self._paint_slot(p, QRectF(rect))
                continue
            self._paint_chip(p, rect, h)

        # TEMP label, drop zone, chips, bin
        p.setFont(self._label_font)
        p.setPen(QColor(COLORS["muted"]))
        p.drawText(QRect(0, self._label_y(), 200, LABEL_H), Qt.AlignLeft | Qt.AlignVCenter, "TEMP")
        zone = self._zone()
        hot_zone = g is not None and not g.from_temp and g.target == "temp"
        p.setPen(QPen(QColor(COLORS["outline"] if hot_zone else COLORS["border"]), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(zone).adjusted(0.5, 0.5, -0.5, -0.5), CHIP_RADIUS, CHIP_RADIUS)
        if not self._trects:
            p.setPen(QColor(COLORS["disabled"]))
            p.drawText(zone, Qt.AlignCenter, "DRAG CHIPS HERE TO LEAVE THEM OUT")
        ty = self._ty()
        for h, x0, x1 in self._trects:
            if h == dragged:
                self._paint_slot(p, QRectF(x0, ty, x1 - x0, TCHIP_H))
                continue
            self._paint_scaled(p, h, x0, ty, TEMP_SCALE)
        self._paint_bin(p, self._bin_rect(), hot=g is not None and g.target == "bin")

        if g is not None:
            self._paint_dragged(p, g, y0)
        else:
            self._paint_handles(p, y0)
            self._paint_join_badges(p, y0)
        p.end()

    def _paint_slot(self, p: QPainter, r: QRectF):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(COLORS["slot"]))
        p.drawRoundedRect(r, CHIP_RADIUS, CHIP_RADIUS)

    def _paint_scaled(self, p: QPainter, head: int, x: float, y: float, scale: float,
                      lifted: bool = False):
        p.save()
        p.translate(x, y)
        p.scale(scale, scale)
        p.setFont(self._font)
        self._paint_chip(p, QRect(0, 0, self._chip_w(head), CHIP_H), head, lifted=lifted)
        p.restore()

    def _paint_dragged(self, p: QPainter, g: _Gesture, y0: int):
        in_main = g.target == "main"
        scale = 1.0 if in_main else TEMP_SCALE
        w, h = self._chip_w(g.head) * scale, CHIP_H * scale
        left = g.x - g.grab_fx * w
        if in_main and not g.from_temp:
            top = y0 - 6  # rearranging: stays on the row
        else:
            top = g.y - g.grab_fy * h
        sep_drag = g.mode == "sep" and in_main
        p.setOpacity(0.55 if sep_drag else 1.0)  # keep the drop point visible
        self._paint_scaled(p, g.head, left, top, scale, lifted=True)
        p.setOpacity(1.0)
        if in_main and g.sep_target is not None:
            cx = g.sep_target[-1]
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(COLORS["caret"]))
            p.drawRect(QRect(cx - 1, y0 - 8, 3, CHIP_H + 16))

    def _chip_colors(self, head: int):
        tok = self.state.tokens[head]
        if self._is_sep(head):
            if tok.skipped:
                return QColor(COLORS["sep_deleted"]), QColor(COLORS["muted"])
            return QColor(COLORS["sep_chip"]), QColor(COLORS["sep_text"])
        return QColor(TAG_PALETTE[tok.color % len(TAG_PALETTE)]), QColor(TAG_TEXT_COLOR)

    def _paint_bin(self, p: QPainter, r: QRect, hot: bool = False):
        p.setPen(QPen(QColor(COLORS["danger"] if hot else COLORS["outline"]), 1))
        p.setBrush(QColor(COLORS["danger"]) if hot else Qt.NoBrush)
        p.drawRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), CHIP_RADIUS, CHIP_RADIUS)
        p.setPen(QPen(QColor(TAG_TEXT_COLOR if hot else COLORS["text"]), 1.4))
        p.setBrush(Qt.NoBrush)
        cx, top = r.center().x() + 0.5, r.center().y() - 7.5
        p.drawLine(QPointF(cx - 7, top + 2), QPointF(cx + 7, top + 2))  # lid
        p.drawLine(QPointF(cx - 2.5, top), QPointF(cx + 2.5, top))  # handle
        p.drawRoundedRect(QRectF(cx - 5.5, top + 4.5, 11, 11.5), 1.5, 1.5)  # can
        p.drawLine(QPointF(cx - 2, top + 7.5), QPointF(cx - 2, top + 13))
        p.drawLine(QPointF(cx + 2, top + 7.5), QPointF(cx + 2, top + 13))

    def _paint_chip(self, p: QPainter, rect: QRect, head: int, lifted: bool = False):
        disp = self.state.display_text(head)
        fill, text_color = self._chip_colors(head)

        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(rect, CHIP_RADIUS, CHIP_RADIUS)
        if lifted:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(TAG_TEXT_COLOR), 1))
            p.drawRoundedRect(rect.adjusted(0, 0, -1, -1), CHIP_RADIUS, CHIP_RADIUS)

        off = self._text_offset(head)
        text_rect = rect.adjusted(off, 0, -(SEP_PAD if self._is_sep(head) else 0), 0)
        # a delimiter that's part of this word: square, desaturated stripe
        stripe = QColor.fromHsvF(
            fill.hsvHueF(), fill.hsvSaturationF() * 0.35, min(1.0, fill.valueF() * 0.93)
        )
        runs = self.state.separator_runs(head)
        if runs:
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(rect), CHIP_RADIUS, CHIP_RADIUS)
            p.save()
            p.setClipPath(clip)
            p.setPen(Qt.NoPen)
            p.setBrush(stripe)
            for a, b in runs:
                p.drawRect(QRect(
                    rect.left() + off + a * self._char_w(), rect.top(),
                    (b - a) * self._char_w(), rect.height(),
                ))
            p.restore()
        p.setPen(QPen(text_color, 1))
        # show spaces as a faint dot so a space chip isn't blank
        shown = disp.replace(" ", "\u00b7") if self._is_sep(head) else disp
        p.drawText(text_rect, Qt.AlignCenter, shown)

    def _paint_handles(self, p: QPainter, y0: int):
        cy = y0 + CHIP_H / 2
        g = self._g
        active = self._index_of(g.head) if g is not None and g.mode == "pad" else None
        for slot, (h, _, _) in enumerate(self._rects):
            if not self.state.is_paddable(h):
                continue
            x = self._seam_x(slot)
            hot = slot in (self._hover_slot, active)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 220) if hot else QColor(255, 255, 255, 90))
            p.drawRoundedRect(
                QRectF(x - HANDLE_W / 2, cy - HANDLE_H / 2, HANDLE_W, HANDLE_H), 3, 3
            )

    def _paint_join_badges(self, p: QPainter, y0: int):
        """A + in a circle on the seam between two chips that nothing
        separates any more: click it to glue them back into one chip."""
        for _, jx in self._join_gaps():
            hot = jx == self._hover_join
            c = QPointF(jx, y0)
            p.setPen(QPen(QColor(COLORS["outline_hover"] if hot else COLORS["outline"]), 1.2))
            p.setBrush(QColor(COLORS["bg"]))  # opaque: it sits over both chips
            p.drawEllipse(c, JOIN_R, JOIN_R)
            p.setPen(QPen(QColor("#ffffff" if hot else COLORS["text"]), 1.6))
            p.drawLine(QPointF(jx - JOIN_ARM, y0), QPointF(jx + JOIN_ARM, y0))
            p.drawLine(QPointF(jx, y0 - JOIN_ARM), QPointF(jx, y0 + JOIN_ARM))

    # -- hit testing -------------------------------------------------------

    def _in_band(self, y: int) -> bool:
        y0 = self._y0()
        return y0 <= y <= y0 + CHIP_H

    def _hit(self, x: int, y: int | None = None):
        """Main-row display index of the chip under (x, y), or None."""
        if y is not None and not self._in_band(y):
            return None
        for d, (_, x0, x1) in enumerate(self._rects):
            if x0 <= x <= x1:
                return d
        return None

    def _temp_hit(self, x: int, y: int):
        """TEMP chip under (x, y), or None."""
        ty = self._ty()
        if not ty <= y <= ty + TCHIP_H:
            return None
        for h, x0, x1 in self._trects:
            if x0 <= x <= x1:
                return h
        return None

    def _seam_x(self, slot: int) -> int:
        if not self._rects:
            return self.width() // 2
        lo = self._rects[slot - 1][2] if slot > 0 else self._rects[0][1] - GAP
        hi = self._rects[slot][1] if slot < len(self._rects) else self._rects[-1][2] + GAP
        return (lo + hi) // 2

    def _join_gaps(self) -> list[tuple[int, int]]:
        """(display slot, x) for every pair of neighbouring main-row chips
        that can be glued back into one: nothing separates them any more
        (their delimiter was deleted or dragged down to TEMP)."""
        if not self.state:
            return []
        heads = [h for h, _, _ in self._rects]
        return [
            (k, self._seam_x(k))
            for k in range(1, len(heads))
            if self.state.can_join(heads[k - 1], heads[k])
        ]

    def _join_at(self, x: int, y: int) -> tuple[int, int] | None:
        """(display slot, x) of the join badge under (x, y), or None. The
        badge straddles the top edge of the two chips it joins."""
        if self._g is not None:  # no badges while a drag is running
            return None
        cy = self._y0()
        for k, jx in self._join_gaps():
            if (x - jx) ** 2 + (y - cy) ** 2 <= JOIN_HIT**2:
                return k, jx
        return None

    def _nearest_slot(self, x: int) -> int:
        """Display gap (0..n) closest to x."""
        if not self._rects:
            return 0
        d = self._hit(x)
        if d is not None:
            _, x0, x1 = self._rects[d]
            return d if (x - x0) <= (x1 - x) else d + 1
        return min(range(len(self._rects) + 1), key=lambda s: abs(x - self._seam_x(s)))

    def _insert_limit(self) -> int:
        """Inserted chips can't go after the locked extension."""
        for k, (h, _, _) in enumerate(self._rects):
            if self.state.is_locked(h):
                return k
        return len(self._rects)

    def _gap_slot(self, x: int) -> int:
        """Nearest gap a chip can be inserted or dropped into."""
        return min(self._nearest_slot(x), self._insert_limit())

    def _movable_slots(self) -> list[int]:
        return [(a + b) // 2 for h, a, b in self._rects if not self.state.is_fixed(h)]

    def _handle_at(self, x: int, y: int):
        """Number/counter chip whose padding handle is under (x, y)."""
        if not self._rects or not self._in_band(y):
            return None
        best, best_d = None, HANDLE_HIT + 1
        for k, (h, _, _) in enumerate(self._rects):
            if not self.state.is_paddable(h):
                continue
            dist = abs(x - self._seam_x(k))
            if dist < best_d:
                best, best_d = h, dist
        return best

    def _stripe_at(self, x: int, y: int):
        """(head, char index) if (x, y) is on a delimiter stripe."""
        d = self._hit(x, y)
        if d is None:
            return None
        h, x0, _ = self._rects[d]
        idx = (x - x0 - self._text_offset(h)) // self._char_w()
        for a, b in self.state.separator_runs(h):
            if a <= idx < b:
                return h, idx
        return None

    def _drop_target(self, x: int, y: int, from_temp: bool) -> str | None:
        if self._bin_rect().adjusted(-6, -6, 6, 6).contains(x, y):
            return "bin"
        if y >= self._mid_y():
            return None if from_temp else "temp"
        return "main"

    def _sep_target_at(self, x: int, y: int, head: int):
        """Where a dragged delimiter would land: between the letters of a
        text chip under the cursor, else the nearest gap between chips."""
        d = self._hit(x, y)
        if d is not None:
            h, x0, _ = self._rects[d]
            if h != head and self.state.can_insert_into(h):
                off = self._text_offset(h)
                n = len(self.state.display_text(h))
                i = round((x - x0 - off) / self._char_w())
                if 0 < i < n:
                    return ("into", h, i, x0 + off + i * self._char_w())
        slot = self._gap_slot(x)
        return ("gap", slot, self._seam_x(slot))

    def _order_with(self, head: int, centre: float, display: list[int],
                    slots: list[int]) -> list[int]:
        """`display` with word chip `head` moved to the movable slot nearest
        `centre`; delimiters and other fixed chips keep their places."""
        target = min(range(len(slots)), key=lambda k: abs(centre - slots[k]))
        movable = [h for h in display if not self.state.is_fixed(h) and h != head]
        movable.insert(target, head)
        it = iter(movable)
        return [h if self.state.is_fixed(h) else next(it) for h in display]

    def _insert_pos(self, slot: int, display: list[int]) -> int:
        """Token position for a chip inserted at display gap `slot`:
        right after its display-left neighbour."""
        if slot == 0:
            return display[0] if display else 0
        return self.state.members(display[slot - 1])[-1] + 1

    def _after_edit(self, edited: bool):
        self.refresh()
        if edited:
            self.changed.emit()

    # -- mouse events -------------------------------------------------------

    def mousePressEvent(self, event):
        if not self.state or event.button() != Qt.LeftButton:
            return
        self._g = None
        # a click on the bar while editing only commits the edit, and the
        # double-click it may turn into is ignored
        self._swallow_dclick = self._editor is not None
        if self._editor is not None:
            self._finish_edit(True)
            return
        x, y = int(event.position().x()), int(event.position().y())
        if (join := self._join_at(x, y)) is not None:
            self._join(join[0])
            return
        self._g = self._gesture_at(event)
        self.update()

    def _gesture_at(self, event) -> _Gesture | None:
        """What a press at this point starts, if anything."""
        pos = event.position()
        x, y = int(pos.x()), int(pos.y())
        th = self._temp_hit(x, y)
        if th is not None:
            x0, x1 = next((a, b) for h, a, b in self._trects if h == th)
            return _Gesture("temp", th, pos, grab_fx=(x - x0) / max(1, x1 - x0),
                            grab_fy=(y - self._ty()) / TCHIP_H)
        h = self._handle_at(x, y)
        if h is not None:
            return _Gesture("pad", h, pos, pad_start=self.state.pad_value(h))
        d = self._hit(x, y)
        if d is None:
            return None
        head, x0, x1 = self._rects[d]
        if event.modifiers() & Qt.AltModifier:
            mode = "alt"
        elif self.state.is_movable_sep(head):
            mode = "sep"
        elif self.state.is_fixed(head):
            return None
        else:
            mode = "move"
        g = _Gesture(mode, head, pos, grab_fx=(x - x0) / max(1, x1 - x0),
                     grab_fy=(y - self._y0()) / CHIP_H, grab_dx=x - x0)
        if mode == "move":
            g.display, g.slots = self.state.live_chips(), self._movable_slots()
        return g

    def _moved(self, g: _Gesture, pos: QPointF) -> bool:
        return (pos - g.press).manhattanLength() > CLICK_SLOP

    def mouseMoveEvent(self, event):
        if not self.state:
            return
        x, y = int(event.position().x()), int(event.position().y())
        g = self._g
        if g is None or g.mode == "alt":
            self._hover(x, y)
            return

        if g.mode == "pad":
            delta = round((g.press.x() - x) / self._char_w())  # drag left = more padding
            new_pad = max(1, min(20, g.pad_start + delta))
            if self.state.pad_value(g.head) != new_pad:
                self.state.set_pad_width(g.head, new_pad)
                self._after_edit(True)
            return

        if not g.moving:
            if not self._moved(g, event.position()):
                return
            g.moving = True
            self.setCursor(Qt.ClosedHandCursor)
        g.x, g.y = x, y
        g.target = self._drop_target(x, y, g.from_temp)
        g.order = g.sep_target = None
        if g.target != "main":
            if not g.from_temp:  # heading for TEMP / the bin: the main row closes up
                g.order = [h for h in self.state.live_chips() if h != g.head]
        elif g.mode == "move":
            centre = x - g.grab_dx + self._chip_w(g.head) / 2
            g.order = self._order_with(g.head, centre, g.display, g.slots)
        self._relayout()
        if g.target == "main" and self.state.is_movable_sep(g.head):
            if g.from_temp:
                slot = self._gap_slot(x)
                g.sep_target = ("gap", slot, self._seam_x(slot))
            else:
                g.sep_target = self._sep_target_at(x, y, g.head)
        self.update()

    def _hover(self, x: int, y: int):
        """Cursor and handle highlight feedback when no drag is running."""
        join = self._join_at(x, y)
        jx = join[1] if join is not None else None
        h = None if jx is not None else self._handle_at(x, y)
        slot = self._index_of(h)
        if slot != self._hover_slot or jx != self._hover_join:
            self._hover_slot, self._hover_join = slot, jx
            self.update()
        if jx is not None:
            self.setCursor(Qt.PointingHandCursor)
            return
        d = self._hit(x, y)
        if h is not None:
            self.setCursor(Qt.SizeHorCursor)
        elif self._temp_hit(x, y) is not None or (d is not None and (
            not self.state.is_fixed(self._rects[d][0])
            or self.state.is_movable_sep(self._rects[d][0])
        )):
            self.setCursor(Qt.OpenHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    def leaveEvent(self, event):
        if self._hover_slot is not None or self._hover_join is not None:
            self._hover_slot = self._hover_join = None
            self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        g, self._g = self._g, None
        if g is None or not self.state:
            return
        pos = event.position()
        x, y = int(pos.x()), int(pos.y())
        edited = False
        if g.moving:
            edited = self._drop(g, x)
            self.setCursor(Qt.OpenHandCursor)
        elif g.mode == "sep":
            self._defer_click(("sep", g.head))
        elif g.mode == "move" and (stripe := self._stripe_at(x, y)) is not None:
            self._defer_click(("split", stripe))
        elif g.mode == "alt" and not self._moved(g, pos):
            edited = (
                self.state.glue_around(g.head) if self._is_sep(g.head)
                else self.state.split_chip(g.head)
            )
        self._after_edit(edited)

    def _join(self, slot: int):
        """Glue the two chips either side of the join badge at display
        gap `slot` into one chip."""
        if self.state is None or not 0 < slot < len(self._rects):
            return
        left, right = self._rects[slot - 1][0], self._rects[slot][0]
        self._hover_join = None
        # the badge goes away with the join, and the chips under it take
        # the double-click this click may still turn into
        self._swallow_dclick = True
        self._after_edit(self.state.join_chips(left, right))

    def _drop(self, g: _Gesture, x: int) -> bool:
        """Apply a finished drag. Returns True if the model changed."""
        if g.target == "bin":
            self.state.discard(g.head)
        elif g.from_temp:
            if g.target != "main":
                return False
            self._restore_at(g.head, x)
        elif g.target == "temp":
            self.state.toggle_deleted(g.head)
        elif g.mode == "sep":
            if g.sep_target is None:
                return False
            if g.sep_target[0] == "into":
                _, word, index, _ = g.sep_target
                self.state.insert_into(g.head, word, index)
            else:
                self.state.move_to_live_gap(g.head, g.sep_target[1])
        elif g.order is not None:
            self.state.arrange_live(g.order)
        else:
            return False
        return True

    def _restore_at(self, head: int, x: int):
        """Bring a TEMP chip back into the name, near where it's dropped."""
        self.state.toggle_deleted(head)
        self._relayout()
        if self.state.is_movable_sep(head):
            self.state.move_to_live_gap(head, self._gap_slot(x))
        elif not self.state.is_fixed(head):
            order = self._order_with(head, x, self.state.live_chips(), self._movable_slots())
            self.state.arrange_live(order)

    # -- single clicks that wait out a possible double-click -----------------

    def _defer_click(self, action: tuple):
        self._pending_click = action
        self._click_timer.start(QApplication.doubleClickInterval())

    def _apply_click(self, action: tuple) -> bool:
        kind, arg = action
        if kind == "sep":
            return self.state.toggle_sep(arg)
        return self.state.split_at(*arg)  # "split"

    def _fire_pending_click(self):
        action, self._pending_click = self._pending_click, None
        if action is not None and self.state:
            self._after_edit(self._apply_click(action))

    # -- in-place text editing ------------------------------------------

    def mouseDoubleClickEvent(self, event):
        if not self.state or event.button() != Qt.LeftButton:
            return
        # the double-click replaces the second press: whatever the first
        # click set up (gesture, deferred click) is superseded
        self._g = None
        self._click_timer.stop()
        self._pending_click = None
        if self._editor is not None or self._swallow_dclick:
            self._swallow_dclick = False
            self._finish_edit(True)
            return
        self.refresh()
        x, y = int(event.position().x()), int(event.position().y())
        if y >= self._mid_y():
            return
        d = self._hit(x, y)
        if d is None:  # a gap: insert a new chip and type into it
            slot = self._gap_slot(x)
            idx = self.state.insert_synthetic(
                self._insert_pos(slot, self.state.live_chips()),
                out_slot=self.state.live_to_full_slot(slot),
            )
            self.refresh()
            self._start_editor(idx, new=True)
        elif (stripe := self._stripe_at(x, y)) is not None:
            self._after_edit(self._apply_click(("split", stripe)))
        else:
            ctrl = bool(event.modifiers() & Qt.ControlModifier)
            self._start_editor(self._rects[d][0], all_matching=not ctrl)

    def _start_editor(self, head: int, new: bool = False, all_matching: bool = False):
        x0, x1 = self._rect_of(head)
        ed = _ChipEditor(self.state.edit_text(head), self, head, new, all_matching)
        ed.setValidator(QRegularExpressionValidator(QRegularExpression(BAD_FILENAME_CHARS), ed))
        ed.setAlignment(Qt.AlignCenter)
        fill, text_color = self._chip_colors(head)
        if new:
            fill = QColor(TAG_PALETTE[self.state.tokens[head].color % len(TAG_PALETTE)])
            text_color = QColor(TAG_TEXT_COLOR)
        ed.setStyleSheet(
            f"QLineEdit {{ background: {fill.name()}; color: {text_color.name()}; "
            f"border: 2px solid {TAG_TEXT_COLOR}; border-radius: {CHIP_RADIUS}px; padding: 0px; "
            f'font-family: "{self._font.family()}"; font-size: {FONT_PX}px; }}'
        )
        w = max(x1 - x0, self._char_w() * 6) + 8
        ed.setGeometry((x0 + x1) // 2 - w // 2, self._y0(), w, CHIP_H)
        # bound to this editor, so a late editingFinished from a closing
        # editor can't finish its successor
        ed.editingFinished.connect(lambda: self._finish_edit(True, ed))
        ed.cancelled.connect(lambda: self._finish_edit(False, ed))
        self._editor = ed
        ed.show()
        ed.setFocus()
        ed.selectAll()

    def _discard_editor(self):
        """Close the editor without touching the model."""
        ed, self._editor = self._editor, None
        if ed is not None:
            ed.blockSignals(True)
            ed.hide()
            ed.deleteLater()

    def _finish_edit(self, commit: bool, ed: _ChipEditor | None = None):
        if self._editor is None or (ed is not None and ed is not self._editor):
            return
        ed = self._editor
        self._discard_editor()
        if commit:
            text = ed.text()
            if parse_sequence_pattern(text) is None:
                text = text.replace(":", "")
            self.state.set_text(ed.head, text, all_matching=ed.all_matching)
        elif ed.new:
            self.state.remove_token_at(ed.head)
        self._after_edit(True)
