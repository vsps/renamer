"""Breaks a filename into chunks the way the reference tag-UI does:
each chunk is a run of "content" characters followed by whatever
delimiter characters immediately trail it (., -, _, space), so the
delimiter stays glued to the end of the chunk it closes rather than
becoming its own token. E.g. "elula_v6_052.0002.cryptomatte.exr" ->
["elula_", "v6_", "052.", "0002.", "cryptomatte.", "exr"].

A chunk is "number" kind when its content (with the trailing
delimiter stripped) is non-empty and entirely digits; otherwise it's
"text". This is a derived property, not stored, because edited
tokens (rename_logic.EditableToken) recompute it from whatever text
they currently hold.
"""
from __future__ import annotations

from dataclasses import dataclass

DELIMS = set(". -_")


def split_trailing_delims(s: str) -> tuple[str, str]:
    """Split `s` into (core, trailing_delimiter_run)."""
    i = len(s)
    while i > 0 and s[i - 1] in DELIMS:
        i -= 1
    return s[:i], s[i:]


def kind_of_text(text: str) -> str:
    core, _ = split_trailing_delims(text)
    return "number" if core and core.isdigit() else "text"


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
    def core(self) -> str:
        return split_trailing_delims(self.text)[0]

    @property
    def suffix(self) -> str:
        return split_trailing_delims(self.text)[1]

    @property
    def kind(self) -> str:
        return kind_of_text(self.text)

    @property
    def value(self) -> int:
        if self.kind != "number":
            raise ValueError("value only valid for number tokens")
        return int(self.core)


def auto_tokenize(name: str) -> list[Token]:
    """Split `name` into chunks: a run of non-delimiter characters plus
    whatever delimiter run immediately follows it."""
    tokens: list[Token] = []
    n = len(name)
    i = 0
    idx = 0
    while i < n:
        start = i
        while i < n and name[i] not in DELIMS:
            i += 1
        while i < n and name[i] in DELIMS:
            i += 1
        tokens.append(Token(index=idx, start=start, end=i, text=name[start:i]))
        idx += 1
    return tokens


def kind_pattern(tokens: list[Token]) -> tuple[str, ...]:
    return tuple(t.kind for t in tokens)
