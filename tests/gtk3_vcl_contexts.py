#!/usr/bin/env python3
"""Rebuild the style contexts LibreOffice's gtk3 VCL plugin draws with and report what it reads from them.

LibreOffice paints its native controls (vcl/unx/gtk3/salnativewidgets-gtk.cxx: createStyleContext and the
GtkSalGraphics constructor) on synthetic GtkWidgetPath contexts with no real widget ancestry, and reads its
system colors (GtkSalGraphics::updateSettings) from them with the alpha dropped. This rebuilds every one of
those paths, reads background, color and border in each state, flags colors the generated CSS does not
produce (Adwaita leaks), and derives the StyleSettings colors LibreOffice would get.

Usage (needs a display, e.g. GDK_BACKEND=broadway with broadwayd):
    gtk3_vcl_contexts.py <css-file> <dark|light>    -> JSON on stdout
"""
import json
import sys
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GObject

css_path, mode = sys.argv[1], sys.argv[2]
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from gtk3_color_leaks import _allowed_colors, _is_allowed  # noqa: E402

css_text = open(css_path, encoding="utf-8").read()
Gtk.Settings.get_default().set_property("gtk-theme-name", "Adwaita")
Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", mode == "dark")
# Read settled values: real-widget contexts (toolbar button, tree header, text view) otherwise return CSS transition frames.
Gtk.Settings.get_default().set_property("gtk-enable-animations", False)
prov = Gtk.CssProvider(); prov.load_from_data(css_text.encode())
Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)
allowed = _allowed_colors(css_text)

top = Gtk.Window(); top.realize()
TOP = top.get_style_context()
T = lambda name: getattr(Gtk, name[3:]).__gtype__ if name else GObject.TYPE_NONE
S = {}

def make(path, parent=None):
    ctx = Gtk.StyleContext(); ctx.set_screen(Gdk.Screen.get_default()); ctx.set_path(path)
    ctx.set_parent(parent if parent is not None else TOP)
    return ctx

def new(tname, name, *classes):
    p = Gtk.WidgetPath(); p.append_type(T(tname)); p.iter_set_object_name(-1, name)
    for c in classes: p.iter_add_class(-1, c)
    return p

def child(parent_key, tname, name, *classes, extra=None):
    p = S[parent_key].get_path().copy()
    if extra: p.append_type(T(extra))
    p.append_type(T(tname)); p.iter_set_object_name(-1, name)
    for c in classes: p.iter_add_class(-1, c)
    return make(p, S[parent_key])

def sibs_path(parent_key, which):
    p = S[parent_key].get_path().copy()
    sib = Gtk.WidgetPath()
    sib.append_type(T("GtkEntry")); sib.iter_set_object_name(-1, "entry"); sib.iter_add_class(-1, "combo")
    sib.append_type(T("GtkButton")); sib.iter_set_object_name(-1, "button"); sib.iter_add_class(-1, "combo")
    p.append_with_siblings(sib, which)
    return make(p, S[parent_key])

S["Window"] = make(new(None, "window", "background"), TOP)
S["Button"] = make(new("GtkButton", "button"))
S["LinkButton"] = make(new("GtkButton", "button", "link"))
S["CheckButton"] = make(new("GtkCheckButton", "checkbutton"))
S["CheckButtonCheck"] = child("CheckButton", "GtkCheckButton", "check")
S["RadioButton"] = make(new("GtkRadioButton", "radiobutton"))
S["RadioButtonRadio"] = child("RadioButton", "GtkRadioButton", "radio")
S["Entry"] = make(new("GtkEntry", "entry"))
S["Combobox"] = make(new(None, "combobox"))
S["ComboboxBox"] = child("Combobox", None, "box", "horizontal", "linked")
S["ComboboxEntry"] = sibs_path("ComboboxBox", 0)
S["ComboboxButton"] = sibs_path("ComboboxBox", 1)
S["ComboboxButtonBox"] = child("ComboboxButton", None, "box", "horizontal")
S["ComboboxArrow"] = child("ComboboxButtonBox", "GtkButton", "arrow", extra="GtkRadioButton")
S["Listbox"] = make(new(None, "combobox"))
S["ListboxBox"] = child("Listbox", None, "box", "horizontal", "linked")
p = S["ListboxBox"].get_path().copy(); sib = Gtk.WidgetPath(); sib.append_type(T("GtkButton")); sib.iter_set_object_name(-1, "button"); sib.iter_add_class(-1, "combo"); p.append_with_siblings(sib, 0)
S["ListboxButton"] = make(p, S["ListboxBox"])
S["ListboxButtonBox"] = child("ListboxButton", None, "box", "horizontal")
S["ListboxArrow"] = child("ListboxButtonBox", "GtkButton", "arrow", extra="GtkRadioButton")
S["Spin"] = child("Window", "GtkSpinButton", "spinbutton", "horizontal")
S["SpinUp"] = child("Spin", "GtkSpinButton", "button", "up")
S["SpinDown"] = child("Spin", "GtkSpinButton", "button", "down")
for o in ("vertical", "horizontal"):
    k = o[0].upper()
    S[f"{k}Scrollbar"] = make(new("GtkScrollbar", "scrollbar", o))
    S[f"{k}ScrollContents"] = child(f"{k}Scrollbar", "GtkScrollbar", "contents")
    S[f"{k}ScrollTrough"] = child(f"{k}ScrollContents", "GtkScrollbar", "trough")
    S[f"{k}ScrollSlider"] = child(f"{k}ScrollTrough", "GtkScrollbar", "slider")
    S[f"{k}ScrollButton"] = child(f"{k}Scrollbar", "GtkScrollbar", "button")
