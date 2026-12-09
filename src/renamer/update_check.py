"""Check GitHub Releases for a newer version than the one running.

Pure stdlib (urllib + json), no Qt import, so it's unit-testable
without a display and safe to call from a background thread.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

REPO = "vsps/renamer"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"
REQUEST_TIMEOUT = 6  # seconds; a slow/offline GitHub must never stall startup


@dataclass
class UpdateInfo:
    version: str  # e.g. "1.2.0", without the leading "v"
    html_url: str  # the release page, always a safe fallback link
    asset_url: str | None  # best-matching downloadable asset for this OS, if any


def parse_version(v: str) -> tuple[int, ...]:
    """'v1.2.0' / '1.2.0' -> (1, 2, 0). Non-numeric segments become 0
    rather than raising, so an odd tag can't crash the comparison."""
    v = v.strip().lstrip("vV")
    parts = re.split(r"[.\-+]", v)
    out = []
    for p in parts:
        m = re.match(r"\d+", p)
        out.append(int(m.group()) if m else 0)
    return tuple(out) or (0,)


def is_newer(current: str, latest: str) -> bool:
    return parse_version(latest) > parse_version(current)


def pick_asset(assets: list[dict], platform: str) -> str | None:
    """Pick the most relevant release asset for `platform` (pass
    sys.platform: 'win32' / 'darwin' / 'linux'). Prefers the installer
    on Windows and the DMG on macOS over the portable/zip alternative."""
    by_name = {a.get("name", ""): a.get("browser_download_url") for a in assets}
    if platform.startswith("win"):
        order = ["windows-x64-setup.exe", "windows-x64.zip"]
    elif platform == "darwin":
        order = ["macos-arm64.dmg", "macos-arm64.zip"]
    else:
        return None
    for suffix in order:
        for name, url in by_name.items():
            if name.endswith(suffix):
                return url
    return None


def fetch_latest_release(timeout: float = REQUEST_TIMEOUT) -> dict | None:
    """Raw GET of the GitHub "latest release" API. Returns None on any
    network/parse failure (offline, blocked, rate-limited) instead of
    raising -- an update check must never crash or hang the app."""
    req = urllib.request.Request(
        API_URL,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "renamer-updater"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None


def check_for_update(current_version: str, platform: str) -> UpdateInfo | None:
    """None if up to date, unreachable, or `current_version` is the
    "0.0.0" dev placeholder (a from-source run should never nag)."""
    if current_version == "0.0.0":
        return None
    data = fetch_latest_release()
    if not data:
        return None
    tag = data.get("tag_name", "")
    if not tag or not is_newer(current_version, tag):
        return None
    return UpdateInfo(
        version=tag.lstrip("vV"),
        html_url=data.get("html_url", RELEASES_URL),
        asset_url=pick_asset(data.get("assets", []), platform),
    )
