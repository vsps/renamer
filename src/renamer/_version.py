"""Single source of truth for the running app's version.

The release workflow (.github/workflows/release.yml) overwrites this
file with the tag's version just before the PyInstaller build, so a
frozen build always reports the version it was actually built from.
Running from source keeps this placeholder, which the updater treats
as "dev build, never check" -- see renamer.update_check.
"""
__version__ = "0.0.0"
