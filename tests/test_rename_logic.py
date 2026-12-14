import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest

from renamer.rename_logic import EditState, StructureMismatch, parse_sequence_pattern


def head_of_text(es, text):
    return next(h for h in es.chips() if es.display_text(h) == text)


# -- basics -----------------------------------------------------------------

def test_render_identity():
    es = EditState.from_name("shot_010.png")
    assert es.render() == "shot_010.png"
    assert [es.display_text(h) for h in es.chips()] == ["shot", "_", "010", ".", "png"]


def test_extension_is_locked():
    es = EditState.from_name("shot_010.png")  # shot _ 010 . png
    assert es.is_locked(3) and es.is_locked(4)
    es.toggle_deleted(4)
    es.toggle_deleted(3)
    es.set_text(4, "")
    assert es.render() == "shot_010.png"
    es.set_text(4, "jpg")  # still editable
    assert es.render() == "shot_010.jpg"


def test_no_lock_without_a_text_extension():
    assert not any(t.locked for t in EditState.from_name("file.001").tokens)
    assert not any(t.locked for t in EditState.from_name(".bashrc").tokens)


def test_seps_and_extension_are_fixed_words_are_movable():
    es = EditState.from_name("elula_v6_052.0003.exr")
    assert [es.display_text(h) for h in es.movable_chips()] == ["elula", "v6", "052", "0003"]


# -- deleting -----------------------------------------------------------------

def test_deleting_a_middle_word_takes_the_doubled_delimiter():
    es = EditState.from_name("shot_final_v2.png")  # shot _ final _ v2 . png
    es.toggle_deleted(2)
    assert es.render() == "shot_v2.png"
    assert es.tokens[3].deleted and es.tokens[3].auto_deleted
    es.toggle_deleted(2)
    assert es.render() == "shot_final_v2.png"
    assert not es.tokens[3].deleted


def test_deleting_the_word_before_the_extension_keeps_the_dot():
    es = EditState.from_name("shot_final_v2.png")
    es.toggle_deleted(4)  # v2
    assert es.render() == "shot_final.png"


def test_deleting_the_first_word_drops_its_trailing_delimiter():
    es = EditState.from_name("shot_final_v2.png")
    es.toggle_deleted(0)
    assert es.render() == "final_v2.png"


def test_clicking_an_auto_hidden_delimiter_brings_it_back():
    es = EditState.from_name("shot_final_v2.png")
    es.toggle_deleted(2)
    es.toggle_deleted(3)
    assert es.render() == "shot__v2.png"
    es.toggle_deleted(2)
    assert es.render() == "shot_final_v2.png"


def test_delimiters_can_be_deleted_by_hand():
    es = EditState.from_name("a_b.txt")
    es.toggle_deleted(1)
    assert es.render() == "ab.txt"


# -- merging -------------------------------------------------------------------

def test_merge_across_a_delimiter_and_split_back():
    es = EditState.from_name("my_file_v2.txt")  # my _ file _ v2 . txt
    assert es.absorbable(0) == [1, 2, 3, 4]  # stops at the locked dot
    es.set_chip_extent(0, 2)
    assert [es.display_text(h) for h in es.chips()] == ["my_file", "_", "v2", ".", "txt"]
    assert es.render() == "my_file_v2.txt"
    assert es.has_handle(0)
    es.set_chip_extent(0, 0)
    assert [es.display_text(h) for h in es.chips()] == ["my", "_", "file", "_", "v2", ".", "txt"]


def test_alt_click_glue_and_split():
    es = EditState.from_name("my_file_v2.txt")
    assert es.glue_around(1)
    assert es.display_text(0) == "my_file"
    assert es.split_chip(0)
    assert es.display_text(0) == "my"


