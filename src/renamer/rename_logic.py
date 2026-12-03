"""Editable token state for one 'sample' filename, and the logic to
replay those edits onto sibling files in the same sequence.

Design notes (see README for the full picture):

- EditState.tokens holds one EditableToken per auto-tokenized run, in
  original left-to-right order. Their start/end offsets stay
  contiguous and only ever move at a shared boundary between two
  *adjacent* non-number tokens (a "merge" drag) -- number tokens are
  pinned in place and never swallow neighbouring characters.
- Number tokens instead carry a `pad_width`, purely a display/output
  property (zero-padding), independent of the source string.
- `deleted` marks a token excluded from output.
- `output_order` is a permutation of token indices (deleted ones are
  simply skipped at render time) used to support drag-and-drop
  reordering independent of the original left-to-right layout.
- `replay_on` re-tokenizes a sibling filename and maps the same edits
  onto it positionally, substituting each number token's own value.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .tokenizer import Token, auto_tokenize, kind_pattern


class StructureMismatch(Exception):
    """Raised when a sibling filename doesn't tokenize the same shape
    as the sample (so the edit template can't be replayed on it)."""


@dataclass
class EditableToken:
    start: int
    end: int
    kind: str
    deleted: bool = False
    pad_width: int | None = None  # num tokens only; None = natural width

    @property
    def width(self) -> int:
        return self.end - self.start


@dataclass
class EditState:
    source_name: str
    tokens: list[EditableToken] = field(default_factory=list)
    output_order: list[int] = field(default_factory=list)

    @classmethod
    def from_name(cls, name: str) -> "EditState":
        auto = auto_tokenize(name)
        tokens = [EditableToken(start=t.start, end=t.end, kind=t.kind) for t in auto]
        return cls(source_name=name, tokens=tokens, output_order=list(range(len(tokens))))

    def text_of(self, i: int) -> str:
        t = self.tokens[i]
        return self.source_name[t.start:t.end]

    def kind_pattern(self) -> tuple[str, ...]:
        return tuple(t.kind for t in self.tokens)

    # -- editing operations -------------------------------------------------

    def move_boundary(self, left_index: int, delta: int) -> int:
        """Move the cut point between tokens[left_index] and
        tokens[left_index+1] by `delta` chars (positive = grows the
        left token). Only legal between two non-'num' tokens. Clamped
        so neither token goes negative width. Returns the delta
        actually applied."""
        left = self.tokens[left_index]
        right = self.tokens[left_index + 1]
        if left.kind == "num" or right.kind == "num":
            raise ValueError("number tokens don't merge with neighbours")
        if delta > 0:
            delta = min(delta, right.width)
        elif delta < 0:
            delta = -min(-delta, left.width)
        left.end += delta
        right.start += delta
        return delta

    def set_pad_width(self, index: int, pad_width: int) -> None:
        tok = self.tokens[index]
        if tok.kind != "num":
            raise ValueError("pad_width only applies to number tokens")
        natural = tok.width
        value_digits = len(str(int(self.text_of(index))))
        tok.pad_width = max(pad_width, value_digits, 1)

    def toggle_deleted(self, index: int) -> None:
        self.tokens[index].deleted = not self.tokens[index].deleted

    def reorder_output(self, new_order: list[int]) -> None:
        assert sorted(new_order) == sorted(range(len(self.tokens)))
        self.output_order = new_order

    # -- rendering ------------------------------------------------------

    def render(self) -> str:
        """Render the sample itself (no substitution needed)."""
        return self._assemble({i: self.piece_text(i) for i in range(len(self.tokens))})

    def piece_text(self, i: int) -> str:
        tok = self.tokens[i]
        raw = self.source_name[tok.start:tok.end]
        if tok.kind == "num":
            pad = tok.pad_width or tok.width
            return str(int(raw)).zfill(pad)
        return raw

    def _assemble(self, pieces: dict[int, str]) -> str:
        return "".join(pieces[i] for i in self.output_order if not self.tokens[i].deleted)

    def _runs(self) -> list[list[int]]:
        """Split token indices into maximal runs separated by 'num' tokens;
        each num token is its own single-index run."""
        runs: list[list[int]] = []
        current: list[int] = []
        for i, tok in enumerate(self.tokens):
            if tok.kind == "num":
                if current:
                    runs.append(current)
                    current = []
                runs.append([i])
            else:
                current.append(i)
        if current:
            runs.append(current)
        return runs

    def replay_on(self, sibling_name: str) -> str:
        """Apply this edit template to another filename in the same
        sequence, substituting its own number value(s)."""
        sib_tokens = auto_tokenize(sibling_name)
        if tuple(t.kind for t in sib_tokens) != self.kind_pattern():
            raise StructureMismatch(
                f"{sibling_name!r} doesn't match the sample's token pattern"
            )

        pieces: dict[int, str] = {}
        for run in self._runs():
            first, last = run[0], run[-1]
            if self.tokens[first].kind == "num":
                tok = self.tokens[first]
                sib_tok = sib_tokens[first]
                pad = tok.pad_width or tok.width
                pieces[first] = str(sib_tok.value).zfill(pad)
                continue

            run_outer_start = self.tokens[first].start
            run_outer_end = self.tokens[last].end
            cuts = [self.tokens[i].start - run_outer_start for i in run]
            cuts.append(self.tokens[last].end - run_outer_start)

            sib_outer_start = sib_tokens[first].start
            sib_outer_end = sib_tokens[last].end
            sib_run_text = sibling_name[sib_outer_start:sib_outer_end]
            expected_len = run_outer_end - run_outer_start
            if len(sib_run_text) != expected_len:
                raise StructureMismatch(
                    f"{sibling_name!r} differs in the non-number parts of the name"
                )

            for pos, idx in enumerate(run):
                pieces[idx] = sib_run_text[cuts[pos]:cuts[pos + 1]]

        return self._assemble(pieces)
