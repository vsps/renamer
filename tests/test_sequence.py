import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from renamer.sequence import detect_sequences


def test_simple_sequence():
    names = [f"shot_{i:03d}.png" for i in range(1, 6)]
    seqs = detect_sequences(names)
    assert len(seqs) == 1
    seq = seqs[0]
    assert seq.is_sequence
    assert sorted(seq.members) == sorted(names)


def test_singleton_not_a_sequence():
    seqs = detect_sequences(["readme.txt"])
    assert len(seqs) == 1
    assert not seqs[0].is_sequence


def test_two_independent_sequences():
    a = [f"shotA_{i:03d}.png" for i in range(1, 4)]
    b = [f"shotB_{i:03d}.png" for i in range(1, 4)]
    seqs = detect_sequences(a + b)
    assert len(seqs) == 2
    for s in seqs:
        assert s.is_sequence
        assert len(s.members) == 3


def test_other_numeric_slot_must_stay_constant():
    # second number (resolution tag) only matches for 010/012 -> they form a
    # sequence; 011 (the odd one out, "4k") stays a singleton.
    names = ["shot_010_2k.png", "shot_011_4k.png", "shot_012_2k.png"]
    seqs = detect_sequences(names)
    by_size = sorted(seqs, key=lambda s: len(s.members))
    assert len(by_size[0].members) == 1 and by_size[0].members == ["shot_011_4k.png"]
    assert len(by_size[1].members) == 2
    assert by_size[1].is_sequence


def test_mixed_pad_widths_still_group():
    names = ["frame_9.png", "frame_10.png", "frame_11.png"]
    seqs = detect_sequences(names)
    assert len(seqs) == 1
    assert seqs[0].is_sequence
