import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest

from renamer.rename_logic import EditState, StructureMismatch


def test_render_identity():
    es = EditState.from_name("shot_010.png")
    assert es.render() == "shot_010.png"


def test_delete_whole_token():
    # tokens: shot_ | 010_ | final_ | v2. | png
    es = EditState.from_name("shot_010_final_v2.png")
    final_idx = [i for i in range(len(es.tokens)) if es.text_of(i) == "final_"][0]
    es.toggle_deleted(final_idx)
    assert es.render() == "shot_010_v2.png"


def test_pad_width_stretch():
    es = EditState.from_name("shot_7.png")
    num_idx = [i for i in range(len(es.tokens)) if es.kind_of(i) == "number"][0]
    es.set_pad_width(num_idx, 4)
    assert es.render() == "shot_0007.png"


def test_pad_width_cannot_go_below_value_digits():
    es = EditState.from_name("shot_123.png")
    num_idx = [i for i in range(len(es.tokens)) if es.kind_of(i) == "number"][0]
    es.set_pad_width(num_idx, 1)
    assert es.render() == "shot_123.png"


def test_merge_boundary_preserves_full_text():
    # tokens: "My " | "File." | "png"  (all text -- a legal merge)
    es = EditState.from_name("My File.png")
    es.move_boundary(1, 1)  # grow token0 by 1, shrink token1 by 1
    assert es.text_of(0) == "My F"
    assert es.text_of(1) == "ile."
    assert es.render() == "My File.png"


def test_negative_delta_shrinks_left_grows_right():
    es = EditState.from_name("My File.png")
    es.move_boundary(2, -1)  # boundary between "File." and "png"
    assert es.text_of(1) == "File"
    assert es.text_of(2) == ".png"
    assert es.render() == "My File.png"


def test_move_boundary_rejects_crossing_a_number_token():
    # tokens: shot_ | 010. | png
    es = EditState.from_name("shot_010.png")
    with pytest.raises(ValueError):
        es.move_boundary(1, 1)  # shot_ | 010.  (right side is a number)
    with pytest.raises(ValueError):
        es.move_boundary(2, 1)  # 010. | png    (left side is a number)


def test_reorder_output():
    # tokens: first_ | second. | txt
    es = EditState.from_name("first_second.txt")
    es.reorder_output([1, 0, 2])
    assert es.render() == "second.first_txt"


def test_insert_synthetic_token_appears_in_place():
    es = EditState.from_name("shot_010.png")  # shot_ | 010. | png
    pos = es.insert_synthetic(1)
    assert es.output_order == [0, 1, 2, 3]
    es.resize_synthetic(pos, 2)
    assert es.render() == "shot_  010.png"


def test_remove_token_at_undoes_insert():
    es = EditState.from_name("shot_010.png")
    es.insert_synthetic(1)
    es.remove_token_at(1)
    assert es.output_order == [0, 1, 2]
    assert es.render() == "shot_010.png"


def test_replay_on_sibling_basic():
    es = EditState.from_name("shot_010.png")
    num_idx = [i for i in range(len(es.tokens)) if es.kind_of(i) == "number"][0]
    es.set_pad_width(num_idx, 4)
    assert es.replay_on("shot_011.png") == "shot_0011.png"
    assert es.replay_on("shot_9.png") == "shot_0009.png"


def test_replay_carries_a_synthetic_insertion_literally():
    es = EditState.from_name("shot_010.png")
    pos = es.insert_synthetic(1)
    es.resize_synthetic(pos, 2)
    assert es.replay_on("shot_011.png") == "shot_  011.png"


def test_replay_preserves_deletion_of_a_middle_word():
    # tokens: shot_ | 0009_ | final_ | draft. | png
    es = EditState.from_name("shot_0009_final_draft.png")
    final_idx = [i for i in range(len(es.tokens)) if es.text_of(i) == "final_"][0]
    es.toggle_deleted(final_idx)
    assert es.render() == "shot_0009_draft.png"
    assert es.replay_on("shot_0123_final_draft.png") == "shot_0123_draft.png"


def test_replay_rejects_structural_mismatch():
    es = EditState.from_name("shot_010.png")
    with pytest.raises(StructureMismatch):
        es.replay_on("totally_different_name.mov")


def test_replay_rejects_different_non_number_text_length():
    es = EditState.from_name("shot_010_final.png")
    with pytest.raises(StructureMismatch):
        es.replay_on("shot_011_fin.png")
