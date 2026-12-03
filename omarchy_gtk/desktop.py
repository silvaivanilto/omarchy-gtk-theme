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
from collections.abc import Iterator
from pathlib import Path

from omarchy_gtk.css import (
    generate_gtk3_css,
    generate_gtk4_css,
    generate_libreoffice_css,
    generate_xdg_portal_css,
)
from omarchy_gtk.fsutil import remove_config_file, write_if_changed
from omarchy_gtk.icons import active_icon_theme, sync_symbolic_folder_icons
from omarchy_gtk.libreoffice import sync_startcenter
from omarchy_gtk.tokens import _round_half_up, _xdg_dir

MARK_BEGIN = "/* omarchy-gtk-theme begin */"
MARK_END = "/* omarchy-gtk-theme end */"
SETTINGS_KEYS = ("gtk-font-name", "gtk-icon-theme-name", "gtk-application-prefer-dark-theme", "gtk-enable-animations")

# Generated stylesheets per GTK config dir, in `@import` order.
GTK4_OUTPUTS = {"omarchy.css": generate_gtk4_css}
GTK3_OUTPUTS = {
    "omarchy.css": generate_gtk3_css,
    "omarchy-libreoffice.css": generate_libreoffice_css,
    "omarchy-xdg-portal.css": generate_xdg_portal_css,
}


def _import_lines(outputs: dict) -> str:
    return "\n".join(f'@import url("{name}");' for name in outputs)


def _write_outputs(config_dir: Path, outputs: dict, state: dict) -> bool:
    """Write every generated stylesheet and the managed `@import` block of `gtk.css`."""
    changed = False
    for name, generate in outputs.items():
        changed = write_if_changed(config_dir / name, generate(state)) or changed
    return update_import_block(config_dir / "gtk.css", _import_lines(outputs), uninstall=False) or changed


def remove_outputs(gtk4_dir: Path, gtk3_dir: Path) -> None:
    """Remove the generated stylesheets and their `@import` blocks."""
    for config_dir, outputs in ((gtk4_dir, GTK4_OUTPUTS), (gtk3_dir, GTK3_OUTPUTS)):
        update_import_block(config_dir / "gtk.css", "", uninstall=True)
        for name in outputs:
            (config_dir / name).unlink(missing_ok=True)


def update_import_block(gtk_css: Path, import_line: str, uninstall: bool) -> bool:
    gtk_css.parent.mkdir(parents=True, exist_ok=True)
    text = gtk_css.read_text(encoding="utf-8", errors="replace") if gtk_css.is_file() else ""
    pattern = re.compile(rf"\n?{re.escape(MARK_BEGIN)}.*?{re.escape(MARK_END)}\n?", re.S)
    cleaned = pattern.sub("\n", text).strip()
    if uninstall:
        if cleaned:
            return write_if_changed(gtk_css, cleaned + "\n")
        return remove_config_file(gtk_css)
    block = f"{MARK_BEGIN}\n{import_line}\n{MARK_END}"
    out = f"{block}\n\n{cleaned}\n" if cleaned else f"{block}\n"
    return write_if_changed(gtk_css, out)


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
    """GTK settings derived from the resolved Omarchy state: font, icon theme, color scheme and animations
    (off when Hyprland's animations are off, `omarchy toggle animations`, as omarchy-ui's GTK binding does).

    The font point size is anchored at the default 12px text size (12px body -> 9pt), like the
    terminals. `omarchy display text size` scales GTK's pt fonts through GNOME's
    `text-scaling-factor` (quantized from this very `font-name`), so following `base-size`
    here as well would scale the interface font twice. The CSS uses px, which GTK does not
    scale, so the CSS follows `base-size` directly.
    """
    tk = state["tokens"]
    font = tk["font"]
    family = font.get("resolvedFamily") or "monospace"
    base_size = max(1, int(font.get("baseSize", 12)))
    body_at_default = float(font.get("body", 12)) * 12.0 / base_size
    points = max(1, _round_half_up(body_at_default * 0.75))
    return {
        "gtk-font-name": f"{family} {points}",
        "gtk-icon-theme-name": active_icon_theme(state),
        "gtk-application-prefer-dark-theme": "0" if tk["mode"] == "light" else "1",
        "gtk-enable-animations": "0" if tk.get("reduceMotion") else "1",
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
    if values is None and not parser.options("Settings"):
        if parser.sections() == ["Settings"]:
            return remove_config_file(path)
        parser.remove_section("Settings")
    buf = io.StringIO()
    parser.write(buf, space_around_delimiters=False)
    return write_if_changed(path, buf.getvalue())


def sync_gsettings(values: dict[str, str]) -> None:
    """Mirror font, icon theme, color scheme and animations to GNOME settings (used by GTK apps and portals)."""
    if not shutil.which("gsettings") or not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return
    wanted = {
        "font-name": values["gtk-font-name"],
        "icon-theme": values["gtk-icon-theme-name"],
        "color-scheme": "prefer-dark" if values["gtk-application-prefer-dark-theme"] == "1" else "prefer-light",
        "enable-animations": "true" if values["gtk-enable-animations"] == "1" else "false",
    }
    for key, value in wanted.items():
        try:
            cur = subprocess.run(
                ["gsettings", "get", "org.gnome.desktop.interface", key],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if cur.returncode == 0 and cur.stdout.strip().strip("'") == value:
                continue
            subprocess.run(
                ["gsettings", "set", "org.gnome.desktop.interface", key, value],
                capture_output=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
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
    # The configured XDG config dir (lock + icon overlay) vs. the real ~/.config (desktop-wide side effects).
    is_live_gtk3 = gtk3_dir == _xdg_dir("XDG_CONFIG_HOME", ".config") / "gtk-3.0"
    is_live_desktop = gtk3_dir.resolve() == (Path.home() / ".config/gtk-3.0").resolve()
    runtime_dir = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
    lock_ctx = _apply_lock(runtime_dir) if is_live_gtk3 else contextlib.nullcontext()
    with lock_ctx:
        c4 = _write_outputs(gtk4_dir, GTK4_OUTPUTS, state)
        c3 = _write_outputs(gtk3_dir, GTK3_OUTPUTS, state)
        if sync_settings:
            values = desktop_settings(state)
            c4 = sync_gtk_settings_ini(gtk4_dir, values) or c4
            c3 = sync_gtk_settings_ini(gtk3_dir, values) or c3
            if is_live_desktop:
                sync_gsettings(values)
        c_ico = sync_symbolic_folder_icons(state, _xdg_dir("XDG_DATA_HOME", ".local/share"), uninstall=False) if is_live_gtk3 else False
        if (c3 or c_ico) and is_live_desktop:
            restart_portal_gtk_if_active()
        if is_live_gtk3 and sync_startcenter(state) == "updated" and not quiet:
            print("Updated the LibreOffice Start Center colors.", flush=True)
        if not quiet and (always_log or c4 or c3):
            tk = state["tokens"]
            print(
                f"Applied Omarchy GTK3/GTK4 theme ({source}): {state['theme']} "
                f"({tk['mode']}, radius={tk['radius']}px, font={tk['font']['resolvedFamily']})",
                flush=True,
            )
