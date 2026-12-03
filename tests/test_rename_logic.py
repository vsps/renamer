import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest

from renamer.rename_logic import EditState, StructureMismatch


def test_render_identity():
    es = EditState.from_name("shot_010.png")
    assert es.render() == "shot_010.png"


def test_delete_token():
    es = EditState.from_name("shot_010_final.png")
    # tokens: shot, _, 010, _, final, ., png
    final_idx = [i for i, t in enumerate(es.tokens) if es.text_of(i) == "final"][0]
    sep_idx = final_idx - 1
    es.toggle_deleted(final_idx)
    es.toggle_deleted(sep_idx)
    assert es.render() == "shot_010.png"


def test_pad_width_stretch():
    es = EditState.from_name("shot_7.png")
    num_idx = [i for i, t in enumerate(es.tokens) if t.kind == "num"][0]
    es.set_pad_width(num_idx, 4)
    assert es.render() == "shot_0007.png"


def test_pad_width_cannot_go_below_value_digits():
    es = EditState.from_name("shot_123.png")
    num_idx = [i for i, t in enumerate(es.tokens) if t.kind == "num"][0]
    es.set_pad_width(num_idx, 1)
    assert es.render() == "shot_123.png"


def test_merge_boundary_eats_separator():
    es = EditState.from_name("My File.png")
    # tokens: My, " ", File, ., png  -> merge the space into "My"
    es.move_boundary(0, 1)  # grow token0 ("My") by 1, shrink token1 (" ")
    assert es.text_of(0) == "My "
    assert es.text_of(1) == ""
    assert es.render() == "My File.png"  # unchanged overall text, just regrouped


def test_merge_then_delete_drops_the_space_too():
    es = EditState.from_name("My File.png")
    es.move_boundary(0, 1)  # "My " / "" / "File" / "." / "png"
    es.toggle_deleted(2)  # delete "File"
    assert es.render() == "My .png"


def test_reorder_output():
    es = EditState.from_name("first_second.txt")
    # tokens: first, _, second, ., txt (indices 0..4)
    es.reorder_output([2, 1, 0, 3, 4])
    assert es.render() == "second_first.txt"


def test_replay_on_sibling_basic():
    es = EditState.from_name("shot_010.png")
    num_idx = [i for i, t in enumerate(es.tokens) if t.kind == "num"][0]
    es.set_pad_width(num_idx, 4)
    assert es.replay_on("shot_011.png") == "shot_0011.png"
    assert es.replay_on("shot_9.png") == "shot_0009.png"


def test_replay_preserves_edits_across_width_changes():
    es = EditState.from_name("shot_0009_final.png")
    final_idx = [i for i, t in enumerate(es.tokens) if es.text_of(i) == "final"][0]
    es.toggle_deleted(final_idx)
    es.toggle_deleted(final_idx - 1)
    # sibling frame number has a different digit count than the sample
    assert es.replay_on("shot_0123_final.png") == "shot_0123.png"


def test_replay_rejects_structural_mismatch():
    es = EditState.from_name("shot_010.png")
    with pytest.raises(StructureMismatch):
        es.replay_on("totally_different_name.mov")


def test_replay_rejects_different_non_number_text():
    es = EditState.from_name("shot_010_final.png")
    with pytest.raises(StructureMismatch):
        es.replay_on("shot_011_fin.png")
