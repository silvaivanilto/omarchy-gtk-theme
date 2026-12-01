#!/usr/bin/env python3
"""Report GTK 3 colors that leak from Adwaita through the generated omarchy.css.

Loads the generated CSS at USER priority over Adwaita (light or dark), builds the
real gtk3-widget-factory UI plus widgets it lacks (file chooser, color/font
choosers, info bars, places sidebar, dialogs, ...), forces every state on every
widget and prints each computed `color`, `background-color` or visible border
color that is not one of the colors the generated CSS defines.

Usage (needs a display, e.g. GDK_BACKEND=broadway with broadwayd):
    gtk3_color_leaks.py <omarchy.css> <widget-factory.ui> <dark|light>
Exit status: 0 when nothing leaks, 1 otherwise.
"""

from __future__ import annotations

import re
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

RGBA_RE = re.compile(r"rgba\((\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\)")
STATES = {
    "normal": Gtk.StateFlags.NORMAL,
    "hover": Gtk.StateFlags.PRELIGHT,
    "active": Gtk.StateFlags.ACTIVE,
    "checked": Gtk.StateFlags.CHECKED,
    "selected": Gtk.StateFlags.SELECTED,
    "disabled": Gtk.StateFlags.INSENSITIVE,
    "focus": Gtk.StateFlags.FOCUSED,
    "backdrop": Gtk.StateFlags.BACKDROP,
    "link": Gtk.StateFlags.LINK,
    "visited": Gtk.StateFlags.VISITED,
}


def _key(c: Gdk.RGBA) -> tuple[int, int, int, int]:
    return (round(c.red * 255), round(c.green * 255), round(c.blue * 255), round(c.alpha * 100))


def _allowed_colors(css_text: str) -> set[tuple[int, int, int, int]]:
    allowed = {(0, 0, 0, 0)}
    for m in RGBA_RE.finditer(css_text):
        allowed.add((int(m[1]), int(m[2]), int(m[3]), round(float(m[4]) * 100)))
    return allowed


def _is_allowed(c: Gdk.RGBA, allowed: set[tuple[int, int, int, int]]) -> bool:
    k = _key(c)
    if k[3] == 0:
        return True
    return any(all(abs(k[i] - a[i]) <= 1 for i in range(4)) for a in allowed)


def _describe(w: Gtk.Widget) -> str:
    sc = w.get_style_context()
    name = sc.get_path().iter_get_object_name(-1) or type(w).__name__
    parent = w.get_parent()
    pname = parent.get_style_context().get_path().iter_get_object_name(-1) if parent else "-"
    return f"{type(w).__name__}<{name}{''.join('.' + c for c in sc.list_classes())}> in <{pname}>"


