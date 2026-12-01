#!/usr/bin/env python3
"""Render LibreOffice's native VCL parts the way drawNativeControl does (vcl/unx/gtk3/salnativewidgets-gtk.cxx),
on the synthetic style contexts rebuilt by tests/gtk3_vcl_contexts.py, as a parts x states gallery PNG.

Usage (needs a display, e.g. GDK_BACKEND=broadway with broadwayd):
    gtk3_vcl_gallery.py <css-file> <dark|light> <out.png>
"""
import contextlib
import io
import runpy
import sys
from pathlib import Path

import cairo
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

css_path, mode, out_png = sys.argv[1], sys.argv[2], sys.argv[3]
sys.argv = [sys.argv[0], css_path, mode]
with contextlib.redirect_stdout(io.StringIO()):
    ns = runpy.run_path(str(Path(__file__).resolve().parent / "gtk3_vcl_contexts.py"))
S = ns["S"]; F = Gtk.StateFlags
STATES = [("normal", F.NORMAL), ("hover", F.PRELIGHT), ("pressed", F.ACTIVE | F.PRELIGHT), ("focus", F.FOCUSED), ("checked", F.CHECKED), ("disabled", F.INSENSITIVE)]
W, H, LW = 120, 44, 150
parts = []
def rc(ctx, cr, x, y, w, h, fl):
    s = ctx.get_state(); ctx.set_state(fl)
    Gtk.render_background(ctx, cr, x, y, w, h); Gtk.render_frame(ctx, cr, x, y, w, h); ctx.set_state(s)
def part(name):
    def deco(fn): parts.append((name, fn)); return fn
    return deco
@part("Pushbutton")
def _(cr, x, y, fl): rc(S["Button"], cr, x + 10, y + 8, 100, 28, fl)
@part("Editbox")
def _(cr, x, y, fl): rc(S["Entry"], cr, x + 10, y + 8, 100, 28, fl)
@part("MultilineEdit")
def _(cr, x, y, fl): rc(S["TextView"], cr, x + 10, y + 8, 100, 28, fl)
@part("Checkbox")
def _(cr, x, y, fl):
    c = S["CheckButtonCheck"]; s = c.get_state(); c.set_state(fl)
    Gtk.render_background(c, cr, x + 50, y + 14, 16, 16); Gtk.render_check(c, cr, x + 50, y + 14, 16, 16); Gtk.render_frame(c, cr, x + 50, y + 14, 16, 16); c.set_state(s)
@part("Radiobutton")
def _(cr, x, y, fl):
    c = S["RadioButtonRadio"]; s = c.get_state(); c.set_state(fl)
    Gtk.render_background(c, cr, x + 50, y + 14, 16, 16); Gtk.render_option(c, cr, x + 50, y + 14, 16, 16); Gtk.render_frame(c, cr, x + 50, y + 14, 16, 16); c.set_state(s)
def combo(cr, x, y, fl, pre):
    rc(S[pre], cr, x + 10, y + 8, 100, 28, fl); rc(S[pre + "Box"], cr, x + 10, y + 8, 100, 28, fl)
    if pre == "Combobox": rc(S["ComboboxEntry"], cr, x + 10, y + 8, 72, 28, fl)
    rc(S[pre + "Button"], cr, x + (82 if pre == "Combobox" else 10), y + 8, 28 if pre == "Combobox" else 100, 28, fl)
    a = S[pre + "Arrow"]; s = a.get_state(); a.set_state(fl); Gtk.render_arrow(a, cr, 3.14159, x + 88, y + 16, 12); a.set_state(s)
@part("Combobox")
def _(cr, x, y, fl): combo(cr, x, y, fl, "Combobox")
@part("Listbox")
def _(cr, x, y, fl): combo(cr, x, y, fl, "Listbox")
@part("SpinButtons")
def _(cr, x, y, fl):
    rc(S["Window"], cr, x + 10, y + 8, 100, 28, F.NORMAL); rc(S["Spin"], cr, x + 10, y + 8, 100, 28, fl)
    for k, bx, icon in (("SpinDown", 54, "list-remove-symbolic"), ("SpinUp", 82, "list-add-symbolic")):
        c = S[k]; s = c.get_state(); c.set_state(fl)
        Gtk.render_background(c, cr, x + bx, y + 8, 28, 28); Gtk.render_frame(c, cr, x + bx, y + 8, 28, 28); c.set_state(s)
