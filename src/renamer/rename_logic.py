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

from dataclasses import dataclass, field

from .tokenizer import auto_tokenize, split_trailing_delims

SYNTH_FILL = " "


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

    @property
    def is_synthetic(self) -> bool:
        return self.origin_index is None

    @property
    def width(self) -> int:
        return len(self.extra) if self.is_synthetic else self.end - self.start


@dataclass
class EditState:
    source_name: str
    tokens: list[EditableToken] = field(default_factory=list)
    output_order: list[int] = field(default_factory=list)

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

    def piece_text(self, i: int) -> str:
        tok = self.tokens[i]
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

    def insert_synthetic(self, pos: int) -> int:
        """Splice a new, initially-empty synthetic token in at
        position `pos` of `tokens` (shift+drag). Returns `pos`.
        Placed into output_order right where it sits positionally,
        so the default preview reflects left-to-right layout until
        the user explicitly reorders it."""
        self.tokens.insert(pos, EditableToken(origin_index=None, extra=""))
        self.output_order = [(idx + 1 if idx >= pos else idx) for idx in self.output_order]
        if pos == 0:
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
        tok.extra = SYNTH_FILL * max(0, length)

    # -- rendering ------------------------------------------------------

    def render(self) -> str:
        return self._assemble({i: self.piece_text(i) for i in range(len(self.tokens))})

    def _assemble(self, pieces: dict[int, str]) -> str:
        return "".join(pieces[i] for i in self.output_order if not self.tokens[i].deleted)

    def replay_on(self, sibling_name: str) -> str:
        """Apply this edit template to another filename in the same
        sequence, substituting its own number value(s)."""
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
            pieces[i] = tok.extra if tok.is_synthetic else origin_pieces[tok.origin_index]
        return self._assemble(pieces)