def _extra_windows() -> list[Gtk.Window]:
    """Widgets real apps (and the xdg-desktop-portal file chooser) use that widget-factory lacks."""
    wins: list[Gtk.Window] = []

    def win(child: Gtk.Widget) -> Gtk.Window:
        w = Gtk.Window()
        w.add(child)
        w.show_all()
        wins.append(w)
        return w

    chooser = Gtk.FileChooserWidget(action=Gtk.FileChooserAction.OPEN)
    chooser.set_size_request(900, 600)
    win(chooser)
    win(Gtk.ColorChooserWidget())
    win(Gtk.FontChooserWidget())

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    for kind in (
        Gtk.MessageType.INFO,
        Gtk.MessageType.WARNING,
        Gtk.MessageType.ERROR,
        Gtk.MessageType.QUESTION,
        Gtk.MessageType.OTHER,
    ):
        bar = Gtk.InfoBar(message_type=kind, show_close_button=True)
        bar.get_content_area().add(Gtk.Label(label="<a href='https://example.org'>link</a> text", use_markup=True))
        bar.add_button("Act", 1)
        box.add(bar)
    places = Gtk.PlacesSidebar()
    places.set_size_request(200, 400)
    box.add(places)
    status = Gtk.Statusbar()
    status.push(0, "status")
    box.add(status)
    search = Gtk.SearchBar()
    search.add(Gtk.SearchEntry())
    search.set_search_mode(True)
    box.add(search)
    toolbar = Gtk.Toolbar()
    toolbar.insert(Gtk.ToolButton(icon_name="document-new"), 0)
    toolbar.insert(Gtk.ToggleToolButton(icon_name="edit-find"), 1)
    box.add(toolbar)
    box.add(Gtk.Calendar())
    box.add(Gtk.LinkButton(uri="https://example.org", label="link"))
    error_entry = Gtk.Entry()
    error_entry.get_style_context().add_class("error")
    box.add(error_entry)
    store = Gtk.ListStore(str)
    store.append(["row"])
    tree = Gtk.TreeView(model=store)
    tree.append_column(Gtk.TreeViewColumn("column", Gtk.CellRendererText(), text=0))
    box.add(tree)
    main = win(box)
    header = Gtk.HeaderBar(title="Title", subtitle="Subtitle", show_close_button=True)
    header.pack_start(Gtk.Button(label="Button"))
    main.set_titlebar(header)
    header.show_all()

    about = Gtk.AboutDialog(program_name="App", version="1", comments="comments", website="https://example.org")
    message = Gtk.MessageDialog(
        message_type=Gtk.MessageType.QUESTION,
        buttons=Gtk.ButtonsType.OK_CANCEL,
        text="Primary",
        secondary_text="Secondary",
    )
    assistant = Gtk.Assistant()
    page = Gtk.Label(label="page")
    assistant.append_page(page)
    assistant.set_page_title(page, "Intro")
    for dialog in (about, message, assistant):
        dialog.show_all()
        wins.append(dialog)
    return wins


