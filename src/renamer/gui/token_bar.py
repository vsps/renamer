"""TokenBar: the flat, drag-editable visualisation of one filename's
tokens.

Interactions:
  - click a chip                 -> toggle delete (strikethrough)
  - drag the seam between two
    adjacent text/separator chips -> grow one, shrink the other
  - drag the left edge of a
    number chip                   -> stretch zero-padding
"""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..rename_logic import EditState
from .style import COLORS

EDGE_ZONE = 7
CHIP_H = 54
CHIP_GAP = 3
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
        self._drag_mode: str | None = None  # "boundary" | "pad"
        self._drag_index: int | None = None
        self._drag_start_x: int = 0
        self._drag_applied: int = 0
        self._press_pos = None
        self._press_index: int | None = None

    # -- state ---------------------------------------------------------

    def set_state(self, state: EditState | None):
        self.state = state
        self._relayout()
        self.updateGeometry()
        self.update()

    def _char_w(self) -> int:
        return self._metrics.horizontalAdvance("0")

    def _display_text(self, i: int) -> str:
        return self.state.piece_text(i)

    def _relayout(self):
        self._rects = []
        if not self.state:
            return
        x = 8
        for i, tok in enumerate(self.state.tokens):
            disp = self._display_text(i)
            w = max(len(disp), 1) * self._char_w() + CHIP_PAD_X * 2
            self._rects.append((i, x, x + w))
            x += w + CHIP_GAP
        self._total_w = x + 8

    def sizeHint(self):
        self._relayout()
        w = getattr(self, "_total_w", 400)
        return QSize(max(w, 400), CHIP_H + 20)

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
            tok = self.state.tokens[i]
            rect = QRect(x0, y0, x1 - x0, CHIP_H)
            self._paint_chip(p, rect, i, tok)
        p.end()

    def _paint_chip(self, p: QPainter, rect: QRect, i: int, tok):
        if tok.deleted:
            fill, border = QColor(COLORS["token_deleted"]), QColor(COLORS["border"])
            text_color = QColor(COLORS["muted"])
        elif tok.kind == "num":
            fill, border = QColor(COLORS["token_num"]), QColor(COLORS["token_num_border"])
            text_color = QColor(COLORS["accent_text"])
        elif tok.kind == "sep":
            fill, border = QColor(COLORS["token_sep"]), QColor(COLORS["token_sep_border"])
            text_color = QColor(COLORS["text"])
        else:
            fill, border = QColor(COLORS["token_text"]), QColor(COLORS["token_text_border"])
            text_color = QColor(COLORS["text"])

        p.fillRect(rect, fill)
        p.setPen(QPen(border, 1))
        p.drawRect(rect.adjusted(0, 0, -1, -1))

        disp = self._display_text(i)
        p.setPen(QPen(text_color, 1))
        text_rect = rect.adjusted(CHIP_PAD_X, 0, -CHIP_PAD_X, 0)
        p.drawText(text_rect, Qt.AlignCenter, disp if disp else "\u2205")
        if tok.deleted and disp:
            mid_y = rect.center().y()
            p.drawLine(text_rect.left(), mid_y, text_rect.right(), mid_y)

        # affordance marks
        if tok.kind == "num":
            # pad-stretch grip on the left edge
            gx = rect.left() + 2
            p.setPen(QPen(QColor(COLORS["accent_text"]), 2))
            p.drawLine(gx, rect.top() + 10, gx, rect.bottom() - 10)
            p.drawLine(gx + 3, rect.top() + 10, gx + 3, rect.bottom() - 10)
        else:
            nxt = i + 1
            if nxt < len(self.state.tokens) and self.state.tokens[nxt].kind != "num" and tok.kind != "num":
                gx = rect.right()
                p.setPen(QPen(QColor(COLORS["muted"]), 2))
                p.drawLine(gx - 1, rect.top() + 14, gx - 1, rect.bottom() - 14)

    # -- hit testing -------------------------------------------------------

    def _rect_at(self, x: int):
        for i, x0, x1 in self._rects:
            if x0 <= x <= x1:
                return i, x0, x1
        return None

    def _boundary_near(self, x: int):
        """Return left_index if x is within EDGE_ZONE of a mergeable seam."""
        for idx in range(len(self._rects) - 1):
            i, x0, x1 = self._rects[idx]
            j, jx0, jx1 = self._rects[idx + 1]
            left_tok = self.state.tokens[i]
            right_tok = self.state.tokens[j]
            if left_tok.kind == "num" or right_tok.kind == "num":
                continue
            if abs(x - x1) <= EDGE_ZONE:
                return i
        return None

    def _pad_handle_near(self, x: int):
        hit = self._rect_at(x)
        if not hit:
            return None
        i, x0, x1 = hit
        if self.state.tokens[i].kind == "num" and abs(x - x0) <= EDGE_ZONE + 4:
            return i
        return None

    # -- mouse events -------------------------------------------------------

    def mousePressEvent(self, event):
        if not self.state:
            return
        x = int(event.position().x())
        pad_i = self._pad_handle_near(x)
        if pad_i is not None:
            self._drag_mode = "pad"
            self._drag_index = pad_i
            self._drag_start_x = x
            tok = self.state.tokens[pad_i]
            self._drag_applied = tok.pad_width or tok.width
            return
        b_i = self._boundary_near(x)
        if b_i is not None:
            self._drag_mode = "boundary"
            self._drag_index = b_i
            self._drag_start_x = x
            self._drag_applied = 0
            return
        hit = self._rect_at(x)
        self._press_pos = event.position()
        self._press_index = hit[0] if hit else None

    def mouseMoveEvent(self, event):
        if not self.state:
            return
        x = int(event.position().x())
        if self._drag_mode == "boundary":
            char_w = self._char_w()
            total_delta = round((x - self._drag_start_x) / char_w)
            step = total_delta - self._drag_applied
            if step:
                applied = self.state.move_boundary(self._drag_index, step)
                self._drag_applied += applied
                self._relayout()
                self.changed.emit()
                self.update()
            return
        if self._drag_mode == "pad":
            char_w = self._char_w()
            delta = round((self._drag_start_x - x) / char_w)  # drag left = more padding
            new_pad = max(1, self._drag_applied + delta)
            new_pad = min(new_pad, 12)
            tok = self.state.tokens[self._drag_index]
            if (tok.pad_width or tok.width) != new_pad:
                self.state.set_pad_width(self._drag_index, new_pad)
                self._relayout()
                self.changed.emit()
                self.update()
            return

        # hover cursor feedback
        if self._boundary_near(x) is not None or self._pad_handle_near(x) is not None:
            self.setCursor(Qt.SizeHorCursor)
        elif self._rect_at(x) is not None:
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if self._drag_mode:
            self._drag_mode = None
            self._drag_index = None
            self.updateGeometry()
            return
        if self._press_index is not None and self._press_pos is not None:
            moved = (event.position() - self._press_pos).manhattanLength()
            if moved <= CLICK_SLOP:
                self.state.toggle_deleted(self._press_index)
                self.changed.emit()
                self.update()
        self._press_pos = None
        self._press_index = None
