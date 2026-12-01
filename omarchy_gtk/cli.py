"""CLI entrypoint, Omarchy hook installation and systemd user watcher setup."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path

from omarchy_gtk.css import generate_gtk3_css, generate_gtk4_css
from omarchy_gtk.desktop import (
    MARK_BEGIN,
    _systemctl_user,
    apply_state,
    remove_outputs,
    sync_gtk_settings_ini,
)
from omarchy_gtk.fsutil import write_if_changed
from omarchy_gtk.icons import ICON_STAMP_NAME, sync_symbolic_folder_icons
from omarchy_gtk.libreoffice import status_line as libreoffice_status_line
from omarchy_gtk.libreoffice import sync_startcenter
from omarchy_gtk.tokens import _xdg_dir, resolve_state
from omarchy_gtk.watch import watch_loop

ROOT_DIR = Path(__file__).resolve().parent.parent
BIN_DIR = ROOT_DIR / "bin"
WATCH_UNIT = "omarchy-gtk-watch.service"


def _hook_paths(config_home: Path) -> list[Path]:
    return [config_home / f"omarchy/hooks/{event}.d/omarchy-gtk-hook" for event in ("theme-set", "font-set")]


def _is_live_config(config_home: Path) -> bool:
    return config_home.resolve() == (Path.home() / ".config").resolve()


def sync_omarchy_hooks(config_home: Path, uninstall: bool) -> list[Path]:
    hook_src = BIN_DIR / "omarchy-gtk-hook"
    targets = _hook_paths(config_home)
    changed: list[Path] = []
    for dst in targets:
        if uninstall:
            if dst.is_symlink() or dst.is_file():
                dst.unlink()
                changed.append(dst)
            continue
        if not hook_src.is_file():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.is_symlink() and dst.resolve() == hook_src.resolve():
            continue
        if dst.exists() or dst.is_symlink():
            dst.unlink()
        dst.symlink_to(hook_src)
        changed.append(dst)
    return changed


def sync_watch_service(config_home: Path, enable: bool, quiet: bool) -> None:
    unit_name = WATCH_UNIT
    unit_path = config_home / "systemd/user" / unit_name
    has_systemctl = _is_live_config(config_home) and bool(shutil.which("systemctl"))

    if not enable:
        if has_systemctl:
            _systemctl_user("disable", "--now", unit_name)
        if unit_path.is_file() or unit_path.is_symlink():
            unit_path.unlink()
            if has_systemctl:
                _systemctl_user("daemon-reload")
        return

    # systemd expands `%` specifiers in ExecStart= and Condition*=, so a literal `%` in the path is doubled.
    apply_bin = str(BIN_DIR / "omarchy-gtk-apply").replace("%", "%%")
    quoted_bin = '"' + apply_bin.replace("\\", "\\\\").replace('"', '\\"') + '"'
    unit_content = (
        "[Unit]\n"
        "Description=Omarchy GTK3/GTK4 live theme & rounding watcher\n"
        "PartOf=graphical-session.target\n"
        "After=graphical-session.target\n"
        # Skip cleanly (instead of crash-looping) if the repository was moved or deleted.
        f"ConditionPathExists={apply_bin}\n\n"
        "[Service]\n"
        f"ExecStart={quoted_bin} --watch --quiet\n"
        "Restart=on-failure\n"
        "RestartSec=2\n\n"
        "[Install]\n"
        "WantedBy=graphical-session.target\n"
    )
    write_if_changed(unit_path, unit_content)
    if has_systemctl:
        _systemctl_user("daemon-reload")
        _systemctl_user("enable", unit_name)
        # restart (not start) so a watcher already running picks up updated code.
        _systemctl_user("restart", unit_name)
    if not quiet:
        print(f"Enabled systemd user watcher: {unit_path}")


@contextlib.contextmanager
def _temp_env(**values: str) -> Iterator[None]:
    """Set environment variables for the duration of the block, then restore them."""
    saved = {k: os.environ.get(k) for k in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def sync_baseline_style_css(quiet: bool) -> int:
    """Regenerate src/style.css from the bundled Tokyo Night fixture (radius 0, monospace)."""
    tokyo = ROOT_DIR / "tests/fixtures/themes/tokyo-night"
    if not tokyo.is_dir():
        print(f"omarchy-gtk-apply: fixture not found: {tokyo}", file=sys.stderr)
        return 1
    with _temp_env(OMARCHY_GTK_THEME_DIR=str(tokyo), OMARCHY_GTK_ROUNDING="0", OMARCHY_GTK_FONT_FAMILY="monospace"):
        css = generate_gtk4_css(resolve_state())
    target = ROOT_DIR / "src/style.css"
    changed = write_if_changed(target, css)
    if not quiet:
        print(f"{'Updated' if changed else 'Already up to date'}: {target}")
    return 0


def print_status(config_home: Path) -> int:
    """Report what is installed and which theme the generated CSS was built from."""
    data_home = _xdg_dir("XDG_DATA_HOME", ".local/share")

    def first_line(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8").split("\n", 1)[0].strip("/* ").strip()
        except OSError:
            return "missing"

    def imported(gtk_css: Path) -> str:
        try:
            return "yes" if MARK_BEGIN in gtk_css.read_text(encoding="utf-8") else "no"
        except OSError:
            return "no"

    try:
        stamp = json.loads((data_home / "icons" / ICON_STAMP_NAME).read_text(encoding="utf-8"))
        icons_line = f"{stamp.get('key', {}).get('iconTheme', '?')} ({len(stamp.get('files', []))} overlay files)"
    except (OSError, ValueError):
        icons_line = "not synced"
    hooks = [p for p in _hook_paths(config_home) if p.is_symlink() or p.is_file()]
    watch_unit = config_home / "systemd/user" / WATCH_UNIT
    if _is_live_config(config_home) and watch_unit.is_file():
        watcher = "active" if _systemctl_user("is-active", "--quiet", WATCH_UNIT) == 0 else "installed, inactive"
    else:
        watcher = "installed" if watch_unit.is_file() else "not installed"
    rows = [
        ("GTK 4 CSS", first_line(config_home / "gtk-4.0/omarchy.css")),
        ("GTK 3 CSS", first_line(config_home / "gtk-3.0/omarchy.css")),
        ("Imported", f"gtk-4.0 {imported(config_home / 'gtk-4.0/gtk.css')}, gtk-3.0 {imported(config_home / 'gtk-3.0/gtk.css')}"),
        ("Icons", icons_line),
        ("Hooks", ", ".join(p.parent.name for p in hooks) if hooks else "not installed"),
        ("Watcher", watcher),
        ("LO colors", libreoffice_status_line()),
    ]
    for label, value in rows:
        print(f"{label + ':':<11}{value}")
    if hooks and watcher == "active":
        print("Note: hooks and watcher both apply the theme; keep one (--install-hooks or --enable-watch).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="omarchy-gtk-apply",
        description="Generates ~/.config/gtk-4.0/omarchy.css and ~/.config/gtk-3.0/omarchy.css from the Omarchy design tokens.",
    )
    parser.add_argument("-q", "--quiet", action="store_true", help="Suppress status output")
    parser.add_argument("-w", "--watch", action="store_true", help="Watch the Omarchy theme and reapply automatically")
    parser.add_argument("--install-hooks", action="store_true", help="Symlink Omarchy theme-set/font-set hooks and apply CSS")
    parser.add_argument("--enable-watch", action="store_true", help="Install & enable systemd user omarchy-gtk-watch.service")
    parser.add_argument("--disable-watch", action="store_true", help="Disable & remove systemd user omarchy-gtk-watch.service")
    parser.add_argument("--theme-dir", help="Read theme from a specific directory instead of the active theme")
    parser.add_argument("--rounding", type=int, help="Override corner radius in px (OMARCHY_GTK_ROUNDING)")
    parser.add_argument("--print-gtk4", action="store_true", help="Print generated GTK 4 CSS to stdout and exit")
    parser.add_argument("--print-gtk3", action="store_true", help="Print generated GTK 3 CSS to stdout and exit")
    parser.add_argument("--dump-tokens", action="store_true", help="Print resolved design tokens as JSON and exit")
    parser.add_argument("--sync-baseline", action="store_true", help="Regenerate standalone src/style.css from the Tokyo Night fixture and exit")
    parser.add_argument("--no-settings", action="store_true", help="Do not sync font, icon theme and color scheme to GTK settings.ini and GNOME settings")
    parser.add_argument("--uninstall", action="store_true", help="Remove Omarchy GTK3/GTK4 CSS overrides, hooks, and watcher service")
    parser.add_argument("--status", action="store_true", help="Show what is installed and exit")
    args = parser.parse_args()

    if args.sync_baseline:
        return sync_baseline_style_css(args.quiet)
    if args.install_hooks and args.enable_watch:
        parser.error("--install-hooks and --enable-watch do the same job; choose one")

    if args.no_settings:
        os.environ["OMARCHY_GTK_SYNC_SETTINGS"] = "0"
    if args.theme_dir:
        os.environ["OMARCHY_GTK_THEME_DIR"] = args.theme_dir
    if args.rounding is not None:
        os.environ["OMARCHY_GTK_ROUNDING"] = str(args.rounding)

    config_home = _xdg_dir("XDG_CONFIG_HOME", ".config")
    gtk4_dir = config_home / "gtk-4.0"
    gtk3_dir = config_home / "gtk-3.0"

    if args.status:
        return print_status(config_home)

    if args.uninstall:
        remove_outputs(gtk4_dir, gtk3_dir)
        sync_gtk_settings_ini(gtk4_dir, None)
        sync_gtk_settings_ini(gtk3_dir, None)
        sync_omarchy_hooks(config_home, uninstall=True)
        sync_symbolic_folder_icons({}, _xdg_dir("XDG_DATA_HOME", ".local/share"), uninstall=True)
        if sync_startcenter(None, uninstall=True) == "deferred" and not args.quiet:
            print("LibreOffice is running: close it and run --uninstall again to restore its Start Center colors.")
        sync_watch_service(config_home, enable=False, quiet=args.quiet)
        if not args.quiet:
            print("Removed Omarchy GTK3/GTK4 CSS overrides.")
        return 0

    if args.disable_watch:
        sync_watch_service(config_home, enable=False, quiet=args.quiet)
        if not args.quiet:
            print("Disabled systemd user watcher.")
        return 0

    # Hooks and the watcher both re-apply on theme changes; installing one removes the other.
    if args.install_hooks:
        if (config_home / "systemd/user" / WATCH_UNIT).is_file():
            sync_watch_service(config_home, enable=False, quiet=True)
            if not args.quiet:
                print("Disabled the systemd user watcher in favor of the Omarchy hooks.")
        sync_omarchy_hooks(config_home, uninstall=False)

    if args.enable_watch:
        if sync_omarchy_hooks(config_home, uninstall=True) and not args.quiet:
            print("Removed the Omarchy hooks in favor of the systemd user watcher.")
        sync_watch_service(config_home, enable=True, quiet=args.quiet)

    if args.watch:
        return watch_loop(gtk4_dir, gtk3_dir, args.quiet)

    state = resolve_state()
    if args.dump_tokens:
        sys.stdout.write(json.dumps(state["tokens"], indent=2) + "\n")
        return 0
    if args.print_gtk4:
        sys.stdout.write(generate_gtk4_css(state))
        return 0
    if args.print_gtk3:
        sys.stdout.write(generate_gtk3_css(state))
        return 0

    apply_state(state, gtk4_dir, gtk3_dir, "live", args.quiet, always_log=True)
    return 0
