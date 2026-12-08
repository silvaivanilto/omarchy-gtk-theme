"""CLI entrypoint, Omarchy hook installation and systemd user watcher setup."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import sys
from pathlib import Path

from omarchy_gtk.css import generate_gtk3_css, generate_gtk4_css
from omarchy_gtk.desktop import (
    _systemctl_user,
    apply_state,
    restore_gsettings,
    sync_gtk_settings_ini,
    update_import_block,
    write_if_changed,
)
from omarchy_gtk.icons import sync_symbolic_folder_icons
from omarchy_gtk.tokens import _xdg_dir, resolve_state
from omarchy_gtk.watch import watch_loop

ROOT_DIR = Path(__file__).resolve().parent.parent
BIN_DIR = ROOT_DIR / "bin"


def hook_script(apply_bin: Path) -> str:
    """The hook Omarchy runs on theme-set / font-set.

    A standalone script rather than a symlink into the checkout: if the checkout is moved or deleted,
    a symlink would dangle and the GTK theme would silently stop following Omarchy; this says so instead.
    """
    return (
        "#!/bin/bash\n"
        "# Installed by omarchy-gtk-apply --install-hooks; remove with omarchy-gtk-apply --uninstall.\n"
        f"APPLY={shlex.quote(str(apply_bin))}\n"
        'if [[ ! -x $APPLY ]]; then\n'
        '  msg="omarchy-gtk-theme is gone from $APPLY, so GTK apps no longer follow the Omarchy theme. '
        'Run bin/omarchy-gtk-apply --install-hooks from its new location, or delete ${BASH_SOURCE[0]}."\n'
        '  echo "$msg" >&2\n'
        '  command -v notify-send >/dev/null && notify-send -u critical "Omarchy GTK theme" "$msg"\n'
        "  exit 0\n"
        "fi\n"
        'exec "$APPLY" --quiet\n'
    )


def sync_omarchy_hooks(config_home: Path, uninstall: bool) -> list[Path]:
    apply_bin = BIN_DIR / "omarchy-gtk-apply"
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
        if not apply_bin.is_file():
            continue
        # Older releases installed a symlink into the checkout; never write through it into bin/.
        if dst.is_symlink():
            dst.unlink()
        if write_if_changed(dst, hook_script(apply_bin)):
            changed.append(dst)
        dst.chmod(0o755)
    return changed


def _systemd_quote(arg: str) -> str:
    """Quote one ExecStart argument so paths with spaces, quotes, `%` or `$` survive systemd's parser."""
    escaped = arg.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$")
    return f'"{escaped}"'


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

    apply_bin = str(BIN_DIR / "omarchy-gtk-apply")
    unit_dir.mkdir(parents=True, exist_ok=True)
    unit_content = (
        "[Unit]\n"
        "Description=Omarchy GTK3/GTK4 live theme & rounding watcher\n"
        "After=graphical-session.target\n\n"
        "[Service]\n"
        f"ExecStart={_systemd_quote(apply_bin)} --watch --quiet\n"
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
        update_import_block(gtk4_dir / "gtk.css", "", uninstall=True)
        update_import_block(gtk3_dir / "gtk.css", "", uninstall=True)
        (gtk4_dir / "omarchy.css").unlink(missing_ok=True)
        (gtk3_dir / "omarchy.css").unlink(missing_ok=True)
        (gtk3_dir / "omarchy-libreoffice.css").unlink(missing_ok=True)
        (gtk3_dir / "omarchy-xdg-portal.css").unlink(missing_ok=True)
        sync_gtk_settings_ini(gtk4_dir, None)
        sync_gtk_settings_ini(gtk3_dir, None)
        if config_home.resolve() == (Path.home() / ".config").resolve():
            restore_gsettings()
        sync_omarchy_hooks(config_home, uninstall=True)
        sync_symbolic_folder_icons({}, _xdg_dir("XDG_DATA_HOME", ".local/share"), uninstall=True)
        sync_watch_service(config_home, enable=False, quiet=args.quiet)
        if not args.quiet:
            print("Removed Omarchy GTK3/GTK4 CSS overrides.")
        return 0

    if args.disable_watch:
        sync_watch_service(config_home, enable=False, quiet=args.quiet)
        if not args.quiet:
            print("Disabled systemd user watcher.")
        return 0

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
