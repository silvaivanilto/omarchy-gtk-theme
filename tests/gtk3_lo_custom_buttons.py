#!/usr/bin/env python3
"""LibreOffice's in-document buttons (header/footer, page break, content control, unfloat table) under a GTK 3 stylesheet.

weld::Button::set_custom_button() paints the button content as `* { background-image: url(png); background-size; border-radius: 0;
border-width: 0; }` at GTK_STYLE_PROVIDER_PRIORITY_APPLICATION (vcl/unx/gtk3/gtkinst.cxx, WidgetBackground::use_custom_content). A theme
loaded at USER priority that sets background-image on those buttons blanks them. This builds the real .ui files, adds that provider with a
red image and reports, per state, whether the red content shows. It also checks that ordinary GTK buttons still lose Adwaita's gradients:
each is rendered again with an extra `background-image: none` above the theme, and the two renders must match.

Usage: gtk3_lo_custom_buttons.py <css> <dark|light> <tmpdir>   (prints JSON)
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
CUSTOM = (
    ("modules/swriter/ui/hfmenubutton.ui", "menubutton"),
    ("modules/swriter/ui/hfmenubutton.ui", "button"),
    ("modules/swriter/ui/pbmenubutton.ui", "menubutton"),
    ("modules/swriter/ui/unfloatbutton.ui", "button"),
    ("modules/swriter/ui/contentcontrolaliasbutton.ui", "button"),
)
STATES = {"normal": None, "hover": Gtk.StateFlags.PRELIGHT, "active": Gtk.StateFlags.ACTIVE, "checked": Gtk.StateFlags.CHECKED}
W, H = 160, 24


def render(widget: Gtk.Widget, root: Gtk.Widget, flag, extra: Gtk.CssProvider | None = None) -> bytes:
    if extra is not None:
        widget.get_style_context().add_provider(extra, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
    win = Gtk.OffscreenWindow()
    win.add(root)
    widget.set_size_request(W, H)
    win.show_all()
    widget.show()
    if flag is not None:
        widget.set_state_flags(flag, False)
    while Gtk.events_pending():
        Gtk.main_iteration()
    a = widget.get_allocation()
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, a.width, a.height)
    widget.draw(cairo.Context(surf))
    surf.flush()
    data = bytes(surf.get_data())
    win.remove(root)
    win.destroy()
    return data, surf.get_stride(), a.width, a.height


def main() -> None:
    css_path, mode, tmp = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    settings = Gtk.Settings.get_default()
    settings.set_property("gtk-application-prefer-dark-theme", mode == "dark")
    settings.set_property("gtk-enable-animations", False)
    theme = Gtk.CssProvider()
    theme.load_from_path(css_path)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), theme, Gtk.STYLE_PROVIDER_PRIORITY_USER)

    png = tmp / "content.png"
    img = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(img)
    ctx.set_source_rgb(1, 0, 0)
    ctx.paint()
    img.write_to_png(str(png))
    content_css = ('* { background-image: url("%s"); background-size: %dpx %dpx; border-radius: 0; border-width: 0; }'
                   % (png.as_uri(), W, H)).encode()

    custom = {}
    for ui, wid in CUSTOM:
        if not (UI_ROOT / ui).exists():
            continue
        for state, flag in STATES.items():
            builder = Gtk.Builder()
            builder.add_from_string(lo_ui_text(str(UI_ROOT / ui)))
            btn = builder.get_object(wid)
            root = btn
            while root.get_parent():
                root = root.get_parent()
            content = Gtk.CssProvider()
            content.load_from_data(content_css)
            btn.get_style_context().add_provider(content, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            data, stride, w, h = render(btn, root, flag)
            o = (h // 2) * stride + (w // 2) * 4
            custom.setdefault(f"{Path(ui).name}#{wid}", {})[state] = [data[o + 2], data[o + 1], data[o]] == [255, 0, 0]

    reset = Gtk.CssProvider()
    reset.load_from_data(b"* { background-image: none; }")
    ordinary = {}
    makers = {
        "button": lambda: Gtk.Button(label="Text"),
        "flat text-button": lambda: Gtk.Button(label="Text", relief=Gtk.ReliefStyle.NONE),
        "flat image-button": lambda: Gtk.Button.new_from_icon_name("edit-find-symbolic", Gtk.IconSize.BUTTON),
        "toggle": lambda: Gtk.ToggleButton(label="Toggle"),
        "suggested": lambda: Gtk.Button(label="OK"),
        "link": lambda: Gtk.LinkButton(uri="https://example.invalid", label="Link"),
    }
    for name, make in makers.items():
        for state, flag in STATES.items():
            renders = []
            for extra in (None, reset):
                btn = make()
                if name == "flat image-button":
                    btn.set_relief(Gtk.ReliefStyle.NONE)
                if name == "suggested":
                    btn.get_style_context().add_class("suggested-action")
                box = Gtk.Box()
                box.add(btn)
                renders.append(render(btn, box, flag, extra)[0])
            ordinary.setdefault(name, {})[state] = renders[0] == renders[1]
    print(json.dumps({"custom": custom, "ordinary": ordinary}))


if __name__ == "__main__":
    main()
