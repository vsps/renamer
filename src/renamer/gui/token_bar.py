"""TokenBar: the flat, drag-editable visualisation of one filename's
tokens, styled like the reference tag UI (flush flat-colour rounded
chips, no borders, mono text), centred in the bar.

The bar shows chips in *output order* (EditState.output_order), so
rearranging here is the same thing as the "Output order" row.

Interactions:
  - click a chip, no movement        -> toggle delete (strikethrough)
  - drag a chip                       -> rearrange: the chip follows
                                          the cursor and the others
                                          shuffle out of the way
  - drag the little handle on the
    seam between two chips            -> resize that boundary,
                                          extending one neighbour and
                                          shrinking the other (only
                                          between two text chips that
                                          are still side by side as in
                                          the original name)
  - drag the handle on the left
    edge of a number chip             -> stretch zero-padding
  - double-click a chip               -> edit its text in place
  - double-click a gap / empty bar    -> add a new chip with your text
  - shift+drag anywhere                -> open up a new gap and fill it
                                          with a literal inserted
                                          token (drag again on it to
                                          resize or empty it away)
"""
from __future__ import annotations

from PySide6.QtCore import QRect, QRectF, QRegularExpression, QSize, Qt
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen, QRegularExpressionValidator
from PySide6.QtWidgets import QLineEdit, QWidget

from ..rename_logic import EditState, parse_sequence_pattern
from ..tokenizer import split_trailing_delims
from .style import TAG_PALETTE, TAG_TEXT_COLOR, COLORS, mono_family

