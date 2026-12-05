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


def test_insert_synthetic_honours_display_slot():
    es = EditState.from_name("shot_010.png")  # shot_ | 010. | png
    es.reorder_output([2, 1, 0])
    es.insert_synthetic(1, out_pos=1)  # drop it second in the display
    assert es.output_order == [3, 1, 2, 0]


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


def test_set_text_overrides_an_original_chip_for_every_sibling():
    es = EditState.from_name("shot_010_final.png")  # shot_ | 010_ | final. | png
    es.set_text(0, "plate_")
    assert es.render() == "plate_010_final.png"
    assert es.replay_on("shot_011_final.png") == "plate_011_final.png"
    es.set_text(0, "shot_")  # back to the natural text clears the override
    assert es.tokens[0].override is None


def test_set_text_empty_deletes_original_chip():
    es = EditState.from_name("shot_010_final.png")
    es.set_text(2, "")
    assert es.tokens[2].deleted
    assert es.render() == "shot_010_png"
    es.set_text(2, "final.")
    assert not es.tokens[2].deleted


def test_set_text_on_inserted_chip_and_empty_removes_it():
    es = EditState.from_name("shot_010.png")
    pos = es.insert_synthetic(1)
    es.set_text(pos, "v2_")
    assert es.render() == "shot_v2_010.png"
    assert es.replay_on("shot_011.png") == "shot_v2_011.png"
    es.set_text(pos, "")
    assert len(es.tokens) == 3 and es.render() == "shot_010.png"


def test_resize_synthetic_keeps_typed_text():
    es = EditState.from_name("shot_010.png")
    pos = es.insert_synthetic(1)
    es.set_text(pos, "ab")
    es.resize_synthetic(pos, 4)
    assert es.tokens[pos].extra == "ab  "
    es.resize_synthetic(pos, 1)
    assert es.tokens[pos].extra == "a"


def test_parse_sequence_pattern():
    from renamer.rename_logic import parse_sequence_pattern

    assert parse_sequence_pattern("####") == (1, 4, "")
    assert parse_sequence_pattern("1001:####") == (1001, 4, "")
    assert parse_sequence_pattern("0:##") == (0, 2, "")
    assert parse_sequence_pattern("1001:###.") == (1001, 3, ".")
    for bad in ["", "#a#", "1001:", "a####", "10 01:##"]:
        assert parse_sequence_pattern(bad) is None


def test_hashes_in_an_empty_chip_make_a_zero_padded_counter():
    es = EditState.from_name("shot_010.png")
    pos = es.insert_synthetic(1)
    es.set_text(pos, "####")
    assert es.render() == "shot_0001010.png"
    assert es.render(2) == "shot_0003010.png"


def test_counter_with_start_number_numbers_each_file_in_the_batch():
    es = EditState.from_name("shot_010.png")  # shot_ | 010. | png
    pos = es.insert_synthetic(2)  # after the frame chip
    es.set_text(pos, "1001:####")
    assert es.edit_text(pos) == "1001:####"
    assert es.replay_on("shot_011.png", 0) == "shot_011.1001png"
    assert es.replay_on("shot_012.png", 1) == "shot_012.1002png"
    assert es.replay_on("shot_013.png", 22) == "shot_013.1023png"


def test_counter_replaces_an_original_chip_and_can_be_retyped():
    es = EditState.from_name("shot_010_final.png")
    es.set_text(0, "##")  # shot_ -> counter
    assert es.render(4) == "05_010_final.png"  # keeps the chip's "_"
    es.set_text(0, "shot_")
    assert es.tokens[0].seq is None and es.render() == "shot_010_final.png"


def test_resize_counter_changes_padding():
    es = EditState.from_name("a_1.png")
    pos = es.insert_synthetic(0)
    es.set_text(pos, "##")
    es.resize_synthetic(pos, 5)
    assert es.render() == "00001a_1.png"


def test_counter_typed_into_a_number_chip_keeps_its_delimiter():
    es = EditState.from_name("cam_008.exr")  # cam_ | 008. | exr
    es.set_text(1, "1001:###")
    assert es.render(0) == "cam_1001.exr"
    assert es.replay_on("cam_009.exr", 2) == "cam_1003.exr"
    assert es.edit_text(1) == "1001:###."
    es.set_text(1, "7:##_")  # an explicit delimiter wins
    assert es.render(0) == "cam_07_exr"


def test_display_text_shows_the_counter_start_not_the_current_file():
    es = EditState.from_name("shot_010.png")
    pos = es.insert_synthetic(0)
    es.set_text(pos, "1001:####")
    es.seq_index = 5
    assert es.display_text(pos) == "1001"
    assert es.piece_text(pos) == "1006"
