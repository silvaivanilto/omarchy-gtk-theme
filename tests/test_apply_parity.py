#!/usr/bin/env python3
"""Unit and token-parity tests for omarchy_gtk and bin/omarchy-gtk-apply."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from omarchy_gtk import css as css_mod  # noqa: E402
from omarchy_gtk import desktop as desktop_mod  # noqa: E402
from omarchy_gtk import icons as icons_mod  # noqa: E402
from omarchy_gtk import tokens as tokens_mod  # noqa: E402
from omarchy_gtk import watch as watch_mod  # noqa: E402

APPLY_PATH = ROOT / "bin" / "omarchy-gtk-apply"
FIXTURES_DIR = ROOT / "tests" / "fixtures" / "themes"
EXPECTED_DIR = ROOT / "tests" / "fixtures" / "expected"

GTK3_MARKERS = (
    "@define-color theme_unfocused_fg_color",
    "spinbutton > entry:focus",
    "levelbar",
    "calendar:selected",
    "switch:disabled",
    "check:disabled",
    "headerbar button.titlebutton",
    "flowbox > flowboxchild",
    "progressbar.vertical",
    "scale.vertical",
    "scrollbar.overlay-indicator",
    "placessidebar.frame",
    "messagedialog.csd .dialog-action-area",
    "popover modelbutton check:last-child",
    "list.boxed-list textview.view",
    "entry + button.combo",
)


# Parse CSS on stdin with the given GTK version in a subprocess (GTK 3 and 4 cannot share a process).
PARSE_CHECK = """
import sys
try:
    import gi
    gi.require_version("Gtk", sys.argv[1])
    from gi.repository import Gtk
except Exception:
    sys.exit(77)
errors = []
p = Gtk.CssProvider()
p.connect("parsing-error", lambda _p, sec, err: errors.append(err.message))
data = sys.stdin.read()
if sys.argv[1] == "3.0":
    p.load_from_data(data.encode())
else:
    p.load_from_string(data)