S["Progress"] = make(new("GtkProgressBar", "progressbar", "horizontal"))
S["ProgressTrough"] = child("Progress", "GtkProgressBar", "trough")
S["ProgressProgress"] = child("ProgressTrough", "GtkProgressBar", "progress")
S["Notebook"] = child("Window", "GtkNotebook", "notebook")
S["NotebookStack"] = child("Notebook", "GtkNotebook", "stack")
S["NotebookHeader"] = child("Notebook", "GtkNotebook", "header", "frame", "top")
S["NotebookTabs"] = child("NotebookHeader", "GtkNotebook", "tabs", "top")
S["NotebookTab"] = child("NotebookTabs", "GtkNotebook", "tab", "top")
S["NotebookTabLabel"] = child("NotebookTab", None, "label")
S["Frame"] = make(new("GtkFrame", "frame", "frame"))
S["MenuBar"] = child("Window", "GtkMenuBar", "menubar", "background")
S["MenuBarItem"] = child("MenuBar", "GtkMenuItem", "menuitem")
S["MenuWindow"] = child("MenuBarItem", None, "window", "background", "popup")
S["Menu"] = child("MenuWindow", "GtkMenu", "menu")
S["MenuItem"] = child("Menu", "GtkMenuItem", "menuitem")
S["MenuItemLabel"] = child("MenuItem", None, "label")
S["MenuItemArrow"] = child("MenuItem", "GtkMenuItem", "arrow")
S["CheckMenuItem"] = child("Menu", "GtkCheckMenuItem", "menuitem")
S["CheckMenuItemCheck"] = child("CheckMenuItem", "GtkCheckMenuItem", "check")
S["RadioMenuItem"] = child("Menu", "GtkRadioMenuItem", "menuitem")
S["RadioMenuItemRadio"] = child("RadioMenuItem", "GtkRadioMenuItem", "radio")
S["SepMenuItem"] = child("Menu", "GtkSeparatorMenuItem", "menuitem")
S["SepMenuItemSep"] = child("SepMenuItem", "GtkSeparatorMenuItem", "separator")
tp = Gtk.WidgetPath(); tp.append_type(T("GtkWindow")); tp.iter_add_class(-1, "tooltip"); tp.append_type(T("GtkLabel")); tp.iter_add_class(-1, "label")
S["Tooltip"] = make(tp)
tv = Gtk.WidgetPath(); tv.append_type(T("GtkTextView")); tv.iter_add_class(-1, "view")
S["TextViewSynthetic"] = make(tv)

# Real widgets in a GtkFixed inside a window (getStyleContext / toolbar / tree header)
win = Gtk.Window(); fixed = Gtk.Fixed(); win.add(fixed)
real = {}
for key, w in (("TextView", Gtk.TextView()), ("HSep", Gtk.Separator.new(Gtk.Orientation.HORIZONTAL)), ("VSep", Gtk.Separator.new(Gtk.Orientation.VERTICAL))):
    fixed.put(w, 0, 0); real[key] = w
