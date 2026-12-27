"""Atomic desktop file writes, GTK settings.ini, gsettings and portal sync."""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

from omarchy_gtk.css import (
    generate_gtk3_css,
    generate_gtk4_css,
    generate_libreoffice_css,
    generate_xdg_portal_css,
)
from omarchy_gtk.icons import DEFAULT_ICON_THEME, PAPIRUS_THEMES, icon_theme_installed, sync_symbolic_folder_icons
from omarchy_gtk.tokens import _env_opt, _round_half_up, _xdg_dir, has_fractional_scale

MARK_BEGIN = "/* omarchy-gtk-theme begin */"
MARK_END = "/* omarchy-gtk-theme end */"
_WARNED_MISSING: list[str] = []
SETTINGS_KEYS = ("gtk-font-name", "gtk-icon-theme-name", "gtk-application-prefer-dark-theme")
INTERFACE_SCHEMA = "org.gnome.desktop.interface"


def _read_text(path: Path) -> str:
    """Read a user file losslessly: bytes that are not UTF-8 survive a round trip through `write_if_changed`."""
    return path.read_text(encoding="utf-8", errors="surrogateescape")


def _symlink_target(path: Path) -> Path | None:
    """Final target of a user-managed symlink (e.g. a dotfiles repo), if it can be written in place."""
    if not path.is_symlink():
        return None
    try:
        target = path.resolve()
    except (OSError, RuntimeError):  # symlink loop
        return None
    if target.is_dir():
        return None
    if not target.parent.is_dir():
        print(f"omarchy-gtk-apply: {target.parent} does not exist; replacing the link {path} with a regular file.", file=sys.stderr)
        return None
    # The atomic write needs a temp file next to the target; a read-only store (e.g. home-manager's
    # /nix/store) cannot be updated in place, so fall back to replacing the link.
    if not os.access(target.parent, os.W_OK) or (target.exists() and not os.access(target, os.W_OK)):
        print(f"omarchy-gtk-apply: {target} is read-only; replacing the link {path} with a regular file.", file=sys.stderr)
        return None
    return target


def write_if_changed(path: Path, content: str, follow_symlinks: bool = False) -> bool:
    """Atomically write `content` to `path` only if it differs from the current file.

    By default a symlink at `path` is replaced by a regular file (generated icons may be links
    into read-only system themes). With `follow_symlinks`, a link to a user file (dotfiles managed
    with stow and similar) is kept and its target is updated instead.
    """
    if follow_symlinks:
        target = _symlink_target(path)
        if target is not None:
            path = target
    if path.is_symlink():
        path.unlink()
    elif path.is_file():
        try:
            if _read_text(path) == content:
                return False
        except OSError:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            errors="surrogateescape",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as fh:
            fh.write(content)
            tmp_path = fh.name
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    return True


def update_import_block(gtk_css: Path, import_line: str, uninstall: bool) -> None:
    text = _read_text(gtk_css) if gtk_css.is_file() else ""
    pattern = re.compile(rf"\n?{re.escape(MARK_BEGIN)}.*?{re.escape(MARK_END)}\n?", re.S)
    cleaned = pattern.sub("\n", text).strip()
    if uninstall:
        if cleaned:
            write_if_changed(gtk_css, cleaned + "\n", follow_symlinks=True)
        elif gtk_css.is_symlink():
            # Keep a dotfiles link in place; only empty the file it points to.
            if gtk_css.exists():
                write_if_changed(gtk_css, "", follow_symlinks=True)
        elif gtk_css.is_file():
            gtk_css.unlink()
        return
    gtk_css.parent.mkdir(parents=True, exist_ok=True)
    block = f"{MARK_BEGIN}\n{import_line}\n{MARK_END}"
    out = f"{block}\n\n{cleaned}\n" if cleaned else f"{block}\n"
    write_if_changed(gtk_css, out, follow_symlinks=True)


