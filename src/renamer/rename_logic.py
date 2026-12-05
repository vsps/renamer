"""Editable token state for one 'sample' filename, and the logic to
replay those edits onto sibling files in the same sequence.

Every EditableToken is either:
  - an "origin" token (origin_index is not None): a slice
    [start:end) of source_name, exactly one of the chunks produced by
    tokenizer.auto_tokenize(source_name). Origin tokens are never
    created or destroyed after EditState.from_name() -- there are
    always exactly N of them (N = number of auto-tokenized chunks),
    which is what makes replay_on() possible: a sibling's own
    auto_tokenize must line up with them 1:1.
  - a "synthetic" token (origin_index is None): literal fabricated
    text (`extra`) the user inserted with shift+drag. It renders the
    same `extra` string for every sibling -- it has no source slice
    to read from siblings.

`tokens` is the current left-to-right display order (synthetic
tokens get spliced in at a position when inserted). `output_order` is
a separate permutation of positions into `tokens`, used for
drag-and-drop reordering independent of that left-to-right layout.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .tokenizer import auto_tokenize, split_trailing_delims

SYNTH_FILL = " "


_SEQ_PATTERN = re.compile(r"(?:(\d+):)?(#+)([. \-_]*)")


def parse_sequence_pattern(text: str) -> tuple[int, int, str] | None:
    """'####' -> (1, 4, ''); '1001:####' -> (1001, 4, '');
    '1001:####.' -> (1001, 4, '.') (optional trailing delimiter);
    anything else None."""
    m = _SEQ_PATTERN.fullmatch(text.lstrip())
    if not m:
        return None
    return (int(m.group(1)) if m.group(1) is not None else 1, len(m.group(2)), m.group(3))


class StructureMismatch(Exception):
    """Raised when a sibling filename doesn't tokenize the same shape
    as the sample (so the edit template can't be replayed on it)."""


@dataclass
class EditableToken:
    origin_index: int | None  # None => synthetic/inserted
    start: int = 0
    end: int = 0
    extra: str = ""
    deleted: bool = False
    pad_width: int | None = None
    # Literal replacement text typed by the user (double-click edit) for
    # an origin token. It only changes what's *rendered*; the source
    # slice (start/end) still drives replay matching. Every sibling gets
    # this same literal.
    override: str | None = None
    # Generated counter (start, zero-pad width) typed as "####" or
    # "1001:####". Renders start + <file's position in the batch>,
    # zero padded, so each file gets its own number.
    seq: tuple[int, int, str] | None = None

    @property
    def is_synthetic(self) -> bool:
        return self.origin_index is None

    @property
    def width(self) -> int:
        if self.is_synthetic:
            return self.seq[1] if self.seq else len(self.extra)
        return self.end - self.start


@dataclass
class EditState:
    source_name: str
    tokens: list[EditableToken] = field(default_factory=list)
    output_order: list[int] = field(default_factory=list)
    # position of the file being shown/rendered within the batch; drives
    # generated "####" counters
    seq_index: int = 0

    @classmethod
    def from_name(cls, name: str) -> "EditState":
        auto = auto_tokenize(name)
        tokens = [EditableToken(origin_index=i, start=t.start, end=t.end) for i, t in enumerate(auto)]
        return cls(source_name=name, tokens=tokens, output_order=list(range(len(tokens))))

    # -- reading current content -------------------------------------------------

    def text_of(self, i: int) -> str:
        tok = self.tokens[i]
        return self._text_of_token(tok)

    def _text_of_token(self, tok: EditableToken) -> str:
        if tok.is_synthetic:
            return tok.extra
        return self.source_name[tok.start:tok.end]

    def kind_of(self, i: int) -> str:
        return self._kind_of_token(self.tokens[i])

    def _kind_of_token(self, tok: EditableToken) -> str:
        core, _ = split_trailing_delims(self._text_of_token(tok))
        return "number" if core and core.isdigit() else "text"

    def kind_pattern(self) -> tuple[str, ...]:
        return tuple(self._kind_of_token(t) for t in self.tokens if not t.is_synthetic)

    def piece_text(self, i: int, seq_index: int | None = None) -> str:
        tok = self.tokens[i]
        if tok.seq is not None:
            return self._generated(tok, self.seq_index if seq_index is None else seq_index)
        if tok.override is not None:
            return tok.override
        return self._natural_piece(tok)

    @staticmethod
    def _generated(tok: EditableToken, n: int) -> str:
        start, width, suffix = tok.seq
        return str(start + n).zfill(width) + suffix

    def edit_text(self, i: int) -> str:
        """What the in-place editor should start with."""
        tok = self.tokens[i]
        if tok.seq is not None:
            return f"{tok.seq[0]}:{'#' * tok.seq[1]}{tok.seq[2]}"
        return self.piece_text(i)

    def display_text(self, i: int) -> str:
        """Chip label: counters show their first value (the start), not
        the current file's, so '1001:####' reads 1001 on the chip."""
        return self.piece_text(i, 0)

    def _natural_piece(self, tok: EditableToken) -> str:
        raw = self._text_of_token(tok)
        if self._kind_of_token(tok) == "number":
            core, suffix = split_trailing_delims(raw)
            pad = tok.pad_width or len(core)
            return str(int(core)).zfill(pad) + suffix
        return raw

    # -- editing operations -------------------------------------------------

    def move_boundary(self, slot: int, delta: int) -> int:
        """Move the boundary before position `slot` in `tokens` (i.e.
        between tokens[slot-1] and tokens[slot]) by `delta` chars
        (positive = grows the left token, shrinks the right one).
        Clamped so neither side goes negative.

        Only legal between two *origin*, *text*-kind tokens: crossing
        into/out of a number token or a synthetic (inserted) token
        would desync the run this boundary belongs to from a
        sibling's own natural tokenization, breaking replay_on. Use
        set_pad_width for numbers and resize_synthetic for inserted
        tokens instead.
        """
        left = self.tokens[slot - 1]
        right = self.tokens[slot]
        if left.is_synthetic or right.is_synthetic:
            raise ValueError("can't merge across a synthetic (inserted) token")
        if any(t.override is not None or t.seq is not None for t in (left, right)):
            raise ValueError("can't merge a chip whose text was edited")
        if self._kind_of_token(left) == "number" or self._kind_of_token(right) == "number":
            raise ValueError("can't merge across a number token; use set_pad_width instead")
        if delta > 0:
            delta = min(delta, right.width)
        elif delta < 0:
            delta = -min(-delta, left.width)
        self._grow_left(left, delta)
        self._grow_right(right, delta)
        return delta

    def _grow_left(self, tok: EditableToken, delta: int) -> None:
        """Token sits to the LEFT of the boundary: positive delta grows it."""
        if tok.is_synthetic:
            tok.extra = SYNTH_FILL * max(0, len(tok.extra) + delta)
        else:
            tok.end += delta

    def _grow_right(self, tok: EditableToken, delta: int) -> None:
        """Token sits to the RIGHT of the boundary: positive delta shrinks it
        (same delta the left side grew by)."""
        if tok.is_synthetic:
            tok.extra = SYNTH_FILL * max(0, len(tok.extra) - delta)
        else:
            tok.start += delta

    def set_pad_width(self, index: int, pad_width: int) -> None:
        tok = self.tokens[index]
        core, _ = split_trailing_delims(self._text_of_token(tok))
        if not (core and core.isdigit()):
            raise ValueError("pad_width only applies to number tokens")
        value_digits = len(str(int(core)))
        tok.pad_width = max(pad_width, value_digits, 1)

    def toggle_deleted(self, index: int) -> None:
        self.tokens[index].deleted = not self.tokens[index].deleted

    def reorder_output(self, new_order: list[int]) -> None:
        assert sorted(new_order) == sorted(range(len(self.tokens)))
        self.output_order = new_order

    def insert_synthetic(self, pos: int, out_pos: int | None = None) -> int:
        """Splice a new, initially-empty synthetic token in at
        position `pos` of `tokens` (shift+drag). Returns `pos`.
        Placed into output_order at `out_pos` if given (the GUI passes
        the display slot the user dragged at), otherwise right after
        its positional left neighbour, so the default preview reflects
        left-to-right layout until the user explicitly reorders it."""
        self.tokens.insert(pos, EditableToken(origin_index=None, extra=""))
        self.output_order = [(idx + 1 if idx >= pos else idx) for idx in self.output_order]
        if out_pos is not None:
            insert_at = out_pos
        elif pos == 0:
            insert_at = 0
        else:
            insert_at = self.output_order.index(pos - 1) + 1
        self.output_order.insert(insert_at, pos)
        return pos

    def remove_token_at(self, pos: int) -> None:
        """Undo insert_synthetic (used to clean up a shift+drag that
        ended at zero width)."""
        self.tokens.pop(pos)
        self.output_order = [idx for idx in self.output_order if idx != pos]
        self.output_order = [(idx - 1 if idx > pos else idx) for idx in self.output_order]

    def resize_synthetic(self, index: int, length: int) -> None:
        """Set an inserted token's literal length directly (shift+drag
        on an already-inserted token). Unlike move_boundary this never
        steals from a neighbour -- it's a pure, independent insertion."""
        tok = self.tokens[index]
        if not tok.is_synthetic:
            raise ValueError("resize_synthetic only applies to inserted tokens")
        if tok.seq is not None:  # shift+drag on a counter chip changes its padding
            tok.seq = (tok.seq[0], max(1, length), tok.seq[2])
            return
        length = max(0, length)
        if length <= len(tok.extra):
            tok.extra = tok.extra[:length]
        else:
            tok.extra += SYNTH_FILL * (length - len(tok.extra))

    def set_text(self, index: int, text: str) -> None:
        """Replace a chip's text (double-click edit).

        Inserted chips just take the text (empty removes the chip).
        Original chips get a literal override that every sibling will
        receive too; typing the chip's natural text clears the override,
        and clearing the text deletes the chip (click it to restore)."""
        tok = self.tokens[index]
        seq = parse_sequence_pattern(text)
        if tok.is_synthetic:
            if text == "":
                self.remove_token_at(index)
            else:
                tok.seq = seq
                tok.extra = text
            return
        if text == "":
            tok.seq = None
            tok.override = None
            tok.deleted = True
            return
        if seq is not None and seq[2] == "":
            # keep the chip's own trailing delimiter ("0002." -> "1001." not "1001")
            seq = (seq[0], seq[1], split_trailing_delims(self._text_of_token(tok))[1])
        tok.seq = seq
        if seq is not None:
            tok.override = None
        else:
            tok.override = None if text == self._natural_piece(tok) else text
        tok.deleted = False

    # -- rendering ------------------------------------------------------

    def render(self, seq_index: int | None = None) -> str:
        return self._assemble(
            {i: self.piece_text(i, seq_index) for i in range(len(self.tokens))}
        )

    def _assemble(self, pieces: dict[int, str]) -> str:
        return "".join(pieces[i] for i in self.output_order if not self.tokens[i].deleted)

    def replay_on(self, sibling_name: str, seq_index: int | None = None) -> str:
        """Apply this edit template to another filename in the same
        sequence, substituting its own number value(s)."""
        n = self.seq_index if seq_index is None else seq_index
        sib_tokens = auto_tokenize(sibling_name)
        origin_by_idx = sorted(
            (t for t in self.tokens if not t.is_synthetic), key=lambda t: t.origin_index
        )
        kinds = [self._kind_of_token(t) for t in origin_by_idx]
        if tuple(kinds) != tuple(st.kind for st in sib_tokens):
            raise StructureMismatch(f"{sibling_name!r} doesn't match the sample's token pattern")

        runs: list[list[int]] = []
        current: list[int] = []
        for idx, k in enumerate(kinds):
            if k == "number":
                if current:
                    runs.append(current)
                    current = []
                runs.append([idx])
            else:
                current.append(idx)
        if current:
            runs.append(current)

        origin_pieces: dict[int, str] = {}
        for run in runs:
            first, last = run[0], run[-1]
            if kinds[first] == "number":
                tok = origin_by_idx[first]
                core, _ = split_trailing_delims(self.source_name[tok.start:tok.end])
                sib_core, sib_suffix = split_trailing_delims(sib_tokens[first].text)
                pad = tok.pad_width or len(core)
                origin_pieces[first] = str(int(sib_core)).zfill(pad) + sib_suffix
                continue

            run_outer_start = origin_by_idx[first].start
            run_outer_end = origin_by_idx[last].end
            cuts = [origin_by_idx[i].start - run_outer_start for i in run]
            cuts.append(run_outer_end - run_outer_start)

            sib_outer_start = sib_tokens[first].start
            sib_outer_end = sib_tokens[last].end
            sib_run_text = sibling_name[sib_outer_start:sib_outer_end]
            if len(sib_run_text) != run_outer_end - run_outer_start:
                raise StructureMismatch(
                    f"{sibling_name!r} differs in the non-number parts of the name"
                )
            for pos, idx in enumerate(run):
                origin_pieces[idx] = sib_run_text[cuts[pos]:cuts[pos + 1]]

        pieces = {}
        for i, tok in enumerate(self.tokens):
            if tok.seq is not None:
                pieces[i] = self._generated(tok, n)
            elif tok.is_synthetic:
                pieces[i] = tok.extra
            elif tok.override is not None:
                pieces[i] = tok.override
            else:
                pieces[i] = origin_pieces[tok.origin_index]
        return self._assemble(pieces)