def test_click_toggle_merges_a_separator_that_has_a_neighbour():
    es = EditState.from_name("my_file_v2.txt")  # my _ file _ v2 . txt
    assert es.toggle_sep(1)
    assert es.render() == "my_file_v2.txt"  # character kept, just merged
    assert [es.display_text(h) for h in es.chips()] == ["my_file", "_", "v2", ".", "txt"]
    # reversing the merge (as the stripe-click path does) restores it
    assert es.split_chip(0)
    assert [es.display_text(h) for h in es.chips()] == ["my", "_", "file", "_", "v2", ".", "txt"]


def test_click_toggle_skips_a_separator_with_no_mergeable_neighbour():
    es = EditState.from_name("_shot.png")  # leading delimiter: no left neighbour
    sep = es.chips()[0]
    assert es.chip_kind(sep) == "sep"
    assert es.toggle_sep(sep)
    assert es.tokens[sep].skipped
    assert es.render() == "shot.png"  # character dropped, chip stays put
    assert es.toggle_sep(sep)  # click again restores it
    assert not es.tokens[sep].skipped
    assert es.render() == "_shot.png"


def test_click_toggle_mixes_merged_and_skipped_separators():
    es = EditState.from_name("a_b_c_d.txt")  # a _ b _ c _ d . txt
    heads = es.chips()
    first_sep = heads[1]  # between a and b
    last_sep = heads[5]  # between c and d
    assert es.toggle_sep(first_sep)  # merges into "a_b"
    assert es.toggle_sep(last_sep)  # merges into "c_d"
    assert es.render() == "a_b_c_d.txt"
    assert [es.display_text(h) for h in es.chips()] == ["a_b", "_", "c_d", ".", "txt"]


def test_click_toggle_ignores_a_locked_chip():
    es = EditState.from_name("shot_010.png")
    dot = es.chips()[3]
    assert es.is_locked(dot)
    assert not es.toggle_sep(dot)


def test_sep_chips_never_own_a_handle_and_locked_chips_cant_merge():
    es = EditState.from_name("a_b.txt")  # a _ b . txt
    assert not es.has_handle(1)
    assert es.absorbable(2) == []  # b is next to the locked dot


def test_merged_chip_moves_as_one_word():
    es = EditState.from_name("my_file_v2.txt")
    es.set_chip_extent(0, 2)
    es.move_chip(4, 0)  # v2 to the front
    assert es.render() == "v2_my_file.txt"


def test_merged_chip_replays_with_sibling_numbers():
    es = EditState.from_name("v6_052_x.png")  # v6 _ 052 _ x . png
    es.set_chip_extent(0, 2)  # "v6_052"
    es.move_chip(4, 0)
    assert es.render() == "x_v6_052.png"
    assert es.replay_on("v6_053_x.png") == "x_v6_053.png"


# -- rearranging ----------------------------------------------------------------

def test_words_swap_between_fixed_delimiter_slots():
    es = EditState.from_name("a_b-c.txt")  # a _ b - c . txt
    es.move_chip(0, 2)
    assert es.render() == "b_c-a.txt"


def test_arrange_live_keeps_fixed_and_deleted_slots():
    es = EditState.from_name("a_b_c.txt")  # a _ b _ c . txt
    es.toggle_deleted(2)  # b (takes the second _)
    live = [h for h in es.chips() if not es.tokens[h].deleted]
    # Output row: user dragged c in front of a, and dragged a sep around too
    es.arrange_live([4, 1, 0, 5, 6])
    assert es.render() == "c_a.txt"
    assert live  # sanity


def test_reorder_output_token_level():
    es = EditState.from_name("first_second.txt")  # first _ second . txt
    es.reorder_output([2, 1, 0, 3, 4])
    assert es.render() == "second_first.txt"


# -- delimiter editing ------------------------------------------------------------

def test_editing_a_delimiter_can_change_all_matching_ones():
    es = EditState.from_name("a_b_c.txt")
    es.set_text(1, "-", all_matching=True)
    assert es.render() == "a-b-c.txt"
    es.set_text(3, "+")
    assert es.render() == "a-b+c.txt"


def test_bulk_delimiter_edit_skips_the_locked_dot():
    es = EditState.from_name("a.b.txt")  # a . b . txt
    es.set_text(1, "_", all_matching=True)
    assert es.render() == "a_b.txt"


