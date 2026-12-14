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
   - the name splits into word chips and delimiter chips: every run of
     `.` `-` `_` ` ` is its own narrow grey chip, everything between
     is a word (all-digit words are **number** chips, mixed ones like
     `v6` stay whole)
   - **drag a chip down into the TEMP row** to leave it out of the
     name; the main row closes up. Deleting a word also parks the
     delimiter it would leave doubled up (`shot_final_v2` ->
     `shot_v2`). **Drag a TEMP chip back up** to put it in again, where
     you drop it. **Drag any chip onto the bin** at the right of TEMP to
     remove it for good
   - **Reset** (top right of the bar) throws away every edit to the
     sample
   - **drag a word** to rearrange it: it lands between chips (never
     inside one), swapping between the delimiter slots, which stay put
   - **drag a delimiter** anywhere: to any gap between chips, or between
     two letters of a text chip, where it becomes part of that chip
     (shown as a stripe). A caret shows where it will land. Number
     chips, counters and the extension don't take delimiters
   - chips can't be stretched, with one exception: **number chips and
     `####` counters** have a handle in the gap on their left; **drag
     it left** to zero-pad (`7` -> `0007`)
   - **alt-click a delimiter** to glue it and its two neighbours into
     one chip (`my` `_` `file` -> `my_file`, e.g. when an `_` is really
     part of the name); **alt-click a merged chip** to split it
   - when two chips are left with nothing between them (their delimiter
     was clicked away, binned or dragged to TEMP) a **+ badge appears on
     their top edge**: click it to join them into one chip
     (`shot` `010` -> `shot010`)
   - a delimiter that's part of a word chip (merged, or typed into it)
     shows as a square, slightly desaturated **stripe**;
     **double-click the stripe** to split the chip there
   - **double-click a chip** to retype it. On a delimiter this changes
     every matching delimiter (`_` -> `-` everywhere);
     **ctrl+double-click** changes just that one. **Double-click a gap**
     (or empty bar space) to add a new chip. Typing `####` (any number
     of hashes) makes a zero-padded counter that numbers each ticked
     file by its place in the list; `1001:####` starts it at 1001
   - the last `.` and the extension are **locked**: they can't be
     deleted, moved or merged, only retyped
4. The **Output** row under TEMP shows the sample's new filename as
   plain text.
5. The **New** column in the table updates live for every ticked row.
   A row that can't follow the sample's pattern, or would collide with
   another file's new name, shows the reason in red instead.
6. Click **Process...**, review the old -> new list, and **Apply**.

The edit you make to the sample (deletions, merges, pad width,
inserted/typed chips, reorder) is replayed positionally on every other
checked file: each chip maps onto that file's own chunk at the same
position, so numbers (and any differing text) come from the file itself -- see
`src/renamer/rename_logic.py: EditState.replay_on` for the exact
algorithm and its docstring.

## Running it

```
python -m venv .venv
source .venv/Scripts/activate   # git-bash on Windows
pip install -r requirements.txt
python main.py
```

## Downloads

Grab a build from the
[Releases page](https://github.com/vsps/renamer/releases):

- **Windows installer**: `Renamer-windows-x64-setup.exe`. Installs for
  the current user only (no admin rights needed) to
  `%LOCALAPPDATA%\Programs\Renamer`, adds a Start Menu shortcut and an
  uninstaller in Apps & features.
- **Windows portable**: `Renamer-windows-x64.zip`, a single `Renamer.exe`
  that runs from anywhere.
- **macOS (Apple Silicon)**: `Renamer-macos-arm64.dmg`, drag Renamer to
  Applications (or `~/Applications`). Same app as a zip:
  `Renamer-macos-arm64.zip`.

The builds are unsigned: on Windows click **More info -> Run anyway** in
SmartScreen; on macOS right-click the app and choose **Open** the first
time (or run `xattr -dr com.apple.quarantine Renamer.app`).

A packaged build checks GitHub Releases for a newer tag on startup
(`src/renamer/update_check.py`) and shows a dismissible banner with a
**Download** button pointing at the matching installer/DMG when one
exists; **Skip this version** silences that specific version. Builds
run from source (`python main.py`) never check (`src/renamer/_version.py`
is "0.0.0" outside CI, which the updater treats as a dev build).

To publish a release, push a version tag; GitHub Actions
(`.github/workflows/release.yml`) runs the tests, builds everything above with PyInstaller (installer via
Inno Setup, `installer/renamer.iss`) and attaches it to the release:

```
git tag v1.0.0
git push origin v1.0.0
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
  alt-click merge, stripe split, delimiter drag, delimiter collapse, double-click edit,
  the + join badge, anchored rearrange) -- this is the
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
- Chips are whole chunks: there's no way to split inside a word that
  has no delimiter (`shot010`) other than retyping it.
- A file only replays if it splits into the same pattern of
  word/number/delimiter chunks as the sample; otherwise it's reported
  as a mismatch in the New column and skipped.
- No undo stack yet -- re-click/re-drag to fix a mistake, or reload the
  folder to reset.