tb = Gtk.Toolbar(); fixed.put(tb, 0, 0); tb.get_style_context().add_class("toolbar")
sepitem = Gtk.SeparatorToolItem(); tb.insert(sepitem, -1)
btn = Gtk.Button(); tbtn = Gtk.ToolButton(icon_widget=btn); tb.insert(tbtn, -1)
real["Toolbar"], real["ToolbarSeparator"], real["ToolButton"] = tb, sepitem, btn
tree = Gtk.TreeView()
for _ in range(3): tree.append_column(Gtk.TreeViewColumn(title="M"))
fixed.put(tree, 0, 0); real["TreeHeaderButton"] = tree.get_column(1).get_button()
# Like the GtkSalGraphics constructor: the cache window is only realized (never mapped, so no CSS transitions run),
# and gtk_widget_show_all() is called on the container.
win.realize(); fixed.realize(); fixed.show_all()
for k, w in real.items(): S[k] = w.get_style_context()

F = Gtk.StateFlags
STATES = {"normal": F.NORMAL, "prelight": F.PRELIGHT, "active": F.ACTIVE, "selected": F.SELECTED,
          "checked": F.CHECKED, "insensitive": F.INSENSITIVE, "focused": F.FOCUSED, "link": F.LINK, "visited": F.VISITED,
          "prelight|active": F.PRELIGHT | F.ACTIVE, "checked|prelight": F.CHECKED | F.PRELIGHT}

def rgba(c):
    return [round(c.red * 255), round(c.green * 255), round(c.blue * 255), round(c.alpha, 3)]

out = {"contexts": {}, "leaks": []}
for key, ctx in S.items():
    saved_state = ctx.get_state(); rec = {}  # LO's StyleContextSave only saves/restores the state
    for sname, fl in STATES.items():
        if sname in ("link", "visited") and key != "LinkButton":
            continue  # LibreOffice reads LINK/VISITED only on the link button context
        ctx.set_state(fl)
        bg = ctx.get_property("background-color", fl); fg = ctx.get_property("color", fl)
        bc = [ctx.get_property(f"border-{side}-color", fl) for side in ("top", "left")]
        bw = ctx.get_border(fl)
        img = ctx.get_property("background-image", fl)
        rec[sname] = {"bg": rgba(bg), "fg": rgba(fg), "border": rgba(bc[0]), "bw": [bw.top, bw.right, bw.bottom, bw.left], "img": img is not None}
        for label, c in (("bg", bg), ("fg", fg), ("border", bc[0]), ("border-left", bc[1])):
            if label.startswith("border") and max(bw.top, bw.left, bw.bottom, bw.right) == 0:
                continue
            if label == "bg" and c.alpha == 0:
                continue
            if not _is_allowed(c, allowed):
                out["leaks"].append(f"{key}[{sname}].{label} = {rgba(c)}")
    ctx.set_state(saved_state); out["contexts"][key] = rec
def opaque(key, state, prop):
    return out["contexts"][key][state][prop][:3]


# GtkSalGraphics::updateSettings: StyleSettings color -> (context, state, property); getColor() drops the alpha.
out["settings"] = {
    name: opaque(*src)
    for name, src in {
        "WindowColor": ("Window", "normal", "bg"),
        "WindowTextColor": ("Window", "normal", "fg"),
        "FieldColor": ("TextViewSynthetic", "normal", "bg"),
        "HighlightColor": ("TextViewSynthetic", "selected", "bg"),
        "HighlightTextColor": ("TextViewSynthetic", "selected", "fg"),
        "HelpColor": ("Tooltip", "normal", "bg"),
        "HelpTextColor": ("Tooltip", "normal", "fg"),
        "MenuColor": ("Menu", "normal", "bg"),
        "MenuTextColor": ("MenuItemLabel", "normal", "fg"),
        "MenuHighlightTextColor": ("MenuItemLabel", "prelight", "fg"),
        "MenuBarColor": ("MenuBar", "normal", "bg"),
        "MenuBarRolloverColor": ("MenuBar", "selected", "bg"),
        "MenuBarTextColor": ("MenuBarItem", "normal", "fg"),
        "LinkColor": ("LinkButton", "link", "fg"),
        "TabTextColor": ("NotebookTabLabel", "normal", "fg"),
        "TabRolloverTextColor": ("NotebookTabLabel", "prelight", "fg"),
        "TabHighlightTextColor": ("NotebookTabLabel", "checked", "fg"),
        "ToolTextColor": ("ToolButton", "normal", "fg"),
    }.items()
}
out["alpha"] = {"HelpColor": out["contexts"]["Tooltip"]["normal"]["bg"][3]}
# TabHeader (notebookbar tab row): LibreOffice draws the header context, whose path carries `.frame`; a radius curves its hairline ends.
out["radius"] = {"NotebookHeader": S["NotebookHeader"].get_property("border-radius", Gtk.StateFlags.NORMAL)}
json.dump(out, sys.stdout)