# -- numbers / padding ---------------------------------------------------------------

def test_pad_width_stretch():
    es = EditState.from_name("shot_7.png")
    es.set_pad_width(2, 4)
    assert es.render() == "shot_0007.png"


def test_pad_width_cannot_go_below_value_digits():
    es = EditState.from_name("shot_123.png")
    es.set_pad_width(2, 1)
    assert es.render() == "shot_123.png"


def test_replay_on_sibling_with_padding():
    es = EditState.from_name("shot_010.png")
    es.set_pad_width(2, 4)
    assert es.replay_on("shot_011.png") == "shot_0011.png"
    assert es.replay_on("shot_9.png") == "shot_0009.png"


def test_replay_without_padding_keeps_each_files_own_number_width():
    es = EditState.from_name("f_9.png")
    assert es.replay_on("f_10.png") == "f_10.png"
    assert es.replay_on("f_0010.png") == "f_0010.png"


# -- replay -----------------------------------------------------------------------

def test_replay_preserves_deletion_of_a_middle_word():
    es = EditState.from_name("shot_0009_final_draft.png")
    es.toggle_deleted(4)  # final
    assert es.render() == "shot_0009_draft.png"
    assert es.replay_on("shot_0123_final_draft.png") == "shot_0123_draft.png"


def test_replay_rejects_structural_mismatch():
    es = EditState.from_name("shot_010.png")
    with pytest.raises(StructureMismatch):
        es.replay_on("totally_different_name.mov")


def test_replay_uses_the_siblings_own_text():
    es = EditState.from_name("shot_010_final.png")
    assert es.replay_on("shot_011_fin.png") == "shot_011_fin.png"


# -- inserted chips ---------------------------------------------------------------------

def test_insert_synthetic_appears_in_place_and_replays_literally():
    es = EditState.from_name("shot_010.png")  # shot _ 010 . png
    pos = es.insert_synthetic(2)
    assert es.output_order == [0, 1, 2, 3, 4, 5]
    es.set_text(pos, "v2_")
    assert es.render() == "shot_v2_010.png"
    assert es.replay_on("shot_011.png") == "shot_v2_011.png"


def test_insert_synthetic_honours_display_slot():
    es = EditState.from_name("a_b.txt")  # a _ b . txt
    es.move_chip(2, 0)  # b _ a . txt
    assert es.output_order == [2, 1, 0, 3, 4]
    es.insert_synthetic(1, out_slot=1)
    assert es.output_order == [3, 1, 2, 0, 4, 5]


def test_cant_insert_inside_a_chip():
    es = EditState.from_name("my_file.txt")
    es.set_chip_extent(0, 2)
    with pytest.raises(ValueError):
        es.insert_synthetic(1)


def test_remove_token_at_undoes_insert():
    es = EditState.from_name("shot_010.png")
    es.insert_synthetic(2)
    es.remove_token_at(2)
    assert es.output_order == [0, 1, 2, 3, 4]
    assert es.render() == "shot_010.png"


def test_resize_synthetic_keeps_typed_text():
    es = EditState.from_name("shot_010.png")
    pos = es.insert_synthetic(2)
    es.set_text(pos, "ab")
    es.resize_synthetic(pos, 4)
    assert es.tokens[pos].extra == "ab  "
    es.resize_synthetic(pos, 1)
    assert es.tokens[pos].extra == "a"


# -- typed text ------------------------------------------------------------------------------

def test_set_text_overrides_a_chip_for_every_sibling():
    es = EditState.from_name("shot_010_final.png")
    es.set_text(0, "plate")
    assert es.render() == "plate_010_final.png"
    assert es.replay_on("shot_011_final.png") == "plate_011_final.png"
    es.set_text(0, "shot")
    assert es.tokens[0].override is None