CHIP_H = 84
CHIP_PAD_X = 0  # chips hug their text, like the reference
GAP = 12  # space between chips, where the drag handle lives
CHIP_RADIUS = 6
FONT_PX = 26
VPAD = 26  # breathing room above/below the chips
HANDLE_HIT = 9  # px either side of a seam that grabs its handle
HANDLE_W = 6
HANDLE_H = 32
CLICK_SLOP = 4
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
        self.setMinimumHeight(CHIP_H + 2 * VPAD)
        self._font = QFont(mono_family())
        self._font.setPixelSize(FONT_PX)
        self._metrics = QFontMetrics(self._font)
        self._rects: list[tuple[int, int, int]] = []  # (token_index, x0, x1) in display order
        self._total_w = 400
        self._x_off = 0
        self._hover_slot: int | None = None
        self._active_slot: int | None = None

        self._drag_mode: str | None = None  # "boundary" | "pad" | "insert" | "move"
        self._drag_index: int | None = None
        self._drag_start_x: int = 0
        self._drag_applied: int = 0
        self._any_change_applied = False
        self._insert_index: int | None = None
        self._insert_side: str | None = None
        self._insert_orig_len: int = 0
        self._press_pos = None
        self._press_index: int | None = None

        self._editor: _ChipEditor | None = None
        self._edit_token: int | None = None
        self._edit_new = False
        self._last_toggled: int | None = None

        self._moving = False
        self._move_token: int | None = None
        self._move_grab_dx = 0
        self._move_cur_x = 0
        self._move_order: list[int] | None = None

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

    def _chip_w(self, token_index: int) -> int:
        disp = self.state.display_text(token_index)
        return max(len(disp), 1) * self._char_w() + CHIP_PAD_X * 2

    def _y0(self) -> int:
        return (self.height() - CHIP_H) // 2

    def _display_order(self) -> list[int]:
        if self._moving and self._move_order is not None:
            return self._move_order
        return self.state.output_order

    def _relayout(self):
        self._rects = []
        if not self.state:
            self._total_w = 0
            self._x_off = 0
            return
        widths = [(i, self._chip_w(i)) for i in self._display_order()]
        self._total_w = sum(w for _, w in widths) + GAP * (len(widths) + 1)
        self._x_off = max(0, (self.width() - self._total_w) // 2)
        x = self._x_off + GAP
        for i, w in widths:
            self._rects.append((i, x, x + w))
            x += w + GAP

    def sizeHint(self):
        self._relayout()
        return QSize(max(self._total_w, 400), CHIP_H + 2 * VPAD)

    # -- painting --------------------------------------------------------

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QColor(COLORS["panel"]))
        if not self.state:
            p.end()
            return
        p.setFont(self._font)
        y0 = self._y0()
        for i, x0, x1 in self._rects:
            rect = QRect(x0, y0, x1 - x0, CHIP_H)
            if self._moving and i == self._move_token:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(COLORS["border"]))  # landing slot
                p.drawRoundedRect(rect, CHIP_RADIUS, CHIP_RADIUS)
                continue
            self._paint_chip(p, rect, i)
        if self._moving and self._move_token is not None:
            w = self._chip_w(self._move_token)
            left = self._move_cur_x - self._move_grab_dx
            self._paint_chip(p, QRect(left, y0 - 6, w, CHIP_H), self._move_token, lifted=True)
        else:
            self._paint_handles(p, y0)
        p.end()

    def _paint_chip(self, p: QPainter, rect: QRect, i: int, lifted: bool = False):
        tok = self.state.tokens[i]
        disp = self.state.display_text(i)
        if tok.deleted:
            fill = QColor(COLORS["token_deleted"])
            text_color = QColor(COLORS["muted"])
        else:
            fill = QColor(TAG_PALETTE[i % len(TAG_PALETTE)])
            text_color = QColor(TAG_TEXT_COLOR)

        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(rect, CHIP_RADIUS, CHIP_RADIUS)
        if lifted:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(TAG_TEXT_COLOR), 1))
            p.drawRoundedRect(rect.adjusted(0, 0, -1, -1), CHIP_RADIUS, CHIP_RADIUS)

        p.setPen(QPen(text_color, 1))
        text_rect = rect.adjusted(CHIP_PAD_X, 0, -CHIP_PAD_X, 0)
        p.drawText(text_rect, Qt.AlignCenter, disp)
        if tok.deleted and disp:
            mid_y = rect.center().y()
            p.drawLine(text_rect.left(), mid_y, text_rect.right(), mid_y)

    def _paint_handles(self, p: QPainter, y0: int):
        n = len(self._rects)
        cy = y0 + CHIP_H / 2
        for slot in range(n + 1):
            if not self._has_handle(slot):
                continue
            x = self._seam_x(slot)
            hot = slot == self._hover_slot or slot == self._active_slot
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 170) if hot else QColor(0, 0, 0, 60))
            p.drawRoundedRect(
                QRectF(x - HANDLE_W / 2, cy - HANDLE_H / 2, HANDLE_W, HANDLE_H), 3, 3
            )

    # -- hit testing -------------------------------------------------------

    def _in_band(self, y: int) -> bool:
        y0 = self._y0()
        return y0 <= y <= y0 + CHIP_H

    def _hit(self, x: int, y: int | None = None):
        """Display index of the chip under (x, y), or None."""
        if y is not None and not self._in_band(y):
            return None
        for d, (i, x0, x1) in enumerate(self._rects):
            if x0 <= x <= x1:
                return d
        return None

    def _nearest_slot(self, x: int) -> int:
        """Which display boundary (0..n) is closest to x, by chip half."""
        d = self._hit(x)
        if d is None:
            return min(range(len(self._rects) + 1), key=lambda s: abs(x - self._seam_x(s)))
        _, x0, x1 = self._rects[d]
        return d if (x - x0) <= (x1 - x) else d + 1

    def _seam_x(self, slot: int) -> int:
        lo = self._rects[slot - 1][2] if slot > 0 else self._rects[0][1] - GAP
        hi = self._rects[slot][1] if slot < len(self._rects) else self._rects[-1][2] + GAP
        return (lo + hi) // 2

    def _boundary_mergeable(self, slot: int) -> bool:
        """Can the display boundary `slot` be dragged? Both neighbours
        must be original, text-kind chips that are still adjacent in
        the original left-to-right layout."""
        if not self.state:
            return False
        order = self.state.output_order
        if slot < 1 or slot >= len(order):
            return False
        left_i, right_i = order[slot - 1], order[slot]
        if right_i != left_i + 1:
            return False
        left, right = self.state.tokens[left_i], self.state.tokens[right_i]
        if left.is_synthetic or right.is_synthetic:
            return False
        if any(t.override is not None or t.seq is not None for t in (left, right)):
            return False
        return self.state.kind_of(left_i) == "text" and self.state.kind_of(right_i) == "text"

    def _pad_slot(self, slot: int) -> bool:
        """Is this seam the left edge of a number chip (its pad handle)?"""
        if not self.state or slot >= len(self.state.output_order):
            return False
        i = self.state.output_order[slot]
        tok = self.state.tokens[i]
        return (
            not tok.is_synthetic
            and tok.override is None
            and tok.seq is None
            and self.state.kind_of(i) == "number"
        )

    def _has_handle(self, slot: int) -> bool:
        return self._boundary_mergeable(slot) or self._pad_slot(slot)

    def _handle_slot(self, x: int, y: int):
        """Seam whose handle is under (x, y), or None."""
        if not self._rects or not self._in_band(y):
            return None
        best, best_d = None, HANDLE_HIT + 1
        for slot in range(len(self._rects) + 1):
            if not self._has_handle(slot):
                continue
            dist = abs(x - self._seam_x(slot))
            if dist < best_d:
                best, best_d = slot, dist
        return best

    # -- mouse events -------------------------------------------------------

    def mousePressEvent(self, event):
        if not self.state:
            return
        x = int(event.position().x())
        y = int(event.position().y())
        self._press_pos = event.position()
        self._last_toggled = None
        d = self._hit(x, y)
        self._press_index = self._rects[d][0] if d is not None else None
        self._drag_mode = None
        self._moving = False
        self._active_slot = None

        shift = bool(event.modifiers() & Qt.ShiftModifier)
        if shift:
            slot = self._nearest_slot(x)
            order = self.state.output_order
            tokens = self.state.tokens
            left_i = order[slot - 1] if slot > 0 else None
            right_i = order[slot] if slot < len(order) else None
            if left_i is not None and tokens[left_i].is_synthetic:
                self._insert_index, self._insert_side = left_i, "left"
            elif right_i is not None and tokens[right_i].is_synthetic:
                self._insert_index, self._insert_side = right_i, "right"
            else:
                pos = order[slot - 1] + 1 if slot > 0 else 0
                self._insert_index = self.state.insert_synthetic(pos, out_pos=slot)
                self._insert_side = "new"
                self._relayout()
                self._resize_to_content()
            self._insert_orig_len = self.state.tokens[self._insert_index].width
            self._drag_mode = "insert"
            self._drag_start_x = x
            return

        slot = self._handle_slot(x, y)
        if slot is not None:
            self._active_slot = slot
            self._drag_start_x = x
            self._any_change_applied = False
            if self._boundary_mergeable(slot):
                self._drag_mode = "boundary"
                self._drag_index = self.state.output_order[slot]  # positional right-hand index
                self._drag_applied = 0
            else:
                pad_i = self.state.output_order[slot]
                core, _ = split_trailing_delims(self.state.text_of(pad_i))
                self._drag_mode = "pad"
                self._drag_index = pad_i
                self._drag_applied = self.state.tokens[pad_i].pad_width or len(core)
            self.update()
            return

        if d is not None:
            self._drag_mode = "move"
            self._drag_start_x = x
            self._move_token = self._rects[d][0]
            self._move_grab_dx = x - self._rects[d][1]
            self._any_change_applied = False

    def _compute_move_order(self, x: int) -> list[int]:
        tok = self._move_token
        remaining = [i for i in self.state.output_order if i != tok]
        centre = (x - self._move_grab_dx) + self._chip_w(tok) / 2
        cum = self._x_off + GAP
        target = 0
        for k, i in enumerate(remaining):
            w = self._chip_w(i)
            if cum + w / 2 < centre:
                target = k + 1
            cum += w + GAP
        return remaining[:target] + [tok] + remaining[target:]

    def mouseMoveEvent(self, event):
        if not self.state:
            return
        x = int(event.position().x())
        y = int(event.position().y())
        char_w = self._char_w()

        if self._drag_mode == "move":
            if not self._moving and abs(x - self._drag_start_x) > CLICK_SLOP:
                self._moving = True
                self.setCursor(Qt.ClosedHandCursor)
            if self._moving:
                self._move_cur_x = x
                self._move_order = self._compute_move_order(x)
                self._relayout()
                self.update()
            return

        if self._drag_mode == "boundary":
            total_delta = round((x - self._drag_start_x) / char_w)
            step = total_delta - self._drag_applied
            if step:
                try:
                    applied = self.state.move_boundary(self._drag_index, step)
                except ValueError:
                    applied = 0
                if applied:
                    self._drag_applied += applied
                    self._any_change_applied = True
                    self._relayout()
                    self._resize_to_content()
                    self.changed.emit()
                    self.update()
            return

        if self._drag_mode == "pad":
            delta = round((self._drag_start_x - x) / char_w)  # drag left = more padding
            new_pad = max(1, min(20, self._drag_applied + delta))
            cur = self.state.tokens[self._drag_index].pad_width
            if cur != new_pad:
                try:
                    self.state.set_pad_width(self._drag_index, new_pad)
                    self._any_change_applied = True
                except ValueError:
                    pass
                self._relayout()
                self._resize_to_content()
                self.changed.emit()
                self.update()
            return

        if self._drag_mode == "insert":
            signed = round((x - self._drag_start_x) / char_w)
            if self._insert_side == "left":
                new_len = max(0, self._insert_orig_len + signed)
            elif self._insert_side == "right":
                new_len = max(0, self._insert_orig_len - signed)
            else:
                new_len = max(0, abs(signed))
            self.state.resize_synthetic(self._insert_index, new_len)
            self._relayout()
            self._resize_to_content()
            self.changed.emit()
            self.update()
            return

        # hover cursor feedback
        slot = self._handle_slot(x, y)
        if slot != self._hover_slot:
            self._hover_slot = slot
            self.update()
        if slot is not None:
            self.setCursor(Qt.SizeHorCursor)
        elif self._hit(x, y) is not None:
            self.setCursor(Qt.OpenHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    # -- in-place text editing ------------------------------------------

    def mouseDoubleClickEvent(self, event):
        if not self.state or event.button() != Qt.LeftButton:
            return
        x = int(event.position().x())
        y = int(event.position().y())
        d = self._hit(x, y)
        if d is not None:
            i = self._rects[d][0]
            if self._last_toggled == i:  # the first click of this double-click deleted it
                self.state.toggle_deleted(i)
                self.changed.emit()
            self._last_toggled = None
            self._relayout()
            self._start_editor(i)
            return
        order = self.state.output_order
        slot = self._nearest_slot(x)
        pos = order[slot - 1] + 1 if slot > 0 else 0
        idx = self.state.insert_synthetic(pos, out_pos=slot)
        self._relayout()
        self._resize_to_content()
        self.update()
        self._start_editor(idx, new=True)

    def _start_editor(self, token_index: int, new: bool = False):
        d = next(k for k, (i, _, _) in enumerate(self._rects) if i == token_index)
        _, x0, x1 = self._rects[d]
        ed = _ChipEditor(self.state.edit_text(token_index), self)
        ed.setValidator(QRegularExpressionValidator(QRegularExpression(BAD_FILENAME_CHARS), ed))
        ed.setAlignment(Qt.AlignCenter)
        fill = TAG_PALETTE[token_index % len(TAG_PALETTE)]
        ed.setStyleSheet(
            f'QLineEdit {{ background: {fill}; color: {TAG_TEXT_COLOR}; '
            f'border: 2px solid {TAG_TEXT_COLOR}; border-radius: {CHIP_RADIUS}px; padding: 0px; '
            f'font-family: "{self._font.family()}"; font-size: {FONT_PX}px; }}'
        )
        w = max(x1 - x0, self._char_w() * 6) + 8
        ed.setGeometry((x0 + x1) // 2 - w // 2, self._y0(), w, CHIP_H)
        ed.editingFinished.connect(lambda: self._finish_edit(True))
        ed.cancelled.connect(lambda: self._finish_edit(False))
        self._editor, self._edit_token, self._edit_new = ed, token_index, new
        ed.show()
        ed.setFocus()
        ed.selectAll()

    def _finish_edit(self, commit: bool):
        ed = self._editor
        if ed is None:
            return
        self._editor = None
        text, i, new = ed.text(), self._edit_token, self._edit_new
        ed.blockSignals(True)
        ed.hide()
        ed.deleteLater()
        if commit:
            if parse_sequence_pattern(text) is None:
                text = text.replace(":", "")
            self.state.set_text(i, text)
        elif new:
            self.state.remove_token_at(i)
        self._relayout()
        self._resize_to_content()
        self.changed.emit()
        self.update()

    def leaveEvent(self, event):
        if self._hover_slot is not None:
            self._hover_slot = None
            self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_mode == "insert":
            tok = self.state.tokens[self._insert_index]
            if tok.width == 0:
                self.state.remove_token_at(self._insert_index)
            self._drag_mode = None
            self._relayout()
            self._resize_to_content()
            self.changed.emit()
            self.update()
        elif self._drag_mode == "move":
            if self._moving:
                self.state.reorder_output(self._move_order)
                self._moving = False
                self._move_order = None
                self._move_token = None
                self._drag_mode = None
                self._relayout()
                self._resize_to_content()
                self.setCursor(Qt.OpenHandCursor)
                self.changed.emit()
                self.update()
            else:
                self._drag_mode = None
                self.state.toggle_deleted(self._press_index)
                self._last_toggled = self._press_index
                self.changed.emit()
                self.update()
        elif self._drag_mode in ("boundary", "pad"):
            self._drag_mode = None
            self._active_slot = None
            self._resize_to_content()
            self.update()

        self._press_pos = None
        self._press_index = None
