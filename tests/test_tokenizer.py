import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from renamer.tokenizer import auto_tokenize


def test_reference_example():
    toks = auto_tokenize("elula_v6_052.0002.cryptomatte.exr")
    assert [t.text for t in toks] == [
        "elula_", "v6_", "052.", "0002.", "cryptomatte.", "exr",
    ]
    assert [t.kind for t in toks] == ["text", "text", "number", "number", "text", "text"]


def test_delimiter_stays_glued_to_previous_chunk():
    toks = auto_tokenize("shot_010.png")
    assert [t.text for t in toks] == ["shot_", "010.", "png"]
    assert [t.kind for t in toks] == ["text", "number", "text"]


def test_consecutive_delimiters_lumped_into_one_suffix():
    toks = auto_tokenize("a. -b")
    assert [t.text for t in toks] == ["a. -", "b"]


def test_contiguous_coverage():
    name = "My File - 007_final.MOV"
    toks = auto_tokenize(name)
    assert toks[0].start == 0
    assert toks[-1].end == len(name)
    for a, b in zip(toks, toks[1:]):
        assert a.end == b.start
    assert "".join(t.text for t in toks) == name


def test_mixed_alnum_chunk_is_text_not_number():
    toks = auto_tokenize("v6_052.png")
    assert [t.text for t in toks] == ["v6_", "052.", "png"]
    assert toks[0].kind == "text"
    assert toks[1].kind == "number"
