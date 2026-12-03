"""TokenBar: the flat, drag-editable visualisation of one filename's
tokens, styled like the reference tag UI (flush flat-colour chips,
no borders, black text).

Interactions:
  - click a chip, no movement        -> toggle delete (strikethrough)
  - drag inside a chip                -> resizes the nearest boundary,
                                          extending one neighbour and
                                          shrinking the other (only
                                          between two text chips --
                                          crossing a number chip is
                                          blocked; use its pad grip)
  - drag the left edge of a
    number chip                       -> stretch zero-padding
  - shift+drag anywhere                -> open up a new gap and fill
                                          it with a literal inserted
                                          token (drag again on it to
                                          resize or empty it away)
"""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..rename_logic import EditState
from ..tokenizer import split_trailing_delims
from .style import TAG_PALETTE, TAG_TEXT_COLOR, COLORS

EDGE_ZONE = 8
CHIP_H = 54
CHIP_PAD_X = 10
CLICK_SLOP = 4


class TokenBar(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state: EditState | None = None
        self.setMouseTracking(True)
        self.setMinimumHeight(CHIP_H + 20)
        self._font = QFont("Consolas", 13)
        self._metrics = QFontMetrics(self._font)
        self._rects: list[tuple[int, int, int]] = []  # (token_index, x0, x1)
        self._total_w = 400

        self._drag_mode: str | None = None  # "boundary" | "pad" | "insert"
        self._drag_index: int | None = None
        self._drag_start_x: int = 0
        self._drag_applied: int = 0
        self._any_change_applied = False
        self._insert_index: int | None = None
        self._insert_side: str | None = None
        self._insert_orig_len: int = 0
        self._press_pos = None
        self._press_index: int | None = None

    # -- state ---------------------------------------------------------

    def set_state(self, state: EditState | None):
        self.state = state
        self._relayout()
        self._resize_to_content()
        self.update()

    def refresh(self):
        """Re-sync layout/size with the current EditState. Call after
        any edit that didn't originate from this widget's own mouse
        handlers (which already do this internally)."""
        self._relayout()
        self._resize_to_content()
        self.update()

    def _resize_to_content(self):
        self.resize(max(self._total_w, 1), CHIP_H + 20)
        self.updateGeometry()

    def _char_w(self) -> int:
        return self._metrics.horizontalAdvance("0")

    def _relayout(self):
        self._rects = []
        if not self.state:
            return
        x = 0
        for i in range(len(self.state.tokens)):
            disp = self.state.piece_text(i)
            w = max(len(disp), 1) * self._char_w() + CHIP_PAD_X * 2
            self._rects.append((i, x, x + w))
            x += w
        self._total_w = x

    def sizeHint(self):
        self._relayout()
        return QSize(max(self._total_w, 400), CHIP_H + 20)

    # -- painting --------------------------------------------------------

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)
        p.fillRect(self.rect(), QColor(COLORS["panel"]))
        if not self.state:
            p.end()
            return
        p.setFont(self._font)
        y0 = 10
        for i, x0, x1 in self._rects:
            rect = QRect(x0, y0, x1 - x0, CHIP_H)
            self._paint_chip(p, rect, i)
        p.end()

    def _paint_chip(self, p: QPainter, rect: QRect, i: int):
        tok = self.state.tokens[i]
        disp = self.state.piece_text(i)
        if tok.deleted:
            fill = QColor(COLORS["token_deleted"])
            text_color = QColor(COLORS["muted"])
        else:
            fill = QColor(TAG_PALETTE[i % len(TAG_PALETTE)])
            text_color = QColor(TAG_TEXT_COLOR)

        p.fillRect(rect, fill)

        p.setPen(QPen(text_color, 1))
        text_rect = rect.adjusted(CHIP_PAD_X, 0, -CHIP_PAD_X, 0)
        p.drawText(text_rect, Qt.AlignCenter, disp)
        if tok.deleted and disp:
            mid_y = rect.center().y()
            p.drawLine(text_rect.left(), mid_y, text_rect.right(), mid_y)

    # -- hit testing -------------------------------------------------------

    def _rect_at(self, x: int):
        for i, x0, x1 in self._rects:
            if x0 <= x <= x1:
                return i, x0, x1
        return None

    def _nearest_slot(self, x: int) -> int:
        """Which boundary (0..len(tokens)) is closest to x, by chip half."""
        if not self.state:
            return 0
        hit = self._rect_at(x)
        if hit is None:
            return 0 if x <= 0 else len(self.state.tokens)
        i, x0, x1 = hit
        return i if (x - x0) <= (x1 - x) else i + 1

    def _boundary_mergeable(self, slot: int) -> bool:
        if not self.state or slot < 1 or slot >= len(self.state.tokens):
            return False
        left = self.state.tokens[slot - 1]
        right = self.state.tokens[slot]
        if left.is_synthetic or right.is_synthetic:
            return False
        return self.state.kind_of(slot - 1) == "text" and self.state.kind_of(slot) == "text"

    def _pad_handle_near(self, x: int):
        hit = self._rect_at(x)
        if not hit:
            return None
        i, x0, x1 = hit
        tok = self.state.tokens[i]
        if tok.is_synthetic:
            return None
        if self.state.kind_of(i) == "number" and abs(x - x0) <= EDGE_ZONE:
            return i
        return None

    # -- mouse events -------------------------------------------------------

    def mousePressEvent(self, event):
        if not self.state:
            return
        x = int(event.position().x())
        self._press_pos = event.position()
        hit = self._rect_at(x)
        self._press_index = hit[0] if hit else None
        self._drag_mode = None

        shift = bool(event.modifiers() & Qt.ShiftModifier)
        if shift:
            slot = self._nearest_slot(x)
            left_i, right_i = slot - 1, slot
            tokens = self.state.tokens
            if left_i >= 0 and tokens[left_i].is_synthetic:
                self._insert_index, self._insert_side = left_i, "left"
            elif right_i < len(tokens) and tokens[right_i].is_synthetic:
                self._insert_index, self._insert_side = right_i, "right"
            else:
                self._insert_index = self.state.insert_synthetic(slot)
                self._insert_side = "new"
                self._relayout()
                self._resize_to_content()
            self._insert_orig_len = self.state.tokens[self._insert_index].width
            self._drag_mode = "insert"
            self._drag_start_x = x
            return

        pad_i = self._pad_handle_near(x)
        if pad_i is not None:
            core, _ = split_trailing_delims(self.state.text_of(pad_i))
            tok = self.state.tokens[pad_i]
            self._drag_mode = "pad"
            self._drag_index = pad_i
            self._drag_start_x = x
            self._drag_applied = tok.pad_width or len(core)
            self._any_change_applied = False
            return

        slot = self._nearest_slot(x)
        if self._boundary_mergeable(slot):
            self._drag_mode = "boundary"
            self._drag_index = slot
            self._drag_start_x = x
            self._drag_applied = 0
            self._any_change_applied = False
            return
        # otherwise: plain click candidate, resolved on release

    def mouseMoveEvent(self, event):
        if not self.state:
            return
        x = int(event.position().x())
        char_w = self._char_w()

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
        pad_i = self._pad_handle_near(x)
        slot = self._nearest_slot(x)
        if pad_i is not None or self._boundary_mergeable(slot):
            self.setCursor(Qt.SizeHorCursor)
        elif self._rect_at(x) is not None:
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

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
        elif self._drag_mode in ("boundary", "pad"):
            if not self._any_change_applied and self._press_index is not None:
                self.state.toggle_deleted(self._press_index)
                self.changed.emit()
            self._drag_mode = None
            self._resize_to_content()
            self.update()
        elif self._press_index is not None and self._press_pos is not None:
            moved = (event.position() - self._press_pos).manhattanLength()
            if moved <= CLICK_SLOP:
                self.state.toggle_deleted(self._press_index)
                self.changed.emit()
                self.update()

        self._press_pos = None
        self._press_index = None
