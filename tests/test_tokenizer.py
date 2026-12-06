import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from renamer.tokenizer import auto_tokenize


def test_reference_example_splits_delimiters_out():
    toks = auto_tokenize("elula_v6_052.0003.cryptomatte.exr")
    assert [t.text for t in toks] == [
        "elula", "_", "v6", "_", "052", ".", "0003", ".", "cryptomatte", ".", "exr",
    ]
    assert [t.kind for t in toks] == [
        "text", "sep", "text", "sep", "number", "sep", "number", "sep", "text", "sep", "text",
    ]


def test_consecutive_delimiters_are_one_chip():
    toks = auto_tokenize("a. -b")
    assert [t.text for t in toks] == ["a", ". -", "b"]
    assert toks[1].kind == "sep"


def test_mixed_alnum_stays_one_text_chip():
    toks = auto_tokenize("v6_052.png")
    assert [t.text for t in toks] == ["v6", "_", "052", ".", "png"]
    assert toks[0].kind == "text"
    assert toks[2].kind == "number"


def test_non_ascii_digits_are_not_numbers():
    assert auto_tokenize("x\u00b2")[0].kind == "text"
    assert auto_tokenize("\u00b2")[0].kind == "text"


def test_leading_delimiter():
    toks = auto_tokenize("_private.txt")
    assert [t.text for t in toks] == ["_", "private", ".", "txt"]


def test_contiguous_coverage():
    name = "My File - 007_final.MOV"
    toks = auto_tokenize(name)
    assert toks[0].start == 0
    assert toks[-1].end == len(name)
    for a, b in zip(toks, toks[1:]):
        assert a.end == b.start
    assert "".join(t.text for t in toks) == name
