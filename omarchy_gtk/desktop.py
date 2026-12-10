"""Atomic desktop file writes, GTK settings.ini, gsettings and portal sync."""

from __future__ import annotations

import configparser
import contextlib
import fcntl
import io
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
from omarchy_gtk.tokens import _env_opt, _round_half_up, _xdg_dir

MARK_BEGIN = "/* omarchy-gtk-theme begin */"
MARK_END = "/* omarchy-gtk-theme end */"
_WARNED_MISSING: list[str] = []
SETTINGS_KEYS = ("gtk-font-name", "gtk-icon-theme-name", "gtk-application-prefer-dark-theme")


def _symlink_target(path: Path) -> Path | None:
    """Final target of a user-managed symlink (e.g. a dotfiles repo), if it can be written in place."""
    if not path.is_symlink():
        return None
    try:
        target = path.resolve()
    except (OSError, RuntimeError):  # symlink loop
        return None
    if not target.parent.is_dir() or target.is_dir():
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
            if path.read_text(encoding="utf-8", errors="replace") == content:
                return False
        except OSError:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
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
    gtk_css.parent.mkdir(parents=True, exist_ok=True)
    text = gtk_css.read_text(encoding="utf-8", errors="replace") if gtk_css.is_file() else ""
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


def sync_gtk_settings_ini(config_dir: Path, values: dict[str, str] | None) -> bool:
    """Write (or, with `values=None`, remove) the synced keys in `settings.ini`, keeping the rest."""
    path = config_dir / "settings.ini"
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str  # keep key case
    if path.is_file():
        try:
            parser.read(path, encoding="utf-8")
        except configparser.Error:
            parser = configparser.RawConfigParser(strict=False)
            parser.optionxform = str
    if not parser.has_section("Settings"):
        if values is None:
            return False
        parser.add_section("Settings")
    for key in SETTINGS_KEYS:
        if values is None:
            parser.remove_option("Settings", key)
        else:
            parser.set("Settings", key, values[key])
    if values is None and not parser.options("Settings") and not path.is_symlink():
        if path.is_file():
            path.unlink()
            return True
        return False
    buf = io.StringIO()
    parser.write(buf, space_around_delimiters=False)
    return write_if_changed(path, buf.getvalue(), follow_symlinks=True)


def sync_gsettings(values: dict[str, str]) -> None:
    """Mirror font, icon theme and color scheme to GNOME settings (used by GTK apps and portals)."""
    if not shutil.which("gsettings") or not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return
    wanted = {
        "font-name": values["gtk-font-name"],
        "icon-theme": values["gtk-icon-theme-name"],
        "color-scheme": "prefer-dark" if values["gtk-application-prefer-dark-theme"] == "1" else "prefer-light",
    }
    # A stuck D-Bus must not hang the theme-set hook or the watcher.
    for key, value in wanted.items():
        try:
            cur = subprocess.run(
                ["gsettings", "get", "org.gnome.desktop.interface", key],
                capture_output=True, text=True, check=False, timeout=3,
            )
            if cur.returncode == 0 and cur.stdout.strip().strip("'") == value:
                continue
            subprocess.run(
                ["gsettings", "set", "org.gnome.desktop.interface", key, value],
                capture_output=True, check=False, timeout=3,
            )
        except subprocess.TimeoutExpired:
            return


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
        sync_settings = os.environ.get("OMARCHY_GTK_SYNC_SETTINGS", "1") != "0"
    is_live_gtk3 = gtk3_dir == _xdg_dir("XDG_CONFIG_HOME", ".config") / "gtk-3.0"
    is_live_desktop = gtk3_dir.resolve() == (Path.home() / ".config/gtk-3.0").resolve()
    runtime_dir = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
    lock_ctx = _apply_lock(runtime_dir) if is_live_gtk3 else contextlib.nullcontext()
    with lock_ctx:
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
            c4 = sync_gtk_settings_ini(gtk4_dir, values) or c4
            c3 = sync_gtk_settings_ini(gtk3_dir, values) or c3
            if is_live_desktop:
                sync_gsettings(values)
        c_ico = sync_symbolic_folder_icons(state, _xdg_dir("XDG_DATA_HOME", ".local/share"), uninstall=False) if is_live_gtk3 else False
        if (c3 or c_ico) and is_live_desktop:
            restart_portal_gtk_if_active()
        if not quiet and (always_log or c4 or c3):
            tk = state["tokens"]
            print(
                f"Applied Omarchy GTK3/GTK4 theme ({source}): {state['theme']} "
                f"({tk['mode']}, radius={tk['radius']}px, font={tk['font']['resolvedFamily']})",
                flush=True,
            )
