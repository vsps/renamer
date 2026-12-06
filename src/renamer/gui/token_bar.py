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
  - alt-click a delimiter                -> glue its two neighbours
  - alt-click a merged chip              -> split it back
  - double-click a delimiter stripe      -> split the chip there
  - double-click a chip                  -> edit its text in place (on a
                                             delimiter: every matching
                                             delimiter; ctrl+double-click
                                             for just that one)
  - double-click a gap / empty bar       -> add a new chip with your text
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, QRectF, QRegularExpression, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
    QRegularExpressionValidator,
)
from PySide6.QtWidgets import QLineEdit, QWidget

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

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.cancelled.emit()
            return
        super().keyPressEvent(event)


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
        self._x_off = 0
        self._hover_slot: int | None = None

        self._mode: str | None = None  # move/click/alt/handle/pad/insert
        self._press_pos = None
        self._press_head: int | None = None
        self._start_x = 0

        # pad drag
        self._pad_start = 0

        # rearrange drag
        self._moving = False
        self._move_grab_dx = 0
        self._move_cur_x = 0
        self._move_slots: list[int] = []  # x centres of the movable slots
        self._move_display: list[int] = []
        self._move_order: list[int] | None = None  # preview display order
        self._sep_target = None  # ("gap", slot, x) | ("into", head, index, x)
        self._target: str | None = None  # "main" / "temp" / "bin" while dragging
        self._from_temp = False
        self._grab_fx = 0.5  # where the chip was grabbed, as fractions
        self._grab_fy = 0.5
        self._cur_y = 0

        self._editor: _ChipEditor | None = None
        self._edit_head: int | None = None
        self._edit_new = False
        self._edit_all = True
        self._last_toggled: int | None = None

    # -- state ---------------------------------------------------------

    def set_state(self, state: EditState | None):
        self.state = state
        self.refresh()

    def refresh(self):
        """Re-sync layout/size with the current EditState. Call after
        any edit that didn't originate from this widget's own mouse
        handlers (which already do this internally)."""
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

    def _display(self) -> list[int]:
        if self._moving and self._move_order is not None:
            return self._move_order
        return self.state.live_chips()

    def _temp_display(self) -> list[int]:
        return [h for h in self.state.chips() if self.state.tokens[h].deleted]

    def _relayout(self):
        self._rects, self._trects = [], []
        if not self.state:
            self._total_w = 0
            self._x_off = 0
            return
        widths = [(h, self._chip_w(h)) for h in self._display()]
        main_w = sum(w for _, w in widths) + GAP * (len(widths) + 1)
        self._x_off = max(0, (self.width() - main_w) // 2)
        x = self._x_off + GAP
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

    # -- painting --------------------------------------------------------

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QColor(COLORS["bg"]))
        if not self.state:
            p.end()
            return
        y0 = self._y0()
        dragged = self._press_head if self._moving else None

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
        hot_zone = self._moving and not self._from_temp and self._target == "temp"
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
        self._paint_bin(p, self._bin_rect(), hot=self._moving and self._target == "bin")

        if dragged is not None:
            self._paint_dragged(p, dragged, y0)
        else:
            self._paint_handles(p, y0)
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

    def _paint_dragged(self, p: QPainter, head: int, y0: int):
        in_main = self._target == "main"
        scale = 1.0 if in_main else TEMP_SCALE
        w, h = self._chip_w(head) * scale, CHIP_H * scale
        left = self._move_cur_x - self._grab_fx * w
        if in_main and not self._from_temp:
            top = y0 - 6  # rearranging: stays on the row
        else:
            top = self._cur_y - self._grab_fy * h
        sep_drag = self._mode == "sep" and in_main
        p.setOpacity(0.55 if sep_drag else 1.0)  # keep the drop point visible
        self._paint_scaled(p, head, left, top, scale, lifted=True)
        p.setOpacity(1.0)
        if in_main and self._sep_target is not None:
            cx = self._sep_target[-1]
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(COLORS["caret"]))
            p.drawRect(QRect(cx - 1, y0 - 8, 3, CHIP_H + 16))

    def _chip_colors(self, head: int):
        tok = self.state.tokens[head]
        if self._is_sep(head):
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
        active = self._handle_slot_of(self._press_head) if self._mode == "pad" else None
        for k, (h, _, _) in enumerate(self._rects):
            if not self.state.is_paddable(h):
                continue
            slot = k
            x = self._seam_x(slot)
            hot = slot in (self._hover_slot, active)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 220) if hot else QColor(255, 255, 255, 90))
            p.drawRoundedRect(
                QRectF(x - HANDLE_W / 2, cy - HANDLE_H / 2, HANDLE_W, HANDLE_H), 3, 3
            )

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

    def _handle_slot_of(self, head):
        """Gap index of the padding handle for `head` (its left gap)."""
        if head is None:
            return None
        for k, (h, _, _) in enumerate(self._rects):
            if h == head:
                return k
        return None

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

    def _drop_target(self, x: int, y: int) -> str | None:
        if self._bin_rect().adjusted(-6, -6, 6, 6).contains(x, y):
            return "bin"
        if y >= self._mid_y():
            return None if self._from_temp else "temp"
        return "main"

    # -- mouse events -------------------------------------------------------

    def mousePressEvent(self, event):
        if not self.state or event.button() != Qt.LeftButton:
            return
        x = int(event.position().x())
        y = int(event.position().y())
        self._press_pos = event.position()
        self._start_x = x
        self._moving = False
        self._mode = None
        self._target = None
        self._from_temp = False
        mods = event.modifiers()

        th = self._temp_hit(x, y)
        if th is not None:
            x0, x1 = next((a, b) for h, a, b in self._trects if h == th)
            self._mode = "temp"
            self._from_temp = True
            self._press_head = th
            self._grab_fx = (x - x0) / max(1, x1 - x0)
            self._grab_fy = (y - self._ty()) / TCHIP_H
            return

        d = self._hit(x, y)
        self._press_head = self._rects[d][0] if d is not None else None

        h = self._handle_at(x, y)
        if h is not None:
            self._mode = "pad"
            self._press_head = h
            self._pad_start = self.state.pad_value(h)
            self.update()
            return

        if d is None:
            return
        _, x0, x1 = self._rects[d]
        self._grab_fx = (x - x0) / max(1, x1 - x0)
        self._grab_fy = (y - self._y0()) / CHIP_H
        self._move_grab_dx = x - x0
        if mods & Qt.AltModifier:
            self._mode = "alt"
        elif self.state.is_movable_sep(self._press_head):
            self._mode = "sep"
            self._sep_target = None
        elif self.state.is_fixed(self._press_head):
            self._mode = "click"
        else:
            self._begin_move(d, x)

    def _insert_pos(self, slot: int, display: list[int]) -> int:
        """Token position for a chip inserted at display gap `slot`:
        right after its display-left neighbour."""
        if slot == 0:
            return display[0] if display else 0
        return self.state.members(display[slot - 1])[-1] + 1

    def _begin_move(self, d: int, x: int):
        self._mode = "move"
        self._move_display = self.state.live_chips()
        self._move_slots = [
            (rx0 + rx1) // 2 for h, rx0, rx1 in self._rects if not self.state.is_fixed(h)
        ]

    def _compute_sep_target(self, x: int, y: int):
        """Where a dragged delimiter would land: between the letters of a
        text chip under the cursor, else the nearest gap between chips."""
        d = self._hit(x, y)
        if d is not None:
            h, x0, _ = self._rects[d]
            if h != self._press_head and self.state.can_insert_into(h):
                off = self._text_offset(h)
                n = len(self.state.display_text(h))
                i = round((x - x0 - off) / self._char_w())
                if 0 < i < n:
                    return ("into", h, i, x0 + off + i * self._char_w())
        slot = min(self._nearest_slot(x), self._insert_limit())
        return ("gap", slot, self._seam_x(slot))

    def _compute_move_order(self, x: int) -> list[int]:
        head = self._press_head
        centre = (x - self._move_grab_dx) + self._chip_w(head) / 2
        target = min(range(len(self._move_slots)), key=lambda k: abs(centre - self._move_slots[k]))
        movable = [h for h in self._move_display if not self.state.is_fixed(h)]
        movable.remove(head)
        movable.insert(target, head)
        it = iter(movable)
        return [h if self.state.is_fixed(h) else next(it) for h in self._move_display]

    def mouseMoveEvent(self, event):
        if not self.state:
            return
        x = int(event.position().x())
        y = int(event.position().y())
        char_w = self._char_w()

        if self._mode in ("sep", "move", "temp"):
            if not self._moving and self._moved(event):
                self._moving = True
                self.setCursor(Qt.ClosedHandCursor)
            if not self._moving:
                return
            self._move_cur_x, self._cur_y = x, y
            self._target = self._drop_target(x, y)
            head = self._press_head
            if self._mode == "temp":
                self._move_order = None
                self._relayout()
                if self._target == "main" and self.state.is_movable_sep(head):
                    slot = min(self._nearest_slot(x), self._insert_limit())
                    self._sep_target = ("gap", slot, self._seam_x(slot))
                else:
                    self._sep_target = None
            elif self._target != "main":
                # heading for TEMP / the bin: the main row closes up
                self._sep_target = None
                self._move_order = [h for h in self.state.live_chips() if h != head]
                self._relayout()
            elif self._mode == "sep":
                self._move_order = None
                self._relayout()
                self._sep_target = self._compute_sep_target(x, y)
            else:
                self._move_order = self._compute_move_order(x)
                self._relayout()
            self.update()
            return

        if self._mode == "pad":
            delta = round((self._start_x - x) / char_w)  # drag left = more padding
            new_pad = max(1, min(20, self._pad_start + delta))
            if self.state.pad_value(self._press_head) != new_pad:
                self.state.set_pad_width(self._press_head, new_pad)
                self.refresh()
                self.changed.emit()
            return

        # hover cursor feedback
        h = self._handle_at(x, y)
        slot = self._handle_slot_of(h)
        if slot != self._hover_slot:
            self._hover_slot = slot
            self.update()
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

    def _apply_sep_drop(self, head: int, target):
        if target is None:
            return
        if target[0] == "into":
            _, word, index, _ = target
            self.state.insert_into(head, word, index)
        else:
            self.state.move_to_live_gap(head, target[1])

    def _restore_at(self, head: int, x: int):
        """Bring a TEMP chip back into the name, near where it's dropped."""
        self.state.toggle_deleted(head)
        self._move_order = None
        self._relayout()
        if self.state.is_movable_sep(head):
            self.state.move_to_live_gap(head, min(self._nearest_slot(x), self._insert_limit()))
        elif not self.state.is_fixed(head):
            self._press_head = head
            self._move_grab_dx = self._chip_w(head) // 2
            self._move_display = self.state.live_chips()
            self._move_slots = [
                (a + b) // 2 for h, a, b in self._rects if not self.state.is_fixed(h)
            ]
            self.state.arrange_live(self._compute_move_order(x))

    def leaveEvent(self, event):
        if self._hover_slot is not None:
            self._hover_slot = None
            self.update()
        super().leaveEvent(event)

    def _moved(self, event) -> bool:
        return (
            self._press_pos is not None
            and (event.position() - self._press_pos).manhattanLength() > CLICK_SLOP
        )

    def mouseReleaseEvent(self, event):
        mode, self._mode = self._mode, None
        target, self._target = self._target, None
        moving, self._moving = self._moving, False
        sep_target, self._sep_target = self._sep_target, None
        order, self._move_order = self._move_order, None
        head = self._press_head
        x = int(event.position().x())
        edited = False

        if mode in ("sep", "move", "temp") and moving:
            if target == "bin":
                self.state.discard(head)
                edited = True
            elif mode == "temp":
                if target == "main":
                    self._restore_at(head, x)
                    edited = True
            elif target == "temp":
                self.state.toggle_deleted(head)
                edited = True
            elif mode == "sep":
                self._apply_sep_drop(head, sep_target)
                edited = True
            elif order is not None:
                self.state.arrange_live(order)
                edited = True
            self.setCursor(Qt.OpenHandCursor)
        elif mode == "alt":
            if not self._moved(event):
                edited = (
                    self.state.glue_around(head) if self._is_sep(head) else self.state.split_chip(head)
                )
        self._from_temp = False
        self._press_pos = None
        self.refresh()
        if edited:
            self.changed.emit()

    # -- in-place text editing ------------------------------------------

    def mouseDoubleClickEvent(self, event):
        if not self.state or event.button() != Qt.LeftButton:
            return
        self._mode = None
        x = int(event.position().x())
        y = int(event.position().y())
        if y >= self._mid_y():
            return
        d = self._hit(x, y)
        if d is not None:
            h = self._rects[d][0]
            stripe = self._stripe_at(x, y)
            if stripe is not None:
                self.state.split_at(*stripe)
                self.refresh()
                self.changed.emit()
                return
            self.refresh()
            self._edit_all = not (event.modifiers() & Qt.ControlModifier)
            self._start_editor(h)
            return
        display = self.state.live_chips()
        slot = min(self._nearest_slot(x), self._insert_limit())
        idx = self.state.insert_synthetic(
            self._insert_pos(slot, display), out_slot=self.state.live_to_full_slot(slot)
        )
        self.refresh()
        self._edit_all = False
        self._start_editor(idx, new=True)

    def _start_editor(self, head: int, new: bool = False):
        x0, x1 = self._rect_of(head)
        ed = _ChipEditor(self.state.edit_text(head), self)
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
        ed.editingFinished.connect(lambda: self._finish_edit(True))
        ed.cancelled.connect(lambda: self._finish_edit(False))
        self._editor, self._edit_head, self._edit_new = ed, head, new
        ed.show()
        ed.setFocus()
        ed.selectAll()

    def _finish_edit(self, commit: bool):
        ed = self._editor
        if ed is None:
            return
        self._editor = None
        text, h, new = ed.text(), self._edit_head, self._edit_new
        ed.blockSignals(True)
        ed.hide()
        ed.deleteLater()
        if commit:
            if parse_sequence_pattern(text) is None:
                text = text.replace(":", "")
            self.state.set_text(h, text, all_matching=self._edit_all)
        elif new:
            self.state.remove_token_at(h)
        self.refresh()
        self.changed.emit()
