import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from renamer import context_menu as cm

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows registry only")

_TEST_KEY = "RenamerRenameHereTest"


def teardown_function(_fn):
    cm.uninstall(_TEST_KEY)  # always leave the real registry clean


def test_not_installed_by_default():
    assert cm.is_installed(_TEST_KEY) is False


def test_install_then_uninstall_roundtrip():
    cm.install(_TEST_KEY)
    assert cm.is_installed(_TEST_KEY) is True
    cm.uninstall(_TEST_KEY)
    assert cm.is_installed(_TEST_KEY) is False


def test_install_is_idempotent():
    cm.install(_TEST_KEY)
    cm.install(_TEST_KEY)  # must not raise
    assert cm.is_installed(_TEST_KEY) is True


def test_install_writes_command_with_folder_token():
    import winreg

    cm.install(_TEST_KEY)
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        f"Software\\Classes\\Directory\\shell\\{_TEST_KEY}\\command",
    ) as key:
        value, _type = winreg.QueryValueEx(key, None)
    assert value.endswith('"%1"')

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        f"Software\\Classes\\Directory\\Background\\shell\\{_TEST_KEY}\\command",
    ) as key:
        value, _type = winreg.QueryValueEx(key, None)
    assert value.endswith('"%V"')
