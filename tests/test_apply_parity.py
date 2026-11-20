#!/usr/bin/env python3
"""Unit and token-parity tests for bin/omarchy-gtk-apply."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
APPLY_PATH = ROOT / "bin" / "omarchy-gtk-apply"
OMARCHY_UI_ROOT = ROOT.parent / "omarchy-ui"
FIXTURES_DIR = OMARCHY_UI_ROOT / "fixtures" / "themes"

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
    env = {"OMARCHY_UI_THEME_DIR": str(theme_dir), "OMARCHY_UI_ROUNDING": str(rounding)}
    if reduce_motion:
        env["OMARCHY_UI_REDUCE_MOTION"] = "1"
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
                '[controls]\nnormal-color = "0xffaabbcc"\nhover-cursor-color = "rgb(10, 20, 30)"\n'
                'hover-cursor-border = "accent foreground 45deg"\n'
                'normal-border-width-bottom = 2\n'
                '[popups]\nbackground = "rgba(10, 20, 30, 0.5)"\n'
            )
            with theme_env(tdir, 0, reduce_motion=True):
                st = mod.fallback_state()
            controls = st["tokens"]["controls"]
            self.assertEqual(controls["normal"]["fill"][:7], "#aabbcc")
            self.assertEqual(controls["normal"]["border"]["widths"], [1, 1, 2, 1])
            self.assertEqual(controls["hover"]["fill"][:7], "#0a141e")
            self.assertIsNotNone(controls["hover"]["border"]["gradient"])
            self.assertEqual(controls["hover"]["border"]["gradient"]["angle"], 45.0)
            self.assertEqual(st["tokens"]["surfaces"]["popups"]["background"][:7], "#0a141e")

    def test_apply_and_uninstall_in_temp_config(self) -> None:
        theme_dir = FIXTURES_DIR / "tokyo-night"
        if not theme_dir.is_dir():
            self.skipTest("no omarchy-ui fixtures")
        with tempfile.TemporaryDirectory() as tmp, theme_env(theme_dir, 8):
            st = mod.fallback_state()
            gtk4_dir = Path(tmp) / "gtk-4.0"
            gtk3_dir = Path(tmp) / "gtk-3.0"
            mod.apply_state(st, gtk4_dir, gtk3_dir, "test", quiet=True)
            css4 = (gtk4_dir / "omarchy.css").read_text()
            css3 = (gtk3_dir / "omarchy.css").read_text()
            self.assertIn("--om-fg-darker-14:", css4)
            self.assertIn("--om-fg-rule:", css4)
            self.assertIn("--om-fg-38:", css4)
            self.assertIn("border-radius: 8px;", css4)
            self.assertIn("border-radius: 8px;", css3)
            self.assertIn('@import url("omarchy.css");', (gtk4_dir / "gtk.css").read_text())
            mod.update_import_block(gtk4_dir / "gtk.css", "", uninstall=True)
            self.assertFalse((gtk4_dir / "gtk.css").exists())

    def test_gtk3_css_parses_and_covers_controls(self) -> None:
        themes = fixture_themes()
        if not themes:
            self.skipTest("no omarchy-ui fixtures")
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
                    css3 = mod.generate_gtk3_css(mod.fallback_state())
                    lo_css = mod.generate_libreoffice_css(mod.fallback_state())
                    xp_css = mod.generate_xdg_portal_css(mod.fallback_state())
                self.assertIn("toolbutton", lo_css, f"{ctx} libreoffice css empty")
                self.assertNotIn(":focus-within", lo_css)
                for marker in GTK3_MARKERS:
                    self.assertIn(marker, css3, f"{ctx} missing {marker}")
                self.assertNotIn(":focus-within", css3, f"{ctx} uses unsupported :focus-within")
                if Gtk is None:
                    continue
                errors: list[tuple[int, str]] = []
                provider = Gtk.CssProvider()
                provider.connect(
                    "parsing-error",
                    lambda _p, sec, err, errors=errors: errors.append((sec.get_start_line(), err.message)),
                )
                provider.load_from_data(css3.encode("utf-8"))
                self.assertEqual(errors, [], f"{ctx}: {errors}")
                lo_provider = Gtk.CssProvider()
                lo_errors: list[tuple[int, str]] = []
                lo_provider.connect(
                    "parsing-error",
                    lambda _p, sec, err, lo_errors=lo_errors: lo_errors.append((sec.get_start_line(), err.message)),
                )
                lo_provider.load_from_data(lo_css.encode("utf-8"))
                self.assertEqual(lo_errors, [], f"{ctx} libreoffice: {lo_errors}")
                xp_provider = Gtk.CssProvider()
                xp_errors: list[tuple[int, str]] = []
                xp_provider.connect(
                    "parsing-error",
                    lambda _p, sec, err, xp_errors=xp_errors: xp_errors.append((sec.get_start_line(), err.message)),
                )
                xp_provider.load_from_data(xp_css.encode("utf-8"))
                self.assertEqual(xp_errors, [], f"{ctx} xdg-portal: {xp_errors}")

    def test_gtk3_state_specificity_invariants(self) -> None:
        tokyo = FIXTURES_DIR / "tokyo-night"
        if not tokyo.is_dir():
            self.skipTest("no omarchy-ui fixtures")
        try:
            import gi

            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk
        except Exception:
            self.skipTest("GTK 3 GI bindings not available")

        with theme_env(tokyo, 8):
            css3 = mod.generate_gtk3_css(mod.fallback_state())
        self.assertIn("border-radius: 0; font-size:", css3)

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

        # Stackswitcher (including inside headerbar) and spinbutton internal buttons must not leak 1px borders
        ss_b, ss_a = probe([("stackswitcher", []), ("button", [])], Gtk.StateFlags.CHECKED | Gtk.StateFlags.PRELIGHT)
        self.assertEqual((ss_b, ss_a), ((0, 0, 0, 0), 0.0))
        hb_ss_b, hb_ss_a = probe(
            [("headerbar", []), ("stackswitcher", []), ("button", [])],
            Gtk.StateFlags.CHECKED,
        )
        self.assertEqual((hb_ss_b, hb_ss_a), ((0, 0, 0, 0), 0.0))
        sb_b, sb_a = probe([("spinbutton", []), ("button", [])], Gtk.StateFlags.CHECKED | Gtk.StateFlags.PRELIGHT)
        self.assertEqual((sb_b, sb_a), ((0, 0, 0, 0), 0.0))

        # Disabled textview.view must stay transparent (not overridden by .view:disabled)
        _, tv_dis_a = probe([("textview", ["view"])], Gtk.StateFlags.INSENSITIVE)
        self.assertEqual(tv_dis_a, 0.0)

        # GTK 3 popover tail suppression: outer popover is transparent/borderless, inner child carries popup box
        pop_b, pop_a = probe([("popover", ["background"])], Gtk.StateFlags.NORMAL)
        pop_child_b, pop_child_a = probe([("popover", ["background"]), ("stack", [])], Gtk.StateFlags.NORMAL)
        self.assertEqual((pop_b, pop_a), ((0, 0, 0, 0), 0.0))
        self.assertEqual((pop_child_b, pop_child_a), ((1, 1, 1, 1), 1.0))

    def test_style_css_matches_tokyo_night_gtk4_baseline(self) -> None:
        tokyo = FIXTURES_DIR / "tokyo-night"
        if not tokyo.is_dir():
            self.skipTest("no omarchy-ui fixtures")
        with theme_env(tokyo, 0):
            generated = mod.generate_gtk4_css(mod.fallback_state())
        baseline = (ROOT / "src" / "style.css").read_text(encoding="utf-8")
        self.assertEqual(generated, baseline)

    def test_parity_with_core_omarchy_theme(self) -> None:
        core_bin = mod.find_omarchy_theme()
        themes = fixture_themes()
        if not core_bin or not themes:
            self.skipTest("omarchy-theme binary or fixtures not available")
        for theme_dir in themes:
            for radius in (0, 8):
                env = dict(os.environ)
                env["OMARCHY_UI_THEME_DIR"] = str(theme_dir)
                env["OMARCHY_UI_ROUNDING"] = str(radius)
                env["OMARCHY_UI_REDUCE_MOTION"] = "1"
                res = subprocess.run([core_bin, "--state"], env=env, capture_output=True, text=True, check=True)
                core = json.loads(res.stdout)

                with theme_env(theme_dir, radius, reduce_motion=True):
                    fb = mod.fallback_state()

                ctx = f"{theme_dir.name} r={radius}"
                ct = core["tokens"]
                ft = fb["tokens"]
                self.assertEqual(ft["mode"], ct["mode"], ctx)
                self.assertEqual(ft["radius"], ct["radius"], ctx)
                self.assertEqual(ft["palette"], ct["palette"], ctx)
                self.assertEqual(ft["roles"], ct["roles"], ctx)
                for fk, fv in ft["font"].items():
                    self.assertEqual(fv, ct["font"][fk], f"{ctx} font.{fk}")
                for sk, sv in ft["spacing"].items():
                    self.assertEqual(sv, ct["spacing"][sk], f"{ctx} spacing.{sk}")
                for st_name in ("normal", "hover", "focus", "selected", "pressed", "selection"):
                    self.assertEqual(ft["controls"][st_name], ct["controls"][st_name], f"{ctx} controls.{st_name}")
                for surf_name in ("popups", "tooltip", "menu"):
                    for k, v in ft["surfaces"][surf_name].items():
                        self.assertEqual(v, ct["surfaces"][surf_name][k], f"{ctx} surfaces.{surf_name}.{k}")


if __name__ == "__main__":
    unittest.main()