def test_set_text_empty_deletes_and_retyping_restores():
    es = EditState.from_name("shot_010_final.png")  # shot _ 010 _ final . png
    es.set_text(4, "")
    assert es.tokens[4].deleted
    assert es.render() == "shot_010.png"
    es.set_text(4, "final")
    assert es.render() == "shot_010_final.png"


def test_set_text_on_inserted_chip_and_empty_removes_it():
    es = EditState.from_name("shot_010.png")
    pos = es.insert_synthetic(2)
    es.set_text(pos, "v2_")
    es.set_text(pos, "")
    assert len(es.tokens) == 5 and es.render() == "shot_010.png"


def test_typing_into_a_merged_chip_replaces_it_whole():
    es = EditState.from_name("my_file_v2.txt")
    es.set_chip_extent(0, 2)
    es.set_text(0, "myfile")
    assert es.render() == "myfile_v2.txt"
    assert not es.has_handle(0)  # edited chips can't merge/split


# -- counters ------------------------------------------------------------------------------

def test_parse_sequence_pattern():
    assert parse_sequence_pattern("####") == (1, 4, "")
    assert parse_sequence_pattern("1001:####") == (1001, 4, "")
    assert parse_sequence_pattern("0:##") == (0, 2, "")
    assert parse_sequence_pattern("1001:###.") == (1001, 3, ".")
    for bad in ["", "#a#", "1001:", "a####", "10 01:##"]:
        assert parse_sequence_pattern(bad) is None


def test_hashes_in_an_empty_chip_make_a_zero_padded_counter():
    es = EditState.from_name("shot_010.png")
    pos = es.insert_synthetic(2)
    es.set_text(pos, "####")
    assert es.render() == "shot_0001010.png"
    assert es.render(2) == "shot_0003010.png"


def test_counter_with_start_number_numbers_each_file_in_the_batch():
    es = EditState.from_name("shot_010.png")
    pos = es.insert_synthetic(2)
    es.set_text(pos, "1001:####_")
    assert es.edit_text(pos) == "1001:####_"
    assert es.replay_on("shot_011.png", 0) == "shot_1001_011.png"
    assert es.replay_on("shot_012.png", 1) == "shot_1002_012.png"
    assert es.replay_on("shot_013.png", 22) == "shot_1023_013.png"


def test_counter_typed_into_a_number_chip():
    es = EditState.from_name("cam_008.exr")  # cam _ 008 . exr
    es.set_text(2, "1001:###")
    assert es.render(0) == "cam_1001.exr"
    assert es.replay_on("cam_009.exr", 2) == "cam_1003.exr"
    assert es.edit_text(2) == "1001:###"


def test_counter_replaces_an_original_chip_and_can_be_retyped():
    es = EditState.from_name("shot_010_final.png")
    es.set_text(0, "##")
    assert es.render(4) == "05_010_final.png"
    es.set_text(0, "shot")
    assert es.tokens[0].seq is None and es.render() == "shot_010_final.png"


def test_display_text_shows_the_counter_start_not_the_current_file():
    es = EditState.from_name("shot_010.png")
    pos = es.insert_synthetic(0)
    es.set_text(pos, "1001:####")
    es.seq_index = 5
    assert es.display_text(pos) == "1001"
    assert es.chip_text(pos) == "1006"


def test_resize_counter_changes_padding():
    es = EditState.from_name("a_1.png")
    pos = es.insert_synthetic(0)
    es.set_text(pos, "##")
    es.resize_synthetic(pos, 5)
    assert es.render() == "00001a_1.png"


# -- separators inside chips --------------------------------------------------------------

def test_separator_runs_inside_word_chips_only():
    es = EditState.from_name("my_file_v2.txt")
    assert es.separator_runs(1) == []  # a delimiter chip itself
    es.glue_around(1)  # my_file
    assert es.separator_runs(0) == [(2, 3)]


def test_split_a_merged_chip_at_its_delimiter():
    es = EditState.from_name("my_file_v2.txt")
    es.glue_around(1)
    assert es.split_at(0, 2)
    assert [es.display_text(h) for h in es.chips()] == ["my", "_", "file", "_", "v2", ".", "txt"]
    assert not es.split_at(0, 0)  # no delimiter there


