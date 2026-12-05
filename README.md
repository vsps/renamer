# renamer

A flat, no-bevel desktop tool for renaming file sequences by editing a
single sample filename and rolling the edit out to the rest of the
sequence.

![renamer screenshot](docs/screenshot.png)

## How it works

1. **Browse** to a folder (it reopens there next time). Every file
   shows up as a row in the table at the bottom; renamer automatically
   groups them into sequences (same non-numeric layout, one varying
   numeric token).
2. **Click a row** to load it as the *sample* into the chip bar above.
   Its sequence siblings get auto-ticked as rename targets (tick/untick
   any row manually too).
3. **Edit the sample's chips** in the rainbow tag bar (styled after
   Nuke/Cryptomatte-style tag UIs):
   - a chunk = a run of characters plus whatever `.` `-` `_` ` ` run
     immediately trails it (so the delimiter stays glued to the chunk
     it closes, e.g. `elula_`, `v6_`, `052.`, `0002.`); a chunk is a
     **number** chip when it's all digits (plus its trailing
     delimiter), otherwise it's **text**
   - **click** a chip (no drag) to mark it deleted (struck through,
     excluded from the output)
   - **drag a chip** to rearrange it; the others shuffle aside and it
     lands where you drop it
   - **drag the little handle** in the seam between two chips to
     resize that boundary, extending one neighbour and shrinking the
     other -- only between two text chips still adjacent as in the
     original name; crossing a number chip is blocked because it would
     break replay onto siblings
   - **drag the handle on a number chip's left edge** to stretch its
     zero-padding
   - **double-click a chip** to retype its text in place; **double-click
     a gap** between chips (or empty bar space) to insert a brand new
     one. Typing `####` (any number of hashes) makes a zero-padded
     counter that numbers each ticked file by its place in the list;
     `1001:####` starts the counter at 1001
   - **shift+drag** anywhere to open a gap and fill it with a literal
     inserted chip (spaces by default); shift+drag on an existing
     inserted chip resizes it, and dragging it back to zero width
     removes it
4. **Reorder** the non-deleted chips in the "Output order" row the
   same way (drag-and-drop), or by dragging chips in the bar itself --
   both stay in sync.
5. The **New** column in the table updates live for every ticked row.
   A row that can't follow the sample's pattern, or would collide with
   another file's new name, shows the reason in red instead.
6. Click **Process...**, review the old -> new list, and **Apply**.

The edit you make to the sample (deletions, merges, pad width,
inserted/typed chips, reorder) is replayed positionally on every other
checked file, each substituting its own number value(s) -- see
`src/renamer/rename_logic.py: EditState.replay_on` for the exact
algorithm and its docstring.

## Running it

```
python -m venv .venv
source .venv/Scripts/activate   # git-bash on Windows
pip install -r requirements.txt
python main.py
```

## Tests

```
python -m pytest tests/ -q
```

Core tokenizing/sequence/replay logic (`src/renamer/`) is covered by
unit tests and has no Qt dependency. The GUI
(`src/renamer/gui/`) wires that logic to a custom-painted `TokenBar`
widget and a couple of `QListWidget`s. Three scripts exercise it
end to end after UI changes:
- `scripts/smoke_test.py`: drives the window via direct method/model
  calls (load folder -> select sample -> edit -> preview) and saves a
  screenshot.
- `scripts/mouse_interaction_test.py`: drives `TokenBar`'s actual
  mouse handlers with `QTest` synthetic events (plain drag, pad drag,
  shift+drag insert, double-click edit, chip rearrange) -- this is the
  one that actually proves the drag mechanics work, not just the model.
- `scripts/readme_screenshot.py`: regenerates `docs/screenshot.png`.

## Layout

```
src/renamer/
  tokenizer.py      auto-tokenize a filename into text/number chunks
  sequence.py        group filenames in a folder into sequences
  rename_logic.py     EditableToken / EditState: edits + replay-on-sibling
  gui/
    token_bar.py       custom QWidget: the draggable rainbow chip bar
    main_window.py      file table, output-order row, process dialog
    style.py            flat QSS theme + tag-bar palette (colors centralised here)
tests/                 pytest for tokenizer/sequence/rename_logic
scripts/smoke_test.py               headless end-to-end smoke test + screenshot
scripts/mouse_interaction_test.py   QTest-driven drag/click interaction test
scripts/readme_screenshot.py        regenerates docs/screenshot.png
main.py                entry point
```

## Known limitations / ideas for later

- Number-token padding only stretches with leading zeros (the common
  case); there's no UI for trailing padding.
- Plain drag-resize can't cross into or out of a number chip (it would
  desync replay against a sibling's own natural tokenization); use the
  number chip's dedicated left-edge pad grip instead, or delete+
  shift-insert/double-click to restructure around it.
- A sibling only replays successfully if it tokenizes to the exact
  same kind-pattern and the non-number runs are the same length as
  the sample's edited runs; otherwise it's reported as a mismatch in
  the New column and skipped.
- No undo stack yet -- re-click/re-drag to fix a mistake, or reload the
  folder to reset.
