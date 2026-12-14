"""Editable chip state for one 'sample' filename, and the logic to
replay those edits onto sibling files in the same sequence.

Tokens vs chips
---------------
`tokens` holds every piece of the name in left-to-right (positional)
order:
  - origin tokens: one per chunk from tokenizer.auto_tokenize (text,
    number or sep). Their slices never change, so a sibling's own
    auto_tokenize lines up with them 1:1; that's what replay uses.
  - synthetic tokens: chips the user inserted (double-click a gap,
    shift+drag). They render literal text, the same for every file.

A *chip* is a run of positionally consecutive tokens: a token with
`glued=True` belongs to the chip of the token before it. Merging
("my" "_" "file" -> "my_file") just flips glue flags; splitting flips
them back. Per-chip state (deleted, typed text, counter, padding)
lives on the chip's first token, its *head*.

`output_order` is the display order: a permutation of token positions
in which each chip's members always sit together, head first.

Delimiter rules
---------------
  - sep chips and the locked extension stay in their slots when words
    are rearranged (see arrange / move_chip); delimiters themselves can
    be moved to any gap (move_to_gap) or dropped between the letters of
    a text chip (insert_into)
  - deleting a word also hides the delimiter it would leave doubled up
    (its "companion"); restoring the word restores it
  - the last "." and the extension are locked: they can't be deleted,
    moved or merged, only retyped
  - a delimiter inside a word chip (merged, or typed) stays part of it
    until split_at breaks the chip there
  - two chips left with nothing between them (a delimiter deleted or
    dragged to TEMP) can be glued back into one chip: join_chips
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .tokenizer import DELIMS, auto_tokenize, is_delims, is_number

SYNTH_FILL = " "

_SEQ_PATTERN = re.compile(r"(?:(\d+):)?(#+)([. \-_]*)")


def parse_sequence_pattern(text: str) -> tuple[int, int, str] | None:
    """'####' -> (1, 4, ''); '1001:####' -> (1001, 4, '');
    '1001:####_' -> (1001, 4, '_') (optional trailing delimiter);
    anything else None."""
    m = _SEQ_PATTERN.fullmatch(text.lstrip())
    if not m:
        return None
    start = int(m.group(1)) if m.group(1) is not None else 1
    return start, len(m.group(2)), m.group(3)


class StructureMismatch(Exception):
    """Raised when a sibling filename doesn't tokenize the same shape
    as the sample (so the edit template can't be replayed on it)."""


@dataclass(eq=False)
class EditableToken:
    origin_index: int | None  # None => synthetic/inserted
    start: int = 0
    end: int = 0
    extra: str = ""  # synthetic tokens' literal text
    glued: bool = False  # belongs to the previous token's chip
    color: int = 0  # palette slot, stable while the chip moves around
    locked: bool = False  # extension dot / extension
    # per-chip state, only meaningful on a chip's head token
    deleted: bool = False
    auto_deleted: bool = False  # hidden because a neighbouring word was deleted
    skipped: bool = False  # sep chip only: stays put, dropped from the output
    companion: "EditableToken | None" = field(default=None, repr=False)
    pad_width: int | None = None
    override: str | None = None  # literal typed text for the whole chip
    seq: tuple[int, int, str] | None = None  # "####" counter: (start, width, suffix)

    @property
    def is_synthetic(self) -> bool:
        return self.origin_index is None

    @property
    def edited(self) -> bool:
        return self.override is not None or self.seq is not None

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
    next_color: int = 0

    @classmethod
    def from_name(cls, name: str) -> "EditState":
        auto = auto_tokenize(name)
        tokens = []
        color = 0
        for i, t in enumerate(auto):
            tok = EditableToken(origin_index=i, start=t.start, end=t.end)
            if t.kind != "sep":
                tok.color = color
                color += 1
            tokens.append(tok)
        n = len(auto)
        if n >= 3 and auto[-1].kind == "text" and auto[-2].text == ".":
            tokens[-1].locked = tokens[-2].locked = True
        return cls(
            source_name=name, tokens=tokens, output_order=list(range(n)), next_color=color
        )

    # -- tokens ------------------------------------------------------------

    def text_of(self, i: int) -> str:
        """Natural text of the token at position i (ignores chip edits)."""
        tok = self.tokens[i]
        return tok.extra if tok.is_synthetic else self.source_name[tok.start:tok.end]

    def _own_texts(self) -> list[str]:
        return [t.text for t in auto_tokenize(self.source_name)]

    def _token_piece(self, tok: EditableToken, texts: list[str]) -> str:
        if tok.deleted and tok.glued:
            # a chip that's out of the name contributes nothing, even when
            # a join has swallowed it into a live neighbouring chip
            return ""
        if tok.is_synthetic:
            return tok.extra
        raw = texts[tok.origin_index]
        if is_number(raw):
            return str(int(raw)).zfill(tok.pad_width or len(raw))
        return raw

    # -- chips -------------------------------------------------------------

    def head_of(self, pos: int) -> int:
        while pos > 0 and self.tokens[pos].glued:
            pos -= 1
        return pos

    def members(self, head: int) -> list[int]:
        out = [head]
        p = head + 1
        while p < len(self.tokens) and self.tokens[p].glued:
            out.append(p)
            p += 1
        return out

    def chips(self) -> list[int]:
        """Chip heads in display order."""
        return [p for p in self.output_order if not self.tokens[p].glued]

    @staticmethod
    def _generated(tok: EditableToken, n: int) -> str:
        start, width, suffix = tok.seq
        return str(start + n).zfill(width) + suffix

    def _chip_text(self, head: int, n: int, texts: list[str], edits: bool = True) -> str:
        h = self.tokens[head]
        if edits:
            if h.seq is not None:
                return self._generated(h, n)
            if h.override is not None:
                return h.override
        return "".join(self._token_piece(self.tokens[m], texts) for m in self.members(head))

    def chip_text(self, head: int, seq_index: int | None = None) -> str:
        n = self.seq_index if seq_index is None else seq_index
        return self._chip_text(head, n, self._own_texts())

    def display_text(self, head: int) -> str:
        """Chip label: counters show their first value (the start)."""
        return self.chip_text(head, 0)

    def natural_chip_text(self, head: int) -> str:
        return self._chip_text(head, 0, self._own_texts(), edits=False)

    def member_pieces(self, head: int) -> list[str]:
        texts = self._own_texts()
        return [self._token_piece(self.tokens[m], texts) for m in self.members(head)]

    def edit_text(self, head: int) -> str:
        """What the in-place editor should start with."""
        h = self.tokens[head]
        if h.seq is not None:
            return f"{h.seq[0]}:{'#' * h.seq[1]}{h.seq[2]}"
        return self.display_text(head)

    def chip_kind(self, head: int) -> str:
        text = self.display_text(head)
        if not text or is_delims(text):
            return "sep"
        return "number" if is_number(text) else "text"

    def is_locked(self, head: int) -> bool:
        return any(self.tokens[m].locked for m in self.members(head))

    def is_fixed(self, head: int) -> bool:
        """Fixed chips (delimiters, the locked extension) keep their slot
        when words are rearranged."""
        return self.is_locked(head) or self.chip_kind(head) == "sep"

    def is_pad_chip(self, head: int) -> bool:
        h = self.tokens[head]
        return (
            not h.is_synthetic
            and not h.edited
            and len(self.members(head)) == 1
            and is_number(self.text_of(head))
        )

    def is_paddable(self, head: int) -> bool:
        """Number chips and "####" counters can be stretched (zero pad)."""
        return self.is_pad_chip(head) or self.tokens[head].seq is not None

    def pad_value(self, head: int) -> int:
        h = self.tokens[head]
        if h.seq is not None:
            return h.seq[1]
        return h.pad_width or len(self.text_of(head))

    def separator_runs(self, head: int) -> list[tuple[int, int]]:
        """(start, end) character ranges of delimiters sitting *inside* a
        word chip (merged or typed); these show as stripes and can be
        split on."""
        if self.chip_kind(head) == "sep":
            return []
        text = self.display_text(head)
        runs, i = [], 0
        while i < len(text):
            if text[i] in DELIMS:
                j = i
                while j < len(text) and text[j] in DELIMS:
                    j += 1
                runs.append((i, j))
                i = j
            else:
                i += 1
        return runs

    # -- merging / splitting -------------------------------------------------

    def _can_own(self, head: int) -> bool:
        h = self.tokens[head]
        return not (h.deleted or h.edited or self.is_locked(head) or self.chip_kind(head) == "sep")

    def _can_join(self, head: int) -> bool:
        h = self.tokens[head]
        return not (h.deleted or h.edited or self.is_locked(head))

    def absorbable(self, head: int) -> list[int]:
        """Chips to the right that `head` could swallow, nearest first."""
        if not self._can_own(head):
            return []
        heads = self.chips()
        last = self.members(head)[-1]
        out = []
        for nxt in heads[heads.index(head) + 1:]:
            if nxt != last + 1 or not self._can_join(nxt):
                break
            out.append(nxt)
            last = self.members(nxt)[-1]
        return out

    def has_handle(self, head: int) -> bool:
        return self._can_own(head) and (
            len(self.members(head)) > 1 or bool(self.absorbable(head))
        )

    def set_chip_extent(self, head: int, new_last: int) -> None:
        """Grow the chip at `head` to end at token `new_last` (gluing the
        tokens in between) or shrink it, releasing its tail tokens back
        into chips of their own."""
        last = self.members(head)[-1]
        if new_last >= last:
            for p in range(last + 1, new_last + 1):
                self.tokens[p].glued = True
        else:
            for p in range(max(new_last, head) + 1, last + 1):
                self.tokens[p].glued = False
        self._normalize_order()

    def glue_around(self, sep_head: int) -> bool:
        """Merge a delimiter chip and its two neighbours into one chip
        (alt-click). Returns True if anything changed."""
        heads = self.chips()
        k = heads.index(sep_head)
        if self.chip_kind(sep_head) != "sep" or k == 0:
            return False
        prev = heads[k - 1]
        absorb = self.absorbable(prev)
        if not absorb or absorb[0] != sep_head:
            return False
        target = absorb[1] if len(absorb) > 1 else sep_head
        self.set_chip_extent(prev, self.members(target)[-1])
        return True

    def can_join(self, left: int, right: int) -> bool:
        """True if `left` and `right` display next to each other with
        nothing left between them in the name: their delimiter was
        deleted or dragged to TEMP, so gluing them is lossless."""
        live = self.live_chips()
        if left not in live or right not in live:
            return False
        k = live.index(left)
        if k + 1 >= len(live) or live[k + 1] != right:
            return False
        if self.chip_kind(left) == "sep" or self.chip_kind(right) == "sep":
            return False
        lo = self.members(left)[-1] + 1
        if right < lo:
            return False
        # whatever sits positionally between them must be out of the name
        if not all(self.tokens[h].deleted for h in self.chips() if lo <= h < right):
            return False
        return self._can_own(left) and self._can_join(right)

    def join_chips(self, left: int, right: int) -> bool:
        """Glue two adjacent chips into one (`my` `file` -> `myfile`).
        Chips parked between them (their delimiter, dragged to TEMP) get
        swallowed whole, so none of their characters come back.
        Returns True if anything changed."""
        if not self.can_join(left, right):
            return False
        for p in range(self.members(left)[-1] + 1, right):
            self.tokens[p].deleted = True
        self.set_chip_extent(left, self.members(right)[-1])
        return True

    def toggle_sep(self, head: int) -> bool:
        """Click a standalone separator chip: merge it into its left
        neighbour as a stripe when that neighbour can absorb it (the
        character stays, the two chips become one); otherwise just drop
        its character from the output while the chip stays in place,
        dimmed, ready to toggle back. Returns True if anything changed."""
        if not self.is_movable_sep(head):
            return False
        h = self.tokens[head]
        if h.skipped:
            h.skipped = False
            return True
        if self.glue_around(head):
            return True
        h.skipped = True
        return True

    def split_chip(self, head: int) -> bool:
        if len(self.members(head)) < 2 or self.tokens[head].edited:
            return False
        self.set_chip_extent(head, head)
        return True

    def split_at(self, head: int, char_index: int) -> bool:
        """Break a word chip at the delimiter run covering `char_index`
        (double-click on its stripe): left part | delimiter | right part
        become separate chips. Returns True if anything changed."""
        run = next((r for r in self.separator_runs(head) if r[0] <= char_index < r[1]), None)
        if run is None:
            return False
        a, b = run
        h = self.tokens[head]
        members = self.members(head)

        if not h.edited and len(members) > 1:
            # merged chip: unglue around the member(s) forming this run
            cum, bounds = 0, []
            for m, piece in zip(members, self.member_pieces(head)):
                bounds.append((m, cum, cum + len(piece)))
                cum += len(piece)
            first = next((m for m, s, e in bounds if s == a), None)
            after = next((m for m, s, e in bounds if s == b), None)
            if first is not None:
                if first != head:
                    self.tokens[first].glued = False
                if after is not None:
                    self.tokens[after].glued = False
                self._normalize_order()
                return True

        if h.seq is not None:
            start, width, suffix = h.seq
            text = self.display_text(head)
            if suffix and a >= len(text) - len(suffix):
                h.seq = (start, width, "")
                self._insert_after(head, [suffix])
                return True
            return False

        text = self.display_text(head)
        parts = [p for p in (text[:a], text[a:b], text[b:]) if p]
        if h.is_synthetic and len(members) == 1:
            h.extra = parts[0]
        else:
            h.override = None if parts[0] == self.natural_chip_text(head) else parts[0]
        self._insert_after(head, parts[1:])
        return True

    def _insert_after(self, head: int, texts: list[str]) -> None:
        """Insert literal chips right after `head`, positionally and on
        screen."""
        prev = head
        for text in texts:
            pos = self.members(prev)[-1] + 1
            slot = self.chips().index(prev) + 1
            new = self.insert_synthetic(pos, out_slot=slot)
            if new <= head:
                head += 1
            self.tokens[new].extra = text
            prev = new

    def snapshot(self):
        return [t.glued for t in self.tokens], list(self.output_order)

    def restore(self, snap) -> None:
        glued, order = snap
        for t, g in zip(self.tokens, glued):
            t.glued = g
        self.output_order = list(order)

    def _normalize_order(self) -> None:
        order: list[int] = []
        for p in self.output_order:
            if not self.tokens[p].glued:
                order.extend(self.members(p))
        self.output_order = order

    # -- ordering ------------------------------------------------------------

    def reorder_output(self, new_order: list[int]) -> None:
        assert sorted(new_order) == list(range(len(self.tokens)))
        self.output_order = list(new_order)
        self._normalize_order()

    def reorder_chips(self, heads: list[int]) -> None:
        order = [m for h in heads for m in self.members(h)]
        assert sorted(order) == list(range(len(self.tokens)))
        self.output_order = order

    def movable_chips(self) -> list[int]:
        return [h for h in self.chips() if not self.is_fixed(h)]

    def arrange(self, movable: list[int]) -> None:
        """Put the movable chips in this order; fixed chips keep their slots."""
        heads = self.chips()
        it = iter(movable)
        self.reorder_chips([h if self.is_fixed(h) else next(it) for h in heads])

    def move_chip(self, head: int, index: int) -> None:
        movable = self.movable_chips()
        movable.remove(head)
        movable.insert(index, head)
        self.arrange(movable)

    def is_movable_sep(self, head: int) -> bool:
        return (
            self.chip_kind(head) == "sep"
            and not self.is_locked(head)
            and len(self.members(head)) == 1
        )

    def live_chips(self) -> list[int]:
        """Chips that are in the name (not parked as deleted)."""
        return [h for h in self.chips() if not self.tokens[h].deleted]

    def live_to_full_slot(self, slot: int) -> int:
        """Gap `slot` between live chips -> gap index in chips()."""
        live, heads = self.live_chips(), self.chips()
        if not live:
            return len(heads)
        if slot <= 0:
            return heads.index(live[0])
        return heads.index(live[min(slot, len(live)) - 1]) + 1

    def move_to_live_gap(self, head: int, slot: int) -> None:
        """Like move_to_gap, with `slot` counted between live chips (the
        main row), `head` included where it currently is."""
        live = self.live_chips()
        if head in live:
            k = live.index(head)
            if slot in (k, k + 1):
                return
            live.pop(k)
            if slot > k:
                slot -= 1
        heads = [h for h in self.chips() if h != head]
        if slot >= len(live):
            at = heads.index(live[-1]) + 1 if live else len(heads)
        else:
            at = heads.index(live[slot])
        heads.insert(at, head)
        self.reorder_chips(heads)

    def move_to_gap(self, head: int, slot: int) -> None:
        """Move a chip to display gap `slot` (0..n, counted with the chip
        still in place). Used for dragging delimiters anywhere."""
        heads = self.chips()
        k = heads.index(head)
        heads.pop(k)
        if slot > k:
            slot -= 1
        heads.insert(slot, head)
        self.reorder_chips(heads)

    def can_insert_into(self, head: int) -> bool:
        """Text chips (not numbers, counters, delimiters or the locked
        extension) accept a delimiter dropped between their letters."""
        h = self.tokens[head]
        return (
            self.chip_kind(head) == "text"
            and h.seq is None
            and not h.deleted
            and not self.is_locked(head)
        )

    def insert_into(self, sep_head: int, word_head: int, char_index: int) -> bool:
        """Drop the delimiter chip `sep_head` between the letters of
        `word_head` at `char_index`: the delimiter becomes part of that
        chip (shown as a stripe; split_at can break it out again) and its
        own chip goes away. The edited chip is literal text from then on."""
        if not (self.is_movable_sep(sep_head) and self.can_insert_into(word_head)):
            return False
        text = self.chip_text(word_head)
        if not 0 < char_index < len(text):
            return False
        sep = self.chip_text(sep_head)
        new = text[:char_index] + sep + text[char_index:]
        w = self.tokens[word_head]
        if w.is_synthetic and len(self.members(word_head)) == 1:
            w.extra = new
        else:
            w.override = new
        self.remove_token_at(sep_head)
        return True

    def arrange_live(self, live_heads: list[int]) -> None:
        """Reorder from a list of the non-deleted chips (the Output row).
        Fixed chips and deleted words keep their slots."""
        moved = iter([h for h in live_heads if not self.is_fixed(h)])
        self.arrange(
            [h if self.tokens[h].deleted else next(moved) for h in self.movable_chips()]
        )

    # -- deleting ------------------------------------------------------------

    def toggle_deleted(self, head: int) -> None:
        h = self.tokens[head]
        if self.is_locked(head):
            return
        if h.deleted:
            h.deleted = h.auto_deleted = h.skipped = False
            c, h.companion = h.companion, None
            if c is not None and c.deleted and c.auto_deleted:
                c.deleted = c.auto_deleted = False
            return
        h.deleted = True
        if self.chip_kind(head) != "sep":
            c = self._companion_for(head)
            if c is not None:
                ct = self.tokens[c]
                ct.deleted = ct.auto_deleted = True
                h.companion = ct

    def discard(self, head: int) -> None:
        """Remove a chip for good (the bin). Origin tokens can go too:
        replay maps the remaining ones by origin_index, not position."""
        if self.is_locked(head):
            return
        c = self.tokens[head].companion
        doomed = list(self.members(head))
        if c is not None and c.deleted and c.auto_deleted and c in self.tokens:
            doomed.append(self.tokens.index(c))  # its hidden delimiter goes too
        for pos in sorted(doomed, reverse=True):
            self.remove_token_at(pos)

    def _companion_for(self, head: int) -> int | None:
        """The delimiter a deleted word should take with it so the name
        doesn't end up with a doubled or dangling delimiter."""
        live = [p for p in self.chips() if p == head or not self.tokens[p].deleted]
        k = live.index(head)
        prev = live[k - 1] if k > 0 else None
        nxt = live[k + 1] if k + 1 < len(live) else None

        def sep(p):
            return p is not None and self.chip_kind(p) == "sep"

        def free(p):
            return sep(p) and not self.is_locked(p)

        if sep(prev) and sep(nxt):
            return nxt if free(nxt) else (prev if free(prev) else None)
        if prev is None and free(nxt):
            return nxt
        if nxt is None and free(prev):
            return prev
        return None

    # -- editing -------------------------------------------------------------

    def set_pad_width(self, head: int, pad_width: int) -> None:
        h = self.tokens[head]
        if h.seq is not None:
            h.seq = (h.seq[0], max(1, pad_width), h.seq[2])
            return
        if not self.is_pad_chip(head):
            raise ValueError("pad_width only applies to number chips and counters")
        value_digits = len(str(int(self.text_of(head))))
        self.tokens[head].pad_width = max(pad_width, value_digits, 1)

    def insert_synthetic(self, pos: int, out_slot: int | None = None) -> int:
        """Splice a new, initially-empty synthetic chip in at token
        position `pos`, shown at display slot `out_slot` (default: right
        after the chip of its positional left neighbour). Returns pos."""
        if pos < len(self.tokens) and self.tokens[pos].glued:
            raise ValueError("can't insert inside a chip")
        heads = self.chips()
        if out_slot is None:
            out_slot = 0 if pos == 0 else heads.index(self.head_of(pos - 1)) + 1
        tok = EditableToken(origin_index=None, color=self.next_color)
        self.next_color += 1
        self.tokens.insert(pos, tok)
        self.output_order = [i + 1 if i >= pos else i for i in self.output_order]
        heads = [h + 1 if h >= pos else h for h in heads]
        idx = sum(len(self.members(h)) for h in heads[:out_slot])
        self.output_order.insert(idx, pos)
        return pos

    def remove_token_at(self, pos: int) -> None:
        """Undo insert_synthetic (used to clean up a shift+drag that
        ended at zero width, or an inserted chip typed empty)."""
        if pos + 1 < len(self.tokens) and self.tokens[pos + 1].glued and not self.tokens[pos].glued:
            self.tokens[pos + 1].glued = False
        self.tokens.pop(pos)
        self.output_order = [i - 1 if i > pos else i for i in self.output_order if i != pos]

    def resize_synthetic(self, index: int, length: int) -> None:
        """Set an inserted chip's length directly (shift+drag)."""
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

    def set_text(self, head: int, text: str, all_matching: bool = False) -> None:
        """Replace a chip's text (double-click edit).

        Inserted chips just take the text (empty removes the chip).
        Other chips get a literal that every sibling receives too;
        typing the chip's natural text clears it, and clearing the text
        deletes the chip. "####" / "1001:####" make a counter. With
        `all_matching`, editing a delimiter chip changes every other
        (unlocked) delimiter chip that reads the same."""
        h = self.tokens[head]
        if text == "" and self.is_locked(head):
            return
        if h.is_synthetic and len(self.members(head)) == 1:
            if text == "":
                self.remove_token_at(head)
            else:
                h.seq = parse_sequence_pattern(text)
                h.extra = text
            return
        old = self.chip_text(head)
        self._apply_text(head, text)
        if all_matching and text and is_delims(old):
            for other in self.chips():
                t = self.tokens[other]
                if (
                    other != head
                    and not t.is_synthetic
                    and not t.deleted
                    and not self.is_locked(other)
                    and len(self.members(other)) == 1
                    and self.chip_text(other) == old
                ):
                    self._apply_text(other, text)

    def _apply_text(self, head: int, text: str) -> None:
        h = self.tokens[head]
        if text == "":
            h.override = h.seq = None
            if not h.deleted:
                self.toggle_deleted(head)
            return
        seq = parse_sequence_pattern(text)
        h.seq = seq
        h.override = None if (seq is not None or text == self.natural_chip_text(head)) else text
        if h.deleted:
            self.toggle_deleted(head)

    # -- rendering ------------------------------------------------------

    def _assemble(self, n: int, texts: list[str]) -> str:
        return "".join(
            self._chip_text(h, n, texts)
            for h in self.chips()
            if not self.tokens[h].deleted and not self.tokens[h].skipped
        )

    def render(self, seq_index: int | None = None) -> str:
        n = self.seq_index if seq_index is None else seq_index
        return self._assemble(n, self._own_texts())

    def replay_on(self, sibling_name: str, seq_index: int | None = None) -> str:
        """Apply this edit template to another filename in the same
        sequence. Every chip maps onto the sibling's own chunk at the
        same position, so numbers (and any differing text) come from
        the sibling."""
        n = self.seq_index if seq_index is None else seq_index
        sib = auto_tokenize(sibling_name)
        own = auto_tokenize(self.source_name)
        if tuple(t.kind for t in sib) != tuple(t.kind for t in own):
            raise StructureMismatch(f"{sibling_name!r} doesn't match the sample's token pattern")
        return self._assemble(n, [t.text for t in sib])