def test_split_typed_text_into_chips():
    es = EditState.from_name("shot_010.png")  # shot _ 010 . png
    es.set_text(0, "my file")
    assert es.separator_runs(0) == [(2, 3)]
    assert es.split_at(0, 2)
    assert [es.display_text(h) for h in es.chips()] == ["my", " ", "file", "_", "010", ".", "png"]
    assert es.render() == "my file_010.png"
    assert es.replay_on("shot_011.png") == "my file_011.png"


def test_split_inserted_chip():
    es = EditState.from_name("a_1.png")
    pos = es.insert_synthetic(0)
    es.set_text(pos, "x-y")
    assert es.split_at(pos, 1)
    assert [es.display_text(h) for h in es.chips()][:3] == ["x", "-", "y"]
    assert es.render() == "x-ya_1.png"


def test_split_counter_suffix_off():
    es = EditState.from_name("a_1.png")
    pos = es.insert_synthetic(0)
    es.set_text(pos, "10:##_")
    assert es.display_text(pos) == "10_"
    assert es.split_at(pos, 2)
    assert [es.display_text(h) for h in es.chips()][:2] == ["10", "_"]
    assert es.render(3) == "13_a_1.png"


def test_counter_padding_via_set_pad_width():
    es = EditState.from_name("a_1.png")
    pos = es.insert_synthetic(0)
    es.set_text(pos, "####")
    assert es.is_paddable(pos) and es.pad_value(pos) == 4
    es.set_pad_width(pos, 6)
    assert es.render() == "000001a_1.png"
    # chips now: counter, a, _, 1, ., png
    assert es.is_paddable(3) and not es.is_paddable(1) and not es.is_paddable(2)


# -- dragging delimiters -------------------------------------------------------------------

def test_move_a_delimiter_to_any_gap():
    es = EditState.from_name("shot_final_v2.png")  # shot _ final _ v2 . png
    es.move_to_gap(1, 0)  # first "_" to the very front
    assert es.render() == "_shotfinal_v2.png"
    assert es.replay_on("shot_final_v3.png") == "_shotfinal_v3.png"


def test_move_a_delimiter_forward():
    es = EditState.from_name("a_b-c.txt")  # a _ b - c . txt
    es.move_to_gap(1, 4)  # "_" to between "-" and "c"
    assert es.render() == "ab-_c.txt"


def test_locked_dot_and_numbers_cant_take_or_be_dropped_delimiters():
    es = EditState.from_name("shot_010.png")  # shot _ 010 . png
    assert not es.is_movable_sep(3)  # locked dot
    assert es.is_movable_sep(1)
    assert not es.insert_into(1, 2, 1)  # into the number
    assert not es.insert_into(1, 4, 1)  # into the locked extension


def test_drop_a_delimiter_between_letters():
    es = EditState.from_name("myfile_v2.txt")  # myfile _ v2 . txt
    assert es.insert_into(1, 0, 2)
    assert [es.display_text(h) for h in es.chips()] == ["my_file", "v2", ".", "txt"]
    assert es.separator_runs(0) == [(2, 3)]
    assert es.render() == "my_filev2.txt"
    # the edited chip is literal; the rest still follows each file
    assert es.replay_on("myfile_v3.txt") == "my_filev3.txt"
    # and the stripe splits back out
    assert es.split_at(0, 2)
    assert [es.display_text(h) for h in es.chips()] == ["my", "_", "file", "v2", ".", "txt"]


def test_drop_between_letters_needs_an_inside_position():
    es = EditState.from_name("myfile_v2.txt")
    assert not es.insert_into(1, 0, 0)
    assert not es.insert_into(1, 0, 6)


