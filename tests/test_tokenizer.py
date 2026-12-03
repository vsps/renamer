import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from renamer.tokenizer import auto_tokenize, kind_pattern


def test_basic_split():
    toks = auto_tokenize("shot_010.png")
    assert [t.text for t in toks] == ["shot", "_", "010", ".", "png"]
    assert [t.kind for t in toks] == ["text", "sep", "num", "sep", "text"]


def test_number_without_separator():
    toks = auto_tokenize("frame010v2.exr")
    assert [t.text for t in toks] == ["frame", "010", "v", "2", ".", "exr"]
    assert [t.kind for t in toks] == ["text", "num", "text", "num", "sep", "text"]


def test_mixed_delims_lumped_as_one_sep():
    toks = auto_tokenize("a. -b")
    assert [t.text for t in toks] == ["a", ". -", "b"]


def test_contiguous_coverage():
    name = "My File - 007_final.MOV"
    toks = auto_tokenize(name)
    assert toks[0].start == 0
    assert toks[-1].end == len(name)
    for a, b in zip(toks, toks[1:]):
        assert a.end == b.start
    assert "".join(t.text for t in toks) == name
