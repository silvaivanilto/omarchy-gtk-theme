#!/usr/bin/env python3
"""Unit and token-parity tests for bin/omarchy-gtk-apply."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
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

_loader = importlib.machinery.SourceFileLoader("omarchy_gtk_apply", str(APPLY_PATH))
_spec = importlib.util.spec_from_loader("omarchy_gtk_apply", _loader)
assert _spec is not None
mod = importlib.util.module_from_spec(_spec)
_loader.exec_module(mod)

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
        self.assertEqual(mod._parse_color_token("#abc"), (0xAA, 0xBB, 0xCC, 1.0))
        self.assertEqual(mod._parse_color_token("#7aa2f7"), (0x7A, 0xA2, 0xF7, 1.0))
        c = mod._parse_color_token("#7aa2f780")
        self.assertIsNotNone(c)
        self.assertAlmostEqual(c[3], 0x80 / 255.0, places=4)
        c2 = mod._parse_color_token("0x80ff0000")
        self.assertIsNotNone(c2)
        self.assertEqual(c2[:3], (255, 0, 0))
        self.assertAlmostEqual(c2[3], 0x80 / 255.0, places=4)
        self.assertEqual(mod._parse_color_token("rgb(33ccff)"), (0x33, 0xCC, 0xFF, 1.0))
        c3 = mod._parse_color_token("rgba(33ccffee)")
        self.assertIsNotNone(c3)
        self.assertEqual(c3[:3], (0x33, 0xCC, 0xFF))
        self.assertAlmostEqual(c3[3], 0xEE / 255.0, places=4)
        self.assertEqual(mod._parse_color_token("rgb(1, 2, 3)"), (1, 2, 3, 1.0))
        self.assertEqual(mod._parse_color_token("rgba(1, 2, 3, 0.5)"), (1, 2, 3, 0.5))
        self.assertIsNone(mod._parse_color_token("rgba(1, 2, 3, .)"))
        self.assertIsNone(mod._parse_color_token("rgba(1, 2, 3)"))
        self.assertIsNone(mod._parse_color_token("rgb(33ccffee)"))
        self.assertIsNone(mod._parse_color_token("accent"))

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
            self.assertEqual(mod._hypr_socket_path(".socket.sock"), str(newer / ".socket.sock"))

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
                st = mod.resolve_state()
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
        fam, fpath = mod._resolve_font_info("monospace")
        if fpath is None or fpath.suffix.lower() not in (".ttf", ".otf"):
            self.skipTest("System monospace font is not TTF/OTF")
        ratio = mod._ttf_line_height_ratio(fpath)
        self.assertIsNotNone(ratio)
        assert ratio is not None
        self.assertGreaterEqual(ratio, 0.8)
        self.assertLess(ratio, 3.0)
        mod._LINE_HEIGHT_CACHE.pop(fam, None)
        mod._FONT_FILE_CACHE[fam] = fpath
        self.assertAlmostEqual(mod._font_line_height_ratio(fam), ratio, places=6)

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
            st = mod.resolve_state()
            gtk4_dir = Path(tmp) / "gtk-4.0"
            gtk3_dir = Path(tmp) / "gtk-3.0"
            mod.apply_state(st, gtk4_dir, gtk3_dir, "test", quiet=True)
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
            mod.update_import_block(gtk4_dir / "gtk.css", "", uninstall=True)
            self.assertFalse((gtk4_dir / "gtk.css").exists())

    def test_syncs_font_icons_and_color_scheme_to_settings_ini(self) -> None:
        theme_dir = FIXTURES_DIR / "tokyo-night"
        with tempfile.TemporaryDirectory() as tmp, theme_env(theme_dir, 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Adwaita", "OMARCHY_GTK_FONT_FAMILY": "Test Mono"}
        ):
            gtk4_dir = Path(tmp) / "gtk-4.0"
            gtk4_dir.mkdir()
            (gtk4_dir / "settings.ini").write_text("[Settings]\ngtk-decoration-layout=:\n")
            mod.apply_state(mod.resolve_state(), gtk4_dir, Path(tmp) / "gtk-3.0", "test", quiet=True)
            ini = (gtk4_dir / "settings.ini").read_text()
            self.assertIn("gtk-font-name=Test Mono 9", ini)
            self.assertIn("gtk-icon-theme-name=Adwaita", ini)
            self.assertIn("gtk-application-prefer-dark-theme=1", ini)
            self.assertIn("gtk-decoration-layout=:", ini)
            mod.sync_gtk_settings_ini(gtk4_dir, None)
            self.assertEqual((gtk4_dir / "settings.ini").read_text().strip(), "[Settings]\ngtk-decoration-layout=:")
            # Duplicate keys in user-edited settings.ini must not crash sync_gtk_settings_ini
            (gtk4_dir / "settings.ini").write_text("[Settings]\ngtk-font-name=Old 10\ngtk-font-name=Other 11\n")
            mod.sync_gtk_settings_ini(gtk4_dir, {"gtk-font-name": "Test Mono 9", "gtk-icon-theme-name": "Adwaita", "gtk-application-prefer-dark-theme": "1"})
            self.assertIn("gtk-font-name=Test Mono 9", (gtk4_dir / "settings.ini").read_text())

    def test_sync_symbolic_folder_icons_for_yaru_theme(self) -> None:
        if not Path("/usr/share/icons/Yaru-blue-dark/index.theme").is_file():
            self.skipTest("Yaru-blue-dark not installed")
        theme_dir = FIXTURES_DIR / "tokyo-night"
        with tempfile.TemporaryDirectory() as tmp, theme_env(theme_dir, 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Yaru-blue-dark"}
        ):
            data_home = Path(tmp)
            st = mod.resolve_state()
            self.assertTrue(mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            for sub in ("16x16/places", "24x24/places", "48x48/places"):
                self.assertTrue((data_home / "icons/Yaru-blue-dark" / sub / "folder.svg").is_file(), sub)
                self.assertTrue((data_home / "icons/Yaru-blue-dark" / sub / "user-home-symbolic.svg").is_file(), sub)
                self.assertTrue((data_home / "icons/Yaru-blue-dark" / sub / "inode-directory.svg").is_file(), sub)
                self.assertTrue((data_home / "icons/Yaru-blue-dark" / sub / "folder-open.svg").is_file(), sub)
            self.assertTrue(mod.sync_symbolic_folder_icons(st, data_home, uninstall=True))
            self.assertFalse((data_home / "icons/Yaru-blue-dark").exists())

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
            self.assertEqual(mod.desktop_settings(dark_st)["gtk-icon-theme-name"], "Yaru-blue-dark")
            self.assertEqual(mod.desktop_settings(light_st)["gtk-icon-theme-name"], "Yaru-blue")
            missing_dark = {**dark_st, "iconTheme": "NonExistent-Icon-Theme"}
            missing_light = {**light_st, "iconTheme": "NonExistent-Icon-Theme"}
            self.assertEqual(mod.desktop_settings(missing_dark)["gtk-icon-theme-name"], "Adwaita")
            self.assertEqual(mod.desktop_settings(missing_light)["gtk-icon-theme-name"], "Adwaita")

    def test_xsi_symbolic_folder_and_drive_sync(self) -> None:
        if mod.xsi_symbolic_svg("folder") is None:
            self.skipTest("xapp-symbolic-icons not installed")
        nord = FIXTURES_DIR / "nord"
        with tempfile.TemporaryDirectory() as tmp, theme_env(nord, 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Adwaita"}
        ):
            data_home = Path(tmp)
            st = mod.resolve_state()
            # A Papirus folder-color link left by a pre-v5 release must be cleared.
            legacy = data_home / "icons/Papirus-Dark/48x48/places/folder.svg"
            legacy.parent.mkdir(parents=True)
            legacy.symlink_to("/usr/share/icons/Papirus/48x48/places/folder-nordic.svg")
            self.assertTrue(mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            self.assertFalse(legacy.is_symlink() or legacy.exists())
            self.assertFalse((data_home / "icons/Papirus-Dark").exists())

            def link_of(rel: str) -> str:
                path = data_home / "icons/Adwaita" / rel
                self.assertTrue(path.is_symlink(), f"{rel} is not a symlink")
                return os.readlink(path)

            fg_hex = mod._icon_fg_hex(st)

            def painted(rel: str, xsi_name: str) -> None:
                # Plain names are loaded as full-color icons (GTK 3 file chooser list), so they are
                # copies of the XSI SVG painted in the theme foreground, never its dark gray.
                path = data_home / "icons/Adwaita" / rel
                self.assertFalse(path.is_symlink(), f"{rel} should be a recolored copy")
                svg = path.read_text(encoding="utf-8")
                self.assertIn(fg_hex, svg, rel)
                self.assertNotIn("#2e3436", svg.lower(), rel)
                self.assertEqual(svg, mod._recolor_symbolic_svg(mod.xsi_symbolic_svg(xsi_name).read_text(encoding="utf-8"), fg_hex))

            # `-symbolic` overrides are symlinks straight into the installed xapp-symbolic-icons package.
            painted("16x16/places/folder.svg", "folder")
            self.assertEqual(link_of("16x16/places/folder-symbolic.svg"), str(mod.xsi_symbolic_svg("folder")))
            if mod.xsi_symbolic_svg("folder-open") is not None:
                painted("scalable/places/folder-open.svg", "folder-open")
            painted("16x16/mimetypes/inode-directory.svg", "inode-directory")
            self.assertEqual(link_of("16x16/mimetypes/inode-directory-symbolic.svg"), str(mod.xsi_symbolic_svg("inode-directory")))
            if mod.xsi_symbolic_svg("folder-open") is not None:
                self.assertEqual(link_of("16x16/places/folder-open-symbolic.svg"), str(mod.xsi_symbolic_svg("folder-open")))
            painted("16x16/devices/drive-harddisk.svg", "drive-harddisk")
            self.assertEqual(link_of("16x16/devices/drive-harddisk-symbolic.svg"), str(mod.xsi_symbolic_svg("drive-harddisk")))
            # Names follow xapp's xsi-adwaita-symbolic.info map, not a literal xsi-<name>.
            if mod.xsi_adwaita_map().get("drive-removable-media-usb") == "usb-stick":
                self.assertEqual(mod.xsi_symbolic_svg("drive-removable-media-usb").name, "xsi-usb-stick-symbolic.svg")
            # Search entries, search buttons and the sidebar eject button use XSI icons.
            for name, xsi_name in (("system-search", "search"), ("edit-find", "edit-find"), ("edit-clear", "edit-clear"), ("media-eject", "media-eject")):
                self.assertEqual(mod.xsi_symbolic_svg(name).name, f"xsi-{xsi_name}-symbolic.svg")
                self.assertEqual(link_of(f"symbolic/actions/{name}-symbolic.svg"), str(mod.xsi_symbolic_svg(name)))
            # Stock items (Gtk.STOCK_FIND/CLEAR) load plain names, which must beat AdwaitaLegacy's color PNGs.
            for name in mod.STOCK_ACTION_ICON_NAMES:
                if mod.xsi_symbolic_svg(name) is not None:
                    painted(f"16x16/actions/{name}.svg", name)
                    painted(f"scalable/actions/{name}.svg", name)
            # GTK's built-in full-color gtk-* stock icons are shadowed by XSI stand-ins.
            for alias, xsi_for in mod.STOCK_ICON_ALIASES.items():
                if mod.xsi_symbolic_svg(xsi_for) is not None:
                    painted(f"scalable/actions/{alias}.svg", xsi_for)
            # Every `-symbolic` override links to an installed file; every plain name is a real file.
            for path in (data_home / "icons/Adwaita").rglob("*.svg"):
                if path.name.endswith("-symbolic.svg"):
                    self.assertTrue(path.is_symlink(), path)
                    self.assertTrue(Path(os.readlink(path)).is_absolute() and path.resolve().is_file(), path)
                else:
                    self.assertFalse(path.is_symlink(), path)
            # A re-run with nothing changed touches nothing; stale files and old links are rewritten.
            (data_home / "icons" / mod.ICON_STAMP_NAME).unlink()
            self.assertFalse(mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            stale = data_home / "icons/Adwaita/16x16/places/folder.svg"
            stale.unlink()
            stale.symlink_to(mod.xsi_symbolic_svg("folder"))
            (data_home / "icons" / mod.ICON_STAMP_NAME).unlink()
            self.assertTrue(mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            painted("16x16/places/folder.svg", "folder")
            self.assertTrue(mod.sync_symbolic_folder_icons(st, data_home, uninstall=True))
            self.assertFalse((data_home / "icons/Adwaita").exists())

    def test_non_finite_numbers_fall_back_instead_of_crashing(self) -> None:
        nord = FIXTURES_DIR / "nord"
        with tempfile.TemporaryDirectory() as tmp:
            theme = Path(tmp) / "bad"
            theme.mkdir()
            shutil.copy(nord / "colors.toml", theme / "colors.toml")
            (theme / "shell.toml").write_text(
                '[font]\nbase-size = "inf"\n[spacing]\nscale = "1e400"\nsm = "nan"\n'
                '[controls]\nnormal-border-width = "inf"\nnormal-fill-alpha = "nan"\n'
            )
            with mock.patch.dict(os.environ, {"OMARCHY_GTK_THEME_DIR": str(theme), "OMARCHY_GTK_ROUNDING": "abc"}):
                st = mod.resolve_state()
                tk = st["tokens"]
                self.assertEqual(tk["radius"], 0)
                self.assertEqual(tk["font"]["baseSize"], 12)
                self.assertEqual(tk["spacing"]["scale"], 1.0)
                self.assertEqual(tk["spacing"]["sm"], 4)
                self.assertEqual(tk["controls"]["normal"]["border"]["widths"], [1, 1, 1, 1])
                mod.generate_gtk3_css(st)
                mod.generate_gtk4_css(st)
            with mock.patch.dict(os.environ, {"OMARCHY_GTK_THEME_DIR": str(theme), "OMARCHY_GTK_ROUNDING": "6"}):
                self.assertEqual(mod.resolve_state()["tokens"]["radius"], 6)

    def test_icon_theme_variant_follows_mode_across_spellings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"XDG_DATA_HOME": tmp}):
            for name in ("Papirus", "Papirus-Dark", "Papirus-Light", "Yaru-blue", "Yaru-blue-dark", "Solo"):
                (Path(tmp) / "icons" / name).mkdir(parents=True)
                (Path(tmp) / "icons" / name / "index.theme").write_text("[Icon Theme]\n")
            for name, dark, light in (
                ("Papirus", "Papirus-Dark", "Papirus-Light"),
                ("Papirus-Dark", "Papirus-Dark", "Papirus-Light"),
                ("Papirus-Light", "Papirus-Dark", "Papirus-Light"),
                ("Yaru-blue", "Yaru-blue-dark", "Yaru-blue"),
                ("Yaru-blue-dark", "Yaru-blue-dark", "Yaru-blue"),
                ("Solo", "Solo", "Solo"),
                ("Missing", "Missing", "Missing"),
            ):
                self.assertEqual(mod.icon_theme_variant(name, True), dark, name)
                self.assertEqual(mod.icon_theme_variant(name, False), light, name)

    def test_write_if_changed_keeps_symlinked_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dotfiles = Path(tmp) / "dotfiles/gtk.css"
            dotfiles.parent.mkdir()
            dotfiles.write_text("old\n")
            link = Path(tmp) / "config/gtk.css"
            link.parent.mkdir()
            link.symlink_to(dotfiles)
            self.assertTrue(mod.write_if_changed(link, "new\n"))
            self.assertTrue(link.is_symlink())
            self.assertEqual(dotfiles.read_text(), "new\n")
            self.assertFalse(mod.write_if_changed(link, "new\n"))
            # A link into a directory that no longer exists is replaced by a regular file.
            gone = Path(tmp) / "config/settings.ini"
            gone.symlink_to(Path(tmp) / "removed/settings.ini")
            self.assertTrue(mod.write_if_changed(gone, "x\n"))
            self.assertFalse(gone.is_symlink())
            self.assertEqual(gone.read_text(), "x\n")

    def test_icon_cleanup_only_touches_generated_files(self) -> None:
        if mod.xsi_symbolic_svg("folder") is None:
            self.skipTest("xapp-symbolic-icons not installed")
        nord = FIXTURES_DIR / "nord"
        with tempfile.TemporaryDirectory() as tmp, theme_env(nord, 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Adwaita"}
        ):
            data_home = Path(tmp)
            st = mod.resolve_state()
            icons = data_home / "icons"
            # A theme the user installed in ~/.local/share/icons, with real files under our names.
            own = icons / "MyIcons"
            (own / "16x16/actions").mkdir(parents=True)
            (own / "index.theme").write_text("[Icon Theme]\nName=MyIcons\nDirectories=16x16/actions,16x16/places\n")
            (own / "16x16/actions/edit-copy.svg").write_text("<svg/>")
            (own / "16x16/places").mkdir()
            (own / "16x16/places/folder.svg").write_text("<svg/>")
            # An unmarked copy left by an older release in a system theme's overlay dir is cleaned up.
            stale = icons / "Papirus-Dark/16x16/places/folder-music.svg"
            stale.parent.mkdir(parents=True)
            stale.write_text("<svg/>")
            # A user-installed theme's own link into Adwaita is not ours.
            (own / "16x16/places/user-home.svg").symlink_to("/usr/share/icons/Adwaita/scalable/places/user-home.svg")
            # A user-installed Papirus: its real places icons are not legacy links.
            pap = icons / "Papirus-Dark/48x48/places"
            pap.mkdir(parents=True)
            (pap / "folder-blue.svg").write_text("<svg/>")
            self.assertTrue(mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            self.assertTrue(mod.sync_symbolic_folder_icons(st, data_home, uninstall=True))
            self.assertTrue((own / "16x16/actions/edit-copy.svg").is_file())
            self.assertTrue((own / "16x16/places/folder.svg").is_file())
            self.assertTrue((pap / "folder-blue.svg").is_file())
            self.assertTrue((own / "16x16/places/user-home.svg").is_symlink())
            self.assertFalse(stale.exists())
            self.assertFalse((icons / "Adwaita").exists())
            # The active theme is never written into when it exists only in the user's icon dir.
            self.assertEqual(mod._overlay_themes(icons, "MyIcons"), ["Adwaita"])
            self.assertEqual(mod._overlay_themes(icons, "Adwaita"), ["Adwaita"])

    def test_unparseable_settings_ini_is_left_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp)
            original = "gtk-cursor-theme-name=Bibata\n[Settings]\ngtk-sound-theme-name=freedesktop\n"
            (cfg / "settings.ini").write_text(original)
            values = {"gtk-font-name": "Test Mono 9", "gtk-icon-theme-name": "Adwaita", "gtk-application-prefer-dark-theme": "1"}
            with mock.patch("sys.stderr"):
                self.assertFalse(mod.sync_gtk_settings_ini(cfg, values))
                self.assertFalse(mod.sync_gtk_settings_ini(cfg, None))
            self.assertEqual((cfg / "settings.ini").read_text(), original)

    def test_installed_hook_is_a_script_that_survives_a_moved_checkout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_home = Path(tmp) / "config"
            hook = config_home / "omarchy/hooks/theme-set.d/omarchy-gtk-hook"
            # An older release's symlink into the checkout must be replaced, never written through.
            hook.parent.mkdir(parents=True)
            hook.symlink_to(ROOT / "bin/omarchy-gtk-hook")
            before = (ROOT / "bin/omarchy-gtk-hook").read_text()
            changed = mod.sync_omarchy_hooks(config_home, uninstall=False)
            self.assertIn(hook, changed)
            self.assertEqual((ROOT / "bin/omarchy-gtk-hook").read_text(), before)
            self.assertFalse(hook.is_symlink())
            self.assertTrue(os.access(hook, os.X_OK))
            self.assertEqual(mod.sync_omarchy_hooks(config_home, uninstall=False), [])
            # A hook whose checkout is gone says so and does not fail the Omarchy theme switch.
            gone = Path(tmp) / "moved away/bin/omarchy-gtk-apply"
            hook.write_text(mod.hook_script(gone))
            # An empty PATH keeps notify-send from popping a real notification during the test.
            bash = shutil.which("bash") or "/bin/bash"
            res = subprocess.run([bash, str(hook)], capture_output=True, text=True, check=False, env={"PATH": tmp, "HOME": tmp})
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn(str(gone), res.stderr)
            # A present checkout is exec'd, even from a path with spaces.
            probe = Path(tmp) / "with space/bin/omarchy-gtk-apply"
            probe.parent.mkdir(parents=True)
            probe.write_text("#!/bin/bash\necho \"applied $*\"\n")
            probe.chmod(0o755)
            hook.write_text(mod.hook_script(probe))
            res = subprocess.run(["bash", str(hook)], capture_output=True, text=True, check=False)
            self.assertEqual(res.stdout.strip(), "applied --quiet", res.stderr)
            # theme-set and font-set hooks both go.
            self.assertEqual(len(mod.sync_omarchy_hooks(config_home, uninstall=True)), 2)
            self.assertFalse(hook.exists())

    def test_systemd_exec_start_quoting(self) -> None:
        self.assertEqual(mod._systemd_quote("/home/a b/x"), '"/home/a b/x"')
        self.assertEqual(mod._systemd_quote('/p/100%/$HOME/"q"\\'), '"/p/100%%/$$HOME/\\"q\\"\\\\"')

    def test_restore_gsettings_resets_font_and_defers_to_omarchy(self) -> None:
        calls: list[list[str]] = []
        fake = lambda argv, **_kw: calls.append(argv) or subprocess.CompletedProcess(argv, 0)
        with mock.patch.dict(os.environ, {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/dev/null"}), mock.patch(
            "omarchy_gtk.desktop.shutil.which", lambda name: f"/usr/bin/{name}"
        ), mock.patch("omarchy_gtk.desktop.subprocess.run", fake):
            mod.restore_gsettings()
        self.assertEqual(calls, [["gsettings", "reset", "org.gnome.desktop.interface", "font-name"], ["omarchy-theme-set-gnome"]])

    def test_icon_install_respects_user_files_and_drops_stale_links(self) -> None:
        if mod.xsi_symbolic_svg("folder") is None:
            self.skipTest("xapp-symbolic-icons not installed")
        src = mod.xsi_symbolic_svg("folder")
        with tempfile.TemporaryDirectory() as tmp:
            icons = Path(tmp) / "icons"
            # A full theme copied into the user's icon dir (it has an index.theme): its files are kept.
            full = icons / "Papirus/16x16/places"
            full.mkdir(parents=True)
            (icons / "Papirus/index.theme").write_text("[Icon Theme]\nName=Papirus\n")
            (full / "folder.svg").write_text("<svg>mine</svg>")
            (full / "folder-symbolic.svg").write_text("<svg>mine too</svg>")
            self.assertFalse(mod._place_icon(full / "folder.svg", src, "#ffffff"))
            self.assertFalse(mod._place_icon(full / "folder-symbolic.svg", src, "#ffffff"))
            self.assertEqual((full / "folder.svg").read_text(), "<svg>mine</svg>")
            self.assertEqual((full / "folder-symbolic.svg").read_text(), "<svg>mine too</svg>")
            # Our own earlier copy there is still refreshed.
            (full / "user-home.svg").write_text(mod._recolor_symbolic_svg("<svg/>", "#000000"))
            self.assertTrue(mod._place_icon(full / "user-home.svg", src, "#ffffff"))
            # In an overlay dir (no index.theme) names we write are ours.
            overlay = icons / "Adwaita/16x16/places"
            overlay.mkdir(parents=True)
            (overlay / "folder.svg").write_text("<svg/>")
            self.assertTrue(mod._place_icon(overlay / "folder.svg", src, "#ffffff"))
            # A link of ours whose XSI icon went away is dropped; unowned names and user files stay.
            (overlay / "folder-music-symbolic.svg").symlink_to("/usr/share/icons/hicolor/scalable/places/xsi-gone-symbolic.svg")
            (overlay / "notes.svg").write_text("<svg/>")
            self.assertTrue(mod._drop_stale_overrides(overlay, {"folder-music-symbolic.svg", "folder.svg", "notes.svg"}, {"folder.svg"}))
            self.assertFalse((overlay / "folder-music-symbolic.svg").is_symlink())
            self.assertTrue((overlay / "folder.svg").is_file())
            self.assertTrue((overlay / "notes.svg").is_file())

    def test_icon_fast_path_restores_deleted_overrides(self) -> None:
        if mod.xsi_symbolic_svg("folder") is None:
            self.skipTest("xapp-symbolic-icons not installed")
        with tempfile.TemporaryDirectory() as tmp, theme_env(FIXTURES_DIR / "nord", 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Adwaita"}
        ):
            data_home = Path(tmp)
            st = mod.resolve_state()
            self.assertTrue(mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            folder = data_home / "icons/Adwaita/16x16/places/folder.svg"
            folder.unlink()
            self.assertTrue(mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            self.assertTrue(folder.is_file())
            self.assertFalse(mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))

    def test_hook_resolves_apply_through_symlink(self) -> None:
        # Omarchy runs `bash ~/.config/omarchy/hooks/theme-set.d/omarchy-gtk-hook` (a symlink).
        with tempfile.TemporaryDirectory() as tmp:
            hook_text = (ROOT / "bin/omarchy-gtk-hook").read_text()
            probe = Path(tmp) / "bin"
            probe.mkdir()
            (probe / "omarchy-gtk-hook").write_text(hook_text)
            (probe / "omarchy-gtk-apply").write_text("#!/bin/bash\necho applied\n")
            (probe / "omarchy-gtk-apply").chmod(0o755)
            link_dir = Path(tmp) / "hooks/theme-set.d"
            link_dir.mkdir(parents=True)
            (link_dir / "omarchy-gtk-hook").symlink_to(probe / "omarchy-gtk-hook")
            res = subprocess.run(["bash", str(link_dir / "omarchy-gtk-hook")], capture_output=True, text=True, check=False)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stdout.strip(), "applied")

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
                    css3 = mod.generate_gtk3_css(mod.resolve_state())
                    lo_css = mod.generate_libreoffice_css(mod.resolve_state())
                    xp_css = mod.generate_xdg_portal_css(mod.resolve_state())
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
            css3 = mod.generate_gtk3_css(mod.resolve_state())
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
            lo_css = mod.generate_libreoffice_css(mod.resolve_state())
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
                tk = mod.resolve_state()["tokens"]
            pal = tk["palette"]
            fg = mod.parse_hex_rgba(pal["foreground"])
            bg = mod.parse_hex_rgba(pal["background"])
            for role in ("accent", "urgent", "success", "warning"):
                fill = mod.parse_hex_rgba(pal[role])
                chosen = mod.contrast_fg(fill, bg, fg)
                self.assertEqual(chosen[3], 1.0, f"{theme_dir.name} {role} fg must be opaque")
                self.assertGreaterEqual(
                    mod.contrast_ratio(fill, chosen),
                    4.5,
                    f"{theme_dir.name} {role} contrast < 4.5",
                )
            derived = mod._derived_chrome_colors(tk)
            knob_off = mod.parse_hex_rgba(derived["knob_off"])
            chevron = mod.parse_hex_rgba(derived["chevron"])
            if tk["mode"] == "light":
                self.assertGreater(mod.relative_luminance(knob_off), mod.relative_luminance(fg), theme_dir.name)
                self.assertGreater(mod.relative_luminance(chevron), mod.relative_luminance(fg), theme_dir.name)
            else:
                self.assertLessEqual(mod.relative_luminance(knob_off), mod.relative_luminance(fg), theme_dir.name)
                self.assertLessEqual(mod.relative_luminance(chevron), mod.relative_luminance(fg), theme_dir.name)

        # Translucent background must still yield an opaque contrast foreground.
        translucent_bg = (26, 27, 38, 0.5)
        self.assertEqual(mod.contrast_fg((122, 162, 247, 1.0), translucent_bg, (169, 177, 214, 1.0))[3], 1.0)

    def test_gtk4_invariants_and_zero_dead_om_vars(self) -> None:
        import re

        tokyo = FIXTURES_DIR / "tokyo-night"
        with theme_env(tokyo, 8):
            css4 = mod.generate_gtk4_css(mod.resolve_state())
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

        import omarchy_gtk.css as css_mod

        tokyo = FIXTURES_DIR / "tokyo-night"
        with theme_env(tokyo, 0):
            st = mod.resolve_state()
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
        self.assertTrue(mod._event_relevant("config_omarchy", "shell.toml"))
        self.assertTrue(mod._event_relevant("config_omarchy", "icons.theme"))
        self.assertFalse(mod._event_relevant("config_omarchy", "language"))
        self.assertFalse(mod._event_relevant("config_omarchy", "random-notes.txt"))
        self.assertTrue(mod._event_relevant("hypr", "looknfeel.conf"))
        self.assertFalse(mod._event_relevant("hypr", "hyprland.log"))
        self.assertTrue(mod._event_relevant("current", "theme"))
        self.assertFalse(mod._event_relevant("current", "wallpaper.jpg"))

        if mod.xsi_symbolic_svg("folder") is None:
            self.skipTest("xapp-symbolic-icons not installed")
        nord = FIXTURES_DIR / "nord"
        with tempfile.TemporaryDirectory() as tmp, theme_env(nord, 0), mock.patch.dict(
            os.environ, {"OMARCHY_GTK_ICON_THEME": "Adwaita"}
        ):
            data_home = Path(tmp)
            st = mod.resolve_state()
            self.assertTrue(mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            self.assertTrue((data_home / "icons" / mod.ICON_STAMP_NAME).is_file())
            # Second identical run hits the stamp fast path and reports no changes.
            self.assertFalse(mod.sync_symbolic_folder_icons(st, data_home, uninstall=False))
            self.assertTrue(mod.sync_symbolic_folder_icons(st, data_home, uninstall=True))
            self.assertFalse((data_home / "icons" / mod.ICON_STAMP_NAME).exists())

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
                st = mod.resolve_state()
                css4 = mod.generate_gtk4_css(st)
                css3 = mod.generate_gtk3_css(st)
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
                css4_r0 = mod.generate_gtk4_css(mod.resolve_state())
            self.assertIn("border-image: linear-gradient(135deg, var(--om-hover-border-0), var(--om-hover-border-1)) 1;", css4_r0)

            # Extreme border widths must never emit negative min-width/min-height values
            (tdir / "shell.toml").write_text("[controls]\nnormal-border-width = 20\nnormal-fill-alpha = 0.3\n")
            with theme_env(tdir, 0, reduce_motion=True):
                st_big = mod.resolve_state()
                css4_big = mod.generate_gtk4_css(st_big)
                css3_big = mod.generate_gtk3_css(st_big)
            # 0.3 * 255 = 76.5 -> half-up 77 (0x4d), matching JS Math.round()
            self.assertTrue(st_big["tokens"]["controls"]["normal"]["fill"].endswith("4d"))
            self.assertNotIn("min-width: -", css4_big)
            self.assertNotIn("min-height: -", css4_big)
            self.assertNotIn("min-width: -", css3_big)
            self.assertNotIn("min-height: -", css3_big)

    def test_style_css_matches_tokyo_night_gtk4_baseline(self) -> None:
        tokyo = FIXTURES_DIR / "tokyo-night"
        with theme_env(tokyo, 0), mock.patch.dict(os.environ, {"OMARCHY_GTK_FONT_FAMILY": "monospace"}):
            generated = mod.generate_gtk4_css(mod.resolve_state())
        baseline = (ROOT / "src" / "style.css").read_text(encoding="utf-8")
        self.assertEqual(generated, baseline)

    def test_tokens_match_reference_snapshots(self) -> None:
        """Resolved tokens must equal the snapshots stored in tests/fixtures/expected."""
        for theme_dir in fixture_themes():
            expected = json.loads((EXPECTED_DIR / f"{theme_dir.name}.json").read_text())
            for radius in (0, 8):
                with theme_env(theme_dir, radius, reduce_motion=True):
                    tokens = mod.resolve_state()["tokens"]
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


if __name__ == "__main__":
    unittest.main()
