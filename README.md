# renamer

A flat, no-bevel desktop tool for renaming file sequences by editing a
single sample filename and rolling the edit out to the rest of the
sequence.

## How it works

1. **Browse** to a folder. Files are listed on the left; renamer
   automatically groups files into sequences (same non-numeric layout,
   one varying numeric token).
2. **Click a filename** to load it as the *sample* into the tag bar.
   Its sequence siblings get auto-checked as rename targets on the
   left (you can check/uncheck any file manually too).
3. **Edit the sample's tokens** in the flat, flush, rainbow-chip tag
   bar (styled after Nuke/Cryptomatte-style tag UIs):
   - a chunk = a run of characters plus whatever `.` `-` `_` ` ` run
     immediately trails it (so the delimiter stays glued to the chunk
     it closes, e.g. `elula_`, `v6_`, `052.`, `0002.`); a chunk is a
     **number** chip when it's all digits (plus its trailing
     delimiter), otherwise it's **text**
   - **click** a chip (no drag) to mark it deleted (struck through,
     excluded from the output)
   - **drag** inside a chip to extend/shrink it and its neighbour
     (the boundary nearest your press point moves) -- only works
     between two text chips; crossing a number chip is blocked
     because it would break replay onto siblings
   - **drag the left edge of a number chip** to stretch its
     zero-padding
   - **shift+drag** anywhere to open a gap and fill it with a new,
     literal inserted chip (spaces by default); shift+drag on an
     existing inserted chip resizes it, and dragging it back to zero
     width removes it
4. **Reorder** the non-deleted chips in the "Output order" row by
   dragging them (plain drag-and-drop list reorder).
5. Check **Process...**, review the old -> new preview, and **Apply**.

The edit you make to the sample (deletions, merges, pad width,
inserted chips, reorder) is replayed positionally on every other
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
widget and a couple of `QListWidget`s. Two scripts exercise it
end to end after UI changes:
- `scripts/smoke_test.py`: drives the window via direct method/model
  calls (load folder -> select sample -> edit -> preview) and saves a
  screenshot.
- `scripts/mouse_interaction_test.py`: drives `TokenBar`'s actual
  mouse handlers with `QTest` synthetic events (plain drag, pad drag,
  shift+drag insert, click-to-delete) -- this is the one that
  actually proves the drag mechanics work, not just the model.

## Layout

```
src/renamer/
  tokenizer.py      auto-tokenize a filename into text/number chunks
  sequence.py        group filenames in a folder into sequences
  rename_logic.py     EditableToken / EditState: edits + replay-on-sibling
  gui/
    token_bar.py       custom QWidget: the draggable rainbow chip bar
    main_window.py      file list, output-order row, preview, process dialog
    style.py            flat QSS theme + tag-bar palette (colors centralised here)
tests/                 pytest for tokenizer/sequence/rename_logic
scripts/smoke_test.py               headless end-to-end smoke test + screenshot
scripts/mouse_interaction_test.py   QTest-driven drag/click interaction test
main.py                entry point
```

## Known limitations / ideas for later

- Number-token padding only stretches with leading zeros (the common
  case); there's no UI for trailing padding.
- Plain drag-resize can't cross into or out of a number chip (it would
  desync replay against a sibling's own natural tokenization); use the
  number chip's dedicated left-edge pad grip instead, or delete+
  shift-insert to restructure around it.
- A sibling only replays successfully if it tokenizes to the exact
  same kind-pattern and the non-number runs are the same length as
  the sample's edited runs; otherwise it's reported as a mismatch in
  the Process preview and skipped.
- No undo stack yet -- re-click/re-drag to fix a mistake, or reload the
  folder to reset.
