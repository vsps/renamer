"""Windows Explorer "Rename here" right-click integration.

Writes a per-user shell verb (HKEY_CURRENT_USER, no admin needed) so
right-clicking a folder, or the empty space inside one, offers
"Rename here" and launches Renamer pointed straight at that folder.

Pure stdlib (winreg), no Qt import, so it's unit-testable without a
display and safe to call from the GUI thread (it's just a couple of
instant registry writes).
"""
from __future__ import annotations

import sys
from pathlib import Path

KEY_NAME = "RenamerRenameHere"
LABEL = "Rename here"

# Right-click the folder itself: Explorer expands %1 to its full path.
# Right-click empty space inside a folder (its "background"): %1 isn't
# available there, only %V (the current folder).
_TARGETS = [
    ("Directory", "%1"),
    ("Directory\\Background", "%V"),
]


def _base_command() -> str:
    """The quoted, argument-less command that launches Renamer."""
    exe = sys.executable
    if getattr(sys, "frozen", False):
        return f'"{exe}"'
    # Running from source: re-invoke the same interpreter on main.py.
    main_py = Path(__file__).resolve().parents[2] / "main.py"
    return f'"{exe}" "{main_py}"'


def is_installed(key_name: str = KEY_NAME) -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, f"Software\\Classes\\Directory\\shell\\{key_name}"
        ):
            return True
    except FileNotFoundError:
        return False


def install(key_name: str = KEY_NAME) -> None:
    """Idempotent: safe to call again to repair/update the entry."""
    if sys.platform != "win32":
        raise RuntimeError("Explorer context-menu integration is Windows-only")
    import winreg

    command = _base_command()
    exe = sys.executable
    for base, token in _TARGETS:
        shell_key = f"Software\\Classes\\{base}\\shell\\{key_name}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, shell_key) as key:
            winreg.SetValueEx(key, None, 0, winreg.REG_SZ, LABEL)
            winreg.SetValueEx(key, "Icon", 0, winreg.REG_SZ, exe)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, shell_key + "\\command") as key:
            winreg.SetValueEx(key, None, 0, winreg.REG_SZ, f'{command} "{token}"')


def uninstall(key_name: str = KEY_NAME) -> None:
    if sys.platform != "win32":
        return
    import winreg

    for base, _token in _TARGETS:
        shell_key = f"Software\\Classes\\{base}\\shell\\{key_name}"
        for sub in (shell_key + "\\command", shell_key):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
            except FileNotFoundError:
                pass
