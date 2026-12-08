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
from omarchy_gtk.icons import DEFAULT_ICON_THEME, icon_theme_installed, sync_symbolic_folder_icons
from omarchy_gtk.tokens import _env_opt, _round_half_up, _xdg_dir

MARK_BEGIN = "/* omarchy-gtk-theme begin */"
MARK_END = "/* omarchy-gtk-theme end */"
SETTINGS_KEYS = ("gtk-font-name", "gtk-icon-theme-name", "gtk-application-prefer-dark-theme")


def write_if_changed(path: Path, content: str) -> bool:
    """Atomically write `content` to `path` only if it differs from the current file.

    A symlinked `path` (e.g. a gtk.css or settings.ini kept in a dotfiles repo) is written through to
    its target, so the link survives; a link whose target directory is gone becomes a regular file.
    """
    if path.is_symlink():
        target = path.resolve()
        if target.parent.is_dir() and not target.is_dir():
            path = target
        else:
            path.unlink()
    if path.is_file():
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
            write_if_changed(gtk_css, cleaned + "\n")
        elif gtk_css.is_file():
            gtk_css.unlink()
        return
    block = f"{MARK_BEGIN}\n{import_line}\n{MARK_END}"
    out = f"{block}\n\n{cleaned}\n" if cleaned else f"{block}\n"
    write_if_changed(gtk_css, out)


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


_ICON_VARIANT_RE = re.compile(r"-(dark|light)$", re.I)


def icon_theme_variant(name: str, is_dark: bool) -> str:
    """The installed dark or light variant of icon theme `name` for the color mode.

    Themes spell variants differently (`Papirus-Dark`/`Papirus-Light`, `Yaru-blue-dark`); the mode
    picks `-Dark`/`-dark`, or `-Light`/`-light` before the bare name, and keeps `name` when none exists.
    """
    base = _ICON_VARIANT_RE.sub("", name)
    suffixes = ("-Dark", "-dark") if is_dark else ("-Light", "-light", "")
    for suffix in suffixes:
        if icon_theme_installed(base + suffix):
            return base + suffix
    if icon_theme_installed(base):
        return base
    return name


def desktop_settings(state: dict) -> dict[str, str]:
    """GTK settings derived from the resolved Omarchy state: font, icon theme and color scheme."""
    tk = state["tokens"]
    is_dark = tk["mode"] != "light"
    family = tk["font"].get("resolvedFamily") or "monospace"
    points = max(1, _round_half_up(float(tk["font"].get("body", 12)) * 0.75))
    icons = state.get("iconTheme") or DEFAULT_ICON_THEME
    if not _env_opt("ICON_THEME"):
        icons = icon_theme_variant(icons, is_dark)
    if not icon_theme_installed(icons):
        icons = "Adwaita"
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
        except (configparser.Error, UnicodeDecodeError):
            # Rewriting a file we cannot parse would drop every setting the user keeps in it.
            print(f"omarchy-gtk-apply: leaving {path} untouched: it could not be parsed", file=sys.stderr)
            return False
    if not parser.has_section("Settings"):
        if values is None:
            return False
        parser.add_section("Settings")
    for key in SETTINGS_KEYS:
        if values is None:
            parser.remove_option("Settings", key)
        else:
            parser.set("Settings", key, values[key])
    if values is None and not parser.options("Settings"):
        if path.is_file():
            path.unlink()
            return True
        return False
    buf = io.StringIO()
    parser.write(buf, space_around_delimiters=False)
    return write_if_changed(path, buf.getvalue())


def sync_gsettings(values: dict[str, str]) -> None:
    """Mirror font, icon theme and color scheme to GNOME settings (used by GTK apps and portals)."""
    if not shutil.which("gsettings") or not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return
    wanted = {
        "font-name": values["gtk-font-name"],
        "icon-theme": values["gtk-icon-theme-name"],
        "color-scheme": "prefer-dark" if values["gtk-application-prefer-dark-theme"] == "1" else "prefer-light",
    }
    try:
        for key, value in wanted.items():
            cur = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", key], capture_output=True, text=True, check=False, timeout=5)
            if cur.returncode == 0 and cur.stdout.strip().strip("'") == value:
                continue
            subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", key, value], capture_output=True, check=False, timeout=5)
    except subprocess.TimeoutExpired:
        pass


def restore_gsettings() -> None:
    """Undo `sync_gsettings` on uninstall.

    Omarchy never sets `font-name`, so it goes back to its default. Omarchy does own `color-scheme` and
    `icon-theme` (omarchy-theme-set-gnome), so it re-applies those itself instead of a blind reset.
    """
    if not shutil.which("gsettings") or not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return
    try:
        subprocess.run(["gsettings", "reset", "org.gnome.desktop.interface", "font-name"], capture_output=True, check=False, timeout=5)
        if shutil.which("omarchy-theme-set-gnome"):
            subprocess.run(["omarchy-theme-set-gnome"], capture_output=True, check=False, timeout=15)
    except subprocess.TimeoutExpired:
        pass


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
