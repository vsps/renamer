"""Breaks a filename into chips.

Delimiters (. - _ space) get their own chips: a filename is split into
alternating runs of delimiter characters and everything else, so
"elula_v6_052.0003.exr" ->
  elula | _ | v6 | _ | 052 | . | 0003 | . | exr

Each chunk has a kind:
  - "sep":    only delimiter characters
  - "number": only ASCII digits
  - "text":   anything else (mixed chunks like "v6" stay whole)
"""
from __future__ import annotations

from dataclasses import dataclass

DELIMS = set(". -_")


def is_delims(text: str) -> bool:
    return bool(text) and all(c in DELIMS for c in text)


def is_number(text: str) -> bool:
    return bool(text) and text.isascii() and text.isdigit()


def kind_of_text(text: str) -> str:
    if is_delims(text):
        return "sep"
    if is_number(text):
        return "number"
    return "text"


@dataclass(frozen=True)
class Token:
    index: int
    start: int
    end: int
    text: str

    @property
    def width(self) -> int:
        return self.end - self.start

    @property
    def kind(self) -> str:
        return kind_of_text(self.text)

    @property
    def value(self) -> int:
        if self.kind != "number":
            raise ValueError("value only valid for number tokens")
        return int(self.text)


def auto_tokenize(name: str) -> list[Token]:
    """Split `name` into alternating delimiter / non-delimiter runs."""
    tokens: list[Token] = []
    n = len(name)
    i = 0
    while i < n:
        start = i
        delim = name[i] in DELIMS
        while i < n and (name[i] in DELIMS) == delim:
            i += 1
        tokens.append(Token(index=len(tokens), start=start, end=i, text=name[start:i]))
    return tokens


def kind_pattern(tokens: list[Token]) -> tuple[str, ...]:
    return tuple(t.kind for t in tokens)