def _systemctl_user(*args: str, timeout: float = 5.0) -> int:
    if not shutil.which("systemctl"):
        return 127
    try:
        res = subprocess.run(
            ["systemctl", "--user", *args],
            timeout=timeout,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return res.returncode
    except Exception:
        return 1


def restart_portal_gtk_if_active() -> None:
    if _systemctl_user("is-active", "--quiet", "xdg-desktop-portal-gtk.service", timeout=2.0) == 0:
        _systemctl_user("restart", "--no-block", "xdg-desktop-portal-gtk.service", timeout=5.0)


def desktop_settings(state: dict) -> dict[str, str]:
    """GTK settings derived from the resolved Omarchy state: font, icon theme and color scheme."""
    tk = state["tokens"]
    is_dark = tk["mode"] != "light"
    family = tk["font"].get("resolvedFamily") or "monospace"
    points = max(1, _round_half_up(float(tk["font"].get("body", 12)) * 0.75))
    # Papirus only: follow the theme's mode unless one Papirus variant is pinned explicitly.
    icons = state.get("iconTheme") or DEFAULT_ICON_THEME
    if icons not in PAPIRUS_THEMES:
        icons = DEFAULT_ICON_THEME
    if icons == DEFAULT_ICON_THEME or not _env_opt("ICON_THEME"):
        variant = "Papirus-Dark" if is_dark else "Papirus-Light"
        icons = variant if icon_theme_installed(variant) else DEFAULT_ICON_THEME
    if not icon_theme_installed(icons) and not _WARNED_MISSING:
        _WARNED_MISSING.append(icons)
        print(f"omarchy-gtk-apply: {icons} icons not installed (sudo pacman -S papirus-icon-theme).", file=sys.stderr)
    return {
        "gtk-font-name": f"{family} {points}",
        "gtk-icon-theme-name": icons,
        "gtk-application-prefer-dark-theme": "1" if is_dark else "0",
    }


def _ini_section(line: str) -> str | None:
    m = re.match(r"\s*\[([^\]]+)\]\s*$", line)
    return m.group(1) if m else None


def _ini_settings_lines(lines: list[str]) -> Iterator[tuple[int, str, str]]:
    """Yield (index, key, value) for every `key=value` line inside `[Settings]`."""
    section: str | None = None
    for i, line in enumerate(lines):
        name = _ini_section(line)
        if name is not None:
            section = name
        elif section == "Settings" and "=" in line and not line.lstrip().startswith(("#", ";")):
            key, value = line.split("=", 1)
            yield i, key.strip(), value.strip()


def _read_ini_lines(path: Path) -> list[str]:
    return _read_text(path).splitlines() if path.is_file() else []


def read_gtk_settings_ini(config_dir: Path) -> dict[str, str | None]:
    """Current values of the synced keys in `settings.ini` (None when a key is absent)."""
    found: dict[str, str | None] = dict.fromkeys(SETTINGS_KEYS)
    for _, key, value in _ini_settings_lines(_read_ini_lines(config_dir / "settings.ini")):
        if key in found:
            found[key] = value
    return found


def _repair_ini(lines: list[str]) -> list[str]:
    """Make a file GTK would reject as a whole loadable again, without dropping any user content."""
    out: list[str] = []
    seen_section = False
    for line in lines:
        text = line.strip()
        if _ini_section(line) is not None:
            seen_section = True
        elif text and not text.startswith("#"):
            if "=" not in text or text.startswith("="):
                line = f"# {line}"
            elif not seen_section:
                out.append("[Settings]")
                seen_section = True
        out.append(line)
    return out


def sync_gtk_settings_ini(
    config_dir: Path, values: dict[str, str] | None, restore: dict[str, str | None] | None = None
) -> bool:
    """Write the synced keys in `settings.ini`, editing only their lines and keeping everything else.

    With `values=None` the keys go back to `restore` (from `read_gtk_settings_ini`), or are removed.
    """
    path = config_dir / "settings.ini"
    lines = _read_ini_lines(path)
    if values is None:
        if not any(_ini_section(line) == "Settings" for line in lines):
            return False
        wanted = {key: (restore or {}).get(key) for key in SETTINGS_KEYS}
    else:
        lines = _repair_ini(lines)
        wanted = {key: values[key] for key in SETTINGS_KEYS}

    drop: set[int] = set()
    pending = {key: value for key, value in wanted.items() if value is not None}
    for i, key, _ in list(_ini_settings_lines(lines)):
        if key not in wanted:
            continue
        if key in pending:
            lines[i] = f"{key}={pending.pop(key)}"
        else:
            drop.add(i)  # duplicate, or a key to remove
    lines = [line for i, line in enumerate(lines) if i not in drop]

    if pending:
        start = next((i for i, line in enumerate(lines) if _ini_section(line) == "Settings"), None)
        if start is None:
            if lines and lines[-1].strip():
                lines.append("")
            start = len(lines)
            lines.append("[Settings]")
        end = next((i for i in range(start + 1, len(lines)) if _ini_section(lines[i]) is not None), len(lines))
        while end > start + 1 and not lines[end - 1].strip():
            end -= 1
        lines[end:end] = [f"{key}={value}" for key, value in pending.items()]

    if values is None and not path.is_symlink() and all(line.strip() in ("", "[Settings]") for line in lines):
        path.unlink()
        return True
    return write_if_changed(path, "\n".join(lines).rstrip("\n") + "\n", follow_symlinks=True)


def _gsettings(*args: str) -> str | None:
    """Run `gsettings <args>`; None on failure. A stuck D-Bus must not hang the hook or the watcher."""
    try:
        res = subprocess.run(["gsettings", *args], capture_output=True, text=True, check=False, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return res.stdout.strip() if res.returncode == 0 else None


def _gsettings_available() -> bool:
    return bool(shutil.which("gsettings") and os.environ.get("DBUS_SESSION_BUS_ADDRESS"))


def sync_gsettings(values: dict[str, str], previous: dict[str, str | None] | None = None) -> None:
    """Mirror font, icon theme, color scheme and font rendering to GNOME settings (GTK apps, portals).

    The value each key had before the first change is recorded in `previous`.
    """
    if not _gsettings_available():
        return
    previous = previous if previous is not None else {}
    wanted = {
        "font-name": values["gtk-font-name"],
        "icon-theme": values["gtk-icon-theme-name"],
        "color-scheme": "prefer-dark" if values["gtk-application-prefer-dark-theme"] == "1" else "prefer-light",
    }
    # On fractional scales the compositor resamples GTK 3 surfaces, which smears LCD subpixels into
    # colored fringes, and GTK 4's `automatic` font rendering cuts off the top row of some glyphs.
    # Use grayscale and `manual` there, and go back to the user's values on integer scales.
    fractional = has_fractional_scale()
    for key, value in (("font-antialiasing", "grayscale"), ("font-rendering", "manual")):
        if fractional:
            wanted[key] = value
        elif fractional is False and previous.get(key):
            wanted[key] = previous[key]
    for key, value in wanted.items():
        cur = _gsettings("get", INTERFACE_SCHEMA, key)
        if cur is None:
            continue
        cur = cur.strip("'")
        if cur == value:
            continue
        previous.setdefault(key, cur)
        _gsettings("set", INTERFACE_SCHEMA, key, value)


def restore_gsettings(previous: dict[str, str | None]) -> None:
    """Put back the values recorded by `sync_gsettings` (None: unknown, leave the key alone)."""
    if not _gsettings_available():
        return
    for key, value in previous.items():
        if value is not None:
            _gsettings("set", INTERFACE_SCHEMA, key, value)


def _prefs_path(config_home: Path) -> Path:
    return config_home / "omarchy-gtk-theme/state.json"


def load_prefs(config_home: Path) -> dict:
    """Persisted preferences: `syncSettings` and the `previous` desktop values used by --uninstall."""
    try:
        data = json.loads(_prefs_path(config_home).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    if "previous" in data:
        previous = data["previous"] if isinstance(data["previous"], dict) else {}
        data["previous"] = {k: v if isinstance(v := previous.get(k), dict) else {} for k in ("ini", "gsettings")}
    return data


def save_prefs(config_home: Path, prefs: dict) -> None:
    write_if_changed(_prefs_path(config_home), json.dumps(prefs, indent=2, sort_keys=True) + "\n", follow_symlinks=True)


def remove_prefs(config_home: Path) -> None:
    path = _prefs_path(config_home)
    path.unlink(missing_ok=True)
    with contextlib.suppress(OSError):
        path.parent.rmdir()


def settings_sync_enabled(config_home: Path) -> bool:
    env = os.environ.get("OMARCHY_GTK_SYNC_SETTINGS")
    return env != "0" if env is not None else load_prefs(config_home).get("syncSettings", True) is not False


@contextlib.contextmanager
def _apply_lock(lock_dir: Path) -> Iterator[None]:
    """Serialize concurrent hook + watcher runs to avoid interleaved writes."""
    try:
        lock_dir.mkdir(parents=True, exist_ok=True)
        fh = open(lock_dir / "omarchy-gtk-apply.lock", "a+", encoding="utf-8")
    except OSError:
        yield
        return
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        finally:
            fh.close()


def apply_state(
    state: dict,
    gtk4_dir: Path,
    gtk3_dir: Path,
    source: str,
    quiet: bool,
    always_log: bool = False,
    sync_settings: bool | None = None,
) -> None:
    if sync_settings is None:
        sync_settings = settings_sync_enabled(gtk3_dir.parent)
    is_live_gtk3 = gtk3_dir == _xdg_dir("XDG_CONFIG_HOME", ".config") / "gtk-3.0"
    is_live_desktop = gtk3_dir.resolve() == (Path.home() / ".config/gtk-3.0").resolve()
    runtime_dir = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
    lock_ctx = _apply_lock(runtime_dir) if is_live_gtk3 else contextlib.nullcontext()
    with lock_ctx:
        prefs = load_prefs(gtk3_dir.parent) if is_live_gtk3 else {}
        installed_before = (gtk3_dir / "omarchy.css").is_file()
        gtk4_dir.mkdir(parents=True, exist_ok=True)
        gtk3_dir.mkdir(parents=True, exist_ok=True)
        c4 = write_if_changed(gtk4_dir / "omarchy.css", generate_gtk4_css(state))
        c3 = write_if_changed(gtk3_dir / "omarchy.css", generate_gtk3_css(state))
        c3 = write_if_changed(gtk3_dir / "omarchy-libreoffice.css", generate_libreoffice_css(state)) or c3
        c3 = write_if_changed(gtk3_dir / "omarchy-xdg-portal.css", generate_xdg_portal_css(state)) or c3
        update_import_block(gtk4_dir / "gtk.css", '@import url("omarchy.css");', uninstall=False)
        update_import_block(
            gtk3_dir / "gtk.css",
            '@import url("omarchy.css");\n@import url("omarchy-libreoffice.css");\n@import url("omarchy-xdg-portal.css");',
            uninstall=False,
        )
        if sync_settings:
            values = desktop_settings(state)
            if "previous" not in prefs:
                # Installed by a version that kept no backup: what is there now is ours, not the user's.
                upgraded = installed_before and not prefs.pop("settingsUntouched", False)
                prefs["previous"] = {
                    "ini": {} if upgraded else {d.name: read_gtk_settings_ini(d) for d in (gtk4_dir, gtk3_dir)},
                    "gsettings": dict.fromkeys(("font-name", "icon-theme", "color-scheme")) if upgraded else {},
                }
            c4 = sync_gtk_settings_ini(gtk4_dir, values) or c4
            c3 = sync_gtk_settings_ini(gtk3_dir, values) or c3
            if is_live_desktop:
                sync_gsettings(values, prefs["previous"]["gsettings"])
            if is_live_gtk3:
                save_prefs(gtk3_dir.parent, prefs)
        elif is_live_gtk3 and not installed_before and "previous" not in prefs:
            prefs["settingsUntouched"] = True  # --uninstall must not remove keys we never wrote
            save_prefs(gtk3_dir.parent, prefs)
        sync_icons = is_live_gtk3 and (is_live_desktop or bool(os.environ.get("XDG_DATA_HOME", "").strip()))
        c_ico = sync_symbolic_folder_icons(state, _xdg_dir("XDG_DATA_HOME", ".local/share"), uninstall=False) if sync_icons else False
        if (c3 or c_ico) and is_live_desktop:
            restart_portal_gtk_if_active()
        if not quiet and (always_log or c4 or c3):
            tk = state["tokens"]
            print(
                f"Applied Omarchy GTK3/GTK4 theme ({source}): {state['theme']} "
                f"({tk['mode']}, radius={tk['radius']}px, font={tk['font']['resolvedFamily']})",
                flush=True,
            )
