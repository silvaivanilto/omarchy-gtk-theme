#!/usr/bin/env python3
"""LibreOffice toolbar/notebookbar controls inside an InterimItemWindow, under a GTK 3 stylesheet.

The gtk3 VCL plugin places each toolbar .ui inside a clip (GtkSalObjectWidgetClip): an unnamed `widget` holding
`scrolledwindow > viewport`, then a `grid` and the .ui root. libreoffice-gtk3.css styles a few of these by that path
(Calc Name Box, Calc input line expand/collapse buttons, notebookbar indent fields). This builds the real .ui files in
that hierarchy and reports what the theme resolves for them, so a change in LibreOffice's .ui structure or in the
selectors shows up as a test failure instead of a silent visual regression.

Usage: gtk3_lo_interim.py <css> <dark|light>   (prints JSON)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
import cairo  # noqa: E402
from gi.repository import Gdk, Gtk  # noqa: E402

from gtk3_color_leaks import lo_ui_text  # noqa: E402

UI_ROOT = Path("/usr/lib/libreoffice/share/config/soffice.cfg")
N = Gtk.StateFlags.NORMAL


def interim(ui: str, root_id: str) -> tuple[Gtk.Builder, Gtk.Widget, Gtk.Window]:
    """Build `ui` inside LibreOffice's clip: widget > scrolledwindow > viewport > grid > root."""
    builder = Gtk.Builder()
    builder.add_from_string(lo_ui_text(str(UI_ROOT / ui)))
    root = builder.get_object(root_id)
    combos = [w for w in walk(root) if isinstance(w, Gtk.ComboBox)]
    for combo in combos:
        lo_combobox(combo)
    clip = Gtk.Fixed()  # CSS node name `widget`, like GtkSalObjectWidgetClip
    sw = Gtk.ScrolledWindow()
    vp = Gtk.Viewport()
    grid = Gtk.Grid()
    grid.attach(root, 0, 0, 1, 1)
    vp.add(grid)
    sw.add(vp)
    sw.set_size_request(400, 60)
    clip.put(sw, 0, 0)
    win = Gtk.OffscreenWindow()
    win.add(clip)
    win.show_all()
    while Gtk.events_pending():
        Gtk.main_iteration()
    return builder, vp, win


def lo_combobox(combo: Gtk.ComboBox) -> Gtk.Box:
    """Swap a GtkComboBox for LibreOffice's own `box#combobox.linked > entry.combo + button.combo` (vcl/ui/combobox.ui),
    as GtkInstanceComboBox does, keeping its place in the parent box."""
    b = Gtk.Builder()
    b.add_from_file(str(UI_ROOT / "vcl/ui/combobox.ui"))
    box = b.get_object("box")
    parent = combo.get_parent()
    expand, fill, padding, pack = parent.query_child_packing(combo)
    pos = parent.child_get_property(combo, "position")
    parent.remove(combo)
    parent.pack_start(box, expand, fill, padding) if pack == Gtk.PackType.START else parent.pack_end(box, expand, fill, padding)
    parent.reorder_child(box, pos)
    return box


def rgba(ctx: Gtk.StyleContext, state: Gtk.StateFlags = N) -> list[int]:
    c = ctx.get_property("background-color", state)
    return [round(c.red * 255), round(c.green * 255), round(c.blue * 255), round(c.alpha * 1000)]


def walk(w: Gtk.Widget):
    yield w
    if isinstance(w, Gtk.Container):
        children: list[Gtk.Widget] = []
        w.forall(children.append)  # forall: the combo's toggle button is an internal child
        for child in children:
            yield from walk(child)


def combo_parts(root: Gtk.Widget) -> dict:
    combo = next(w for w in walk(root) if w.get_name() == "combobox")
    entry = next(w for w in walk(combo) if isinstance(w, Gtk.Entry))
    button = next(w for w in walk(combo) if isinstance(w, Gtk.ToggleButton))
    box = combo.get_style_context()
    out = {"box": {"radius": box.get_property("border-radius", N), "bg_alpha": round(box.get_property("background-color", N).alpha * 1000)}}
    for name, w in (("entry", entry), ("button", button)):
        ctx = w.get_style_context()
        pad = ctx.get_padding(N)
        out[name] = {"min_height": ctx.get_property("min-height", N), "pad_top": pad.top, "pad_bottom": pad.bottom}
    return out


