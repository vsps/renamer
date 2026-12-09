import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from renamer import update_check as uc


def test_parse_version_basic():
    assert uc.parse_version("v1.2.3") == (1, 2, 3)
    assert uc.parse_version("1.2.3") == (1, 2, 3)


def test_parse_version_tolerates_junk_suffix():
    assert uc.parse_version("v1.2.3-beta.1") == (1, 2, 3, 0, 1)


def test_is_newer():
    assert uc.is_newer("1.0.0", "1.0.1")
    assert uc.is_newer("1.0.0", "v2.0.0")
    assert not uc.is_newer("1.2.0", "1.1.9")
    assert not uc.is_newer("1.0.0", "1.0.0")


def test_pick_asset_windows_prefers_installer():
    assets = [
        {"name": "Renamer-windows-x64.zip", "browser_download_url": "http://x/zip"},
        {"name": "Renamer-windows-x64-setup.exe", "browser_download_url": "http://x/setup"},
        {"name": "Renamer-macos-arm64.dmg", "browser_download_url": "http://x/dmg"},
    ]
    assert uc.pick_asset(assets, "win32") == "http://x/setup"


def test_pick_asset_macos_prefers_dmg():
    assets = [
        {"name": "Renamer-macos-arm64.zip", "browser_download_url": "http://x/zip"},
        {"name": "Renamer-macos-arm64.dmg", "browser_download_url": "http://x/dmg"},
    ]
    assert uc.pick_asset(assets, "darwin") == "http://x/dmg"


def test_pick_asset_unknown_platform_is_none():
    assert uc.pick_asset([{"name": "Renamer-windows-x64.zip"}], "linux") is None


def test_check_for_update_skips_dev_placeholder(monkeypatch):
    monkeypatch.setattr(uc, "fetch_latest_release", lambda **_: {"tag_name": "v9.9.9"})
    assert uc.check_for_update("0.0.0", "win32") is None


def test_check_for_update_none_when_up_to_date(monkeypatch):
    monkeypatch.setattr(uc, "fetch_latest_release", lambda **_: {"tag_name": "v1.0.0"})
    assert uc.check_for_update("1.0.0", "win32") is None


def test_check_for_update_none_on_network_failure(monkeypatch):
    monkeypatch.setattr(uc, "fetch_latest_release", lambda **_: None)
    assert uc.check_for_update("1.0.0", "win32") is None


def test_check_for_update_returns_info_when_newer(monkeypatch):
    monkeypatch.setattr(
        uc,
        "fetch_latest_release",
        lambda **_: {
            "tag_name": "v1.2.0",
            "html_url": "http://x/releases/tag/v1.2.0",
            "assets": [
                {"name": "Renamer-windows-x64-setup.exe", "browser_download_url": "http://x/setup"},
            ],
        },
    )
    info = uc.check_for_update("1.0.0", "win32")
    assert info is not None
    assert info.version == "1.2.0"
    assert info.asset_url == "http://x/setup"
    assert info.html_url == "http://x/releases/tag/v1.2.0"
