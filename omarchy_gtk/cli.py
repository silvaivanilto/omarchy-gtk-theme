"""CLI entrypoint, Omarchy hook installation and systemd user watcher setup."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from omarchy_gtk.css import generate_gtk3_css, generate_gtk4_css
from omarchy_gtk.desktop import (
    _apply_lock,
    _systemctl_user,
    apply_state,
    load_prefs,
    remove_prefs,
    restore_gsettings,
    save_prefs,
    sync_gtk_settings_ini,
    update_import_block,
    write_if_changed,
)
from omarchy_gtk.icons import sync_symbolic_folder_icons
from omarchy_gtk.tokens import _env_opt, _xdg_dir, resolve_state
from omarchy_gtk.watch import watch_loop

ROOT_DIR = Path(__file__).resolve().parent.parent
BIN_DIR = ROOT_DIR / "bin"
APP_ID = "com.omarchy.ComponentsShowcase"


def sync_omarchy_hooks(config_home: Path, uninstall: bool) -> list[Path]:
    hook_src = BIN_DIR / "omarchy-gtk-hook"
    targets = [
        config_home / "omarchy/hooks/theme-set.d/omarchy-gtk-hook",
        config_home / "omarchy/hooks/font-set.d/omarchy-gtk-hook",
    ]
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


def sync_launcher(config_home: Path, data_home: Path, uninstall: bool) -> None:
    """Install (or remove) the showcase's app launcher entry and its icon for the Omarchy icon sets.

    `~/.config/omarchy/icons/<set>/` is Omarchy's overlay for user icons: it draws the templates in the
    theme's colors on every theme or set change. `original` draws nothing itself, so it gets papercraft's.
    """
    src = ROOT_DIR / "resources/launcher"
    entry = data_home / f"applications/{APP_ID}.desktop"
    icons = {name: config_home / f"omarchy/icons/{name}/{APP_ID}.svg.tpl" for name in ("papercraft", "arcade", "original")}
    if uninstall:
        installed = entry.is_file()
        for path in (entry, *icons.values()):
            path.unlink(missing_ok=True)
        # An empty folder would still be listed as a set of the user's own.
        for folder in (*(path.parent for path in icons.values()), config_home / "omarchy/icons"):
            with contextlib.suppress(OSError):
                folder.rmdir()
        if not installed:
            return
    else:
        main_js = str(ROOT_DIR / "src/main.js").replace("%", "%%")
        for ch in ("\\", '"', "`", "$"):
            main_js = main_js.replace(ch, f"\\{ch}")
        # Backslashes are unescaped twice: once as a string value, once as a quoted argument.
        command = f'gjs -m "{main_js}"'.replace("\\", "\\\\")
        write_if_changed(entry, (src / f"{APP_ID}.desktop").read_text(encoding="utf-8").replace("@EXEC@", command))
        for name, dst in icons.items():
            template = src / ("papercraft" if name == "original" else name) / f"{APP_ID}.svg.tpl"
            write_if_changed(dst, template.read_text(encoding="utf-8"))
    is_live = config_home.resolve() == (Path.home() / ".config").resolve()
    draw = shutil.which("omarchy-theme-set-icons") if is_live else None
    if draw:
        try:
            subprocess.run([draw], check=False, timeout=30, stdout=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"omarchy-gtk-apply: could not draw the launcher icon: {e}", file=sys.stderr)


def sync_watch_service(config_home: Path, enable: bool, quiet: bool) -> None:
    unit_dir = config_home / "systemd/user"
    unit_name = "omarchy-gtk-watch.service"
    unit_path = unit_dir / unit_name
    is_live_config = config_home.resolve() == (Path.home() / ".config").resolve()
    has_systemctl = is_live_config and bool(shutil.which("systemctl"))

    if not enable:
        if has_systemctl:
            _systemctl_user("disable", "--now", unit_name)
        if unit_path.is_file() or unit_path.is_symlink():
            unit_path.unlink()
            if has_systemctl:
                _systemctl_user("daemon-reload")
        return

    # Quoted for paths with spaces; `%` starts a systemd specifier.
    apply_bin = str(BIN_DIR / "omarchy-gtk-apply")
    for ch, escaped in (("\\", "\\\\"), ('"', '\\"'), ("%", "%%")):
        apply_bin = apply_bin.replace(ch, escaped)
    unit_dir.mkdir(parents=True, exist_ok=True)
    unit_content = (
        "[Unit]\n"
        "Description=Omarchy GTK3/GTK4 live theme & rounding watcher\n"
        "After=graphical-session.target\n\n"
        "[Service]\n"
        f'ExecStart="{apply_bin}" --watch --quiet\n'
        "Restart=on-failure\n"
        "RestartSec=2\n\n"
        "[Install]\n"
        "WantedBy=graphical-session.target\n"
    )
    write_if_changed(unit_path, unit_content)
    if has_systemctl:
        _systemctl_user("daemon-reload")
        _systemctl_user("enable", "--now", unit_name)
    if not quiet:
        print(f"Enabled systemd user watcher: {unit_path}")


def sync_baseline_style_css(quiet: bool) -> int:
    """Regenerate src/style.css from the bundled Tokyo Night fixture (radius 0, monospace)."""
    tokyo = ROOT_DIR / "tests/fixtures/themes/tokyo-night"
    if not tokyo.is_dir():
        print(f"omarchy-gtk-apply: fixture not found: {tokyo}", file=sys.stderr)
        return 1
    saved = {k: os.environ.get(k) for k in ("OMARCHY_GTK_THEME_DIR", "OMARCHY_GTK_ROUNDING", "OMARCHY_GTK_FONT_FAMILY")}
    try:
        os.environ["OMARCHY_GTK_THEME_DIR"] = str(tokyo)
        os.environ["OMARCHY_GTK_ROUNDING"] = "0"
        os.environ["OMARCHY_GTK_FONT_FAMILY"] = "monospace"
        css = generate_gtk4_css(resolve_state())
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    target = ROOT_DIR / "src/style.css"
    changed = write_if_changed(target, css)
    if not quiet:
        print(f"{'Updated' if changed else 'Already up to date'}: {target}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="omarchy-gtk-apply",
        description="Generates ~/.config/gtk-4.0/omarchy.css and ~/.config/gtk-3.0/omarchy.css from the Omarchy design tokens.",
    )
    parser.add_argument("-q", "--quiet", action="store_true", help="Suppress status output")
    parser.add_argument("-w", "--watch", action="store_true", help="Watch the Omarchy theme and reapply automatically")
    parser.add_argument("--install-hooks", action="store_true", help="Symlink Omarchy theme-set/font-set hooks and apply CSS")
    parser.add_argument("--install-launcher", action="store_true", help="Add the showcase to the app launcher, with an icon that follows the Omarchy icon set and theme")
    parser.add_argument("--enable-watch", action="store_true", help="Install & enable systemd user omarchy-gtk-watch.service")
    parser.add_argument("--disable-watch", action="store_true", help="Disable & remove systemd user omarchy-gtk-watch.service")
    parser.add_argument("--theme-dir", help="Read theme from a specific directory instead of the active theme")
    parser.add_argument("--rounding", type=int, help="Override corner radius in px (OMARCHY_GTK_ROUNDING)")
    parser.add_argument("--print-gtk4", action="store_true", help="Print generated GTK 4 CSS to stdout and exit")
    parser.add_argument("--print-gtk3", action="store_true", help="Print generated GTK 3 CSS to stdout and exit")
    parser.add_argument("--dump-tokens", action="store_true", help="Print resolved design tokens as JSON and exit")
    parser.add_argument("--sync-baseline", action="store_true", help="Regenerate standalone src/style.css from the Tokyo Night fixture and exit")
    parser.add_argument("--no-settings", action="store_true", help="Do not sync font, icon theme and color scheme to GTK settings.ini and GNOME settings (remembered with --install-hooks/--enable-watch)")
    parser.add_argument("--uninstall", action="store_true", help="Remove Omarchy GTK3/GTK4 CSS overrides, hooks, and watcher service")
    args = parser.parse_args()

    if args.sync_baseline:
        return sync_baseline_style_css(args.quiet)

    if args.no_settings:
        os.environ["OMARCHY_GTK_SYNC_SETTINGS"] = "0"
    if args.theme_dir:
        os.environ["OMARCHY_GTK_THEME_DIR"] = args.theme_dir
    if args.rounding is not None:
        os.environ["OMARCHY_GTK_ROUNDING"] = str(args.rounding)

    config_home = _xdg_dir("XDG_CONFIG_HOME", ".config")
    gtk4_dir = config_home / "gtk-4.0"
    gtk3_dir = config_home / "gtk-3.0"

    if args.uninstall:
        sync_watch_service(config_home, enable=False, quiet=args.quiet)
        sync_omarchy_hooks(config_home, uninstall=True)
        sync_launcher(config_home, _xdg_dir("XDG_DATA_HOME", ".local/share"), uninstall=True)
        runtime_dir = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
        with _apply_lock(runtime_dir):
            prefs = load_prefs(config_home)
            previous = prefs.get("previous") or {}
            previous_ini = previous.get("ini") or {}
            update_import_block(gtk4_dir / "gtk.css", "", uninstall=True)
            update_import_block(gtk3_dir / "gtk.css", "", uninstall=True)
            (gtk4_dir / "omarchy.css").unlink(missing_ok=True)
            (gtk3_dir / "omarchy.css").unlink(missing_ok=True)
            (gtk3_dir / "omarchy-libreoffice.css").unlink(missing_ok=True)
            (gtk3_dir / "omarchy-xdg-portal.css").unlink(missing_ok=True)
            if not prefs.get("settingsUntouched"):
                for cfg_dir in (gtk4_dir, gtk3_dir):
                    sync_gtk_settings_ini(cfg_dir, None, restore=previous_ini.get(cfg_dir.name))
            if config_home.resolve() == (Path.home() / ".config").resolve():
                restore_gsettings(previous.get("gsettings") or {})
            remove_prefs(config_home)
            sync_symbolic_folder_icons({}, _xdg_dir("XDG_DATA_HOME", ".local/share"), uninstall=True)
        if not args.quiet:
            print("Removed Omarchy GTK3/GTK4 CSS overrides.")
        return 0

    if args.install_launcher:
        sync_launcher(config_home, _xdg_dir("XDG_DATA_HOME", ".local/share"), uninstall=False)
        if not args.quiet:
            print("Added GTK Showcase to the app launcher.")
        if not (args.install_hooks or args.enable_watch or args.disable_watch):
            return 0

    if args.disable_watch:
        sync_watch_service(config_home, enable=False, quiet=args.quiet)
        if not args.quiet:
            print("Disabled systemd user watcher.")
        return 0

    pinned = _env_opt("THEME_DIR")
    if pinned and not (Path(pinned) / "colors.toml").is_file():
        print(f"omarchy-gtk-apply: no colors.toml in theme directory: {pinned}", file=sys.stderr)
        return 2

    if args.install_hooks or args.enable_watch:
        # The hook and the service run without flags: remember the choice made at install time.
        prefs = load_prefs(config_home)
        prefs["syncSettings"] = not args.no_settings
        save_prefs(config_home, prefs)

    if args.install_hooks:
        sync_omarchy_hooks(config_home, uninstall=False)
        if (
            config_home.resolve() == (Path.home() / ".config").resolve()
            and _systemctl_user("is-active", "--quiet", "omarchy-gtk-watch.service") == 0
        ):
            _systemctl_user("restart", "omarchy-gtk-watch.service")

    if args.enable_watch:
        sync_watch_service(config_home, enable=True, quiet=args.quiet)
        if args.install_hooks and not args.quiet:
            print("Note: hooks and watcher both apply the theme; either one is enough.", file=sys.stderr)

    if args.watch:
        return watch_loop(gtk4_dir, gtk3_dir, args.quiet)

    state = resolve_state()
    source = "live"

    if args.dump_tokens:
        sys.stdout.write(json.dumps(state["tokens"], indent=2) + "\n")
        return 0
    if args.print_gtk4:
        sys.stdout.write(generate_gtk4_css(state))
        return 0
    if args.print_gtk3:
        sys.stdout.write(generate_gtk3_css(state))
        return 0

    apply_state(state, gtk4_dir, gtk3_dir, source, args.quiet, always_log=True)
    return 0
