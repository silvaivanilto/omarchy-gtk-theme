"""Sync the LibreOffice Start Center colors (profile settings, not GTK CSS) with the Omarchy theme.

The thumbnail area of the Start Center is painted with two LibreOffice settings,
`StartCenterThumbnailsBackgroundColor` and `StartCenterThumbnailsTextColor`
(defaults #666666 / #eeeeee), which GTK CSS cannot reach. They live in the user
profile's `registrymodifications.xcu`, which LibreOffice rewrites from memory when
it exits, so the file is only touched while LibreOffice is closed; the watcher
re-applies when the profile's `.lock` disappears.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from urllib.parse import unquote, urlparse

from omarchy_gtk.fsutil import write_if_changed
from omarchy_gtk.tokens import _xdg_dir, parse_hex_rgba

ITEM_PATH = "/org.openoffice.Office.Common/Help/StartCenter"
KEYS = {"background": "StartCenterThumbnailsBackgroundColor", "text": "StartCenterThumbnailsTextColor"}
BACKUP_SUFFIX = ".omarchy-gtk.bak"
STATE_NAME = "libreoffice-startcenter.json"


def profile_dir() -> Path:
    return _xdg_dir("XDG_CONFIG_HOME", ".config") / "libreoffice/4/user"


def _state_file() -> Path:
    return _xdg_dir("XDG_STATE_HOME", ".local/state") / "omarchy-gtk" / STATE_NAME


def is_running(profile: Path) -> bool:
    """LibreOffice holds `<profile>/.lock` while running; a lock without a soffice.bin process is stale."""
    if not (profile / ".lock").exists():
        return False
    default_profile = profile.resolve()
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            if (proc / "comm").read_text().strip() != "soffice.bin":
                continue
            args = (proc / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        custom = [a.decode(errors="replace") for a in args if a.startswith(b"-env:UserInstallation=")]
        if not custom:
            return True  # default profile
        url = custom[0].split("=", 1)[1]
        if url.startswith("file://") and Path(unquote(urlparse(url).path)).resolve() in (default_profile, default_profile.parent):
            return True
    return False


def _rgb_int(hex_color: str) -> int:
    r, g, b, _a = parse_hex_rgba(hex_color)
    return (int(r) << 16) | (int(g) << 8) | int(b)


def desired_values(state: dict) -> dict[str, int]:
    pal = state["tokens"]["palette"]
    return {KEYS["background"]: _rgb_int(pal["background"]), KEYS["text"]: _rgb_int(pal["foreground"])}


def _item_re(name: str) -> re.Pattern[str]:
    return re.compile(
        rf'<item oor:path="{re.escape(ITEM_PATH)}"><prop oor:name="{name}" oor:op="fuse"><value>(-?\d*)</value></prop></item>\n?'
    )


def read_values(text: str) -> dict[str, int | None]:
    out: dict[str, int | None] = {}
    for name in KEYS.values():
        m = _item_re(name).search(text)
        out[name] = int(m[1]) if m and m[1] else None
    return out


def _with_values(text: str, values: dict[str, int | None]) -> str:
    """`text` with each key set to its value (None removes the key)."""
    for name, value in values.items():
        text = _item_re(name).sub("", text)
        if value is not None:
            item = f'<item oor:path="{ITEM_PATH}"><prop oor:name="{name}" oor:op="fuse"><value>{value}</value></prop></item>\n'
            text = text.replace("</oor:items>", item + "</oor:items>", 1)
    return text


def _read_xcu(xcu: Path) -> str | None:
    """The profile text, or None when it is unreadable or not valid UTF-8 (left alone)."""
    try:
        return xcu.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _write_xcu(xcu: Path, original: str, new_text: str, profile: Path) -> bool:
    """Write the profile only if LibreOffice is still closed and nobody changed the file meanwhile."""
    if is_running(profile) or _read_xcu(xcu) != original:
        return False
    write_if_changed(xcu, new_text)
    return True


def sync_startcenter(state: dict | None, uninstall: bool = False) -> str:
    """Apply (or with `uninstall`, remove) the theme's Start Center colors.

    Returns "absent" (no profile), "deferred" (LibreOffice running), "unchanged" or "updated".
    """
    profile = profile_dir()
    xcu = profile / "registrymodifications.xcu"
    if not xcu.is_file():
        return "absent"
    text = _read_xcu(xcu)
    if text is None or "</oor:items>" not in text:
        return "absent"
    state_file = _state_file()
    current = read_values(text)

    if uninstall:
        try:
            written = json.loads(state_file.read_text())
        except (OSError, ValueError):
            return "unchanged"
        # Only remove what this tool wrote and nobody changed since.
        target = {name: None for name, value in written.items() if current.get(name) == value}
        if not target:
            state_file.unlink(missing_ok=True)
            return "unchanged"
        if not _write_xcu(xcu, text, _with_values(text, target), profile):
            return "deferred"
        state_file.unlink(missing_ok=True)
        return "updated"

    assert state is not None
    want = desired_values(state)
    if current == want:
        return "unchanged"
    if is_running(profile):
        return "deferred"
    backup = xcu.with_name(xcu.name + BACKUP_SUFFIX)
    if not backup.exists():
        shutil.copy2(xcu, backup)
    if not _write_xcu(xcu, text, _with_values(text, want), profile):
        return "deferred"
    write_if_changed(state_file, json.dumps(want), follow_symlinks=False)
    return "updated"


def status_line() -> str:
    profile = profile_dir()
    xcu = profile / "registrymodifications.xcu"
    if not xcu.is_file():
        return "no profile"
    text = _read_xcu(xcu)
    if text is None:
        return "unreadable profile"
    values = read_values(text)
    bg, fg = values[KEYS["background"]], values[KEYS["text"]]
    if bg is None and fg is None:
        return "LibreOffice defaults"
    fmt = lambda v: "default" if v is None else f"#{v:06x}"  # noqa: E731
    running = " (LibreOffice running)" if is_running(profile) else ""
    return f"Start Center {fmt(bg)} / {fmt(fg)}{running}"

