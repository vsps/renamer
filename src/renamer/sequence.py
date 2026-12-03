"""Groups filenames in a folder into sequences: sets of files that
share the same non-numeric layout and differ only in one numeric
token (the frame/shot counter).
"""
from __future__ import annotations

from dataclasses import dataclass

from .tokenizer import Token, auto_tokenize


@dataclass
class Sequence:
    members: list[str]              # filenames, sorted
    seq_token_index: int | None     # which token index varies (None if single file / no number)

    @property
    def is_sequence(self) -> bool:
        return len(self.members) > 1 and self.seq_token_index is not None


def _signature(tokens: list[Token]) -> tuple:
    """Shape key used to bucket candidate files together: kind pattern
    plus literal text for non-number tokens (numbers are wildcarded)."""
    return tuple((t.kind, None if t.kind == "number" else t.text) for t in tokens)


def detect_sequences(filenames: list[str]) -> list[Sequence]:
    buckets: dict[tuple, list[tuple[str, list[Token]]]] = {}
    for name in filenames:
        toks = auto_tokenize(name)
        sig = _signature(toks)
        buckets.setdefault(sig, []).append((name, toks))

    sequences: list[Sequence] = []
    for sig, items in buckets.items():
        num_indices = [i for i, (kind, _) in enumerate(sig) if kind == "number"]
        if len(items) == 1 or not num_indices:
            for name, _ in items:
                sequences.append(Sequence(members=[name], seq_token_index=None))
            continue

        # pick the numeric slot with the most distinct values as the
        # real counter; the rest must then be constant to stay grouped.
        distinct_counts = {}
        for ni in num_indices:
            distinct_counts[ni] = len({toks[ni].text for _, toks in items})
        seq_index = max(num_indices, key=lambda ni: distinct_counts[ni])

        if distinct_counts[seq_index] <= 1:
            # nothing actually varies; not a real sequence
            for name, _ in items:
                sequences.append(Sequence(members=[name], seq_token_index=None))
            continue

        other_indices = [ni for ni in num_indices if ni != seq_index]
        sub: dict[tuple, list[str]] = {}
        for name, toks in items:
            other_key = tuple(toks[ni].text for ni in other_indices)
            sub.setdefault(other_key, []).append(name)

        for names in sub.values():
            if len(names) > 1:
                sequences.append(Sequence(members=sorted(names), seq_token_index=seq_index))
            else:
                sequences.append(Sequence(members=names, seq_token_index=None))

    sequences.sort(key=lambda s: s.members[0])
    return sequences
