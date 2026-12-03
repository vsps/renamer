"""Breaks a filename into runs of text / separator / number characters.

Boundaries are detected at transitions between three character classes:
  - "sep":  one of the delimiter characters . - _ (space)
  - "num":  digits 0-9
  - "text": everything else

Consecutive characters of the same class become a single Token. This is
the *auto* tokenization; the GUI lets the user move the cut points
between tokens afterwards (see rename_logic.EditableToken).
"""
from __future__ import annotations

from dataclasses import dataclass

DELIMS = set(". -_")


def char_kind(c: str) -> str:
    if c in DELIMS:
        return "sep"
    if c.isdigit():
        return "num"
    return "text"


@dataclass(frozen=True)
class Token:
    index: int
    start: int
    end: int
    text: str
    kind: str  # "text" | "sep" | "num"

    @property
    def value(self) -> int:
        if self.kind != "num":
            raise ValueError("value only valid for num tokens")
        return int(self.text)

    @property
    def width(self) -> int:
        return self.end - self.start


def auto_tokenize(name: str) -> list[Token]:
    """Run-length tokenize `name` into Token objects covering it fully."""
    tokens: list[Token] = []
    n = len(name)
    i = 0
    idx = 0
    while i < n:
        k = char_kind(name[i])
        j = i + 1
        while j < n and char_kind(name[j]) == k:
            j += 1
        tokens.append(Token(index=idx, start=i, end=j, text=name[i:j], kind=k))
        i = j
        idx += 1
    return tokens


def kind_pattern(tokens: list[Token]) -> tuple[str, ...]:
    return tuple(t.kind for t in tokens)
