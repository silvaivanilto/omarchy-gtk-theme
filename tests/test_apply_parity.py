#!/usr/bin/env python3
"""Unit and token-parity tests for bin/omarchy-gtk-apply."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
APPLY_PATH = ROOT / "bin" / "omarchy-gtk-apply"
FIXTURES_DIR = ROOT / "tests" / "fixtures" / "themes"
EXPECTED_DIR = ROOT / "tests" / "fixtures" / "expected"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from omarchy_gtk import cli, css, desktop, icons, libreoffice, tokens, watch  # noqa: E402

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
        self.assertEqual(tokens._parse_color_token("#abc"), (0xAA, 0xBB, 0xCC, 1.0))
        self.assertEqual(tokens._parse_color_token("#7aa2f7"), (0x7A, 0xA2, 0xF7, 1.0))
        c = tokens._parse_color_token("#7aa2f780")
        self.assertIsNotNone(c)
        self.assertAlmostEqual(c[3], 0x80 / 255.0, places=4)
        c2 = tokens._parse_color_token("0x80ff0000")
        self.assertIsNotNone(c2)
        self.assertEqual(c2[:3], (255, 0, 0))
        self.assertAlmostEqual(c2[3], 0x80 / 255.0, places=4)
        self.assertEqual(tokens._parse_color_token("rgb(33ccff)"), (0x33, 0xCC, 0xFF, 1.0))
        c3 = tokens._parse_color_token("rgba(33ccffee)")
        self.assertIsNotNone(c3)
        self.assertEqual(c3[:3], (0x33, 0xCC, 0xFF))
        self.assertAlmostEqual(c3[3], 0xEE / 255.0, places=4)
        self.assertEqual(tokens._parse_color_token("rgb(1, 2, 3)"), (1, 2, 3, 1.0))
        self.assertEqual(tokens._parse_color_token("rgba(1, 2, 3, 0.5)"), (1, 2, 3, 0.5))
        self.assertIsNone(tokens._parse_color_token("rgba(1, 2, 3, .)"))
        self.assertIsNone(tokens._parse_color_token("rgba(1, 2, 3)"))
        self.assertIsNone(tokens._parse_color_token("rgb(33ccffee)"))
        self.assertIsNone(tokens._parse_color_token("accent"))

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
            self.assertEqual(tokens._hypr_socket_path(".socket.sock"), str(newer / ".socket.sock"))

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
                st = tokens.resolve_state()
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
        fam, fpath = tokens._resolve_font_info("monospace")
        if fpath is None or fpath.suffix.lower() not in (".ttf", ".otf"):
            self.skipTest("System monospace font is not TTF/OTF")
        ratio = tokens._ttf_line_height_ratio(fpath)
        self.assertIsNotNone(ratio)
        assert ratio is not None
        self.assertGreaterEqual(ratio, 0.8)
        self.assertLess(ratio, 3.0)
        tokens._LINE_HEIGHT_CACHE.pop(fam, None)
        tokens._FONT_FILE_CACHE[fam] = fpath
        self.assertAlmostEqual(tokens._font_line_height_ratio(fam), ratio, places=6)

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
                    rc = proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2)
                    rc = -1
                if proc.stderr:
                    proc.stderr.close()
            self.assertEqual(rc, 0, "watcher must exit cleanly with code 0 on SIGTERM")

    def test_apply_and_uninstall_in_temp_config(self) -> None:
        theme_dir = FIXTURES_DIR / "tokyo-night"
        with tempfile.TemporaryDirectory() as tmp, theme_env(theme_dir, 8):
            st = tokens.resolve_state()
            gtk4_dir = Path(tmp) / "gtk-4.0"
            gtk3_dir = Path(tmp) / "gtk-3.0"
            desktop.apply_state(st, gtk4_dir, gtk3_dir, "test", quiet=True)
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
            desktop.update_import_block(gtk4_dir / "gtk.css", "", uninstall=True)
            self.assertFalse((gtk4_dir / "gtk.css").exists())

    def test_syncs_font_icons_and_color_scheme_to_settings_ini(self) -> None:
        theme_dir = FIXTURES_DIR / "tokyo-night"
        with tempfile.TemporaryDirectory() as tmp, theme_env(theme_dir, 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Adwaita", "OMARCHY_GTK_FONT_FAMILY": "Test Mono"}
        ):
            gtk4_dir = Path(tmp) / "gtk-4.0"
            gtk4_dir.mkdir()
            (gtk4_dir / "settings.ini").write_text("[Settings]\ngtk-decoration-layout=:\n")
            desktop.apply_state(tokens.resolve_state(), gtk4_dir, Path(tmp) / "gtk-3.0", "test", quiet=True)
            ini = (gtk4_dir / "settings.ini").read_text()
            self.assertIn("gtk-font-name=Test Mono 9", ini)
            self.assertIn("gtk-icon-theme-name=Adwaita", ini)
            self.assertIn("gtk-application-prefer-dark-theme=1", ini)
            self.assertIn("gtk-decoration-layout=:", ini)
            desktop.sync_gtk_settings_ini(gtk4_dir, None)
            self.assertEqual((gtk4_dir / "settings.ini").read_text().strip(), "[Settings]\ngtk-decoration-layout=:")
            # Duplicate keys in user-edited settings.ini must not crash sync_gtk_settings_ini
            (gtk4_dir / "settings.ini").write_text("[Settings]\ngtk-font-name=Old 10\ngtk-font-name=Other 11\n")
            desktop.sync_gtk_settings_ini(gtk4_dir, {"gtk-font-name": "Test Mono 9", "gtk-icon-theme-name": "Adwaita", "gtk-application-prefer-dark-theme": "1", "gtk-enable-animations": "1"})
            self.assertIn("gtk-font-name=Test Mono 9", (gtk4_dir / "settings.ini").read_text())
            # Uninstalling when [Settings] becomes empty must keep unrelated sections intact
            (gtk4_dir / "settings.ini").write_text("[Settings]\ngtk-font-name=Test Mono 9\n\n[Custom]\nfoo=bar\n")
            desktop.sync_gtk_settings_ini(gtk4_dir, None)
            self.assertTrue((gtk4_dir / "settings.ini").is_file())
            self.assertEqual((gtk4_dir / "settings.ini").read_text().strip(), "[Custom]\nfoo=bar")

    def test_sync_symbolic_folder_icons_for_yaru_theme(self) -> None:
        if not Path("/usr/share/icons/Yaru-blue-dark/index.theme").is_file():
            self.skipTest("Yaru-blue-dark not installed")
        theme_dir = FIXTURES_DIR / "tokyo-night"
        with tempfile.TemporaryDirectory() as tmp, theme_env(theme_dir, 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Yaru-blue-dark"}
        ):
            data_home = Path(tmp)
            st = tokens.resolve_state()
            self.assertTrue(icons.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            for sub in ("16x16/places", "24x24/places", "48x48/places"):
                self.assertTrue((data_home / "icons/Yaru-blue-dark" / sub / "folder.svg").is_file(), sub)
                self.assertTrue((data_home / "icons/Yaru-blue-dark" / sub / "user-home-symbolic.svg").is_file(), sub)
                self.assertTrue((data_home / "icons/Yaru-blue-dark" / sub / "inode-directory.svg").is_file(), sub)
                self.assertTrue((data_home / "icons/Yaru-blue-dark" / sub / "folder-open.svg").is_file(), sub)
            self.assertTrue(icons.sync_symbolic_folder_icons(st, data_home, uninstall=True))
            self.assertFalse((data_home / "icons/Yaru-blue-dark").exists())

    def test_reduced_motion_turns_off_animations_and_transitions(self) -> None:
        """Hyprland's animations off (`omarchy toggle animations`) reach GTK: no animations, no state transitions."""
        nord = FIXTURES_DIR / "nord"
        for reduce, enabled, duration in ((False, "1", "120ms"), (True, "0", "0ms")):
            with theme_env(nord, 0, reduce_motion=reduce):
                st = tokens.resolve_state()
                self.assertEqual(st["tokens"]["motion"]["fast"], 120, "motion tokens stay nominal (omarchy-ui's canonical JSON)")
                self.assertEqual(desktop.desktop_settings(st)["gtk-enable-animations"], enabled)
                for name, text in (("gtk3", css.generate_gtk3_css(st)), ("gtk4", css.generate_gtk4_css(st))):
                    self.assertIn(f"transition-duration: {duration}; transition-timing-function: cubic-bezier(0.23, 1, 0.32, 1);", text, name)
        with tempfile.TemporaryDirectory() as tmp:
            values = {"gtk-font-name": "Test Mono 9", "gtk-icon-theme-name": "Adwaita", "gtk-application-prefer-dark-theme": "1", "gtk-enable-animations": "0"}
            desktop.sync_gtk_settings_ini(Path(tmp), values)
            self.assertIn("gtk-enable-animations=0", (Path(tmp) / "settings.ini").read_text())
            desktop.sync_gtk_settings_ini(Path(tmp), None)
            self.assertFalse((Path(tmp) / "settings.ini").exists(), "uninstall removes the synced key too")

    def test_tokens_match_omarchy_ui_resolver(self) -> None:
        """Every token omarchy-ui's resolver also produces is identical, for every fixture at radius 0 and 8.

        Optional: runs when omarchy-ui's `omarchy-theme` CLI is found ($OMARCHY_UI_THEME_CLI, PATH, or a sibling
        ../omarchy-ui build), so an upstream change to the token rules shows up here. The theme never depends on it."""
        cli_path = os.environ.get("OMARCHY_UI_THEME_CLI") or shutil.which("omarchy-theme")
        sibling = ROOT.parent / "omarchy-ui" / "target" / "release" / "omarchy-theme"
        if not cli_path and sibling.is_file():
            cli_path = str(sibling)
        if not cli_path:
            self.skipTest("omarchy-ui's omarchy-theme CLI not found")

        def flat(d: object, prefix: str = "") -> dict[str, object]:
            if isinstance(d, dict):
                out: dict[str, object] = {}
                for k, v in d.items():
                    out.update(flat(v, f"{prefix}.{k}" if prefix else k))
                return out
            return {prefix: d}

        diffs: list[str] = []
        for theme_dir in fixture_themes():
            for radius in (0, 8):
                for reduce in (False, True):
                    env = {
                        k: v for k, v in os.environ.items() if not k.startswith(("OMARCHY_UI_", "OMARCHY_GTK_"))
                    } | {
                        "OMARCHY_UI_THEME_DIR": str(theme_dir),
                        "OMARCHY_UI_ROUNDING": str(radius),
                        "OMARCHY_UI_REDUCE_MOTION": "1" if reduce else "0",
                        "OMARCHY_UI_FONT_FAMILY": "monospace",
                    }
                    run = subprocess.run([cli_path, "--compact"], capture_output=True, text=True, env=env, timeout=30, check=True)
                    theirs = flat(json.loads(run.stdout))
                    with theme_env(theme_dir, radius, reduce_motion=reduce):
                        ours = flat(tokens.resolve_state()["tokens"])
                    for key in sorted(theirs.keys() & ours.keys()):
                        if key == "font.resolvedFamily":  # omarchy-ui resolves an overridden family through fc-match
                            continue
                        a, b = theirs[key], ours[key]
                        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, abs_tol=1e-9):
                            continue
                        if a != b:
                            diffs.append(f"{theme_dir.name} r={radius} reduce={reduce} {key}: omarchy-ui {a!r}, ours {b!r}")
        self.assertEqual(diffs[:20], [], f"{len(diffs)} token(s) differ from omarchy-ui")

    def test_desktop_settings_matches_icon_theme_to_mode(self) -> None:
        if not Path("/usr/share/icons/Yaru-blue-dark/index.theme").is_file():
            self.skipTest("Yaru-blue-dark not installed")
        dark_st = {
            "iconTheme": "Yaru-blue",
            "tokens": {"mode": "dark", "font": {"resolvedFamily": "monospace", "body": 12}},
        }
        light_st = {
            "iconTheme": "Yaru-blue-dark",
            "tokens": {"mode": "light", "font": {"resolvedFamily": "monospace", "body": 12}},
        }
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OMARCHY_GTK_ICON_THEME", None)
            self.assertEqual(desktop.desktop_settings(dark_st)["gtk-icon-theme-name"], "Yaru-blue-dark")
            self.assertEqual(desktop.desktop_settings(light_st)["gtk-icon-theme-name"], "Yaru-blue")
            if Path("/usr/share/icons/Papirus-Dark/index.theme").is_file():
                missing_dark = {**dark_st, "iconTheme": "NonExistent-Icon-Theme"}
                missing_light = {**light_st, "iconTheme": "NonExistent-Icon-Theme"}
                self.assertEqual(desktop.desktop_settings(missing_dark)["gtk-icon-theme-name"], "Papirus-Dark")
                self.assertEqual(desktop.desktop_settings(missing_light)["gtk-icon-theme-name"], "Papirus-Light")

    def test_papirus_theme_mode_and_folder_color_sync(self) -> None:
        if not Path("/usr/share/icons/Papirus-Dark/index.theme").is_file():
            self.skipTest("Papirus-Dark not installed")
        nord = FIXTURES_DIR / "nord"
        with tempfile.TemporaryDirectory() as tmp, theme_env(nord, 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Papirus-Dark"}
        ):
            data_home = Path(tmp)
            st = tokens.resolve_state()
            self.assertEqual(icons.nearest_papirus_folder_color(st["tokens"]["palette"]["accent"]), "nordic")
            self.assertTrue(icons.sync_symbolic_folder_icons(st, data_home, uninstall=False))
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
            self.assertTrue(icons.sync_symbolic_folder_icons(st, data_home, uninstall=True))
            self.assertFalse((data_home / "icons/Papirus-Dark").exists())

    def test_icon_sync_repairs_dangling_overlay_links(self) -> None:
        if not Path("/usr/share/icons/Papirus-Dark/index.theme").is_file():
            self.skipTest("Papirus-Dark not installed")
        with tempfile.TemporaryDirectory() as tmp, theme_env(FIXTURES_DIR / "nord", 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Papirus-Dark"}
        ):
            data_home = Path(tmp)
            st = tokens.resolve_state()
            self.assertTrue(icons.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            self.assertFalse(icons.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            folder_svg = data_home / "icons/Papirus-Dark/48x48/places/folder.svg"
            target = os.readlink(folder_svg)
            # Simulate an icon package update that removed the link's target.
            folder_svg.unlink()
            folder_svg.symlink_to(Path(tmp) / "gone/folder-nordic.svg")
            self.assertTrue(folder_svg.is_symlink() and not folder_svg.exists())
            self.assertTrue(icons.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            self.assertEqual(os.readlink(folder_svg), target)
            self.assertTrue(icons.sync_symbolic_folder_icons(st, data_home, uninstall=True))

    def test_watch_unit_is_session_bound_and_skips_missing_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_home = Path(tmp)
            cli.sync_watch_service(config_home, enable=True, quiet=True)
            unit = (config_home / "systemd/user" / cli.WATCH_UNIT).read_text()
            apply_bin = str(cli.BIN_DIR / "omarchy-gtk-apply")
            self.assertIn("PartOf=graphical-session.target\n", unit)
            self.assertIn(f"ConditionPathExists={apply_bin}\n", unit)
            self.assertIn(f'ExecStart="{apply_bin}" --watch --quiet\n', unit)
            cli.sync_watch_service(config_home, enable=False, quiet=True)
            self.assertFalse((config_home / "systemd/user" / cli.WATCH_UNIT).exists())
            # A literal `%` in the repository path is escaped from systemd's specifier expansion.
            with mock.patch.object(cli, "BIN_DIR", Path("/opt/100%/bin")):
                cli.sync_watch_service(config_home, enable=True, quiet=True)
            unit = (config_home / "systemd/user" / cli.WATCH_UNIT).read_text()
            self.assertIn("ConditionPathExists=/opt/100%%/bin/omarchy-gtk-apply\n", unit)
            self.assertIn('ExecStart="/opt/100%%/bin/omarchy-gtk-apply" --watch --quiet\n', unit)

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
                    css3 = css.generate_gtk3_css(tokens.resolve_state())
                    lo_css = css.generate_libreoffice_css(tokens.resolve_state())
                    xp_css = css.generate_xdg_portal_css(tokens.resolve_state())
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
            css3 = css.generate_gtk3_css(tokens.resolve_state())
        self.assertIn("border-radius: 8px; font-size: 12px;", css3)
        self.assertIn("-gtk-icon-style: symbolic;", css3)

        provider = Gtk.CssProvider()
        provider.load_from_data(css3.encode("utf-8"))

        def probe(path_items: list[tuple[str, list[str]]], state: int) -> tuple[tuple[int, int, int, int], float]:
            import warnings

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

        # Vertical linked button groups join into one block (no gap, outer corners only); border widths stay reserved, and only
        # the lower of two stacked disabled buttons hides its top border (one divider, not two lines)
        def linked_vertical(index: int, count: int, disabled: tuple[int, ...] = (), node: str = "box") -> tuple[int, int, int, float]:
            box = Gtk.WidgetPath()
            pos = box.append_type(Gtk.Box.__gtype__)
            box.iter_set_object_name(pos, node)
            box.iter_add_class(pos, "linked")
            box.iter_add_class(pos, "vertical")
            siblings = Gtk.WidgetPath()
            for k in range(count):
                pos = siblings.append_type(Gtk.Button.__gtype__)
                siblings.iter_set_object_name(pos, "button")
                if k in disabled:
                    siblings.iter_set_state(pos, Gtk.StateFlags.INSENSITIVE)
            box.append_with_siblings(siblings, index)
            ctx = Gtk.StyleContext()
            ctx.set_path(box)
            ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
            st = Gtk.StateFlags.INSENSITIVE if index in disabled else Gtk.StateFlags.NORMAL
            ctx.set_state(st)
            top_alpha = ctx.get_property("border-top-color", st).alpha
            return ctx.get_margin(st).top, ctx.get_border(st).top, ctx.get_property("border-radius", st), top_alpha

        # (margin-top, border-top width, top-left radius, ...)
        self.assertEqual(linked_vertical(0, 3)[:3], (0, 1, 8), "first button of a vertical linked group: top corners rounded")
        self.assertEqual(linked_vertical(1, 3)[:3], (0, 1, 0), "middle button: no gap, border width kept")
        self.assertEqual(linked_vertical(2, 3)[:3], (0, 1, 0), "last button: square top corners")
        self.assertEqual(linked_vertical(0, 1)[:3], (0, 1, 8), "lone button keeps all corners")
        self.assertEqual(linked_vertical(1, 3, disabled=(0, 1))[3], 0, "disabled under disabled: top border hidden (single divider)")
        self.assertGreater(linked_vertical(1, 3, disabled=(1,))[3], 0, "disabled under an enabled button keeps its top border")
        # vertical stack switchers are tabs (50-lists-navigation.css): they keep the tab radius and the s_xxs gap, not the block shape
        for k in range(3):
            self.assertEqual(linked_vertical(k, 3, node="stackswitcher")[::2], (0 if k == 0 else 2, 4), f"vertical stackswitcher button {k}")
        after = Gtk.WidgetPath()
        group = Gtk.WidgetPath()
        pos = group.append_type(Gtk.Box.__gtype__)
        group.iter_set_object_name(pos, "box")
        group.iter_add_class(pos, "linked")
        group.iter_add_class(pos, "vertical")
        group.iter_set_object_name(group.append_type(Gtk.Button.__gtype__), "button")
        after.append_type(Gtk.Box.__gtype__)
        after.append_with_siblings(group, 1)
        after_ctx = Gtk.StyleContext()
        after_ctx.set_path(after)
        after_ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.assertGreater(after_ctx.get_margin(Gtk.StateFlags.NORMAL).top, 0, "button right after a vertical linked group touches it")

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
            lo_css = css.generate_libreoffice_css(tokens.resolve_state())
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
        self.assertIn("box#combobox > entry:not(:only-child) + button.combo:disabled {", lo_css)
        self.assertIn("border-image: none; border-left-width: 0;", lo_css)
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

        # LibreOffice updateSettings() probes synthetic GtkTextView.view:selected without CSS object_name
        # and drops alpha from background-color for HighlightColor / AccentColor (e.g. Calc active headers).
        import warnings

        wp_lo_hl = Gtk.WidgetPath()
        wp_lo_hl.append_type(Gtk.TextView.__gtype__)
        wp_lo_hl.iter_add_class(-1, "view")
        ctx_lo_hl = Gtk.StyleContext()
        ctx_lo_hl.set_path(wp_lo_hl)
        ctx_lo_hl.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        ctx_lo_hl.add_provider(lo_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        ctx_lo_hl.set_state(Gtk.StateFlags.SELECTED)
        lo_hl_fg = ctx_lo_hl.get_color(Gtk.StateFlags.SELECTED)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            lo_hl_bg = ctx_lo_hl.get_background_color(Gtk.StateFlags.SELECTED)
        self.assertEqual(round(lo_hl_bg.alpha, 3), 1.0)
        lo_hl_bg_t = (round(lo_hl_bg.red * 255), round(lo_hl_bg.green * 255), round(lo_hl_bg.blue * 255), 1.0)
        lo_hl_fg_t = (round(lo_hl_fg.red * 255), round(lo_hl_fg.green * 255), round(lo_hl_fg.blue * 255), 1.0)
        self.assertGreaterEqual(tokens.contrast_ratio(lo_hl_bg_t, lo_hl_fg_t), 4.5)
        # Real treeview.view:selected keeps Omarchy translucent tinted highlight
        tv_ctx = Gtk.StyleContext()
        tv_wp = Gtk.WidgetPath()
        p_tv = tv_wp.append_type(Gtk.TreeView.__gtype__)
        tv_wp.iter_set_object_name(p_tv, "treeview")
        tv_wp.iter_add_class(p_tv, "view")
        tv_ctx.set_path(tv_wp)
        tv_ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        tv_ctx.set_state(Gtk.StateFlags.SELECTED)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            tv_bg = tv_ctx.get_background_color(Gtk.StateFlags.SELECTED)
        self.assertLess(tv_bg.alpha, 0.5)

        # LibreOffice Calc inputbar: scrolledwindow#monoborder matches entry border (normal_border),
        # scrollbar slider min-height is 0 so bottom border is not clipped in single-line mode,
        # and button.small-button restores LibreOffice's compact 0-padding/0-border sizing.
        wp_mono = Gtk.WidgetPath()
        p_mono = wp_mono.append_type(Gtk.ScrolledWindow.__gtype__)
        wp_mono.iter_set_object_name(p_mono, "scrolledwindow")
        wp_mono.iter_set_name(p_mono, "monoborder")
        wp_mono.iter_add_class(p_mono, "frame")
        ctx_mono = Gtk.StyleContext()
        ctx_mono.set_path(wp_mono)
        ctx_mono.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        ctx_mono.add_provider(lo_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        ctx_mono.set_state(Gtk.StateFlags.NORMAL)
        mono_b = ctx_mono.get_border(Gtk.StateFlags.NORMAL)
        mono_bc = ctx_mono.get_property("border-top-color", Gtk.StateFlags.NORMAL)
        self.assertEqual((mono_b.top, mono_b.right, mono_b.bottom, mono_b.left), (1, 1, 1, 1))
        self.assertGreaterEqual(round(mono_bc.alpha, 2), 0.35)

        wp_small = Gtk.WidgetPath()
        p_small = wp_small.append_type(Gtk.Button.__gtype__)
        wp_small.iter_set_object_name(p_small, "button")
        wp_small.iter_add_class(p_small, "small-button")
        wp_small.iter_add_class(p_small, "flat")
        ctx_small = Gtk.StyleContext()
        ctx_small.set_path(wp_small)
        ctx_small.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        ctx_small.add_provider(lo_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        for st_flag in (Gtk.StateFlags.NORMAL, Gtk.StateFlags.INSENSITIVE):
            ctx_small.set_state(st_flag)
            sm_b = ctx_small.get_border(st_flag)
            sm_p = ctx_small.get_padding(st_flag)
            self.assertEqual((sm_b.top, sm_b.right, sm_b.bottom, sm_b.left), (0, 0, 0, 0))
            self.assertEqual((sm_p.top, sm_p.right, sm_p.bottom, sm_p.left), (0, 0, 0, 0))

        # scrolledwindow#monoborder uses opaque field_bg (no double-composited inner halo around sc_input_window)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            mono_bg = ctx_mono.get_background_color(Gtk.StateFlags.NORMAL)
        self.assertEqual(round(mono_bg.alpha, 3), 1.0)

        # button.small-button.image-button.popup (e.g. Writer hfmenubutton.ui) stays compact,
        # while StartCenter mbActions (button.image-button.popup without .small-button) aligns to entry_h.
        wp_hf = Gtk.WidgetPath()
        p_hf = wp_hf.append_type(Gtk.MenuButton.__gtype__)
        wp_hf.iter_set_object_name(p_hf, "button")
        for cls in ("popup", "flat", "image-button", "toggle", "small-button"):
            wp_hf.iter_add_class(p_hf, cls)
        ctx_hf = Gtk.StyleContext()
        ctx_hf.set_path(wp_hf)
        ctx_hf.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        ctx_hf.add_provider(lo_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        ctx_hf.set_state(Gtk.StateFlags.NORMAL)
        self.assertEqual(ctx_hf.get_property("min-height", Gtk.StateFlags.NORMAL), 0)
        self.assertEqual(ctx_hf.get_padding(Gtk.StateFlags.NORMAL).top, 0)

        # LibreOffice Sidebar inline toolbars (toolbar.small-button & scrolledwindow viewport toolbar) stay borderless
        sb_tb1_b, _ = probe_lo([("toolbar", ["horizontal", "small-button"])], Gtk.StateFlags.NORMAL)
        sb_tb2_b, _ = probe_lo([("scrolledwindow", []), ("viewport", []), ("toolbar", [])], Gtk.StateFlags.NORMAL)
        self.assertEqual((sb_tb1_b.top, sb_tb1_b.right, sb_tb1_b.bottom, sb_tb1_b.left), (0, 0, 0, 0))
        self.assertEqual((sb_tb2_b.top, sb_tb2_b.right, sb_tb2_b.bottom, sb_tb2_b.left), (0, 0, 0, 0))

        # Combobox popup treeview must NOT tint the entire popup on :focus (only :selected rows get accent_fill)
        wp_pop = Gtk.WidgetPath()
        for gt, nm, wn, clss in [
            (Gtk.Window.__gtype__, "window", "gtk-combobox-popup-window", []),
            (Gtk.ScrolledWindow.__gtype__, "scrolledwindow", None, ["frame"]),
            (Gtk.TreeView.__gtype__, "treeview", None, ["view"]),
        ]:
            p = wp_pop.append_type(gt)
            wp_pop.iter_set_object_name(p, nm)
            if wn:
                wp_pop.iter_set_name(p, wn)
            for c in clss:
                wp_pop.iter_add_class(p, c)
        ctx_pop = Gtk.StyleContext()
        ctx_pop.set_path(wp_pop)
        ctx_pop.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        ctx_pop.add_provider(lo_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            ctx_pop.set_state(Gtk.StateFlags.NORMAL)
            pop_norm_bg = ctx_pop.get_background_color(Gtk.StateFlags.NORMAL)
            ctx_pop.set_state(Gtk.StateFlags.FOCUSED)
            pop_foc_bg = ctx_pop.get_background_color(Gtk.StateFlags.FOCUSED)
            ctx_pop.set_state(Gtk.StateFlags.SELECTED)
            pop_sel_bg = ctx_pop.get_background_color(Gtk.StateFlags.SELECTED)
        self.assertEqual((round(pop_foc_bg.red, 3), round(pop_foc_bg.alpha, 3)), (round(pop_norm_bg.red, 3), 1.0))
        self.assertLess(pop_sel_bg.alpha, 0.5)

        # LibreOffice FieldColor (GtkTextView.view normal) is opaque pre-blended normal_fill,
        # and DarkShadowColor (GtkTextView.view:disabled color) is toned down from bright faint grey.
        ctx_lo_hl.set_state(Gtk.StateFlags.NORMAL)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            lo_fld_bg = ctx_lo_hl.get_background_color(Gtk.StateFlags.NORMAL)
        self.assertEqual(round(lo_fld_bg.alpha, 3), 1.0)
        ctx_lo_hl.set_state(Gtk.StateFlags.INSENSITIVE)
        lo_dsh = ctx_lo_hl.get_color(Gtk.StateFlags.INSENSITIVE)
        self.assertLess(round(lo_dsh.red * 255), 110)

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

        # Hovering a checked treeview column header keeps hover highlight (doesn't dim back to chrome_bg)
        _, hdr_norm_a = probe([("treeview", ["view"]), ("header", []), ("button", [])], Gtk.StateFlags.NORMAL)
        _, hdr_hov_a = probe([("treeview", ["view"]), ("header", []), ("button", [])], Gtk.StateFlags.PRELIGHT)
        _, hdr_ch_hov_a = probe(
            [("treeview", ["view"]), ("header", []), ("button", [])],
            Gtk.StateFlags.CHECKED | Gtk.StateFlags.PRELIGHT,
        )
        self.assertEqual(hdr_ch_hov_a, hdr_hov_a)
        self.assertNotEqual(hdr_ch_hov_a, hdr_norm_a)

    def test_contrast_fg_wcag_and_light_mode_chrome(self) -> None:
        for theme_dir in fixture_themes():
            with theme_env(theme_dir, 0):
                tk = tokens.resolve_state()["tokens"]
            pal = tk["palette"]
            fg = tokens.parse_hex_rgba(pal["foreground"])
            bg = tokens.parse_hex_rgba(pal["background"])
            for role in ("accent", "urgent", "success", "warning"):
                fill = tokens.parse_hex_rgba(pal[role])
                chosen = tokens.contrast_fg(fill, bg, fg)
                self.assertEqual(chosen[3], 1.0, f"{theme_dir.name} {role} fg must be opaque")
                self.assertGreaterEqual(
                    tokens.contrast_ratio(fill, chosen),
                    4.5,
                    f"{theme_dir.name} {role} contrast < 4.5",
                )
            derived = css._derived_chrome_colors(tk)
            knob_off = tokens.parse_hex_rgba(derived["knob_off"])
            chevron = tokens.parse_hex_rgba(derived["chevron"])
            if tk["mode"] == "light":
                self.assertGreater(tokens.relative_luminance(knob_off), tokens.relative_luminance(fg), theme_dir.name)
                self.assertGreater(tokens.relative_luminance(chevron), tokens.relative_luminance(fg), theme_dir.name)
            else:
                self.assertLessEqual(tokens.relative_luminance(knob_off), tokens.relative_luminance(fg), theme_dir.name)
                self.assertLessEqual(tokens.relative_luminance(chevron), tokens.relative_luminance(fg), theme_dir.name)

        # Translucent background must still yield an opaque contrast foreground.
        translucent_bg = (26, 27, 38, 0.5)
        self.assertEqual(tokens.contrast_fg((122, 162, 247, 1.0), translucent_bg, (169, 177, 214, 1.0))[3], 1.0)

    def test_gtk4_invariants_and_zero_dead_om_vars(self) -> None:
        import re

        tokyo = FIXTURES_DIR / "tokyo-night"
        with theme_env(tokyo, 8):
            css4 = css.generate_gtk4_css(tokens.resolve_state())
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
        import re

        tokyo = FIXTURES_DIR / "tokyo-night"
        with theme_env(tokyo, 0):
            st = tokens.resolve_state()
            orig_render = css._render_template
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
                    ("gtk4", css.generate_gtk4_css),
                    ("gtk3", css.generate_gtk3_css),
                    ("libreoffice", css.generate_libreoffice_css),
                    ("xdg-portal", css.generate_xdg_portal_css),
                ):
                    css._render_template = wrap(label)
                    fn(st)
            finally:
                css._render_template = orig_render

            self.assertEqual(unused_report, {}, f"Unused CSS template context keys: {unused_report}")

            css3 = css.generate_gtk3_css(st)
            lo3 = css.generate_libreoffice_css(st)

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
        self.assertTrue(watch._event_relevant("config_omarchy", "shell.toml"))
        self.assertTrue(watch._event_relevant("config_omarchy", "icons.theme"))
        self.assertFalse(watch._event_relevant("config_omarchy", "language"))
        self.assertFalse(watch._event_relevant("config_omarchy", "random-notes.txt"))
        self.assertTrue(watch._event_relevant("hypr", "looknfeel.conf"))
        self.assertFalse(watch._event_relevant("hypr", "hyprland.log"))
        self.assertTrue(watch._event_relevant("current", "theme"))
        self.assertFalse(watch._event_relevant("current", "wallpaper.jpg"))

        if not Path("/usr/share/icons/Papirus-Dark/index.theme").is_file():
            self.skipTest("Papirus-Dark not installed")
        nord = FIXTURES_DIR / "nord"
        with tempfile.TemporaryDirectory() as tmp, theme_env(nord, 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Papirus-Dark"}
        ):
            data_home = Path(tmp)
            st = tokens.resolve_state()
            self.assertTrue(icons.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            self.assertTrue((data_home / "icons" / icons.ICON_STAMP_NAME).is_file())
            # Second identical run hits the stamp fast path and reports no changes.
            self.assertFalse(icons.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            self.assertTrue(icons.sync_symbolic_folder_icons(st, data_home, uninstall=True))
            self.assertFalse((data_home / "icons" / icons.ICON_STAMP_NAME).exists())

    def test_scaled_font_thick_border_and_translucent_bg(self) -> None:
        import re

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
                st = tokens.resolve_state()
                css4 = css.generate_gtk4_css(st)
                css3 = css.generate_gtk3_css(st)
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
                css4_r0 = css.generate_gtk4_css(tokens.resolve_state())
            self.assertIn("border-image: linear-gradient(135deg, var(--om-hover-border-0), var(--om-hover-border-1)) 1;", css4_r0)

            # Extreme border widths must never emit negative min-width/min-height values
            (tdir / "shell.toml").write_text("[controls]\nnormal-border-width = 20\nnormal-fill-alpha = 0.3\n")
            with theme_env(tdir, 0, reduce_motion=True):
                st_big = tokens.resolve_state()
                css4_big = css.generate_gtk4_css(st_big)
                css3_big = css.generate_gtk3_css(st_big)
            # 0.3 * 255 = 76.5 -> half-up 77 (0x4d), matching JS Math.round()
            self.assertTrue(st_big["tokens"]["controls"]["normal"]["fill"].endswith("4d"))
            self.assertNotIn("min-width: -", css4_big)
            self.assertNotIn("min-height: -", css4_big)
            self.assertNotIn("min-width: -", css3_big)
            self.assertNotIn("min-height: -", css3_big)

            # Disabled inputs must suppress gradient border-image even at radius=0
            (tdir / "shell.toml").write_text('[controls]\nnormal-border = "accent foreground 45deg"\n')
            with theme_env(tdir, 0, reduce_motion=True):
                st_grad = tokens.resolve_state()
                css4_grad = css.generate_gtk4_css(st_grad)
                css3_grad = css.generate_gtk3_css(st_grad)
            dis3 = next(l for l in css3_grad.splitlines() if l.startswith("entry:disabled, spinbutton:disabled {"))
            dis4 = next(l for l in css4_grad.splitlines() if l.startswith("entry:disabled, spinbutton:disabled,"))
            self.assertIn("linear-gradient", css3_grad)
            self.assertTrue(dis3.endswith("border-image: none; }"), dis3)
            self.assertTrue(dis4.endswith("border-image: none; filter: none; }"), dis4)

            # Non-finite or invalid numeric env/toml values must fall back safely without crashing
            (tdir / "shell.toml").write_text(
                '[font]\nbase-size = nan\ncaption = inf\n[spacing]\nscale = -inf\nmd = nan\n'
                '[controls]\nnormal-fill-alpha = nan\nnormal-border-width = nan\nnormal-border-width-top = inf\n'
            )
            with mock.patch.dict(os.environ, {"OMARCHY_GTK_THEME_DIR": str(tdir), "OMARCHY_GTK_ROUNDING": "notanumber"}):
                st_bad = tokens.resolve_state()
            self.assertEqual(st_bad["tokens"]["radius"], 0)
            self.assertEqual(st_bad["tokens"]["font"]["baseSize"], 12)
            self.assertEqual(st_bad["tokens"]["spacing"]["scale"], 1.0)

    def test_symlinked_hook_and_symbolic_icon_subdir_filter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / "config"
            data = root / "data"
            cli.sync_omarchy_hooks(cfg, uninstall=False)
            hook = cfg / "omarchy/hooks/theme-set.d/omarchy-gtk-hook"
            self.assertTrue(hook.is_symlink())
            env = {k: v for k, v in os.environ.items() if not k.startswith(("OMARCHY_GTK_", "OMARCHY_UI_"))}
            env.update(
                {
                    "XDG_CONFIG_HOME": str(cfg),
                    "XDG_DATA_HOME": str(data),
                    "OMARCHY_GTK_THEME_DIR": str(FIXTURES_DIR / "tokyo-night"),
                    "OMARCHY_GTK_ROUNDING": "0",
                    "OMARCHY_GTK_SYNC_SETTINGS": "0",
                }
            )
            res = subprocess.run([str(hook)], env=env, capture_output=True, text=True, timeout=10, check=False)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertTrue((cfg / "gtk-4.0/omarchy.css").is_file())
            self.assertTrue((cfg / "gtk-3.0/omarchy.css").is_file())

            # _theme_icon_subdirs must exclude top-level symbolic/places as well as 16x16/symbolic/places
            fake_theme = data / "icons/FakeSym"
            fake_theme.mkdir(parents=True)
            (fake_theme / "index.theme").write_text(
                "[Icon Theme]\n"
                "Directories=16x16/places,symbolic/places,16x16/symbolic/places,16x16/symbolic-up-to-20/devices,symbolic/devices,24x24/devices\n"
            )
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(data)}):
                places, _, devices, _ = icons._theme_icon_subdirs("FakeSym")
            self.assertEqual(places, ["16x16/places"])
            self.assertEqual(devices, ["24x24/devices"])

    def test_symlinked_user_config_is_written_through_and_kept(self) -> None:
        """Dotfile managers symlink gtk.css / settings.ini: the link must survive apply and uninstall."""
        with tempfile.TemporaryDirectory() as tmp, theme_env(FIXTURES_DIR / "nord", 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Adwaita"}
        ):
            root = Path(tmp)
            dots = root / "dotfiles"
            dots.mkdir()
            (dots / "gtk.css").write_text("/* mine */\n")
            (dots / "settings.ini").write_text("[Settings]\ngtk-decoration-layout=:\n")
            gtk3_dir = root / "gtk-3.0"
            gtk3_dir.mkdir()
            (gtk3_dir / "gtk.css").symlink_to(dots / "gtk.css")
            (gtk3_dir / "settings.ini").symlink_to(dots / "settings.ini")

            desktop.apply_state(tokens.resolve_state(), root / "gtk-4.0", gtk3_dir, "test", quiet=True)
            self.assertTrue((gtk3_dir / "gtk.css").is_symlink())
            self.assertTrue((gtk3_dir / "settings.ini").is_symlink())
            self.assertIn('@import url("omarchy.css");', (dots / "gtk.css").read_text())
            self.assertIn("/* mine */", (dots / "gtk.css").read_text())
            self.assertIn("gtk-icon-theme-name=Adwaita", (dots / "settings.ini").read_text())
            # A second run with nothing new must not rewrite anything.
            self.assertFalse(desktop.update_import_block(gtk3_dir / "gtk.css", '@import url("omarchy.css");\n@import url("omarchy-libreoffice.css");\n@import url("omarchy-xdg-portal.css");', uninstall=False))

            desktop.update_import_block(gtk3_dir / "gtk.css", "", uninstall=True)
            self.assertTrue((gtk3_dir / "gtk.css").is_symlink())
            self.assertEqual((dots / "gtk.css").read_text(), "/* mine */\n")
            # Emptied files keep the link and get an empty target instead of being deleted.
            (dots / "gtk.css").write_text("")
            desktop.update_import_block(gtk3_dir / "gtk.css", "x", uninstall=False)
            desktop.update_import_block(gtk3_dir / "gtk.css", "", uninstall=True)
            self.assertTrue((gtk3_dir / "gtk.css").is_symlink())
            self.assertEqual((dots / "gtk.css").read_text(), "")

    def test_icon_overlay_never_touches_files_it_did_not_create(self) -> None:
        if not Path("/usr/share/icons/Papirus-Dark/index.theme").is_file():
            self.skipTest("Papirus-Dark not installed")
        with tempfile.TemporaryDirectory() as tmp, theme_env(FIXTURES_DIR / "nord", 0):
            data_home = Path(tmp)
            icons_root = data_home / "icons"
            # A real, user-installed icon theme (has index.theme) and a hand-made overlay file.
            user_theme = icons_root / "MyTheme/48x48/places"
            user_theme.mkdir(parents=True)
            (icons_root / "MyTheme/index.theme").write_text("[Icon Theme]\nName=MyTheme\nDirectories=48x48/places\n")
            (user_theme / "folder.svg").write_text("<svg id='mine'/>")
            (user_theme / "user-home.svg").write_text("<svg id='mine'/>")
            user_papirus = icons_root / "Papirus/48x48/places"
            user_papirus.mkdir(parents=True)
            (icons_root / "Papirus/index.theme").write_text("[Icon Theme]\nName=Papirus\nDirectories=48x48/places\n")
            (user_papirus / "folder-blue.svg").write_text("<svg id='mine'/>")
            handmade = icons_root / "Papirus-Dark/48x48/places/my-custom.svg"
            handmade.parent.mkdir(parents=True)
            handmade.write_text("<svg id='mine'/>")
            mine = sorted(str(p) for p in icons_root.rglob("*.svg"))

            for icon_theme in ("Papirus-Dark", "Adwaita", "Papirus-Dark"):
                with mock.patch.dict(os.environ, {"OMARCHY_GTK_ICON_THEME": icon_theme}):
                    icons.sync_symbolic_folder_icons(tokens.resolve_state(), data_home)
                for path in mine:
                    self.assertEqual(Path(path).read_text(), "<svg id='mine'/>", path)
            self.assertTrue((icons_root / "Papirus-Dark/48x48/places/folder.svg").is_symlink())
            self.assertFalse((icons_root / "Adwaita").exists(), "switching back must remove the Adwaita overlay")

            stamp = json.loads((icons_root / icons.ICON_STAMP_NAME).read_text())
            self.assertEqual(stamp["v"], icons.ICON_STAMP_VERSION)
            self.assertNotIn("Papirus-Dark/48x48/places/my-custom.svg", stamp["files"])
            self.assertFalse(any(f.startswith(("MyTheme/", "Papirus/")) for f in stamp["files"]))

            self.assertTrue(icons.sync_symbolic_folder_icons({}, data_home, uninstall=True))
            self.assertEqual(sorted(str(p) for p in icons_root.rglob("*.svg")), mine)

    def test_icon_overlay_migrates_legacy_stamp_only_in_overlay_dirs(self) -> None:
        if not Path("/usr/share/icons/Papirus-Dark/index.theme").is_file():
            self.skipTest("Papirus-Dark not installed")
        with tempfile.TemporaryDirectory() as tmp, theme_env(FIXTURES_DIR / "nord", 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Papirus-Dark"}
        ):
            icons_root = Path(tmp) / "icons"
            stale = icons_root / "Adwaita/16x16/places/folder.svg"
            stale.parent.mkdir(parents=True)
            stale.write_text("<svg id='old-overlay'/>")
            real = icons_root / "Real/16x16/places/folder.svg"
            real.parent.mkdir(parents=True)
            real.write_text("<svg id='real'/>")
            (icons_root / "Real/index.theme").write_text("[Icon Theme]\nName=Real\n")
            (icons_root / icons.ICON_STAMP_NAME).write_text(json.dumps({"v": 4, "iconTheme": "Adwaita"}))

            self.assertTrue(icons.sync_symbolic_folder_icons(tokens.resolve_state(), Path(tmp)))
            self.assertFalse(stale.exists(), "v4 overlays are cleaned up on migration")
            self.assertEqual(real.read_text(), "<svg id='real'/>")
            self.assertEqual(json.loads((icons_root / icons.ICON_STAMP_NAME).read_text())["v"], icons.ICON_STAMP_VERSION)

    def test_gtk_font_points_stay_anchored_when_text_size_grows(self) -> None:
        """`omarchy display text size` scales pt fonts via text-scaling-factor; font-name must not follow base-size too."""
        with tempfile.TemporaryDirectory() as tmp:
            theme = Path(tmp) / "big-text"
            shutil.copytree(FIXTURES_DIR / "tokyo-night", theme)
            shell = theme / "shell.toml"
            shell.write_text(shell.read_text().replace("base-size = 12", "base-size = 16"))
            with theme_env(theme, 0), mock.patch.dict(os.environ, {"OMARCHY_GTK_FONT_FAMILY": "Test Mono", "OMARCHY_GTK_ICON_THEME": "Adwaita"}):
                st = tokens.resolve_state()
            self.assertEqual(st["tokens"]["font"]["body"], 16)
            self.assertIn("font-size: 16px", css.generate_gtk4_css(st))
            self.assertEqual(desktop.desktop_settings(st)["gtk-font-name"], "Test Mono 9")

    def test_icon_lookup_honors_xdg_data_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sys_icons = Path(tmp) / "share/icons/OnlyHere"
            sys_icons.mkdir(parents=True)
            (sys_icons / "index.theme").write_text("[Icon Theme]\nName=OnlyHere\nDirectories=32x32/places\n")
            with mock.patch.dict(os.environ, {"XDG_DATA_DIRS": str(Path(tmp) / "share"), "XDG_DATA_HOME": str(Path(tmp) / "home")}):
                self.assertTrue(icons.icon_theme_installed("OnlyHere"))
                self.assertEqual(icons._theme_icon_subdirs("OnlyHere")[0], ["32x32/places"])

    def test_hooks_and_watcher_are_mutually_exclusive_and_status_reports_them(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config"
            env = {k: v for k, v in os.environ.items() if not k.startswith(("OMARCHY_GTK_", "OMARCHY_UI_"))}
            env.update(
                {
                    "XDG_CONFIG_HOME": str(cfg),
                    "XDG_DATA_HOME": str(Path(tmp) / "data"),
                    "OMARCHY_GTK_THEME_DIR": str(FIXTURES_DIR / "nord"),
                    "OMARCHY_GTK_ROUNDING": "0",
                    "OMARCHY_GTK_SYNC_SETTINGS": "0",
                }
            )
            run = lambda *a: subprocess.run([sys.executable, str(APPLY_PATH), *a], env=env, capture_output=True, text=True, timeout=30, check=False)
            hook = cfg / "omarchy/hooks/theme-set.d/omarchy-gtk-hook"
            unit = cfg / "systemd/user/omarchy-gtk-watch.service"

            self.assertEqual(run("--quiet", "--install-hooks").returncode, 0)
            self.assertTrue(hook.is_symlink())
            self.assertEqual(run("--quiet", "--enable-watch").returncode, 0)
            self.assertTrue(unit.is_file())
            self.assertFalse(hook.exists() or hook.is_symlink(), "enabling the watcher removes the hooks")
            self.assertEqual(run("--quiet", "--install-hooks").returncode, 0)
            self.assertTrue(hook.is_symlink())
            self.assertFalse(unit.exists(), "installing hooks removes the watcher")
            self.assertNotEqual(run("--install-hooks", "--enable-watch").returncode, 0)

            status = run("--status")
            self.assertEqual(status.returncode, 0, status.stderr)
            self.assertIn("GTK 4 CSS: Generated from scratch by omarchy-gtk-apply for GTK 4: nord", status.stdout)
            self.assertIn("Hooks:     theme-set.d, font-set.d", status.stdout)
            self.assertIn("Watcher:   not installed", status.stdout)

    def test_style_css_matches_tokyo_night_gtk4_baseline(self) -> None:
        tokyo = FIXTURES_DIR / "tokyo-night"
        with theme_env(tokyo, 0), mock.patch.dict(os.environ, {"OMARCHY_GTK_FONT_FAMILY": "monospace"}):
            generated = css.generate_gtk4_css(tokens.resolve_state())
        baseline = (ROOT / "src" / "style.css").read_text(encoding="utf-8")
        self.assertEqual(generated, baseline)

    def test_tokens_match_reference_snapshots(self) -> None:
        """Resolved tokens must equal the snapshots stored in tests/fixtures/expected."""
        for theme_dir in fixture_themes():
            expected = json.loads((EXPECTED_DIR / f"{theme_dir.name}.json").read_text())
            for radius in (0, 8):
                with theme_env(theme_dir, radius, reduce_motion=True):
                    tk = tokens.resolve_state()["tokens"]
                ref = expected[str(radius)]
                ctx = f"{theme_dir.name} r={radius}"
                for key in ("mode", "radius", "palette", "roles"):
                    self.assertEqual(tk[key], ref[key], f"{ctx} {key}")
                for key, value in tk["font"].items():
                    if key == "resolvedFamily":  # depends on the machine's fontconfig
                        continue
                    self.assertEqual(value, ref["font"][key], f"{ctx} font.{key}")
                for key, value in tk["spacing"].items():
                    self.assertEqual(value, ref["spacing"][key], f"{ctx} spacing.{key}")
                for name in ("normal", "hover", "focus", "selected", "pressed", "selection"):
                    self.assertEqual(tk["controls"][name], ref["controls"][name], f"{ctx} controls.{name}")
                for name in ("popups", "tooltip", "menu"):
                    for key, value in tk["surfaces"][name].items():
                        self.assertEqual(value, ref["surfaces"][name][key], f"{ctx} surfaces.{name}.{key}")


LIBREOFFICE_UI_DIR = Path("/usr/lib/libreoffice/share/config/soffice.cfg")
# Whole modules for the shared VCL/SFX/file-picker/UI-utility dialogs, plus the most used Writer/Calc/Impress ones.
LIBREOFFICE_UI_MODULES = ("vcl", "sfx", "fps", "uui")
LIBREOFFICE_UI_FILES = (
    "cui/ui/optionsdialog.ui",
    "cui/ui/optgeneralpage.ui",
    "cui/ui/optviewpage.ui",
    "cui/ui/charnamepage.ui",
    "cui/ui/effectspage.ui",
    "cui/ui/paragalignpage.ui",
    "cui/ui/borderpage.ui",
    "cui/ui/numberingformatpage.ui",
    "cui/ui/specialcharacters.ui",
    "svx/ui/findreplacedialog.ui",
    "svx/ui/sidebarparagraph.ui",
    "svx/ui/sidebartextpanel.ui",
    "modules/swriter/ui/inserttable.ui",
)


def libreoffice_sample_ui_files() -> list[str]:
    """LibreOffice dialog .ui files checked by the color-leak test (empty when LibreOffice is not installed)."""
    if not LIBREOFFICE_UI_DIR.is_dir():
        return []
    files = [str(p) for module in LIBREOFFICE_UI_MODULES for p in sorted((LIBREOFFICE_UI_DIR / module / "ui").glob("*.ui"))]
    return files + [str(LIBREOFFICE_UI_DIR / rel) for rel in LIBREOFFICE_UI_FILES if (LIBREOFFICE_UI_DIR / rel).is_file()]


class LibreOfficeStartCenterTests(unittest.TestCase):
    """The Start Center thumbnail colors are LibreOffice profile settings, synced while LibreOffice is closed."""

    XCU = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<oor:items xmlns:oor="http://openoffice.org/2001/registry">\n'
        '<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="X" oor:op="fuse"><value>1</value></prop></item>\n'
        "</oor:items>\n"
    )

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        env = {"XDG_CONFIG_HOME": str(self.tmp / "config"), "XDG_STATE_HOME": str(self.tmp / "state")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.profile = self.tmp / "config/libreoffice/4/user"
        self.profile.mkdir(parents=True)
        self.xcu = self.profile / "registrymodifications.xcu"
        self.xcu.write_text(self.XCU)
        self.state = {"tokens": {"palette": {"background": "#282c34ff", "foreground": "#abb2bfff"}}}

    def test_sync_writes_backs_up_and_uninstall_restores(self) -> None:
        self.assertEqual(libreoffice.sync_startcenter(self.state), "updated")
        values = libreoffice.read_values(self.xcu.read_text())
        self.assertEqual(values, {"StartCenterThumbnailsBackgroundColor": 0x282C34, "StartCenterThumbnailsTextColor": 0xABB2BF})
        self.assertTrue(self.xcu.read_text().rstrip().endswith("</oor:items>"))
        self.assertEqual((self.profile / "registrymodifications.xcu.omarchy-gtk.bak").read_text(), self.XCU)
        self.assertEqual(libreoffice.sync_startcenter(self.state), "unchanged")
        self.assertEqual(libreoffice.sync_startcenter(None, uninstall=True), "updated")
        self.assertEqual(self.xcu.read_text(), self.XCU)

    def test_uninstall_keeps_values_the_user_changed(self) -> None:
        libreoffice.sync_startcenter(self.state)
        text = self.xcu.read_text().replace("<value>2632756</value>", "<value>123</value>")
        self.xcu.write_text(text)
        libreoffice.sync_startcenter(None, uninstall=True)
        self.assertEqual(libreoffice.read_values(self.xcu.read_text())["StartCenterThumbnailsBackgroundColor"], 123)
        self.assertIsNone(libreoffice.read_values(self.xcu.read_text())["StartCenterThumbnailsTextColor"])

    def test_running_libreoffice_defers(self) -> None:
        (self.profile / ".lock").write_text("")
        with mock.patch.object(libreoffice, "is_running", return_value=True):
            self.assertEqual(libreoffice.sync_startcenter(self.state), "deferred")
        self.assertEqual(self.xcu.read_text(), self.XCU)

    def test_custom_profile_url_is_percent_decoded(self) -> None:
        # soffice.bin -env:UserInstallation=file:///.../with%20space: the decoded path must match the profile.
        spaced = self.tmp / "with space"
        (spaced / "user").mkdir(parents=True)
        (spaced / "user" / ".lock").write_text("")
        url = "file://" + str(spaced).replace(" ", "%20")
        proc = mock.MagicMock()
        proc.name = "4242"
        proc.__truediv__ = lambda _self, name: {
            "comm": mock.Mock(read_text=lambda: "soffice.bin\n"),
            "cmdline": mock.Mock(read_bytes=lambda: b"soffice.bin\0-env:UserInstallation=" + url.encode() + b"\0"),
        }[name]
        with mock.patch.object(Path, "iterdir", return_value=iter([proc])):
            self.assertTrue(libreoffice.is_running(spaced / "user"))

    def test_stale_lock_does_not_block(self) -> None:
        (self.profile / ".lock").write_text("")
        with mock.patch.object(Path, "iterdir", return_value=iter(())):
            self.assertFalse(libreoffice.is_running(self.profile))

    def test_no_profile_is_left_alone(self) -> None:
        shutil.rmtree(self.tmp / "config/libreoffice")
        self.assertEqual(libreoffice.sync_startcenter(self.state), "absent")
        self.assertFalse((self.tmp / "config/libreoffice").exists())

    def test_combo_popup_rows_match_menu_rows(self) -> None:
        # LibreOffice sizes the popup as rows * renderer height + separator * (rows + 1): rows must reach
        # popupRowHeight through the separator, and the list inset plus the 1px borders must fit in the extra one.
        for row_h, font_px in ((28, 12), (28, 14), (32, 12), (24, 16)):
            sp = css._popup_row_spacing(row_h, font_px, 4)
            renderer_h = math.ceil(font_px * 1.25) + 4
            if row_h - renderer_h >= 2:
                self.assertEqual(renderer_h + sp["pop_row_sep"], row_h)
            self.assertLessEqual(2 * sp["pop_list_pad_y"] + 2, sp["pop_row_sep"])

    def test_watcher_reacts_to_lock_removal_only(self) -> None:
        self.assertTrue(watch._event_relevant("libreoffice", ".lock"))
        self.assertFalse(watch._event_relevant("libreoffice", "registrymodifications.xcu"))

    def test_invalid_utf8_profile_is_left_alone(self) -> None:
        broken = b"<oor:items>\xff\xfe</oor:items>\n"
        self.xcu.write_bytes(broken)
        self.assertEqual(libreoffice.sync_startcenter(self.state), "absent")
        self.assertEqual(libreoffice.sync_startcenter(None, uninstall=True), "absent")
        self.assertEqual(libreoffice.status_line(), "unreadable profile")
        self.assertEqual(self.xcu.read_bytes(), broken)

    def test_libreoffice_starting_mid_sync_defers_without_writing(self) -> None:
        # Closed at the first check, running by the time the profile would be written.
        with mock.patch.object(libreoffice, "is_running", side_effect=[False, True]):
            self.assertEqual(libreoffice.sync_startcenter(self.state), "deferred")
        self.assertEqual(self.xcu.read_text(), self.XCU)
        self.assertFalse(libreoffice._state_file().exists())

    def test_profile_changed_mid_sync_is_not_overwritten(self) -> None:
        # The first read sees the original profile; the file changes before the write re-checks it.
        changed = self.XCU.replace("<value>1</value>", "<value>2</value>")
        self.xcu.write_text(changed)
        with mock.patch.object(libreoffice, "_read_xcu", side_effect=[self.XCU, changed]):
            self.assertEqual(libreoffice.sync_startcenter(self.state), "deferred")
        self.assertEqual(self.xcu.read_text(), changed)


class LibreOfficeCustomButtonTests(unittest.TestCase):
    """In-document buttons whose content LibreOffice paints as a background-image (tests/gtk3_lo_custom_buttons.py)."""

    def test_custom_content_shows_and_ordinary_buttons_keep_the_reset(self) -> None:
        broadwayd = shutil.which("broadwayd")
        if not broadwayd:
            self.skipTest("needs broadwayd")
        if not Path("/usr/lib/libreoffice/share/config/soffice.cfg/modules/swriter/ui/hfmenubutton.ui").exists():
            self.skipTest("needs LibreOffice's .ui files")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            display = f":{21000 + os.getpid() % 9000}"
            server = subprocess.Popen([broadwayd, display], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                time.sleep(0.5)
                (tmp_path / "config").mkdir()
                env = {**os.environ, "GDK_BACKEND": "broadway", "BROADWAY_DISPLAY": display, "XDG_CONFIG_HOME": str(tmp_path / "config")}
                for theme, mode in (("tokyo-night", "dark"), ("catppuccin-latte", "light")):
                    with theme_env(FIXTURES_DIR / theme, 6):
                        st = tokens.resolve_state()
                        full_css = "\n".join((css.generate_gtk3_css(st), css.generate_libreoffice_css(st), css.generate_xdg_portal_css(st)))
                    css_file = tmp_path / f"{theme}.css"
                    css_file.write_text(full_css, encoding="utf-8")
                    proc = subprocess.run(
                        [sys.executable, "-I", str(ROOT / "tests/gtk3_lo_custom_buttons.py"), str(css_file), mode, str(tmp_path)],
                        env=env, capture_output=True, text=True, timeout=120,
                    )
                    self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
                    out = json.loads(proc.stdout)
                    with self.subTest(theme=theme):
                        self.assertTrue(out["custom"])
                        for button, states in out["custom"].items():
                            for state, shown in states.items():
                                self.assertTrue(shown, f"{button} {state}: LibreOffice's content blanked by the theme")
                        for button, states in out["ordinary"].items():
                            for state, same in states.items():
                                self.assertTrue(same, f"{button} {state}: Adwaita's gradient shows through")
            finally:
                server.terminate()
                server.wait(timeout=5)


def _rgba_list(css_rgba: str) -> list[int]:
    """`rgba(r, g, b, a)` -> [r, g, b, alpha * 1000], the shape tests/gtk3_lo_interim.py reports."""
    r, g, b, a = (float(v) for v in css_rgba[css_rgba.index("(") + 1 : -1].split(","))
    return [round(r), round(g), round(b), round(a * 1000)]


class LibreOfficeInterimWindowTests(unittest.TestCase):
    """Toolbar .ui files inside LibreOffice's InterimItemWindow clip (tests/gtk3_lo_interim.py)."""

    def test_calc_name_box_input_buttons_and_notebookbar_fields(self) -> None:
        broadwayd = shutil.which("broadwayd")
        if not broadwayd:
            self.skipTest("needs broadwayd")
        ui = Path("/usr/lib/libreoffice/share/config/soffice.cfg")
        if not all((ui / p).exists() for p in ("modules/scalc/ui/posbox.ui", "modules/scalc/ui/inputbar.ui", "svx/ui/paralrspacing.ui", "svx/ui/fontnamebox.ui")):
            self.skipTest("needs LibreOffice's .ui files")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            display = f":{31000 + os.getpid() % 9000}"
            server = subprocess.Popen([broadwayd, display], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                time.sleep(0.5)
                (tmp_path / "config").mkdir()
                env = {**os.environ, "GDK_BACKEND": "broadway", "BROADWAY_DISPLAY": display, "XDG_CONFIG_HOME": str(tmp_path / "config")}
                for theme, mode, rounding in (("tokyo-night", "dark", 0), ("catppuccin-latte", "light", 8)):
                    with theme_env(FIXTURES_DIR / theme, rounding):
                        st = tokens.resolve_state()
                        full_css = "\n".join((css.generate_gtk3_css(st), css.generate_libreoffice_css(st), css.generate_xdg_portal_css(st)))
                        ctx = css.libreoffice_context(st)
                    css_file = tmp_path / f"{theme}.css"
                    css_file.write_text(full_css, encoding="utf-8")
                    proc = subprocess.run(
                        [sys.executable, "-I", str(ROOT / "tests/gtk3_lo_interim.py"), str(css_file), mode],
                        env=env, capture_output=True, text=True, timeout=120,
                    )
                    self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
                    out = json.loads(proc.stdout)
                    with self.subTest(theme=theme):
                        for name in ("posbox", "fontnamebox"):
                            box = out[name].pop("box")
                            if box["bg_alpha"]:
                                # an opaque box behind entry + button must follow the fields' rounding, or its square corners show
                                self.assertEqual(box["radius"], ctx["R"], f"{name} box#combobox corners")
                        for part, m in out["posbox"].items():
                            self.assertEqual(m["min_height"], ctx["lo_posbox_h"], f"Name Box {part} height")
                            self.assertEqual((m["pad_top"], m["pad_bottom"]), (0, 0), f"Name Box {part} vertical padding")
                        for part, m in out["fontnamebox"].items():
                            self.assertNotEqual(m["min_height"], ctx["lo_posbox_h"], f"Name Box sizing leaked to the font name {part}")
                        # input line field, and the square field-colored box behind it (whose corners show unless it is
                        # rounded too): left side rounded, right side square where the expand button joins
                        left = 0 if ctx["R"] else 255
                        line_shape = {"top_left": left, "bottom_left": left, "top_right": 255, "bottom_right": 255}
                        self.assertEqual(out["inputbar_background_corners"], line_shape, "input line background box corners")
                        self.assertEqual(out["inputbar_field_corners"], line_shape, "input line field corners")
                        for bid, m in out["inputbar"].items():
                            self.assertEqual(m["bg"], _rgba_list(ctx["field_bg"]), f"input line {bid} button background")
                            # opaque: the button's left edge lies on the field's border, which would show through a translucent fill
                            self.assertEqual(m["hover_bg"], _rgba_list(ctx["hover_opaque"]), f"input line {bid} button hover")
                            self.assertEqual(m["active_bg"], _rgba_list(ctx["pressed_opaque"]), f"input line {bid} button pressed")
                            self.assertEqual(m["image_margin"], [ctx["lo_expand_ml"], ctx["lo_expand_mr"]], f"input line {bid} width")
                            self.assertEqual(m["margin_left"], -ctx["lo_join_overlap"], f"input line {bid} button not joined to the field")
                            self.assertEqual(m["radius_top_left"], 0, f"input line {bid} button rounded at the seam")
                        ins, bw = ctx["lo_slider_inset"], ctx["bw"]
                        self.assertGreaterEqual(ins, max(2, ctx["R"]), "slider inset clears the rounded corners")
                        self.assertEqual(out["monoborder_slider"], {"vertical": [ins, bw, ins, bw], "horizontal": [bw, ins, bw, ins]}, "field slider inset")
                        self.assertEqual(out["popup_separator"], _rgba_list(ctx["track"]), "combo popup separator is not a hairline")
                        # font previews are cached on an opaque FieldColor fill: the list must be that color, or each row shows a box
                        self.assertEqual(out["popup_list_bg"], out["field_color"], "combo popup list vs LibreOffice FieldColor")
                        self.assertEqual(out["field_color"][3], 1000, "FieldColor must be opaque")
                        lr = out["paralrspacing"]
                        self.assertEqual(lr["viewport_bg"][3], 0, "InterimItemWindow viewport must be transparent")
                        self.assertEqual(lr["spin_bg"], _rgba_list(ctx["field_bg"]))
                        self.assertEqual(lr["spin_hover_bg"], _rgba_list(ctx["hover_opaque"]))
            finally:
                server.terminate()
                server.wait(timeout=5)


class LibreOfficeVclContextTests(unittest.TestCase):
    """LibreOffice's own native drawing and system colors (tests/gtk3_vcl_contexts.py rebuilds its synthetic style paths)."""

    @staticmethod
    def _contrast(a: list[int], b: list[int]) -> float:
        return tokens.contrast_ratio((*a, 1.0), (*b, 1.0))

    def test_vcl_contexts_have_no_leaks_and_usable_system_colors(self) -> None:
        broadwayd = shutil.which("broadwayd")
        if not broadwayd:
            self.skipTest("needs broadwayd")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            display = f":{20000 + os.getpid() % 10000}"
            server = subprocess.Popen([broadwayd, display], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                time.sleep(0.5)
                (tmp_path / "config").mkdir()
                env = {**os.environ, "GDK_BACKEND": "broadway", "BROADWAY_DISPLAY": display, "XDG_CONFIG_HOME": str(tmp_path / "config")}
                for theme, mode in (("tokyo-night", "dark"), ("catppuccin-latte", "light"), ("gruvbox", "dark"), ("flexoki-light", "light")):
                    with theme_env(FIXTURES_DIR / theme, 6):
                        st = tokens.resolve_state()
                        full_css = "\n".join((css.generate_gtk3_css(st), css.generate_libreoffice_css(st), css.generate_xdg_portal_css(st)))
                    css_file = tmp_path / f"{theme}.css"
                    css_file.write_text(full_css, encoding="utf-8")
                    proc = subprocess.run(
                        [sys.executable, "-I", str(ROOT / "tests/gtk3_vcl_contexts.py"), str(css_file), mode],
                        env=env, capture_output=True, text=True, timeout=120,
                    )
                    self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
                    out = json.loads(proc.stdout)
                    s = out["settings"]
                    with self.subTest(theme=theme):
                        self.assertEqual(out["leaks"], [], "Adwaita colors in LibreOffice's native VCL contexts")
                        # HelpColor must be a real, opaque tooltip background (it turned black when transparent).
                        self.assertEqual(out["alpha"]["HelpColor"], 1.0)
                        # The notebookbar tab row hairline is the header's bottom border: square ends, even with radius > 0.
                        self.assertEqual(out["radius"]["NotebookHeader"], 0, "notebook header.frame corners curve the tab hairline")
                        self.assertGreaterEqual(self._contrast(s["HelpTextColor"], s["HelpColor"]), 4.5)
                        for text, back in (("MenuTextColor", "MenuColor"), ("HighlightTextColor", "HighlightColor"),
                                           ("WindowTextColor", "FieldColor"), ("MenuBarTextColor", "MenuBarRolloverColor")):
                            self.assertGreaterEqual(self._contrast(s[text], s[back]), 4.5, f"{text} on {back}")
                        # VCL tabs: hover and selected labels read like GTK's own tabs, not like inactive ones.
                        self.assertEqual(s["TabRolloverTextColor"], s["WindowTextColor"])
                        self.assertGreaterEqual(self._contrast(s["TabTextColor"], s["WindowColor"]), 4.5, "inactive VCL tab text")
                        pal = st["tokens"]["controls"]["selected"]["text"]
                        self.assertEqual(s["TabHighlightTextColor"], list(tokens.parse_hex_rgba(pal)[:3]))
                        self.assertNotEqual(s["MenuBarRolloverColor"], s["MenuBarColor"])
                        # Native parts LibreOffice draws with the state on the node only (no state on the ancestors).
                        ctx = out["contexts"]
                        faint = list(tokens.parse_hex_rgba(st["tokens"]["roles"]["textFaint"])[:3])
                        self.assertEqual(ctx["CheckMenuItemCheck"]["insensitive"]["fg"][:3], faint)
                        self.assertEqual(ctx["RadioMenuItemRadio"]["insensitive"]["fg"][:3], faint)
                        self.assertEqual(ctx["ProgressProgress"]["insensitive"]["bg"][:3], faint)
                        tool = ctx["ToolButton"]
                        self.assertEqual(tool["normal"]["bg"][3], 0)  # flat at rest
                        self.assertGreater(tool["prelight"]["bg"][3], 0)  # hover shows
                        self.assertGreater(tool["checked"]["bg"][3], tool["prelight"]["bg"][3])  # toggled (e.g. Bold on) stands out
            finally:
                server.terminate()
                server.wait()


class InactiveTabTextTests(unittest.TestCase):
    """Inactive tabs and view switchers use the theme's dim text, lifted toward fg only as far as WCAG AA needs."""

    def test_inactive_tab_text_reads_at_aa_and_keeps_legible_dim(self) -> None:
        for theme in fixture_themes():
            with self.subTest(theme=theme.name), theme_env(theme, 0):
                st = tokens.resolve_state()
                tk = st["tokens"]
                bg = tokens.parse_hex_rgba(tk["palette"]["background"])
                fg = tokens.parse_hex_rgba(tk["palette"]["foreground"])
                dim = tokens.parse_hex_rgba(tk["roles"]["textDim"])
                tab = tokens.legible_text(dim, bg, fg)
                self.assertGreaterEqual(tokens.contrast_ratio(tab, (*bg[:3], 1.0)), 4.5)
                if tokens.contrast_ratio((*dim[:3], 1.0), (*bg[:3], 1.0)) >= 4.5:
                    self.assertEqual(tab[:3], dim[:3])  # already legible: the theme's own dim is kept
                expected = tokens.rgba_css(tab)
                self.assertIn(f"--om-tab-text: {expected};", css.generate_gtk4_css(st))
                gtk3 = css.generate_gtk3_css(st)
                rule = next(line for line in gtk3.splitlines() if line.startswith("notebook > header > tabs > tab, stackswitcher > button"))
                self.assertIn(f"color: {expected};", rule)


class PopupCornerTests(unittest.TestCase):
    """Rounded GTK 3 menus and LibreOffice combo popups must not show a square window background past their corners."""

    def test_composited_popup_toplevels_are_transparent_and_menus_paint_under_their_border(self) -> None:
        with theme_env(FIXTURES_DIR / "tokyo-night", 6):
            st = tokens.resolve_state()
            gtk3, lo = css.generate_gtk3_css(st), css.generate_libreoffice_css(st)
        self.assertIn("window.popup.csd, window.popup.csd:backdrop { background-color: transparent;", gtk3)
        self.assertIn("window#gtk-combobox-popup-window.csd { background-color: transparent; }", lo)
        # The rounded surfaces paint under their own border, so a translucent border keeps the same color.
        self.assertIn("menu, .menu, .context-menu { background-image: none; background-clip: border-box;", gtk3)
        self.assertIn("window#gtk-combobox-popup-window scrolledwindow { background-clip: border-box;", lo)


class WatcherRobustnessTests(unittest.TestCase):
    """A failing apply must never stop the watcher, and Hyprland config edits merge with `configreloaded`."""

    def _watcher(self) -> watch._Watcher:
        from gi.repository import Gio, GLib

        return watch._Watcher(Gio, GLib, Path("/nonexistent/gtk-4.0"), Path("/nonexistent/gtk-3.0"), quiet=True)

    def setUp(self) -> None:
        try:
            import gi  # noqa: F401
        except ImportError:
            self.skipTest("PyGObject not installed")

    def test_startup_apply_failure_keeps_the_watcher_running(self) -> None:
        w = self._watcher()
        with mock.patch.object(watch, "resolve_state", side_effect=RuntimeError("boom")), mock.patch.object(
            w, "_watch_specs", return_value=[]
        ), mock.patch.object(w, "connect_hypr_socket"), mock.patch.object(w, "arm_theme_dir"), mock.patch(
            "sys.stderr"
        ) as err:
            w.GLib.timeout_add(50, lambda: (w.loop.quit(), w.GLib.SOURCE_REMOVE)[1])
            self.assertEqual(w.run(), 0)
        self.assertIn("apply failed", "".join(str(c.args[0]) for c in err.write.call_args_list))

    def test_hypr_file_event_waits_longer_than_other_events(self) -> None:
        w = self._watcher()
        delays: list[int] = []
        with mock.patch.object(w.GLib, "timeout_add", side_effect=lambda ms, _cb: delays.append(ms) or 1), mock.patch.object(
            w.GLib, "source_remove"
        ):
            w.schedule_reload(False, watch._HYPR_FILE_COALESCE_MS)
            w.schedule_reload(False)
        self.assertEqual(delays, [watch._HYPR_FILE_COALESCE_MS, watch._COALESCE_MS])
        self.assertGreater(watch._HYPR_FILE_COALESCE_MS, watch._COALESCE_MS)


class Gtk3ColorLeakTests(unittest.TestCase):
    """No Adwaita color may survive under the generated GTK 3 CSS, in GTK widgets or LibreOffice dialogs (tests/gtk3_color_leaks.py)."""

    def test_gtk3_widgets_have_no_adwaita_color_leaks(self) -> None:
        factory = shutil.which("gtk3-widget-factory")
        broadwayd = shutil.which("broadwayd")
        if not (factory and broadwayd and shutil.which("objcopy")):
            self.skipTest("needs gtk3-widget-factory, broadwayd and objcopy")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            res = tmp_path / "wf.gresource"
            subprocess.run(
                ["objcopy", "-O", "binary", "--only-section=.gresource.widget_factory", factory, str(res)],
                check=True,
                capture_output=True,
            )
            ui = tmp_path / "widget-factory.ui"
            from gi.repository import Gio

            data = Gio.Resource.load(str(res)).lookup_data("/org/gtk/WidgetFactory/widget-factory.ui", 0)
            ui.write_bytes(data.get_data())

            display = f":{30000 + os.getpid() % 10000}"
            server = subprocess.Popen([broadwayd, display], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                time.sleep(0.5)
                (tmp_path / "config").mkdir()
                env = {
                    **os.environ,
                    "GDK_BACKEND": "broadway",
                    "BROADWAY_DISPLAY": display,
                    "XDG_CONFIG_HOME": str(tmp_path / "config"),  # keep the user's installed gtk.css out
                }
                for theme, mode in (("tokyo-night", "dark"), ("catppuccin-latte", "light")):
                    with theme_env(FIXTURES_DIR / theme, 8):
                        st = tokens.resolve_state()
                        full_css = "\n".join(
                            (css.generate_gtk3_css(st), css.generate_libreoffice_css(st), css.generate_xdg_portal_css(st))
                        )
                    css_file = tmp_path / f"{theme}.css"
                    css_file.write_text(full_css, encoding="utf-8")
                    proc = subprocess.run(
                        [sys.executable, "-I", str(ROOT / "tests/gtk3_color_leaks.py"), str(css_file), str(ui), mode],
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=180,
                    )
                    self.assertEqual(proc.returncode, 0, f"{theme}: Adwaita colors leak:\n{proc.stdout}{proc.stderr[-2000:]}")
                    lo_files = libreoffice_sample_ui_files()
                    if lo_files:
                        proc = subprocess.run(
                            [sys.executable, "-I", str(ROOT / "tests/gtk3_color_leaks.py"), "--libreoffice", str(css_file), mode]
                            + lo_files,
                            env=env,
                            capture_output=True,
                            text=True,
                            timeout=300,
                        )
                        self.assertEqual(
                            proc.returncode, 0, f"{theme}: LibreOffice dialogs leak Adwaita colors:\n{proc.stdout}{proc.stderr[-2000:]}"
                        )
            finally:
                server.terminate()
                server.wait()


if __name__ == "__main__":
    unittest.main()