def setup_css(css_text: str, dark: bool) -> set[tuple[int, int, int, int]]:
    """Load the CSS at USER priority over Adwaita and return the colors it defines."""
    settings = Gtk.Settings.get_default()
    settings.set_property("gtk-theme-name", "Adwaita")
    settings.set_property("gtk-application-prefer-dark-theme", dark)
    settings.set_property("gtk-enable-animations", False)  # no half-way transition colors
    provider = Gtk.CssProvider()
    provider.load_from_data(css_text.encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    return _allowed_colors(css_text)


def check_windows(wins: list[Gtk.Window], allowed: set[tuple[int, int, int, int]]) -> list[str]:
    """Force every state on every widget of `wins` and list the colors not in `allowed`."""
    leaks: dict[tuple[str, str, tuple[int, int, int, int]], list[str]] = {}

    def check(w: Gtk.Widget) -> None:
        sc = w.get_style_context()
        orig = w.get_state_flags()
        is_tree = isinstance(w, Gtk.TreeView)  # tree/grid lines use border colors at width 0
        for state_name, flag in STATES.items():
            w.set_state_flags(flag | (orig & Gtk.StateFlags.DIR_LTR), True)
            st = sc.get_state()
            border = sc.get_border(st)
            props = {
                "color": sc.get_color(st),
                "background-color": sc.get_property("background-color", st),
                "border-top-color": sc.get_property("border-top-color", st) if (border.top or is_tree) else None,
                "border-left-color": sc.get_property("border-left-color", st) if (border.left or is_tree) else None,
            }
            for prop, color in props.items():
                if color is not None and not _is_allowed(color, allowed):
                    leaks.setdefault((_describe(w), prop, _key(color)), []).append(state_name)
        w.set_state_flags(orig, True)

    def walk(w: Gtk.Widget) -> None:
        check(w)
        if isinstance(w, Gtk.Container):
            w.forall(walk)

    for w in wins:
        walk(w)
    return [
        f"{desc} :: {prop} = rgba{color} @ {','.join(sorted(set(states)))}" for (desc, prop, color), states in leaks.items()
    ]


def _show_builder_windows(builder: Gtk.Builder) -> list[Gtk.Window]:
    wins = [o for o in builder.get_objects() if isinstance(o, Gtk.Window)]
    for w in wins:
        w.show_all()
    return wins


def find_leaks(css_text: str, ui_text: str, dark: bool) -> list[str]:
    allowed = setup_css(css_text, dark)
    builder = Gtk.Builder()
    builder.add_from_string(ui_text.replace('class="MyTextView"', 'class="GtkTextView"'))
    wins = [o for o in builder.get_objects() if isinstance(o, Gtk.Window)]
    for w in wins:
        if w.get_visible():
            w.show_all()
        else:
            w.realize()
    wins += _extra_windows()
    GLib.MainContext.default().iteration(False)
    return check_windows(wins, allowed)


# --- LibreOffice dialogs -------------------------------------------------------------------------

# LibreOffice-only classes in its .ui files, mapped to the GTK widgets the gtk3 VCL plugin builds for them.
LO_CLASS_MAP = {
    "VclOptionalBox": "GtkBox",
    "svtlo-ManagedMenuButton": "GtkMenuButton",
    "sfxlo-PriorityMergedHBox": "GtkBox",
    "sfxlo-PriorityHBox": "GtkBox",
    "sfxlo-DropdownBox": "GtkBox",
    "sfxlo-ContextVBox": "GtkBox",
}
_ACCESSIBLE_RE = re.compile(r'<child internal-child="accessible">.*?</child>', re.S)
_A11Y_RE = re.compile(r"<accessibility>.*?</accessibility>", re.S)


def lo_ui_text(path: str) -> str | None:
    """A LibreOffice .ui file prepared for GtkBuilder, or None when it is not a gtk3 weld dialog."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if "sfxlo-Notebookbar" in text or "NotebookBar" in text:
        return None  # notebookbars are drawn by VCL, not by GTK widgets
    text = _A11Y_RE.sub("", _ACCESSIBLE_RE.sub("", text))
    for src, dst in LO_CLASS_MAP.items():
        text = text.replace(f'class="{src}"', f'class="{dst}"')
    return text


def lo_windows(paths: list[str]) -> tuple[list[Gtk.Window], list[str]]:
    """Build every LibreOffice dialog in `paths`; also returns the files GtkBuilder could not load."""
    wins: list[Gtk.Window] = []
    skipped: list[str] = []
    for path in paths:
        text = lo_ui_text(path)
        if text is None:
            continue
        builder = Gtk.Builder()
        builder.set_translation_domain("")
        try:
            builder.add_from_string(text)
        except GLib.Error as err:
            skipped.append(f"{path}: {err.message}")
            continue
        wins += _show_builder_windows(builder)
        # Tab pages and sidebar panels have a plain container as root: host them in a window like LibreOffice does.
        for obj in builder.get_objects():
            if isinstance(obj, Gtk.Widget) and not isinstance(obj, (Gtk.Window, Gtk.Menu, Gtk.Popover)) and obj.get_parent() is None:
                host = Gtk.Window()
                host.add(obj)
                host.show_all()
                wins.append(host)
    GLib.MainContext.default().iteration(False)
    return wins, skipped


def main() -> int:
    if sys.argv[1] == "--libreoffice":
        # gtk3_color_leaks.py --libreoffice <css> <dark|light> <file.ui>...
        css_path, mode, paths = sys.argv[2], sys.argv[3], sys.argv[4:]
        with open(css_path, encoding="utf-8") as fh:
            allowed = setup_css(fh.read(), mode == "dark")
        leaks, skipped, count = [], [], 0
        for path in paths:  # one file at a time keeps the display server's window count low
            wins, file_skipped = lo_windows([path])
            skipped += file_skipped
            count += len(wins)
            leaks += [f"{path.rsplit('/', 3)[-3]}/{path.rsplit('/', 1)[-1]}: {line}" for line in check_windows(wins, allowed)]
            for w in wins:
                w.destroy()
        for line in skipped:
            print(f"# skipped {line}", file=sys.stderr)
        print(f"# {count} windows from {len(paths)} files", file=sys.stderr)
        for line in leaks:
            print(line)
        return 1 if leaks else 0
    css_path, ui_path, mode = sys.argv[1:4]
    with open(css_path, encoding="utf-8") as fh:
        css_text = fh.read()
    with open(ui_path, encoding="utf-8") as fh:
        ui_text = fh.read()
    leaks = find_leaks(css_text, ui_text, mode == "dark")
    for line in leaks:
        print(line)
    return 1 if leaks else 0


if __name__ == "__main__":
    sys.exit(main())