def test_discard_removes_a_chip_for_good():
    es = EditState.from_name("shot_final_v2.png")  # shot _ final _ v2 . png
    es.toggle_deleted(2)  # final (+ its "_")
    es.discard(2)
    # its hidden companion "_" goes in the bin with it
    assert [es.display_text(h) for h in es.chips()] == ["shot", "_", "v2", ".", "png"]
    assert es.render() == "shot_v2.png"
    assert es.replay_on("shot_final_v3.png") == "shot_v3.png"
    es.discard(es.chips()[-1])  # locked extension: ignored
    assert es.render() == "shot_v2.png"


def test_discard_a_merged_chip():
    es = EditState.from_name("my_file_v2.txt")
    es.glue_around(1)
    es.discard(0)
    assert [es.display_text(h) for h in es.chips()] == ["_", "v2", ".", "txt"]
    assert es.replay_on("my_file_v3.txt") == "_v3.txt"


# -- joining chips that lost their delimiter -----------------------------------------------

def test_join_chips_after_a_delimiter_is_dragged_to_temp():
    es = EditState.from_name("shot_010.png")  # shot _ 010 . png
    es.toggle_deleted(1)  # the "_" parked in TEMP
    live = es.live_chips()
    assert es.can_join(live[0], live[1])  # shot | 010
    assert es.join_chips(live[0], live[1])
    assert [es.display_text(h) for h in es.chips()] == ["shot010", ".", "png"]
    assert es.render() == "shot010.png"  # the parked "_" stays out of the name
    assert es.replay_on("plate_011.png") == "plate011.png"


def test_join_a_chip_that_was_binned():
    es = EditState.from_name("my_file_v2.png")  # my _ file _ v2 . png
    es.discard(1)  # the first "_"
    assert es.render() == "myfile_v2.png"
    assert es.can_join(0, 1)
    assert es.join_chips(0, 1)
    assert [es.display_text(h) for h in es.chips()] == ["myfile", "_", "v2", ".", "png"]
    assert es.render() == "myfile_v2.png"


def test_join_is_undoable_with_alt_click():
    es = EditState.from_name("shot_final.png")
    es.toggle_deleted(1)
    assert es.join_chips(0, 2)
    assert es.render() == "shotfinal.png"
    es.split_chip(0)
    assert [es.display_text(h) for h in es.chips()] == ["shot", "_", "final", ".", "png"]
    assert es.tokens[1].deleted  # back in TEMP, still out of the name
    assert es.render() == "shotfinal.png"


def test_no_join_across_a_live_delimiter():
    es = EditState.from_name("shot_final.png")
    assert not es.can_join(0, 2)  # the "_" is still in the name
    assert not es.join_chips(0, 2)


def test_join_needs_two_words_and_a_joinable_right_hand_chip():
    es = EditState.from_name("a_b.png")
    es.toggle_deleted(1)
    assert not es.can_join(1, 2)  # the parked "_" itself isn't a word
    assert not es.can_join(2, 1)  # nor in the other direction
    two = EditState.from_name("a_b.png")
    assert not two.can_join(0, 1)  # a delimiter chip is no join partner
    edited = EditState.from_name("a_b.png")
    edited.set_text(0, "zz")  # typed-over chips don't absorb
    edited.toggle_deleted(1)
    assert not edited.can_join(0, 2)


# -- main row (live chips) -------------------------------------------------------------------

def test_live_chips_skip_parked_ones():
    es = EditState.from_name("shot_final_v2.png")  # shot _ final _ v2 . png
    es.toggle_deleted(2)
    assert [es.display_text(h) for h in es.live_chips()] == ["shot", "_", "v2", ".", "png"]
    assert es.live_to_full_slot(0) == 0
    assert es.live_to_full_slot(2) == 2  # right after the live "_"


def test_move_a_delimiter_between_live_chips():
    es = EditState.from_name("shot_final_v2.png")
    es.toggle_deleted(2)  # final + one "_" parked
    live_sep = next(h for h in es.live_chips() if es.display_text(h) == "_")
    es.move_to_live_gap(live_sep, 0)
    assert es.render() == "_shotv2.png"
    es.move_to_live_gap(live_sep, 3)  # between v2 and the "."
    assert es.render() == "shotv2_.png"