@part("Scrollbar H")
def _(cr, x, y, fl):
    for k in ("HScrollbar", "HScrollContents", "HScrollTrough"): rc(S[k], cr, x + 10, y + 16, 100, 12, F.NORMAL)
    rc(S["HScrollSlider"], cr, x + 30, y + 17, 40, 10, fl)
@part("Progress")
def _(cr, x, y, fl):
    t, p = S["ProgressTrough"], S["ProgressProgress"]
    rc(t, cr, x + 10, y + 18, 100, 8, fl); rc(p, cr, x + 10, y + 18, 60, 8, fl)
@part("TabItem")
def _(cr, x, y, fl):
    rc(S["NotebookHeader"], cr, x + 5, y + 6, 110, 34, F.NORMAL); rc(S["NotebookTab"], cr, x + 20, y + 8, 80, 30, fl)
    lab = S["NotebookTabLabel"]; s = lab.get_state(); lab.set_state(fl)
    Gtk.render_layout(lab, cr, x + 40, y + 14, ns["top"].create_pango_layout("Tab")); lab.set_state(s)
@part("TabPane/Body")
def _(cr, x, y, fl): rc(S["Notebook"], cr, x + 10, y + 6, 100, 32, fl); rc(S["NotebookStack"], cr, x + 14, y + 10, 92, 24, fl)
@part("Frame")
def _(cr, x, y, fl): rc(S["Frame"], cr, x + 10, y + 6, 100, 32, fl)
@part("MenuBar item")
def _(cr, x, y, fl):
    rc(S["MenuBar"], cr, x, y + 4, W, 36, F.NORMAL); rc(S["MenuBarItem"], cr, x + 20, y + 8, 80, 28, fl)
@part("Menu item")
def _(cr, x, y, fl):
    rc(S["Menu"], cr, x, y, W, H, F.NORMAL); rc(S["MenuItem"], cr, x + 4, y + 8, W - 8, 28, fl)
    c = S["CheckMenuItemCheck"]; s = c.get_state(); c.set_state(fl | F.CHECKED); Gtk.render_check(c, cr, x + 12, y + 14, 16, 16); c.set_state(s)
    a = S["MenuItemArrow"]; s = a.get_state(); a.set_state(fl); Gtk.render_arrow(a, cr, 3.14159 / 2, x + 96, y + 16, 12); a.set_state(s)
@part("Menu separator")
def _(cr, x, y, fl):
    rc(S["Menu"], cr, x, y, W, H, F.NORMAL); c = S["SepMenuItemSep"]; s = c.get_state(); c.set_state(F.BACKDROP | F.INSENSITIVE)
    Gtk.render_line(c, cr, x + 8, y + 22, x + W - 8, y + 22); c.set_state(s)
@part("Toolbar button")
def _(cr, x, y, fl): rc(S["Toolbar"], cr, x, y + 2, W, 40, F.NORMAL); rc(S["ToolButton"], cr, x + 40, y + 6, 36, 32, fl)
@part("List header")
def _(cr, x, y, fl): rc(S["TreeHeaderButton"], cr, x + 10, y + 8, 100, 28, fl)

surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, LW + W * len(STATES), 24 + H * len(parts)); cr = cairo.Context(surf)
win = S["Window"]; Gtk.render_background(win, cr, 0, 0, surf.get_width(), surf.get_height())
lay = ns["top"].create_pango_layout("")
for j, (sn, _) in enumerate(STATES):
    lay.set_text(sn, -1); Gtk.render_layout(win, cr, LW + j * W + 10, 4, lay)
for i, (name, fn) in enumerate(parts):
    y = 24 + i * H
    lay.set_text(name, -1); Gtk.render_layout(win, cr, 6, y + 14, lay)
    for j, (sn, fl) in enumerate(STATES):
        cr.save(); fn(cr, LW + j * W, y, fl); cr.restore()
surf.write_to_png(out_png)