def corner_alphas(w: Gtk.Widget, size: int = 40, inset: int = 0) -> dict[str, int]:
    """Alpha (0-255) of the corner pixels, `inset` px in (past a padding-box background clip), when `w`'s background
    renders in a size x size box."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    Gtk.render_background(w.get_style_context(), cairo.Context(surf), 0, 0, size, size)
    surf.flush()
    data, stride = surf.get_data(), surf.get_stride()
    alpha = lambda x, y: data[y * stride + x * 4 + 3]  # noqa: E731 (ARGB32, little-endian: alpha is byte 3)
    a, m = inset, size - 1 - inset
    return {"top_left": alpha(a, a), "top_right": alpha(m, a), "bottom_right": alpha(m, m), "bottom_left": alpha(a, m)}


def main() -> None:
    css_path, mode = sys.argv[1], sys.argv[2]
    settings = Gtk.Settings.get_default()
    settings.set_property("gtk-application-prefer-dark-theme", mode == "dark")
    settings.set_property("gtk-enable-animations", False)
    theme = Gtk.CssProvider()
    theme.load_from_path(css_path)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), theme, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    out: dict = {}

    # Calc Name Box: the only vertical root box (grid > box.vertical > box#combobox).
    b, _, win = interim("modules/scalc/ui/posbox.ui", "PosBox")
    out["posbox"] = combo_parts(b.get_object("PosBox"))
    win.destroy()

    # Font name box: a horizontal root; the Name Box sizing must not reach it.
    b, _, win = interim("svx/ui/fontnamebox.ui", "FontNameBox")
    out["fontnamebox"] = combo_parts(b.get_object("FontNameBox"))
    win.destroy()

    # Calc input line expand/collapse buttons: .small-button children of the root InputBar grid.
    b, _, win = interim("modules/scalc/ui/inputbar.ui", "InputBar")
    b.get_object("down").show()  # no_show_all in the .ui; sc inputwin.cxx shows one of the two (collapsed: `down`)
    out["inputbar"] = {}
    for bid, img in (("down", "image1"), ("up", "image2")):
        ctx = b.get_object(bid).get_style_context()
        margin = b.get_object(img).get_style_context().get_margin(N)
        out["inputbar"][bid] = {
            "bg": rgba(ctx),
            "hover_bg": rgba(ctx, Gtk.StateFlags.PRELIGHT),
            "active_bg": rgba(ctx, Gtk.StateFlags.ACTIVE),
            "image_margin": [margin.left, margin.right],
            # joined to the input line like the Name Box combo: square left corners, the left border on the field's right border
            "margin_left": ctx.get_margin(N).left,
            "radius_top_left": ctx.get_property("border-radius", N),
        }
    # the field's `background` box, painted square in the field color by sc inputwin.cxx (a per-widget background-color
    # provider): render it and report which corner pixels stay transparent.
    bg_box = b.get_object("background")
    lo_bg = Gtk.CssProvider()
    lo_bg.load_from_data(b"* { background-color: #ff0000; }")
    bg_box.get_style_context().add_provider(lo_bg, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    out["inputbar_background_corners"] = corner_alphas(bg_box)
    field = b.get_object("scrolledwindow")  # scrolledwindow#monoborder: background clipped inside its border
    out["inputbar_field_corners"] = corner_alphas(field, inset=field.get_style_context().get_border(N).left)
    win.destroy()

    # Notebookbar indent fields: the clip's viewport is transparent, the spin fields keep the window background.
    b, vp, win = interim("svx/ui/paralrspacing.ui", "ParaLRSpacingWindow")
    spin = b.get_object("beforetextindent").get_style_context()
    out["paralrspacing"] = {
        "viewport_bg": rgba(vp.get_style_context()),
        "spin_bg": rgba(spin),
        "spin_hover_bg": rgba(spin, Gtk.StateFlags.PRELIGHT),
    }
    win.destroy()

    # Combo popup separator rows (Calc Name Box): gtk_render_line in the `color` of treeview.view.separator.
    pop = Gtk.Window(type=Gtk.WindowType.POPUP)
    pop.set_name("gtk-combobox-popup-window")
    tree = Gtk.TreeView()
    pop.add(tree)
    sep = tree.get_style_context()
    sep.add_class("separator")
    c = sep.get_property("color", N)
    out["popup_separator"] = [round(c.red * 255), round(c.green * 255), round(c.blue * 255), round(c.alpha * 1000)]
    sep.remove_class("separator")
    out["popup_list_bg"] = rgba(sep)
    # FieldColor: the gtk3 plugin reads it from a `GtkTextView.view` path (vcl/unx/gtk3/salnativewidgets-gtk.cxx UpdateSettings)
    path = Gtk.WidgetPath()
    path.append_type(Gtk.TextView)
    path.iter_add_class(-1, "view")
    field = Gtk.StyleContext()
    field.set_path(path)
    out["field_color"] = rgba(field)
    pop.destroy()

    # Input line scrollbar: shown on hover even when nothing scrolls, at full height; the slider is inset from the
    # field's border and its rounded corners.
    out["monoborder_slider"] = {}
    for orient in ("vertical", "horizontal"):
        path = Gtk.WidgetPath()
        path.append_type(Gtk.ScrolledWindow)
        path.iter_set_object_name(-1, "scrolledwindow")
        path.iter_set_name(-1, "monoborder")
        path.append_type(Gtk.Scrollbar)
        path.iter_set_object_name(-1, "scrollbar")
        path.iter_add_class(-1, orient)
        for node in ("contents", "trough", "slider"):
            path.append_type(Gtk.Widget)
            path.iter_set_object_name(-1, node)
        ctx = Gtk.StyleContext()
        ctx.set_path(path)
        m = ctx.get_margin(N)
        out["monoborder_slider"][orient] = [m.top, m.right, m.bottom, m.left]

    print(json.dumps(out))


if __name__ == "__main__":
    main()
