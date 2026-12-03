# renamer

A flat, no-bevel desktop tool for renaming file sequences by editing a
single sample filename and rolling the edit out to the rest of the
sequence.

## How it works

1. **Browse** to a folder. Files are listed on the left; renamer
   automatically groups files into sequences (same non-numeric layout,
   one varying numeric token).
2. **Click a filename** to load it as the *sample* into the token bar.
   Its sequence siblings get auto-checked as rename targets on the
   left (you can check/uncheck any file manually too).
3. **Edit the sample's tokens** in the bar:
   - every run of text / `.` `-` `_` ` ` / digits becomes its own chip
   - **click** a chip to mark it deleted (struck through, excluded
     from the output)
   - **drag the seam** between two adjacent text/separator chips to
     move the boundary between them (e.g. pull a space into the
     neighbouring word)
   - **drag the left edge of a number chip** to stretch its
     zero-padding
4. **Reorder** the non-deleted chips in the "Output order" row by
   dragging them (plain drag-and-drop list reorder).
5. Check **Process...**, review the old -> new preview, and **Apply**.

The edit you make to the sample (deletions, merges, pad width,
reorder) is replayed positionally on every other checked file, each
substituting its own number value(s) — see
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
widget and a couple of `QListWidget`s; `scripts/smoke_test.py` drives
the window headlessly end-to-end (load folder -> select sample ->
edit -> preview) and saves a screenshot, useful after UI changes.

## Layout

```
src/renamer/
  tokenizer.py      auto-tokenize a filename into text/sep/num runs
  sequence.py        group filenames in a folder into sequences
  rename_logic.py     EditableToken / EditState: edits + replay-on-sibling
  gui/
    token_bar.py       custom QWidget: the draggable chip bar
    main_window.py      file list, output-order row, preview, process dialog
    style.py            flat QSS theme (colors centralised here)
tests/                 pytest for tokenizer/sequence/rename_logic
scripts/smoke_test.py  headless end-to-end smoke test + screenshot
main.py                entry point
```

## Known limitations / ideas for later

- Number-token padding only stretches with leading zeros (the common
  case); there's no UI for trailing padding.
- A sibling only replays successfully if it tokenizes to the exact
  same kind-pattern and the non-number runs are the same length as
  the sample's edited runs; otherwise it's reported as a mismatch in
  the Process preview and skipped.
- No undo stack yet — re-click/re-drag to fix a mistake, or reload the
  folder to reset.