print(errors)
sys.exit(1 if errors else 0)
"""


def theme_env(theme_dir: Path, rounding: int, reduce_motion: bool = False) -> mock._patch_dict:
    """Pin the token sources to a fixture theme for the duration of a `with` block."""
    env = {"OMARCHY_GTK_THEME_DIR": str(theme_dir), "OMARCHY_GTK_ROUNDING": str(rounding)}
    if reduce_motion:
        env["OMARCHY_GTK_REDUCE_MOTION"] = "1"
    return mock.patch.dict(os.environ, env)


def fixture_themes() -> list[Path]:
    return sorted(d for d in FIXTURES_DIR.iterdir() if d.is_dir()) if FIXTURES_DIR.is_dir() else []


class ApplyTests(unittest.TestCase):
    def test_parse_color_token_all_forms(self) -> None:
        self.assertEqual(tokens_mod._parse_color_token("#abc"), (0xAA, 0xBB, 0xCC, 1.0))
        self.assertEqual(tokens_mod._parse_color_token("#7aa2f7"), (0x7A, 0xA2, 0xF7, 1.0))
        c = tokens_mod._parse_color_token("#7aa2f780")
        self.assertIsNotNone(c)
        self.assertAlmostEqual(c[3], 0x80 / 255.0, places=4)
        c2 = tokens_mod._parse_color_token("0x80ff0000")
        self.assertIsNotNone(c2)
        self.assertEqual(c2[:3], (255, 0, 0))
        self.assertAlmostEqual(c2[3], 0x80 / 255.0, places=4)
        self.assertEqual(tokens_mod._parse_color_token("rgb(33ccff)"), (0x33, 0xCC, 0xFF, 1.0))
        c3 = tokens_mod._parse_color_token("rgba(33ccffee)")
        self.assertIsNotNone(c3)
        self.assertEqual(c3[:3], (0x33, 0xCC, 0xFF))
        self.assertAlmostEqual(c3[3], 0xEE / 255.0, places=4)
        self.assertEqual(tokens_mod._parse_color_token("rgb(1, 2, 3)"), (1, 2, 3, 1.0))
        self.assertEqual(tokens_mod._parse_color_token("rgba(1, 2, 3, 0.5)"), (1, 2, 3, 0.5))
        self.assertIsNone(tokens_mod._parse_color_token("rgba(1, 2, 3, .)"))
        self.assertIsNone(tokens_mod._parse_color_token("rgba(1, 2, 3)"))
        self.assertIsNone(tokens_mod._parse_color_token("rgb(33ccffee)"))
        self.assertIsNone(tokens_mod._parse_color_token("accent"))

    def test_hypr_socket_discovery_without_signature(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": tmp}):
            os.environ.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
            older = Path(tmp) / "hypr" / "inst-old"
            newer = Path(tmp) / "hypr" / "inst-new"
            empty = Path(tmp) / "hypr" / "inst-empty"
            for d in (older, newer, empty):
                d.mkdir(parents=True)
            (older / ".socket.sock").touch()
            (newer / ".socket.sock").touch()
            now = time.time()
            os.utime(older, (now - 100, now - 100))
            os.utime(newer, (now - 10, now - 10))
            os.utime(empty, (now, now))
            self.assertEqual(tokens_mod._hypr_socket_path(".socket.sock"), str(newer / ".socket.sock"))

    def test_shell_toml_extended_literals_and_control_gradients(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp) / "custom"
            tdir.mkdir()
            (tdir / "colors.toml").write_text(
                'foreground = "#c0caf5"\nbackground = "#1a1b26"\naccent = "#7aa2f7"\n'
            )
            (tdir / "shell.toml").write_text(
                '[hyprland]\nactive-border = "rgba(33ccffee) rgba(00ff99ee) 45deg"\n'
                '[controls]\nnormal-color = "0xffaabbcc"\nhover-cursor-color = "rgb(10, 20, 30)"\n'
                'hover-cursor-border = "accent foreground 45deg"\n'
                'normal-border-width-bottom = 2\n'
                '[popups]\nbackground = "rgba(10, 20, 30, 0.5)"\n'
                '[menu]\nselected-text = "hyprland.active-border"\n'
            )
            with theme_env(tdir, 0, reduce_motion=True):
                st = tokens_mod.resolve_state()
            controls = st["tokens"]["controls"]
            self.assertEqual(controls["normal"]["fill"][:7], "#aabbcc")
            self.assertEqual(controls["normal"]["border"]["widths"], [1, 1, 2, 1])
            self.assertEqual(controls["hover"]["fill"][:7], "#0a141e")
            self.assertIsNotNone(controls["hover"]["border"]["gradient"])
            self.assertEqual(controls["hover"]["border"]["gradient"]["angle"], 45.0)
            self.assertEqual(st["tokens"]["surfaces"]["popups"]["background"][:7], "#0a141e")
            self.assertEqual(st["tokens"]["surfaces"]["menu"]["selectedText"], "#33ccffee")

    def test_dump_tokens_cli_and_omarchy_ui_env_fallback(self) -> None:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("OMARCHY_GTK_", "OMARCHY_UI_"))}
        env["OMARCHY_UI_THEME_DIR"] = str(FIXTURES_DIR / "tokyo-night")
        env["OMARCHY_UI_ROUNDING"] = "8"
        env["OMARCHY_UI_REDUCE_MOTION"] = "1"
        res = subprocess.run(
            [sys.executable, str(APPLY_PATH), "--dump-tokens"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
        data = json.loads(res.stdout)
        self.assertEqual(data["mode"], "dark")
        self.assertEqual(data["radius"], 8)
        self.assertTrue(data["reduceMotion"])
        self.assertEqual(data["palette"]["background"], "#1a1b26ff")

    def test_ttf_line_height_ratio_matches_system_monospace(self) -> None:
        fam, fpath = tokens_mod._resolve_font_info("monospace")
        if fpath is None or fpath.suffix.lower() not in (".ttf", ".otf"):
            self.skipTest("System monospace font is not TTF/OTF")
        ratio = tokens_mod._ttf_line_height_ratio(fpath)
        self.assertIsNotNone(ratio)
        assert ratio is not None
        self.assertGreaterEqual(ratio, 0.8)
        self.assertLess(ratio, 3.0)
        tokens_mod._LINE_HEIGHT_CACHE.pop(fam, None)
        tokens_mod._FONT_FILE_CACHE[fam] = fpath
        self.assertAlmostEqual(tokens_mod._font_line_height_ratio(fam), ratio, places=6)

    def test_watch_live_theme_switch(self) -> None:
        try:
            from gi.repository import Gio, GLib  # noqa: F401
        except Exception:
            self.skipTest("PyGObject Gio/GLib not available")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_home = root / "state"
            config_home = root / "config"
            runtime_dir = root / "runtime"
            current = state_home / "omarchy" / "current"
            (config_home / "omarchy").mkdir(parents=True)
            runtime_dir.mkdir(parents=True)
            shutil.copytree(FIXTURES_DIR / "tokyo-night", current / "theme")
            (current / "theme.name").write_text("tokyo-night\n")

            env = {k: v for k, v in os.environ.items() if not k.startswith(("OMARCHY_GTK_", "OMARCHY_UI_"))}
            env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
            env.update(
                {
                    "XDG_STATE_HOME": str(state_home),
                    "XDG_CONFIG_HOME": str(config_home),
                    "XDG_DATA_HOME": str(root / "data"),
                    "XDG_RUNTIME_DIR": str(runtime_dir),
                    "OMARCHY_GTK_ROUNDING": "0",
                    "OMARCHY_GTK_REDUCE_MOTION": "1",
                }
            )
            proc = subprocess.Popen(
                [sys.executable, str(APPLY_PATH), "--watch", "--quiet", "--no-settings"],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                css4 = config_home / "gtk-4.0" / "omarchy.css"
                css3 = config_home / "gtk-3.0" / "omarchy.css"
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline and not (css4.is_file() and "tokyo-night" in css4.read_text()):
                    time.sleep(0.05)
                self.assertTrue(css4.is_file() and "tokyo-night" in css4.read_text(), "initial watch apply failed")

                # Simulate `omarchy theme set`: copy to next-theme, replace theme dir, rewrite theme.name.
                next_dir = current / "next-theme"
                shutil.copytree(FIXTURES_DIR / "catppuccin-latte", next_dir)
                shutil.rmtree(current / "theme")
                next_dir.rename(current / "theme")
                (current / "theme.name").write_text("catppuccin-latte\n")

                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    if "catppuccin-latte" in css4.read_text() and "catppuccin-latte" in css3.read_text():
                        break
                    time.sleep(0.05)
                self.assertIn("catppuccin-latte (light", css4.read_text())
                self.assertIn("rgba(239, 241, 245, 1.0000)", css4.read_text())
                self.assertIn("catppuccin-latte (light", css3.read_text())
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2)
                if proc.stderr:
                    proc.stderr.close()

    def test_apply_and_uninstall_in_temp_config(self) -> None:
        theme_dir = FIXTURES_DIR / "tokyo-night"
        with tempfile.TemporaryDirectory() as tmp, theme_env(theme_dir, 8):
            st = tokens_mod.resolve_state()
            gtk4_dir = Path(tmp) / "gtk-4.0"
            gtk3_dir = Path(tmp) / "gtk-3.0"
            desktop_mod.apply_state(st, gtk4_dir, gtk3_dir, "test", quiet=True)
            css4 = (gtk4_dir / "omarchy.css").read_text()
            css3 = (gtk3_dir / "omarchy.css").read_text()
            self.assertIn("--om-accent-fg:", css4)
            self.assertIn("--om-chevron:", css4)
            self.assertIn("--disabled-opacity: 100%;", css4)
            self.assertNotIn("--om-fg-darker-14:", css4)
            self.assertNotIn("--om-fg-rule:", css4)
            self.assertNotIn("--om-fg-38:", css4)
            self.assertIn("border-radius: 8px;", css4)
            self.assertIn("border-radius: 8px;", css3)
            self.assertIn('@import url("omarchy.css");', (gtk4_dir / "gtk.css").read_text())
            desktop_mod.update_import_block(gtk4_dir / "gtk.css", "", uninstall=True)
            self.assertFalse((gtk4_dir / "gtk.css").exists())

    def test_syncs_font_icons_and_color_scheme_to_settings_ini(self) -> None:
        theme_dir = FIXTURES_DIR / "tokyo-night"
        with tempfile.TemporaryDirectory() as tmp, theme_env(theme_dir, 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Papirus", "OMARCHY_GTK_FONT_FAMILY": "Test Mono"}
        ):
            gtk4_dir = Path(tmp) / "gtk-4.0"
            gtk4_dir.mkdir()
            (gtk4_dir / "settings.ini").write_text("[Settings]\ngtk-decoration-layout=:\n")
            desktop_mod.apply_state(tokens_mod.resolve_state(), gtk4_dir, Path(tmp) / "gtk-3.0", "test", quiet=True)
            ini = (gtk4_dir / "settings.ini").read_text()
            self.assertIn("gtk-font-name=Test Mono 9", ini)
            self.assertIn("gtk-icon-theme-name=Papirus", ini)
            self.assertIn("gtk-application-prefer-dark-theme=1", ini)
            self.assertIn("gtk-decoration-layout=:", ini)
            desktop_mod.sync_gtk_settings_ini(gtk4_dir, None)
            self.assertEqual((gtk4_dir / "settings.ini").read_text().strip(), "[Settings]\ngtk-decoration-layout=:")
            # Duplicate keys in user-edited settings.ini must not crash sync_gtk_settings_ini
            (gtk4_dir / "settings.ini").write_text("[Settings]\ngtk-font-name=Old 10\ngtk-font-name=Other 11\n")
            desktop_mod.sync_gtk_settings_ini(gtk4_dir, {"gtk-font-name": "Test Mono 9", "gtk-icon-theme-name": "Adwaita", "gtk-application-prefer-dark-theme": "1"})
            self.assertIn("gtk-font-name=Test Mono 9", (gtk4_dir / "settings.ini").read_text())

    def test_desktop_settings_uses_only_papirus_variants(self) -> None:
        if not Path("/usr/share/icons/Papirus-Dark/index.theme").is_file():
            self.skipTest("Papirus-Dark not installed")
        base = {"tokens": {"font": {"resolvedFamily": "monospace", "body": 12}}}
        dark = {**base, "tokens": {**base["tokens"], "mode": "dark"}}
        light = {**base, "tokens": {**base["tokens"], "mode": "light"}}
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OMARCHY_GTK_ICON_THEME", None)
            os.environ.pop("OMARCHY_UI_ICON_THEME", None)
            for icon in ("Papirus", "Adwaita", "Yaru-blue-dark", "NonExistent-Icon-Theme", None):
                self.assertEqual(desktop_mod.desktop_settings({**dark, "iconTheme": icon})["gtk-icon-theme-name"], "Papirus-Dark", icon)
                self.assertEqual(desktop_mod.desktop_settings({**light, "iconTheme": icon})["gtk-icon-theme-name"], "Papirus-Light", icon)

    def test_icon_overlay_comes_only_from_papirus(self) -> None:
        if not Path("/usr/share/icons/Papirus-Dark/index.theme").is_file():
            self.skipTest("Papirus-Dark not installed")
        with tempfile.TemporaryDirectory() as tmp, theme_env(FIXTURES_DIR / "nord", 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Papirus-Dark"}
        ):
            data_home = Path(tmp)
            # A legacy Adwaita overlay left by older versions must be removed.
            legacy = data_home / "icons/Adwaita/16x16/places/folder.svg"
            legacy.parent.mkdir(parents=True)
            legacy.write_text("<svg/>")
            st = tokens_mod.resolve_state()
            self.assertTrue(icons_mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            icons_root = data_home / "icons"
            self.assertEqual(sorted(d.name for d in icons_root.iterdir() if d.is_dir()), ["Papirus-Dark"])
            for f in (icons_root / "Papirus-Dark").rglob("*"):
                if f.is_symlink():
                    target = os.readlink(f)
                    if target.startswith("/"):
                        self.assertTrue(target.startswith("/usr/share/icons/Papirus"), f"{f}: {target}")
            for svg in (icons_root / "Papirus-Dark").rglob("*.svg"):
                if not svg.is_symlink():
                    self.assertNotIn("Adwaita", svg.read_text(errors="replace"), svg)
            devices = icons_root / "Papirus-Dark/16x16/devices"
            self.assertEqual((devices / "media-optical-cd.svg").read_text(), (devices / "media-optical.svg").read_text())

    def test_papirus_theme_mode_and_folder_color_sync(self) -> None:
        if not Path("/usr/share/icons/Papirus-Dark/index.theme").is_file():
            self.skipTest("Papirus-Dark not installed")
        nord = FIXTURES_DIR / "nord"
        with tempfile.TemporaryDirectory() as tmp, theme_env(nord, 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Papirus-Dark"}
        ):
            data_home = Path(tmp)
            st = tokens_mod.resolve_state()
            self.assertEqual(icons_mod.nearest_papirus_folder_color(st["tokens"]["palette"]["accent"]), "nordic")
            self.assertTrue(icons_mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            fg_hex = st["tokens"]["palette"]["foreground"][:7]
            folder_16 = data_home / "icons/Papirus-Dark/16x16/places/folder.svg"
            folder_16_2x = data_home / "icons/Papirus-Dark/16x16@2x/places/folder.svg"
            inode_16 = data_home / "icons/Papirus-Dark/16x16/places/inode-directory.svg"
            docs_16 = data_home / "icons/Papirus-Dark/16x16/places/folder-documents.svg"
            folder_svg = data_home / "icons/Papirus-Dark/48x48/places/folder.svg"
            inode_svg = data_home / "icons/Papirus-Dark/48x48/places/inode-directory.svg"
            downloads_svg = data_home / "icons/Papirus-Dark/48x48/places/folder-downloads.svg"
            desktop_svg = data_home / "icons/Papirus-Dark/48x48/places/folder-desktop.svg"
            drive_svg = data_home / "icons/Papirus-Dark/48x48/devices/drive-harddisk.svg"
            drive_2x_svg = data_home / "icons/Papirus-Dark/32x32@2x/devices/drive-harddisk.svg"
            drive_sym_shadow = data_home / "icons/Papirus-Dark/16x16/devices/drive-harddisk-symbolic.svg"
            net_srv_svg = data_home / "icons/Papirus-Dark/32x32@2x/devices/network-server.svg"
            net_wg_svg = data_home / "icons/Papirus-Dark/32x32@2x/places/network-workgroup.svg"
            folder_2x_svg = data_home / "icons/Papirus-Dark/48x48@2x/places/folder.svg"
            usb_svg = data_home / "icons/Papirus-Dark/48x48/devices/drive-removable-media-usb.svg"
            panel_drive_svg = data_home / "icons/Papirus-Dark/16x16/panel/drive-harddisk.svg"
            panel_drive_2x_svg = data_home / "icons/Papirus-Dark/16x16@2x/panel/drive-harddisk.svg"
            self.assertTrue(folder_16.is_file() and not folder_16.is_symlink())
            self.assertTrue(folder_16_2x.is_file() and not folder_16_2x.is_symlink())
            self.assertIn(fg_hex, folder_16.read_text())
            self.assertIn(fg_hex, docs_16.read_text())
            self.assertTrue(inode_16.is_symlink() and os.readlink(inode_16) == "folder.svg")
            self.assertTrue(folder_svg.is_symlink())
            self.assertTrue(os.readlink(folder_svg).endswith("folder-nordic.svg"))
            self.assertTrue(folder_2x_svg.is_symlink())
            self.assertTrue(os.readlink(folder_2x_svg).endswith("folder-nordic.svg"))
            self.assertTrue(inode_svg.is_symlink())
            self.assertTrue(os.readlink(inode_svg).endswith("folder-nordic.svg"))
            self.assertTrue(downloads_svg.is_symlink())
            self.assertTrue(os.readlink(downloads_svg).endswith("folder-nordic-download.svg"))
            self.assertTrue(desktop_svg.is_symlink())
            self.assertTrue(os.readlink(desktop_svg).endswith("user-nordic-desktop.svg"))
            self.assertTrue(drive_svg.is_file())
            self.assertTrue(drive_2x_svg.is_file())
            self.assertFalse(drive_sym_shadow.exists())
            self.assertTrue(net_srv_svg.is_file() and fg_hex in net_srv_svg.read_text())
            self.assertTrue(net_wg_svg.is_file() and fg_hex in net_wg_svg.read_text())
            self.assertTrue(usb_svg.is_file())
            self.assertTrue(panel_drive_svg.is_file())
            self.assertTrue(panel_drive_2x_svg.is_file())
            drive_txt = drive_svg.read_text()
            self.assertIn('viewBox="0 0 16 16"', drive_txt)
            self.assertIn("ColorScheme-Text", drive_txt)
            self.assertIn(fg_hex, drive_txt)
            # Every generated symbolic drive icon (including USB/optical using #2e3434 in Adwaita) must be recolored
            for svg_path in sorted((data_home / "icons/Papirus-Dark/48x48/devices").glob("*.svg")):
                raw = svg_path.read_text()
                self.assertIn(fg_hex, raw, f"{svg_path.name} missing fg_hex")
                for dark_leak in ("#2e3434", "#2e3436", "#444444", "#2d3336", "#474747"):
                    self.assertNotIn(dark_leak, raw.lower(), f"{svg_path.name} leaked {dark_leak}")
            self.assertTrue(icons_mod.sync_symbolic_folder_icons(st, data_home, uninstall=True))
            self.assertFalse((data_home / "icons/Papirus-Dark").exists())

    def test_gtk3_css_parses_and_covers_controls(self) -> None:
        themes = fixture_themes()
        try:
            import gi

            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk
        except Exception:
            Gtk = None

        for theme_dir in themes:
            for rounding in (0, 8):
                ctx = f"{theme_dir.name} r={rounding}"
                with theme_env(theme_dir, rounding):
                    css3 = css_mod.generate_gtk3_css(tokens_mod.resolve_state())
                    lo_css = css_mod.generate_libreoffice_css(tokens_mod.resolve_state())
                    xp_css = css_mod.generate_xdg_portal_css(tokens_mod.resolve_state())
                self.assertIn("toolbutton", lo_css, f"{ctx} libreoffice css empty")
                self.assertNotIn(":focus-within", lo_css)
                for marker in GTK3_MARKERS:
                    self.assertIn(marker, css3, f"{ctx} missing {marker}")
                self.assertNotIn(":focus-within", css3, f"{ctx} uses unsupported :focus-within")
                if Gtk is None:
                    continue

                def assert_parses(label: str, css_text: str) -> None:
                    errors: list[tuple[int, str]] = []
                    provider = Gtk.CssProvider()
                    provider.connect(
                        "parsing-error",
                        lambda _p, sec, err, errors=errors: errors.append((sec.get_start_line(), err.message)),
                    )
                    provider.load_from_data(css_text.encode("utf-8"))
                    self.assertEqual(errors, [], f"{label}: {errors}")

                assert_parses(ctx, css3)
                assert_parses(f"{ctx} libreoffice", lo_css)
                assert_parses(f"{ctx} xdg-portal", xp_css)

    def test_gtk3_state_specificity_invariants(self) -> None:
        tokyo = FIXTURES_DIR / "tokyo-night"
        try:
            import gi

            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk
        except Exception:
            self.skipTest("GTK 3 GI bindings not available")

        with theme_env(tokyo, 8):
            css3 = css_mod.generate_gtk3_css(tokens_mod.resolve_state())
        self.assertIn("border-radius: 8px; font-size: 12px;", css3)
        self.assertIn("-gtk-icon-style: symbolic;", css3)

        provider = Gtk.CssProvider()
        provider.load_from_data(css3.encode("utf-8"))

        def probe(path_items: list[tuple[str, list[str]]], state: int) -> tuple[tuple[int, int, int, int], float]:
            ctx = Gtk.StyleContext()
            wp = Gtk.WidgetPath()
            for name, classes in path_items:
                pos = wp.append_type(Gtk.Widget.__gtype__)
                wp.iter_set_object_name(pos, name)
                for cls in classes:
                    wp.iter_add_class(pos, cls)
            ctx.set_path(wp)
            ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
            ctx.set_state(state)
            b = ctx.get_border(state)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                bg = ctx.get_background_color(state)
            return (b.top, b.right, b.bottom, b.left), round(bg.alpha, 3)

        # Headerbar buttons must respond to hover/focus/checked despite :not() on rest rule
        _, hb_norm_a = probe([("headerbar", []), ("button", [])], Gtk.StateFlags.NORMAL)
        _, hb_hover_a = probe([("headerbar", []), ("button", [])], Gtk.StateFlags.PRELIGHT)
        _, hb_focus_a = probe([("headerbar", []), ("button", [])], Gtk.StateFlags.FOCUSED)
        _, hb_chk_a = probe([("headerbar", []), ("button", [])], Gtk.StateFlags.CHECKED)
        self.assertEqual(hb_norm_a, 0.0)
        self.assertGreater(hb_hover_a, 0.0)
        self.assertEqual(hb_focus_a, hb_hover_a)
        self.assertGreater(hb_chk_a, hb_hover_a)

        # Checked toggle button must not dim below selected_fill when focused or hovered
        _, chk_a = probe([("button", ["text-button"])], Gtk.StateFlags.CHECKED)
        _, chk_foc_a = probe([("button", ["text-button"])], Gtk.StateFlags.CHECKED | Gtk.StateFlags.FOCUSED)
        _, chk_hov_a = probe([("button", ["text-button"])], Gtk.StateFlags.CHECKED | Gtk.StateFlags.PRELIGHT)
        self.assertEqual(chk_foc_a, chk_a)
        self.assertGreaterEqual(chk_hov_a, chk_a)

        # Stackswitcher (including 2nd/non-first tab inside headerbar) must show accent underline and no border
        ss_b, ss_a = probe([("stackswitcher", []), ("button", [])], Gtk.StateFlags.CHECKED | Gtk.StateFlags.PRELIGHT)
        self.assertEqual((ss_b, ss_a), ((0, 0, 0, 0), 0.0))
        hb_ss_b, hb_ss_a = probe(
            [("headerbar", []), ("stackswitcher", ["linked"]), ("button", ["text-button"])],
            Gtk.StateFlags.CHECKED,
        )
        self.assertEqual((hb_ss_b, hb_ss_a), ((0, 0, 0, 0), 0.0))
        # Verify 2nd button (:not(:first-child)) in headerbar stackswitcher keeps its linear-gradient accent bar
        p2_ctx = Gtk.StyleContext()
        p2_wp = Gtk.WidgetPath()
        for name, classes, sib in [
            ("headerbar", [], None),
            ("stackswitcher", ["horizontal", "linked"], None),
            ("button", ["text-button"], 2),
        ]:
            if sib is None:
                pos = p2_wp.append_type(Gtk.Widget.__gtype__)
                p2_wp.iter_set_object_name(pos, name)
                for cls in classes:
                    p2_wp.iter_add_class(pos, cls)
            else:
                siblings = Gtk.WidgetPath()
                for _ in range(sib):
                    sp = siblings.append_type(Gtk.Widget.__gtype__)
                    siblings.iter_set_object_name(sp, name)
                    for cls in classes:
                        siblings.iter_add_class(sp, cls)
                p2_wp.append_with_siblings(siblings, 1)
        p2_ctx.set_path(p2_wp)
        p2_ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        p2_ctx.set_state(Gtk.StateFlags.CHECKED)
        self.assertIsNotNone(p2_ctx.get_property("background-image", Gtk.StateFlags.CHECKED))

        # Popover menu matches Folio's subtle vertical/horizontal inner padding and cancels GTK3's -10px C border-width
        self.assertIn("popover.menu > *, popover.menu > stack { background-color:", css3)
        self.assertIn("padding: 4px 0; margin: 0; }", css3)
        self.assertIn("popover.menu > stack > box { padding: 0; margin: -10px; }", css3)

        sb_b, sb_a = probe([("spinbutton", []), ("button", [])], Gtk.StateFlags.CHECKED | Gtk.StateFlags.PRELIGHT)
        self.assertEqual((sb_b, sb_a), ((0, 0, 0, 0), 0.0))

        # MessageDialog must have opaque bg on titlebar (no transparent top gap) and zero inner border
        md_b, md_a = probe([("messagedialog", ["csd", "background"])], Gtk.StateFlags.NORMAL)
        md_tb_b, md_tb_a = probe(
            [("messagedialog", ["csd", "background"]), ("headerbar", ["titlebar"])],
            Gtk.StateFlags.NORMAL,
        )
        md_box_tb_b, md_box_tb_a = probe(
            [("messagedialog", ["csd", "background"]), ("box", ["titlebar"])],
            Gtk.StateFlags.NORMAL,
        )
        self.assertEqual((md_b, md_a), ((0, 0, 0, 0), 1.0))
        self.assertEqual((md_tb_b, md_tb_a), ((0, 0, 0, 0), 1.0))
        self.assertEqual((md_box_tb_b, md_box_tb_a), ((0, 0, 0, 0), 1.0))

        # button.default must stay neutral foreground glass (only .suggested-action gets solid accent)
        _, def_btn_a = probe([("button", ["text-button", "default"])], Gtk.StateFlags.NORMAL)
        _, sug_btn_a = probe([("button", ["text-button", "suggested-action"])], Gtk.StateFlags.NORMAL)
        self.assertLess(def_btn_a, 0.2)
        self.assertEqual(sug_btn_a, 1.0)

        # .inline-toolbar (e.g. gnome-disks) keeps hairline border, transparent spacer separator, and flat buttons
        it_b, it_a = probe([("box", ["inline-toolbar"])], Gtk.StateFlags.NORMAL)
        it_sep_b, it_sep_a = probe([("box", ["inline-toolbar"]), ("separator", [])], Gtk.StateFlags.NORMAL)
        _, it_btn_a = probe([("box", ["inline-toolbar"]), ("button", [])], Gtk.StateFlags.NORMAL)
        _, it_btn_hover_a = probe([("box", ["inline-toolbar"]), ("button", [])], Gtk.StateFlags.PRELIGHT)
        self.assertEqual((it_b, it_a), ((1, 1, 1, 1), 1.0))
        self.assertEqual((it_sep_b, it_sep_a), ((0, 0, 0, 0), 0.0))
        self.assertEqual(it_btn_a, 0.0)
        self.assertGreater(it_btn_hover_a, 0.0)

        # Disabled textview.view must stay transparent (not overridden by .view:disabled)
        _, tv_dis_a = probe([("textview", ["view"])], Gtk.StateFlags.INSENSITIVE)
        self.assertEqual(tv_dis_a, 0.0)

        # GTK 3 popover tail suppression: outer popover is transparent/borderless, inner child carries popup box
        pop_b, pop_a = probe([("popover", ["background"])], Gtk.StateFlags.NORMAL)
        pop_child_b, pop_child_a = probe([("popover", ["background"]), ("stack", [])], Gtk.StateFlags.NORMAL)
        pop_mb_b, pop_mb_hover_a = probe([("popover", ["background"]), ("modelbutton", [])], Gtk.StateFlags.PRELIGHT)
        _, pop_mb_focus_a = probe([("popover", ["background"]), ("modelbutton", [])], Gtk.StateFlags.FOCUSED)
        self.assertEqual((pop_b, pop_a), ((0, 0, 0, 0), 0.0))
        self.assertEqual((pop_child_b, pop_child_a), ((1, 1, 1, 1), 1.0))
        self.assertEqual(pop_mb_b, (0, 0, 0, 0))
        self.assertGreater(pop_mb_hover_a, 0.0)
        # Focused first modelbutton in GTK3 GtkPopoverMenu must not stay highlighted or outlined when hovering another item
        self.assertEqual(pop_mb_focus_a, 0.0)
        mb_ctx = Gtk.StyleContext()
        mb_wp = Gtk.WidgetPath()
        for name, classes in [("popover", ["background", "menu"]), ("modelbutton", ["flat"])]:
            pos = mb_wp.append_type(Gtk.Widget.__gtype__)
            mb_wp.iter_set_object_name(pos, name)
            for cls in classes:
                mb_wp.iter_add_class(pos, cls)
        mb_ctx.set_path(mb_wp)
        mb_ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        mb_ctx.set_state(Gtk.StateFlags.FOCUSED)
        self.assertEqual(mb_ctx.get_property("outline-style", Gtk.StateFlags.FOCUSED), Gtk.BorderStyle.NONE)
        self.assertEqual(mb_ctx.get_property("border-radius", Gtk.StateFlags.NORMAL), 8)

        # Non-menu popovers carry comfortable inner padding; scrolledwindow.frame draws borders without double-framing
        pop_grid_ctx = Gtk.StyleContext()
        pop_grid_wp = Gtk.WidgetPath()
        for name, classes in [("popover", ["background"]), ("grid", [])]:
            pos = pop_grid_wp.append_type(Gtk.Widget.__gtype__)
            pop_grid_wp.iter_set_object_name(pos, name)
            for cls in classes:
                pop_grid_wp.iter_add_class(pos, cls)
        pop_grid_ctx.set_path(pop_grid_wp)
        pop_grid_ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        pop_grid_pad = pop_grid_ctx.get_padding(Gtk.StateFlags.NORMAL)
        self.assertGreaterEqual(pop_grid_pad.top, 8)
        self.assertGreaterEqual(pop_grid_pad.left, 8)
        sw_b, _ = probe([("scrolledwindow", ["frame"])], Gtk.StateFlags.NORMAL)
        pop_sw_b, _ = probe([("popover", ["background"]), ("scrolledwindow", ["frame"])], Gtk.StateFlags.NORMAL)
        frame_sw_b, _ = probe([("frame", []), ("scrolledwindow", ["frame"])], Gtk.StateFlags.NORMAL)
        fc_sw_b, _ = probe([("filechooser", []), ("scrolledwindow", ["frame"])], Gtk.StateFlags.NORMAL)
        ps_b, _ = probe([("placessidebar", ["frame"])], Gtk.StateFlags.NORMAL)
        self.assertEqual(sw_b, (1, 1, 1, 1))
        self.assertEqual(pop_sw_b, (1, 1, 1, 1))
        self.assertEqual(frame_sw_b, (0, 0, 0, 0))
        self.assertEqual(fc_sw_b, (0, 0, 0, 0))
        self.assertEqual(ps_b, (0, 0, 0, 0))

        # comboboxentry: button.combo:checked border matches unfocused entry border (no opacity step)
        def probe_combo_entry(entry_state: int, btn_state: int):
            sibs = Gtk.WidgetPath()
            p_e = sibs.append_type(Gtk.Widget.__gtype__)
            sibs.iter_set_object_name(p_e, "entry")
            sibs.iter_set_state(p_e, entry_state)
            p_b = sibs.append_type(Gtk.Widget.__gtype__)
            sibs.iter_set_object_name(p_b, "button")
            sibs.iter_add_class(p_b, "combo")
            sibs.iter_set_state(p_b, btn_state)

            def ctx_for(idx: int, st: int):
                wp = Gtk.WidgetPath()
                for nm, cls in [("combobox", []), ("box", ["linked"])]:
                    pos = wp.append_type(Gtk.Widget.__gtype__)
                    wp.iter_set_object_name(pos, nm)
                    for c in cls:
                        wp.iter_add_class(pos, c)
                wp.append_with_siblings(sibs, idx)
                c = Gtk.StyleContext()
                c.set_path(wp)
                c.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
                c.set_state(st)
                return c

            ce = ctx_for(0, entry_state)
            cb = ctx_for(1, btn_state)
            return (
                ce.get_property("border-top-color", entry_state),
                cb.get_property("border-top-color", btn_state),
                cb.get_border(btn_state),
            )

        e_col, b_col, b_w = probe_combo_entry(Gtk.StateFlags.NORMAL, Gtk.StateFlags.CHECKED)
        self.assertAlmostEqual(e_col.alpha, b_col.alpha, places=3)
        self.assertEqual((b_w.top, b_w.right, b_w.bottom, b_w.left), (1, 1, 1, 0))
        ef_col, bf_col, _ = probe_combo_entry(Gtk.StateFlags.FOCUSED, Gtk.StateFlags.PRELIGHT)
        self.assertAlmostEqual(ef_col.alpha, bf_col.alpha, places=3)

        # Linked vertical buttons use compact gap (s_xxs = 2px) so they read as a group and don't crowd siblings
        self.assertIn(".linked.vertical > button:not(:first-child)", css3)
        self.assertIn("margin-top: 2px; }", css3)

        # GTK 3 shadow-type=none GtkFrame puts .flat on border gadget (frame > border.flat), not on frame
        fr_b, _ = probe([("frame", []), ("border", [])], Gtk.StateFlags.NORMAL)
        fr_flat_b, _ = probe([("frame", []), ("border", ["flat"])], Gtk.StateFlags.NORMAL)
        self.assertEqual(fr_b, (1, 1, 1, 1))
        self.assertEqual(fr_flat_b, (0, 0, 0, 0))

        # Menubar stays borderless, toolbar carries only a bottom hairline, OSD toolbar stays borderless, statusbar carries top hairline
        mb_b, _ = probe([("menubar", [])], Gtk.StateFlags.NORMAL)
        tb_b, _ = probe([("toolbar", [])], Gtk.StateFlags.NORMAL)
        tb_osd_b, _ = probe([("toolbar", ["osd"])], Gtk.StateFlags.NORMAL)
        st_b, _ = probe([("statusbar", [])], Gtk.StateFlags.NORMAL)
        self.assertEqual(mb_b, (0, 0, 0, 0))
        self.assertEqual(tb_b, (0, 0, 1, 0))
        self.assertEqual(tb_osd_b, (0, 0, 0, 0))
        self.assertEqual(st_b, (1, 0, 0, 0))

        # Stacked checkbuttons/radiobuttons keep vertical breathing room
        chk_ctx = Gtk.StyleContext()
        chk_wp = Gtk.WidgetPath()
        p_chk = chk_wp.append_type(Gtk.Widget.__gtype__)
        chk_wp.iter_set_object_name(p_chk, "checkbutton")
        chk_ctx.set_path(chk_wp)
        chk_ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        chk_pad = chk_ctx.get_padding(Gtk.StateFlags.NORMAL)
        self.assertGreaterEqual(chk_pad.top, 2)
        self.assertGreaterEqual(chk_pad.bottom, 2)

        # LibreOffice add-on: menubar borderless, toolbar carries only bottom hairline,
        # and disabled box#combobox entry + button.combo share identical track border opacity
        with theme_env(tokyo, 0):
            lo_css = css_mod.generate_libreoffice_css(tokens_mod.resolve_state())
        lo_provider = Gtk.CssProvider()
        lo_provider.load_from_data(lo_css.encode("utf-8"))

        def probe_lo(path_items: list[tuple[str, list[str]]], state: int):
            ctx = Gtk.StyleContext()
            wp = Gtk.WidgetPath()
            for name, classes in path_items:
                pos = wp.append_type(Gtk.Widget.__gtype__)
                wp.iter_set_object_name(pos, name)
                for cls in classes:
                    wp.iter_add_class(pos, cls)
            ctx.set_path(wp)
            ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
            ctx.add_provider(lo_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
            ctx.set_state(state)
            return ctx.get_border(state), ctx.get_property("border-top-color", state)

        lo_mb_b, _ = probe_lo([("grid", []), ("scrolledwindow", []), ("viewport", []), ("menubar", [])], Gtk.StateFlags.NORMAL)
        lo_tb_b, _ = probe_lo([("toolbar", ["horizontal", "toolbar"])], Gtk.StateFlags.NORMAL)
        self.assertEqual((lo_mb_b.top, lo_mb_b.right, lo_mb_b.bottom, lo_mb_b.left), (0, 0, 0, 0))
        self.assertEqual((lo_tb_b.top, lo_tb_b.right, lo_tb_b.bottom, lo_tb_b.left), (0, 0, 1, 0))
        _, lo_dis_e_col = probe_lo([("box", ["linked"]), ("entry", ["combo"])], Gtk.StateFlags.INSENSITIVE)
        self.assertIn("box#combobox > entry:not(:only-child) + button.combo:disabled { border-color:", lo_css)
        # Verify disabled button.combo border alpha equals disabled entry border alpha (track)
        sibs_lo = Gtk.WidgetPath()
        pe = sibs_lo.append_type(Gtk.Widget.__gtype__)
        sibs_lo.iter_set_object_name(pe, "entry")
        sibs_lo.iter_set_state(pe, Gtk.StateFlags.INSENSITIVE)
        pb = sibs_lo.append_type(Gtk.Widget.__gtype__)
        sibs_lo.iter_set_object_name(pb, "button")
        sibs_lo.iter_add_class(pb, "combo")
        sibs_lo.iter_set_state(pb, Gtk.StateFlags.INSENSITIVE)
        wp_lo_btn = Gtk.WidgetPath()
        pbox = wp_lo_btn.append_type(Gtk.Widget.__gtype__)
        wp_lo_btn.iter_set_object_name(pbox, "box")
        wp_lo_btn.iter_set_name(pbox, "combobox")
        wp_lo_btn.iter_add_class(pbox, "linked")
        wp_lo_btn.append_with_siblings(sibs_lo, 1)
        ctx_lo_btn = Gtk.StyleContext()
        ctx_lo_btn.set_path(wp_lo_btn)
        ctx_lo_btn.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        ctx_lo_btn.add_provider(lo_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        ctx_lo_btn.set_state(Gtk.StateFlags.INSENSITIVE)
        lo_dis_b_col = ctx_lo_btn.get_property("border-top-color", Gtk.StateFlags.INSENSITIVE)
        self.assertAlmostEqual(lo_dis_e_col.alpha, lo_dis_b_col.alpha, places=3)

        # Searchbar and actionbar keep clean hairlines on backdrop without leaking Adwaita border colors
        sb_bar_b, sb_bar_a = probe([("searchbar", []), ("revealer", []), ("box", [])], Gtk.StateFlags.BACKDROP)
        ab_bar_b, ab_bar_a = probe([("actionbar", []), ("revealer", []), ("box", [])], Gtk.StateFlags.BACKDROP)
        self.assertEqual((sb_bar_b, sb_bar_a), ((0, 0, 1, 0), 1.0))
        self.assertEqual((ab_bar_b, ab_bar_a), ((1, 0, 0, 0), 1.0))

        # Sidebar icons must not inherit Adwaita's dimmed 0.7 opacity
        sb_ctx = Gtk.StyleContext()
        sb_wp = Gtk.WidgetPath()
        for name, classes in [("placessidebar", []), ("row", []), ("image", ["sidebar-icon"])]:
            pos = sb_wp.append_type(Gtk.Widget.__gtype__)
            sb_wp.iter_set_object_name(pos, name)
            for cls in classes:
                sb_wp.iter_add_class(pos, cls)
        sb_ctx.set_path(sb_wp)
        sb_ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        sb_ctx.set_state(Gtk.StateFlags.NORMAL)
        self.assertEqual(sb_ctx.get_property("opacity", Gtk.StateFlags.NORMAL), 1.0)

    def test_contrast_fg_wcag_and_light_mode_chrome(self) -> None:
        for theme_dir in fixture_themes():
            with theme_env(theme_dir, 0):
                tk = tokens_mod.resolve_state()["tokens"]
            pal = tk["palette"]
            fg = tokens_mod.parse_hex_rgba(pal["foreground"])
            bg = tokens_mod.parse_hex_rgba(pal["background"])
            for role in ("accent", "urgent", "success", "warning"):
                fill = tokens_mod.parse_hex_rgba(pal[role])
                chosen = tokens_mod.contrast_fg(fill, bg, fg)
                self.assertEqual(chosen[3], 1.0, f"{theme_dir.name} {role} fg must be opaque")
                self.assertGreaterEqual(
                    tokens_mod.contrast_ratio(fill, chosen),
                    4.5,
                    f"{theme_dir.name} {role} contrast < 4.5",
                )
            derived = css_mod._derived_chrome_colors(tk)
            knob_off = tokens_mod.parse_hex_rgba(derived["knob_off"])
            chevron = tokens_mod.parse_hex_rgba(derived["chevron"])
            if tk["mode"] == "light":
                self.assertGreater(tokens_mod.relative_luminance(knob_off), tokens_mod.relative_luminance(fg), theme_dir.name)
                self.assertGreater(tokens_mod.relative_luminance(chevron), tokens_mod.relative_luminance(fg), theme_dir.name)
            else:
                self.assertLessEqual(tokens_mod.relative_luminance(knob_off), tokens_mod.relative_luminance(fg), theme_dir.name)
                self.assertLessEqual(tokens_mod.relative_luminance(chevron), tokens_mod.relative_luminance(fg), theme_dir.name)

        # Translucent background must still yield an opaque contrast foreground.
        translucent_bg = (26, 27, 38, 0.5)
        self.assertEqual(tokens_mod.contrast_fg((122, 162, 247, 1.0), translucent_bg, (169, 177, 214, 1.0))[3], 1.0)

    def test_gtk4_invariants_and_zero_dead_om_vars(self) -> None:
        tokyo = FIXTURES_DIR / "tokyo-night"
        with theme_env(tokyo, 8):
            css4 = css_mod.generate_gtk4_css(tokens_mod.resolve_state())
        self.assertIn(".sidebar-pane:dir(ltr)", css4)
        self.assertIn("-gtk-icon-style: symbolic;", css4)
        self.assertIn("headerbar dropdown > button", css4)
        self.assertIn("bottom-sheet > sheet", css4)
        self.assertIn("searchbar > revealer > box", css4)
        self.assertIn("actionbar > revealer > box", css4)
        self.assertIn("linear-gradient(to right, var(--om-accent), var(--om-accent))", css4)
        self.assertNotIn("navigation-split-view > separator", css4)
        self.assertNotIn("switch:disabled { opacity: 0.5; }", css4)
        self.assertIn("dialog.alert .response-area > button, window.messagedialog .dialog-action-area > button { border-radius: 8px; font-size: 12px; }", css4)

        defined = set(re.findall(r"^\s*--(om-[a-z0-9-]+):", css4, re.M))
        used = set(re.findall(r"var\(--(om-[a-z0-9-]+)\)", css4))
        self.assertEqual(defined - used, set(), f"Dead --om-* variables in GTK 4 CSS: {defined - used}")
        self.assertNotIn("button.default", css4)

    def test_zero_dead_template_keys_and_zero_libreoffice_conflicts(self) -> None:
        tokyo = FIXTURES_DIR / "tokyo-night"
        with theme_env(tokyo, 0):
            st = tokens_mod.resolve_state()
            orig_render = css_mod._render_template
            unused_report: dict[str, list[str]] = {}

            def wrap(name: str):
                def _inner(text: str, ctx: dict[str, object]) -> str:
                    used = set(re.findall(r"\{\{(\w+)\}\}", text))
                    unused = sorted(set(ctx) - used)
                    if unused:
                        unused_report[name] = unused
                    return orig_render(text, ctx)

                return _inner

            try:
                for label, fn in (
                    ("gtk4", css_mod.generate_gtk4_css),
                    ("gtk3", css_mod.generate_gtk3_css),
                    ("libreoffice", css_mod.generate_libreoffice_css),
                    ("xdg-portal", css_mod.generate_xdg_portal_css),
                ):
                    css_mod._render_template = wrap(label)
                    fn(st)
            finally:
                css_mod._render_template = orig_render

            self.assertEqual(unused_report, {}, f"Unused CSS template context keys: {unused_report}")

            css3 = css_mod.generate_gtk3_css(st)
            lo3 = css_mod.generate_libreoffice_css(st)

        def selectors_of(css_text: str) -> set[str]:
            out: set[str] = set()
            buf = ""
            for raw in css_text.splitlines():
                line = raw.strip()
                if not line or line.startswith(("/*", "@")):
                    continue
                buf += " " + line
                if "}" in buf:
                    for sel in buf.split("{", 1)[0].split(","):
                        s = " ".join(sel.split())
                        if s:
                            out.add(s)
                    buf = ""
            return out

        self.assertEqual(
            selectors_of(css3) & selectors_of(lo3),
            set(),
            "libreoffice-gtk3.css must not globally override selectors defined in css/gtk3/",
        )

    def test_watch_event_filter_and_icon_stamp_fast_path(self) -> None:
        self.assertTrue(watch_mod._event_relevant("config_omarchy", "shell.toml"))
        self.assertFalse(watch_mod._event_relevant("config_omarchy", "icons.theme"))  # icon pack is fixed to Papirus
        self.assertFalse(watch_mod._event_relevant("config_omarchy", "language"))
        self.assertFalse(watch_mod._event_relevant("config_omarchy", "random-notes.txt"))
        self.assertTrue(watch_mod._event_relevant("hypr", "looknfeel.conf"))
        self.assertFalse(watch_mod._event_relevant("hypr", "hyprland.log"))
        self.assertTrue(watch_mod._event_relevant("current", "theme"))
        self.assertFalse(watch_mod._event_relevant("current", "wallpaper.jpg"))

        if not Path("/usr/share/icons/Papirus-Dark/index.theme").is_file():
            self.skipTest("Papirus-Dark not installed")
        nord = FIXTURES_DIR / "nord"
        with tempfile.TemporaryDirectory() as tmp, theme_env(nord, 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Papirus-Dark"}
        ):
            data_home = Path(tmp)
            st = tokens_mod.resolve_state()
            self.assertTrue(icons_mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            self.assertTrue((data_home / "icons" / icons_mod.ICON_STAMP_NAME).is_file())
            # Second identical run hits the stamp fast path and reports no changes.
            self.assertFalse(icons_mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            self.assertTrue(icons_mod.sync_symbolic_folder_icons(st, data_home, uninstall=True))
            self.assertFalse((data_home / "icons" / icons_mod.ICON_STAMP_NAME).exists())

    def test_scaled_font_thick_border_and_translucent_bg(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp) / "scaled"
            tdir.mkdir()
            (tdir / "colors.toml").write_text(
                'mode = "dark"\nforeground = "#c0caf5"\nbackground = "#1a1b26cc"\naccent = "#7aa2f7"\n'
            )
            (tdir / "shell.toml").write_text(
                '[font]\nbase-size = 16\n[controls]\nnormal-border-width = 2\n'
                'hover-cursor-border = "accent foreground 45deg"\n'
            )
            with theme_env(tdir, 4, reduce_motion=True):
                st = tokens_mod.resolve_state()
                css4 = css_mod.generate_gtk4_css(st)
                css3 = css_mod.generate_gtk3_css(st)
            self.assertIn("--view-bg-color: transparent;", css4)
            self.assertIn("border: 2px solid var(--om-normal-border);", css4)
            self.assertIn("border: 2px solid rgba(", css3)
            self.assertIn("background-color: transparent;", css3)
            # When radius > 0, border-image gradients are suppressed so rounded corners render cleanly and no dead stop vars exist.
            self.assertNotIn("border-image: linear-gradient", css4)
            defined = set(re.findall(r"^\s*--(om-[a-z0-9-]+):", css4, re.M))
            used = set(re.findall(r"var\(--(om-[a-z0-9-]+)\)", css4))
            self.assertEqual(defined - used, set(), f"Dead --om-* vars at R=4 with gradient: {defined - used}")
            with theme_env(tdir, 0, reduce_motion=True):
                css4_r0 = css_mod.generate_gtk4_css(tokens_mod.resolve_state())
            self.assertIn("border-image: linear-gradient(135deg, var(--om-hover-border-0), var(--om-hover-border-1)) 1;", css4_r0)

            # Extreme border widths must never emit negative min-width/min-height values
            (tdir / "shell.toml").write_text("[controls]\nnormal-border-width = 20\nnormal-fill-alpha = 0.3\n")
            with theme_env(tdir, 0, reduce_motion=True):
                st_big = tokens_mod.resolve_state()
                css4_big = css_mod.generate_gtk4_css(st_big)
                css3_big = css_mod.generate_gtk3_css(st_big)
            # 0.3 * 255 = 76.5 -> half-up 77 (0x4d), matching JS Math.round()
            self.assertTrue(st_big["tokens"]["controls"]["normal"]["fill"].endswith("4d"))
            self.assertNotIn("min-width: -", css4_big)
            self.assertNotIn("min-height: -", css4_big)
            self.assertNotIn("min-width: -", css3_big)
            self.assertNotIn("min-height: -", css3_big)

    def test_style_css_matches_tokyo_night_gtk4_baseline(self) -> None:
        tokyo = FIXTURES_DIR / "tokyo-night"
        with theme_env(tokyo, 0), mock.patch.dict(os.environ, {"OMARCHY_GTK_FONT_FAMILY": "monospace"}):
            generated = css_mod.generate_gtk4_css(tokens_mod.resolve_state())
        baseline = (ROOT / "src" / "style.css").read_text(encoding="utf-8")
        self.assertEqual(generated, baseline)

    def test_tokens_match_reference_snapshots(self) -> None:
        """Resolved tokens must equal the snapshots stored in tests/fixtures/expected."""
        for theme_dir in fixture_themes():
            expected = json.loads((EXPECTED_DIR / f"{theme_dir.name}.json").read_text())
            for radius in (0, 8):
                with theme_env(theme_dir, radius, reduce_motion=True):
                    tokens = tokens_mod.resolve_state()["tokens"]
                ref = expected[str(radius)]
                ctx = f"{theme_dir.name} r={radius}"
                for key in ("mode", "radius", "palette", "roles"):
                    self.assertEqual(tokens[key], ref[key], f"{ctx} {key}")
                for key, value in tokens["font"].items():
                    if key == "resolvedFamily":  # depends on the machine's fontconfig
                        continue
                    self.assertEqual(value, ref["font"][key], f"{ctx} font.{key}")
                for key, value in tokens["spacing"].items():
                    self.assertEqual(value, ref["spacing"][key], f"{ctx} spacing.{key}")
                for name in ("normal", "hover", "focus", "selected", "pressed", "selection"):
                    self.assertEqual(tokens["controls"][name], ref["controls"][name], f"{ctx} controls.{name}")
                for name in ("popups", "tooltip", "menu"):
                    for key, value in tokens["surfaces"][name].items():
                        self.assertEqual(value, ref["surfaces"][name][key], f"{ctx} surfaces.{name}.{key}")

    def test_hook_runs_through_omarchy_symlink(self) -> None:
        """Omarchy runs hooks as `bash <symlink>`; the hook must still find bin/omarchy-gtk-apply."""
        with tempfile.TemporaryDirectory() as tmp:
            hooks = Path(tmp) / "hooks/theme-set.d"
            hooks.mkdir(parents=True)
            link = hooks / "omarchy-gtk-hook"
            link.symlink_to(ROOT / "bin/omarchy-gtk-hook")
            env = {
                **os.environ,
                "OMARCHY_GTK_THEME_DIR": str(FIXTURES_DIR / "tokyo-night"),
                "OMARCHY_GTK_ROUNDING": "0",
                "OMARCHY_GTK_SYNC_SETTINGS": "0",
                "XDG_CONFIG_HOME": str(Path(tmp) / "config"),
                "XDG_DATA_HOME": str(Path(tmp) / "data"),
            }
            res = subprocess.run(["bash", str(link)], cwd=tmp, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertTrue((Path(tmp) / "config/gtk-4.0/omarchy.css").is_file())

    def test_icon_pack_is_always_papirus(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            theme_dir = Path(tmp) / "theme"
            shutil.copytree(FIXTURES_DIR / "tokyo-night", theme_dir)
            (theme_dir / "icons.theme").write_text("Yaru-blue\n")
            with mock.patch.dict(os.environ, {"OMARCHY_GTK_THEME_DIR": str(theme_dir)}):
                os.environ.pop("OMARCHY_GTK_ICON_THEME", None)
                os.environ.pop("OMARCHY_UI_ICON_THEME", None)
                self.assertEqual(icons_mod.resolve_icon_theme(theme_dir), "Papirus")
            with mock.patch.dict(os.environ, {"OMARCHY_GTK_ICON_THEME": "Adwaita"}), mock.patch("sys.stderr"):
                self.assertEqual(icons_mod.resolve_icon_theme(theme_dir), "Papirus")
            with mock.patch.dict(os.environ, {"OMARCHY_GTK_ICON_THEME": "Papirus-Light"}):
                self.assertEqual(icons_mod.resolve_icon_theme(theme_dir), "Papirus-Light")

    def test_installed_user_icon_theme_is_never_touched(self) -> None:
        """A real icon theme in ~/.local/share/icons (it has index.theme) must survive sync and uninstall."""
        if not Path("/usr/share/icons/Papirus-Dark/index.theme").is_file():
            self.skipTest("Papirus-Dark not installed")
        with tempfile.TemporaryDirectory() as tmp, theme_env(FIXTURES_DIR / "nord", 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Papirus-Dark"}
        ):
            data_home = Path(tmp)
            user_themes = {}
            for name in ("Papirus-Dark", "Papirus-Light", "Some-Other-Theme"):
                tdir = data_home / "icons" / name
                for rel in ("48x48/places/folder.svg", "16x16/places/folder-blue.svg", "48x48/devices/drive-harddisk.svg"):
                    (tdir / rel).parent.mkdir(parents=True, exist_ok=True)
                    (tdir / rel).write_text(f"<svg>{name}</svg>")
                (tdir / "index.theme").write_text(f"[Icon Theme]\nName={name}\n")
                user_themes[name] = sorted(str(f.relative_to(tdir)) for f in tdir.rglob("*") if f.is_file())
            st = tokens_mod.resolve_state()
            with mock.patch("sys.stderr"):
                icons_mod.sync_symbolic_folder_icons(st, data_home, uninstall=False)
                icons_mod.sync_symbolic_folder_icons(st, data_home, uninstall=True)
            for name, files in user_themes.items():
                tdir = data_home / "icons" / name
                self.assertEqual(sorted(str(f.relative_to(tdir)) for f in tdir.rglob("*") if f.is_file()), files, name)
                self.assertEqual((tdir / "48x48/places/folder.svg").read_text(), f"<svg>{name}</svg>")

    def test_symlinked_dotfiles_are_kept(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, theme_env(FIXTURES_DIR / "tokyo-night", 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Papirus"}
        ):
            dotfiles = Path(tmp) / "dotfiles"
            dotfiles.mkdir()
            (dotfiles / "gtk.css").write_text("label { color: red; }\n")
            (dotfiles / "settings.ini").write_text("[Settings]\ngtk-decoration-layout=:\n")
            gtk4_dir = Path(tmp) / "gtk-4.0"
            gtk4_dir.mkdir()
            (gtk4_dir / "gtk.css").symlink_to(dotfiles / "gtk.css")
            (gtk4_dir / "settings.ini").symlink_to(dotfiles / "settings.ini")
            desktop_mod.apply_state(tokens_mod.resolve_state(), gtk4_dir, Path(tmp) / "gtk-3.0", "test", quiet=True)
            self.assertTrue((gtk4_dir / "gtk.css").is_symlink())
            self.assertTrue((gtk4_dir / "settings.ini").is_symlink())
            self.assertIn('@import url("omarchy.css");', (dotfiles / "gtk.css").read_text())
            self.assertIn("label { color: red; }", (dotfiles / "gtk.css").read_text())
            self.assertIn("gtk-icon-theme-name=Papirus", (dotfiles / "settings.ini").read_text())
            desktop_mod.update_import_block(gtk4_dir / "gtk.css", "", uninstall=True)
            desktop_mod.sync_gtk_settings_ini(gtk4_dir, None)
            self.assertTrue((gtk4_dir / "gtk.css").is_symlink())
            self.assertEqual((dotfiles / "gtk.css").read_text(), "label { color: red; }\n")
            self.assertEqual((dotfiles / "settings.ini").read_text().strip(), "[Settings]\ngtk-decoration-layout=:")
            # A link into a read-only store (home-manager) falls back to a regular file instead of crashing.
            store = Path(tmp) / "store"
            store.mkdir()
            (store / "gtk.css").write_text("old\n")
            os.chmod(store, 0o555)
            try:
                ro_link = Path(tmp) / "ro-gtk.css"
                ro_link.symlink_to(store / "gtk.css")
                with mock.patch("sys.stderr"):
                    self.assertTrue(desktop_mod.write_if_changed(ro_link, "new\n", follow_symlinks=True))
                self.assertFalse(ro_link.is_symlink())
                self.assertEqual(ro_link.read_text(), "new\n")
                self.assertEqual((store / "gtk.css").read_text(), "old\n")
            finally:
                os.chmod(store, 0o755)
            loop = Path(tmp) / "loop.css"
            loop.symlink_to(loop)
            self.assertTrue(desktop_mod.write_if_changed(loop, "x", follow_symlinks=True))
            self.assertFalse(loop.is_symlink())

    def test_audit_regressions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Bug 2: uninstall must keep settings.ini when extra sections exist.
            cfg = root / "gtk-4.0"
            cfg.mkdir()
            ini = cfg / "settings.ini"
            ini.write_text("[Settings]\ngtk-font-name=Mono 9\n\n[Other]\nkey=val\n")
            desktop_mod.sync_gtk_settings_ini(cfg, None)
            self.assertTrue(ini.is_file())
            self.assertIn("[Other]", ini.read_text())

            # Bug 5: non-numeric OMARCHY_GTK_ROUNDING falls back to 0.
            with mock.patch.dict(os.environ, {"OMARCHY_GTK_THEME_DIR": str(FIXTURES_DIR / "tokyo-night"), "OMARCHY_GTK_ROUNDING": "abc"}):
                self.assertEqual(tokens_mod.resolve_state()["tokens"]["radius"], 0)

            # Bug 6: update_import_block(..., uninstall=True) must not create missing dirs.
            missing_css = root / "nonexistent" / "gtk.css"
            desktop_mod.update_import_block(missing_css, "", uninstall=True)
            self.assertFalse(missing_css.parent.exists())

            # Bug 9: _is_foreign_theme must treat broken index.theme symlinks as foreign.
            foreign = root / "broken-theme"
            foreign.mkdir()
            (foreign / "index.theme").symlink_to(root / "does-not-exist")
            with mock.patch("sys.stderr"):
                self.assertTrue(icons_mod._is_foreign_theme(foreign))

    def test_settings_ini_edits_keep_user_content(self) -> None:
        values = {"gtk-font-name": "M 9", "gtk-icon-theme-name": "Papirus", "gtk-application-prefer-dark-theme": "1"}
        cases = {
            "comment": (b"[Settings]\n# keep me\ngtk-cursor-theme-name=Foo\n", [b"# keep me", b"gtk-cursor-theme-name=Foo"]),
            "malformed": (b"[Settings]\ngtk-cursor-theme-name=Foo\ngarbage\ngtk-xft-dpi=98304\n", [b"# garbage", b"gtk-xft-dpi=98304"]),
            "headerless": (b"gtk-cursor-theme-name=Foo\n", [b"[Settings]\ngtk-cursor-theme-name=Foo"]),
            "latin1": (b"[Settings]\n# coment\xe1rio\n", [b"# coment\xe1rio"]),
            "other section": (b"[Settings]\n\n[Other]\ngtk-font-name=x\n", [b"[Other]\ngtk-font-name=x"]),
        }
        for label, (data, kept) in cases.items():
            with self.subTest(label), tempfile.TemporaryDirectory() as tmp:
                cfg = Path(tmp)
                ini = cfg / "settings.ini"
                ini.write_bytes(data)
                self.assertTrue(desktop_mod.sync_gtk_settings_ini(cfg, values))
                raw = ini.read_bytes()
                for part in [*kept, b"gtk-font-name=M 9"]:
                    self.assertIn(part, raw)
                self.assertEqual(desktop_mod.read_gtk_settings_ini(cfg), values)
                self.assertFalse(desktop_mod.sync_gtk_settings_ini(cfg, values), "second run must be a no-op")
                desktop_mod.sync_gtk_settings_ini(cfg, None, restore={"gtk-font-name": "Mine 11"})
                self.assertEqual(
                    desktop_mod.read_gtk_settings_ini(cfg),
                    {"gtk-font-name": "Mine 11", "gtk-icon-theme-name": None, "gtk-application-prefer-dark-theme": None},
                )

    def test_gsettings_antialiasing_follows_scale_and_is_restored(self) -> None:
        store = {"font-name": "Old 11", "icon-theme": "Old", "color-scheme": "default", "font-antialiasing": "rgba", "font-rendering": "automatic"}
        original = dict(store)

        def fake(cmd: str, _schema: str, key: str, value: str | None = None) -> str:
            if cmd == "set":
                store[key] = str(value)
                return ""
            return f"'{store[key]}'"

        values = {"gtk-font-name": "M 9", "gtk-icon-theme-name": "Papirus", "gtk-application-prefer-dark-theme": "1"}
        previous: dict[str, str | None] = {}
        with mock.patch.object(desktop_mod, "_gsettings", fake), mock.patch.object(
            desktop_mod, "_gsettings_available", return_value=True
        ), mock.patch.object(desktop_mod, "has_fractional_scale") as fractional:
            for scale, expected in ((None, "rgba"), (False, "rgba"), (True, "grayscale"), (None, "grayscale"), (False, "rgba"), (True, "grayscale")):
                fractional.return_value = scale
                desktop_mod.sync_gsettings(values, previous)
                self.assertEqual(store["font-antialiasing"], expected, scale)
                self.assertEqual(store["font-rendering"], "manual" if expected == "grayscale" else "automatic", scale)
            self.assertEqual(previous, original)
            desktop_mod.restore_gsettings(previous)
        self.assertEqual(store, original)

    def test_cli_uninstall_restores_and_no_settings_persists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / "config"
            env = {k: v for k, v in os.environ.items() if not k.startswith(("OMARCHY_GTK_", "OMARCHY_UI_"))}
            env.update(
                XDG_CONFIG_HOME=str(cfg),
                XDG_DATA_HOME=str(root / "data"),
                XDG_RUNTIME_DIR=str(root / "run"),
                OMARCHY_GTK_THEME_DIR=str(FIXTURES_DIR / "tokyo-night"),
            )

            def run(*args: str, **extra: str) -> int:
                return subprocess.run([sys.executable, str(APPLY_PATH), "--quiet", *args], env={**env, **extra}, capture_output=True, timeout=60).returncode

            ini = cfg / "gtk-3.0/settings.ini"
            ini.parent.mkdir(parents=True)
            original = "[Settings]\n# mine\ngtk-font-name=Mine 11\n"
            ini.write_text(original)

            self.assertEqual(run("--theme-dir", str(root / "typo")), 2)
            self.assertFalse((cfg / "gtk-4.0").exists(), "a wrong --theme-dir must not touch the desktop")

            self.assertEqual(run("--install-hooks", "--no-settings"), 0)
            self.assertEqual(run(), 0)  # what the hook runs
            self.assertEqual(ini.read_text(), original)
            self.assertEqual(run("--uninstall"), 0)
            self.assertEqual(ini.read_text(), original)

            # Turning the sync on later must still back up the untouched values.
            self.assertEqual(run("--install-hooks", "--no-settings"), 0)
            self.assertEqual(run("--install-hooks"), 0)
            self.assertEqual(run(), 0)
            self.assertNotIn("Mine 11", ini.read_text())
            self.assertEqual(run("--uninstall"), 0)
            self.assertEqual(ini.read_text(), original)
            self.assertFalse((cfg / "omarchy-gtk-theme").exists())

    def test_install_launcher(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg, data = Path(tmp) / "config", Path(tmp) / "data"
            env = {**os.environ, "XDG_CONFIG_HOME": str(cfg), "XDG_DATA_HOME": str(data), "XDG_RUNTIME_DIR": tmp}

            def run(flag: str) -> None:
                subprocess.run([sys.executable, str(APPLY_PATH), "--quiet", flag], env=env, check=True, capture_output=True, timeout=60)

            run("--install-launcher")
            app_id = "com.omarchy.ComponentsShowcase"
            entry = data / f"applications/{app_id}.desktop"
            self.assertIn(f'Exec=gjs -m "{ROOT}/src/main.js"', entry.read_text())
            self.assertIn(app_id, (ROOT / "src/main.js").read_text())
            if shutil.which("desktop-file-validate"):
                res = subprocess.run(["desktop-file-validate", str(entry)], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, res.stdout)
            icons = sorted(p.parent.name for p in (cfg / "omarchy/icons").rglob(f"{app_id}.svg.tpl"))
            self.assertEqual(icons, ["arcade", "original", "papercraft"])
            run("--uninstall")
            self.assertFalse(entry.exists())
            self.assertFalse((cfg / "omarchy/icons").exists())
            # Combined with --install-hooks both are done, and another icon of the user's stays.
            mine = cfg / "omarchy/icons/arcade/mine.svg"
            mine.parent.mkdir(parents=True)
            mine.write_text("<svg/>")
            subprocess.run([sys.executable, str(APPLY_PATH), "--quiet", "--no-settings", "--install-launcher", "--install-hooks"], env=env, check=True, capture_output=True, timeout=60)
            self.assertTrue(entry.exists())
            self.assertTrue((cfg / "gtk-4.0/omarchy.css").exists())
            run("--uninstall")
            self.assertEqual([p for p in (cfg / "omarchy/icons").rglob("*") if p.is_file()], [mine])

    def test_malformed_state_file_is_tolerated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "omarchy-gtk-theme/state.json"
            path.parent.mkdir()
            empty = {"previous": {"ini": {}, "gsettings": {}}}
            for text, expected in (("{", {}), ("[]", {}), ('{"previous": []}', empty), ('{"previous": {"ini": [], "gsettings": null}}', empty)):
                path.write_text(text)
                self.assertEqual(desktop_mod.load_prefs(Path(tmp)), expected, text)

    def test_invalid_numbers_and_colors_fall_back(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            (tdir / "colors.toml").write_text('foreground = "oops"\ncolor7 = "#112233"\ndark_foreground = "nope"\n')
            (tdir / "shell.toml").write_text("[font]\nbase-size = inf\n[spacing]\nscale = nan\n[controls]\nnormal-border-width = inf\nnormal-fill-alpha = nan\n")
            for rounding in ("inf", "nan", "abc"):
                with mock.patch.dict(os.environ, {"OMARCHY_GTK_THEME_DIR": tmp, "OMARCHY_GTK_ROUNDING": rounding}):
                    tk = tokens_mod.resolve_state()["tokens"]
                self.assertEqual(tk["radius"], 0)
            self.assertEqual(tk["font"]["baseSize"], 12)
            self.assertEqual(tk["spacing"]["scale"], 1.0)
            self.assertEqual(tk["controls"]["normal"]["border"]["widths"], [1, 1, 1, 1])
            self.assertEqual(tk["palette"]["foreground"], "#112233ff")
            self.assertNotEqual(tk["roles"]["textDim"], tk["palette"]["foreground"])

    def test_antialiasing_geometry(self) -> None:
        """Knobs center on whole pixels at any density; destructive buttons keep the shared border box."""
        for height in range(16, 65):
            tk = {"radius": 8, "font": {"body": 12, "resolvedFamily": "monospace"}, "spacing": {
                "scale": height / 28, "controlHeight": height, "md": 6, "scrollbarThickness": 6, "inputPaddingY": 7}}
            m = css_mod._control_metrics(tk)
            for outer, inner in (("track_h", "knob"), ("slider_knob", "slider_track"), ("box", "chk_icon")):
                self.assertEqual((m[outer] - m[inner]) % 2, 0, (height, outer, inner))
            self.assertGreaterEqual(2 * m["sw_r"], m["track_h"])
            self.assertGreaterEqual(2 * m["knob_r"], m["knob"])
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            shutil.copy(FIXTURES_DIR / "tokyo-night/colors.toml", tdir)
            for width, expected in ((3, "3px 3px 3px 3px"), (0, "1px 1px 1px 1px")):
                (tdir / "shell.toml").write_text(f"[controls]\nnormal-border-width = {width}\nhover-cursor-border-width = {width}\n")
                with theme_env(tdir, 0):
                    st = tokens_mod.resolve_state()
                for css in (css_mod.generate_gtk4_css(st), css_mod.generate_gtk3_css(st)):
                    rule = next(line for line in css.splitlines() if line.startswith("button.destructive-action {"))
                    self.assertIn(f"border-width: {expected};", rule)
                self.assertRegex(css_mod.generate_gtk4_css(st), r"scale > trough > slider \{[^}]*background: [^;]+; background-clip: padding-box;")

    def test_menu_icons_match_view_more(self) -> None:
        if not Path("/usr/share/icons/Papirus-Dark/index.theme").is_file():
            self.skipTest("Papirus-Dark not installed")
        with tempfile.TemporaryDirectory() as tmp, theme_env(FIXTURES_DIR / "tokyo-night", 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Papirus-Dark"}
        ):
            data_home = Path(tmp)
            st = tokens_mod.resolve_state()
            stale = data_home / "icons/Papirus-Light/16x16/actions/open-menu.svg"
            stale.parent.mkdir(parents=True)
            stale.write_text("<svg/>")
            self.assertTrue(icons_mod.sync_menu_icons(st, data_home))
            self.assertFalse(stale.exists())
            overlay = data_home / "icons/Papirus-Dark"
            icons = list(overlay.rglob("*.svg"))
            self.assertTrue(icons)
            self.assertLessEqual({f.name for f in icons}, icons_mod.MENU_ICON_FILES)
            fg_hex = st["tokens"]["palette"]["foreground"][:7]
            for svg in icons:
                raw = svg.read_text()
                self.assertIn("viewBox=", raw, svg)
                self.assertIn("currentColor" if svg.name.endswith("-symbolic.svg") else fg_hex, raw, svg)
            self.assertFalse(icons_mod.sync_menu_icons(st, data_home))
            self.assertTrue(icons_mod.sync_menu_icons(st, data_home, uninstall=True))
            self.assertFalse(overlay.exists())

    def test_reduced_motion_disables_transitions_in_desktop_css(self) -> None:
        theme_dir = FIXTURES_DIR / "tokyo-night"
        with theme_env(theme_dir, 0, reduce_motion=True):
            st = tokens_mod.resolve_state()
            css4, css3 = css_mod.generate_gtk4_css(st), css_mod.generate_gtk3_css(st)
        with theme_env(theme_dir, 0):
            st = tokens_mod.resolve_state()
            plain4, plain3 = css_mod.generate_gtk4_css(st), css_mod.generate_gtk3_css(st)
        for css in (css4, css3):
            self.assertTrue(css.rstrip().endswith("* { transition: none; animation: none; }"))
        for css in (plain4, plain3):
            self.assertNotIn("transition: none; animation: none;", css)
        for version, css in (("3.0", css3), ("4.0", css4)):
            res = subprocess.run(
                [sys.executable, "-c", PARSE_CHECK, version],
                input=css, capture_output=True, text=True, timeout=60,
            )
            if res.returncode == 77:
                continue
            self.assertEqual(res.returncode, 0, f"GTK {version}: {res.stdout}{res.stderr}")


if __name__ == "__main__":
    unittest.main()
