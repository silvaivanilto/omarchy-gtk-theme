"""GTK 4, GTK 3 and app-specific CSS generators backed by the css/ templates."""

from __future__ import annotations

import math
import re
from pathlib import Path

from omarchy_gtk.tokens import (
    RGBA,
    _line_height_px,
    _round_half_up,
    contrast_fg,
    darker_color,
    legible_text,
    mix_color,
    parse_hex_rgba,
    rgba_css,
    with_alpha,
)

CSS_DIR = Path(__file__).resolve().parent.parent / "css"
_TPL_RE = re.compile(r"\{\{(\w+)\}\}")
_NO_BORDER = {"color": "#00000000", "widths": [0, 0, 0, 0], "gradient": None}
_CONTROL_STATES = ("normal", "hover", "focus", "selected")
_LO_TOOLBUTTONS = (
    "toolbutton > button",
    "toolbutton > button.flat",
    "toolbutton > box > button",
    "toolbutton > box > button.toggle",
)
_LO_TOOLBUTTON_STATES = {
    "base": "",
    "hover": ":hover",
    "focus": ":focus",
    "checked": ":checked",
    "checked_hover": ":checked:hover",
    "checked_focus": ":checked:focus",
    "active": ":active",
    "checked_active": ":checked:active",
    "disabled": ":disabled",
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def css_color(hex_str: str) -> str:
    """`#rrggbbaa` token -> CSS `rgba()`."""
    return rgba_css(parse_hex_rgba(hex_str))


def _chrome_bg(bg: RGBA, opaque: str) -> str:
    """Chrome surfaces stay transparent over a translucent window background."""
    return "transparent" if bg[3] < 0.999 else opaque


def _font_family(tk: dict) -> str:
    return (tk["font"].get("resolvedFamily") or "monospace").replace('"', '\\"')


def border_is_none(b: dict) -> bool:
    return max(b.get("widths", [0, 0, 0, 0])) <= 0


def border_max(b: dict) -> float:
    return max(b.get("widths", [0, 0, 0, 0]))


def border_with_width(b: dict, w: float) -> dict:
    return {**b, "widths": [w, w, w, w]}


def border_reserve(specs: list[dict]) -> list[float]:
    """Per-side maximum width across states, so state changes never relayout."""
    return [max(float(s.get("widths", [0, 0, 0, 0])[i]) for s in specs) for i in range(4)]


def _border_decl(b: dict, reserve: list[float] | None, allow_gradient: bool = True, var_name: str | None = None) -> str:
    """CSS border declarations: through `--var_name` CSS variables (GTK 4) or inline `rgba()` (GTK 3)."""
    bw = [float(x) for x in b.get("widths", [0, 0, 0, 0])]
    w = [max(reserve[i], bw[i]) if reserve else bw[i] for i in range(4)]
    out = f"border-style: solid; border-width: {w[0]:g}px {w[1]:g}px {w[2]:g}px {w[3]:g}px; "
    if border_is_none(b):
        return out + "border-color: transparent; border-image: none;"
    col_css = f"var(--{var_name})" if var_name else css_color(b["color"])
    grad = b.get("gradient")
    if allow_gradient and grad and len(grad.get("colors", [])) > 1:
        stops = ", ".join(
            f"var(--{var_name}-{i})" if var_name else css_color(c) for i, c in enumerate(grad["colors"])
        )
        out += f"border-color: {col_css}; border-image: linear-gradient({grad['angle'] + 90:g}deg, {stops}) 1; "
        if reserve:
            out += f"border-width: {bw[0]:g}px {bw[1]:g}px {bw[2]:g}px {bw[3]:g}px;"
        return out
    if reserve and any(bw[i] < w[i] for i in range(4)):
        cols = [col_css if bw[i] > 0 else "transparent" for i in range(4)]
        return out + f"border-color: {cols[0]} {cols[1]} {cols[2]} {cols[3]}; border-image: none;"
    return out + f"border-color: {col_css}; border-image: none;"


def border_vars(name: str, b: dict, allow_gradient: bool = True) -> list[str]:
    lines = [f"  --{name}: {css_color(b['color'])};"]
    grad = b.get("gradient")
    if allow_gradient and grad and len(grad.get("colors", [])) > 1:
        lines += [f"  --{name}-{i}: {css_color(stop)};" for i, stop in enumerate(grad["colors"])]
    return lines


def _control_borders(tk: dict, gtk4: bool) -> tuple[list[float], dict[str, str]]:
    """Reserved widths and the `b_*` border declarations shared by every control template."""
    ctrl = tk["controls"]
    reserve = border_reserve([ctrl[k]["border"] for k in _CONTROL_STATES])
    allow_grad = int(tk["radius"]) <= 0
    normal = ctrl["normal"]["border"]

    def var(name: str) -> str | None:
        return name if gtk4 else None

    return reserve, {
        "b_normal": _border_decl(normal, reserve, allow_grad, var("om-normal-border")),
        "b_hover": _border_decl(ctrl["hover"]["border"], reserve, allow_grad, var("om-hover-border")),
        "b_focus": _border_decl(ctrl["focus"]["border"], reserve, allow_grad, var("om-focus-border")),
        "b_none": _border_decl(_NO_BORDER, reserve, False, var("om-normal-border")),
        "b_popup_thin": _border_decl(border_with_width(normal, 1), None, False, var("om-normal-border")),
    }


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------


def _render_template(text: str, ctx: dict[str, object]) -> str:
    return _TPL_RE.sub(lambda m: str(ctx[m.group(1)]), text)


def _render_css_dir(subdir: str, ctx: dict[str, object]) -> str:
    parts = [path.read_text(encoding="utf-8") for path in sorted((CSS_DIR / subdir).glob("*.css"))]
    return _render_template("\n".join(parts), ctx)


def _render_css_file(rel_path: str, ctx: dict[str, object]) -> str:
    return _render_template((CSS_DIR / rel_path).read_text(encoding="utf-8"), ctx)


def _adwaita_vars(chrome_bg: str, bg_zero: str) -> list[str]:
    """libadwaita named colors mapped onto the --om-* tokens (`css/gtk4-adwaita-vars.css`)."""
    text = _render_css_file("gtk4-adwaita-vars.css", {"chrome_bg": chrome_bg, "bg_zero": bg_zero})
    return [line for line in text.splitlines() if line and not line.startswith("/*")]


# ---------------------------------------------------------------------------
# Derived values
# ---------------------------------------------------------------------------


def _control_metrics(tk: dict) -> dict[str, int]:
    """Shared switch/slider/entry geometry derived from spacing and font tokens."""
    s = tk["spacing"]
    f = tk["font"]
    R = max(0, int(tk["radius"]))
    fam = f.get("resolvedFamily") or "monospace"

    def space(px: int) -> int:
        return 0 if px <= 0 else max(1, _round_half_up(px * float(s["scale"])))

    track_h = max(22, _round_half_up(s["controlHeight"] * 0.55))
    knob = max(6, _round_half_up(track_h * 0.72))
    slider_track = max(4, _round_half_up(s["controlHeight"] * 0.11))
    slider_knob = max(14, _round_half_up(s["controlHeight"] * 0.38))
    ring = max(1, space(2))
    return {
        "track_h": track_h,
        "track_w": _round_half_up(track_h * 1.9),
        "knob": knob,
        "knob_inset": max(1, _round_half_up((track_h - knob) / 2.0)),
        "sw_r": track_h // 2 if R > 0 else 0,
        "knob_r": knob // 2 if R > 0 else 0,
        "slider_track": slider_track,
        "slider_knob": slider_knob,
        "scale_pad_y": (max(space(22), slider_knob + s["md"]) - slider_track) // 2,
        "mark_w": ring,
        "mark_h": slider_track + space(4),
        "ring": ring,
        "box": space(16),
        "space_24": max(s["scrollbarThickness"], space(24)),
        "space_6": space(6),
        "paned_wide": max(3, space(5)),
        "tab_close_size": max(12, space(14)),
        "menu_arrow_size": max(14, space(16)),
        "entry_h": _line_height_px(f["body"], fam) + 2 * s["inputPaddingY"],
    }


def _popup_row_spacing(row_height: int, font_px: int, list_pad: int) -> dict[str, int]:
    """Combo popup rows as tall as a menuitem: the text cell is ~1.25x the font plus CellRendererText's 2px ypad
    on each side, and the treeview vertical separator makes up the rest."""
    sep = max(2, row_height - (math.ceil(font_px * 1.25) + 4))
    # LibreOffice adds one extra separator to the popup height; it must also hold the list inset and the 1px popup border.
    return {"pop_row_sep": sep, "pop_list_pad_y": max(0, min(list_pad, (sep - 2) // 2))}


def _derived_chrome_colors(tk: dict) -> dict[str, str]:
    """Mode-aware soft foreground tones and WCAG-checked contrast foregrounds."""
    pal = tk["palette"]
    is_dark = tk["mode"] != "light"
    fg, bg, ac, ur, su, wa = (
        parse_hex_rgba(pal[k]) for k in ("foreground", "background", "accent", "urgent", "success", "warning")
    )
    knob_off = darker_color(fg, 1.25) if is_dark else mix_color(fg, bg, 0.30)
    chevron = darker_color(fg, 1.2) if is_dark else mix_color(fg, bg, 0.25)
    return {
        "knob_off": rgba_css(knob_off),
        # Inactive tabs and view switchers: the theme's dim text, lifted toward fg only as far as WCAG AA needs.
        "tab_text": rgba_css(legible_text(parse_hex_rgba(tk["roles"]["textDim"]), bg, fg)),
        "chevron": rgba_css(chevron),
        "accent_hover": rgba_css(mix_color(ac, fg, 0.15)),
        "accent_fg": rgba_css(contrast_fg(ac, bg, fg)),
        "urgent_fg": rgba_css(contrast_fg(ur, bg, fg)),
        "success_fg": rgba_css(contrast_fg(su, bg, fg)),
        "warning_fg": rgba_css(contrast_fg(wa, bg, fg)),
        "accent_fill": rgba_css(with_alpha(ac, 0.18)),
        "urgent_fill": rgba_css(with_alpha(ur, 0.22)),
        "urgent_border": rgba_css(with_alpha(ur, 0.56)),
    }


def _shared_css_ctx(
    tk: dict,
    chrome_bg: str,
    m: dict[str, int],
    reserve: list[float],
    nb: int,
    borders: dict[str, str],
) -> dict[str, object]:
    """Placeholder context shared by the GTK 3 and GTK 4 templates."""
    f = tk["font"]
    s = tk["spacing"]
    R = max(0, int(tk["radius"]))
    r = min(4, R)
    fam = _font_family(tk)
    slider_track, slider_knob, ring = m["slider_track"], m["slider_knob"], m["ring"]
    return {
        "R": R,
        "r": r,
        "font_stack": "monospace" if fam == "monospace" else f'"{fam}", monospace',
        "chrome_bg": chrome_bg,
        "f_body": f["body"],
        "f_bodySmall": f["bodySmall"],
        "f_caption": f["caption"],
        "f_subtitle": f["subtitle"],
        "f_title": f["title"],
        "f_heading": f["heading"],
        "f_display": f["display"],
        "s_xxs": s["xxs"],
        "s_xs": s["xs"],
        "s_sm": s["sm"],
        "s_md": s["md"],
        "s_rowGap": s["rowGap"],
        # State changes recolor over motion.fast on easeOut (omarchy-ui's restyle.css); none under reduced motion.
        "motion_fast": 0 if tk.get("reduceMotion") else int(tk["motion"]["fast"]),
        "ease_out": "cubic-bezier({})".format(", ".join(f"{v:g}" for v in tk["motion"]["easeOut"])),
        "s_rowPaddingX": s["rowPaddingX"],
        "s_controlGap": s["controlGap"],
        "s_controlPaddingX": s["controlPaddingX"],
        "s_controlPaddingY": s["controlPaddingY"],
        "s_popupRowHeight": s["popupRowHeight"],
        "s_meterThickness": s["meterThickness"],
        "s_scrollbarThickness": s["scrollbarThickness"],
        "header_min_h": max(48, s["controlHeight"] + 2 * s["sm"]),
        "win_ctrl_size": max(0, s["controlHeight"] - 2 * int(reserve[0])),
        "spin_btn_size": max(0, s["controlHeight"] - 2 * nb - 2),
        "btn_min_h": max(0, s["controlHeight"] - 2 * int(reserve[0]) - 2 * s["controlPaddingY"]),
        "btn_min_w": max(0, s["controlHeight"] - 2 * int(reserve[3]) - 2 * s["controlPaddingX"]),
        "entry_h": m["entry_h"],
        "nb": nb,
        "sw_r": m["sw_r"],
        "knob": m["knob"],
        "knob_r": m["knob_r"],
        "sw_ring_offset": max(1, m["space_6"] - nb),
        "scale_pad_y": m["scale_pad_y"],
        "slider_knob_half": slider_knob // 2,
        "slider_track": slider_track,
        "slider_track_half": slider_track // 2,
        "slider_knob_inner": slider_knob - 2 * ring,
        "slider_knob_margin": (slider_knob - slider_track) // 2,
        "ring": ring,
        "mark_w": m["mark_w"],
        "mark_h": m["mark_h"],
        "meter_r": min(r, s["meterThickness"] // 2),
        "space_24": m["space_24"],
        "sb_thin": max(2, s["scrollbarThickness"] // 2),
        "tab_close_size": m["tab_close_size"],
        **borders,
    }


# ---------------------------------------------------------------------------
# Generators
# ---------------------------------------------------------------------------


def generate_gtk4_css(state: dict) -> str:
    """GTK 4 / libadwaita CSS: `:root` token variables followed by the `css/gtk4/` layers."""
    tk = state["tokens"]
    pal = tk["palette"]
    roles = tk["roles"]
    ctrl = tk["controls"]
    surf = tk["surfaces"]
    R = max(0, int(tk["radius"]))
    allow_grad = R == 0
    fg = parse_hex_rgba(pal["foreground"])
    bg = parse_hex_rgba(pal["background"])
    chrome_bg = _chrome_bg(bg, "var(--om-bg)")
    derived = _derived_chrome_colors(tk)
    selected_border = ctrl["selected"]["border"]
    no_selected_border = border_is_none(selected_border)

    def var(name: str, value: str) -> str:
        return f"  --{name}: {value};"

    vars_lines = [
        var("om-fg", rgba_css(fg)),
        var("om-bg", rgba_css(bg)),
        var("om-accent", css_color(pal["accent"])),
        var("om-accent-hover", derived["accent_hover"]),
        var("om-accent-fg", derived["accent_fg"]),
        var("om-urgent", css_color(pal["urgent"])),
        var("om-urgent-fg", derived["urgent_fg"]),
        var("om-success", css_color(pal["success"])),
        var("om-success-fg", derived["success_fg"]),
        var("om-warning", css_color(pal["warning"])),
        var("om-warning-fg", derived["warning_fg"]),
        var("om-dim", css_color(roles["textDim"])),
        var("om-tab-text", derived["tab_text"]),
        var("om-faint", css_color(roles["textFaint"])),
        var("om-track", css_color(roles["track"])),
        var("om-scrim", css_color(roles["scrim"])),
        var("om-normal-fill", css_color(ctrl["normal"]["fill"])),
        *border_vars("om-normal-border", ctrl["normal"]["border"], allow_grad),
        var("om-hover-fill", css_color(ctrl["hover"]["fill"])),
        *border_vars("om-hover-border", ctrl["hover"]["border"], allow_grad),
        var("om-hover-text", css_color(ctrl["hover"]["text"])),
        var("om-focus-fill", css_color(ctrl["focus"]["fill"])),
        *border_vars("om-focus-border", ctrl["focus"]["border"], allow_grad),
        var("om-selected-fill", css_color(ctrl["selected"]["fill"])),
        *([] if no_selected_border else border_vars("om-selected-border", selected_border, allow_grad)),
        var("om-selected-text", css_color(ctrl["selected"]["text"])),
        var("om-pressed", css_color(ctrl["pressed"]["fill"])),
        var("om-selection", css_color(ctrl["selection"]["fill"])),
        var("om-popup-bg", css_color(surf["popups"]["background"])),
        var("om-popup-fg", css_color(surf["popups"]["text"])),
        var("om-menu-bg", css_color(surf["menu"]["background"])),
        var("om-menu-fg", css_color(surf["menu"]["text"])),
        var("om-tooltip-bg", css_color(surf["tooltip"]["background"])),
        var("om-tooltip-fg", css_color(surf["tooltip"]["text"])),
        var("om-knob-off", derived["knob_off"]),
        var("om-chevron", derived["chevron"]),
        var("om-urgent-fill", derived["urgent_fill"]),
        var("om-urgent-border", derived["urgent_border"]),
        var("om-accent-fill", derived["accent_fill"]),
        *_adwaita_vars(chrome_bg, rgba_css(bg, 0.0)),
    ]

    normal_border = ctrl["normal"]["border"]
    reserve, borders = _control_borders(tk, gtk4=True)
    tip_border = border_with_width(normal_border, max(1, _round_half_up(border_max(normal_border))))
    borders["b_tip"] = _border_decl(tip_border, None, False, "om-normal-border")
    borders["b_dialog"] = _border_decl(normal_border, None, allow_grad, "om-normal-border")
    nb = _round_half_up(normal_border["widths"][0])
    m = _control_metrics(tk)
    ctx = {
        **_shared_css_ctx(tk, chrome_bg, m, reserve, nb, borders),
        "sw_track_w": max(0, m["track_w"] - 2 * nb),
        "sw_track_h": max(0, m["track_h"] - 2 * nb),
        "sw_knob_margin": max(0, m["knob_inset"] - nb),
        "sel_border_css": "transparent" if no_selected_border else "var(--om-selected-border)",
        "chk_size": max(0, m["box"] - 2 * nb),
        "chk_icon_size": _round_half_up(m["box"] * 0.85),
        "chk_border_css": "var(--om-normal-border)" if no_selected_border else "var(--om-selected-border)",
    }
    theme_name = state.get("theme", "custom")
    header = (
        f"/* Generated from scratch by omarchy-gtk-apply for GTK 4: {theme_name} ({tk['mode']}, radius {R}px) */\n"
        f":root {{\n" + "\n".join(vars_lines) + "\n}\n\n"
    )
    return header + _render_css_dir("gtk4", ctx) + "\n"


def generate_gtk3_css(state: dict) -> str:
    """GTK 3 CSS: `@define-color` named colors followed by the `css/gtk3/` layers."""
    tk = state["tokens"]
    pal = tk["palette"]
    roles = tk["roles"]
    ctrl = tk["controls"]
    surf = tk["surfaces"]
    R = max(0, int(tk["radius"]))
    bg_c = parse_hex_rgba(pal["background"])
    derived = _derived_chrome_colors(tk)
    fg, bg, accent, urgent = (css_color(pal[k]) for k in ("foreground", "background", "accent", "urgent"))
    success, warning = css_color(pal["success"]), css_color(pal["warning"])
    faint, track = css_color(roles["textFaint"]), css_color(roles["track"])
    chrome_bg = _chrome_bg(bg_c, bg)
    normal_border = css_color(ctrl["normal"]["border"]["color"])
    selected_border = ctrl["selected"]["border"]
    no_selected_border = border_is_none(selected_border)

    named_colors = {
        "theme_fg_color": fg,
        "theme_bg_color": bg,
        "theme_text_color": fg,
        "theme_base_color": bg,
        "theme_selected_bg_color": derived["accent_fill"],
        "theme_selected_fg_color": accent,
        "theme_unfocused_fg_color": fg,
        "theme_unfocused_bg_color": bg,
        "theme_unfocused_text_color": fg,
        "theme_unfocused_base_color": bg,
        "theme_unfocused_selected_bg_color": derived["accent_fill"],
        "theme_unfocused_selected_fg_color": accent,
        "content_view_bg": chrome_bg,
        "insensitive_bg_color": bg,
        "insensitive_fg_color": faint,
        "insensitive_base_color": bg,
        "borders": track,
        "unfocused_borders": track,
        "warning_color": warning,
        "error_color": urgent,
        "success_color": success,
        "accent_color": accent,
        "link_color": accent,
    }

    reserve, borders = _control_borders(tk, gtk4=False)
    borders["b_tip"] = borders["b_popup_thin"]
    nb = _round_half_up(ctrl["normal"]["border"]["widths"][0])
    m = _control_metrics(tk)
    shared = _shared_css_ctx(tk, chrome_bg, m, reserve, nb, borders)
    selected_border_css = "transparent" if no_selected_border else css_color(selected_border["color"])
    ctx = {
        **shared,
        "fg": fg,
        "bg": bg,
        "dim": css_color(roles["textDim"]),
        "tab_text": derived["tab_text"],
        "faint": faint,
        "track": track,
        "accent": accent,
        "accent_hover": derived["accent_hover"],
        "accent_fg": derived["accent_fg"],
        "urgent": urgent,
        "success": success,
        "warning": warning,
        "selection": css_color(ctrl["selection"]["fill"]),
        "normal_fill": css_color(ctrl["normal"]["fill"]),
        "hover_fill": css_color(ctrl["hover"]["fill"]),
        "focus_fill": css_color(ctrl["focus"]["fill"]),
        "selected_fill": css_color(ctrl["selected"]["fill"]),
        "pressed": css_color(ctrl["pressed"]["fill"]),
        "accent_fill": derived["accent_fill"],
        "selected_text": css_color(ctrl["selected"]["text"]),
        "hover_text": css_color(ctrl["hover"]["text"]),
        "knob_off": derived["knob_off"],
        "normal_border": normal_border,
        "hover_border": css_color(ctrl["hover"]["border"]["color"]),
        "urgent_border": derived["urgent_border"],
        "urgent_fill": derived["urgent_fill"],
        "sel_b_col": selected_border_css,
        "chk_b_col": normal_border if no_selected_border else selected_border_css,
        "chevron": derived["chevron"],
        "popup_bg": css_color(surf["popups"]["background"]),
        "popup_fg": css_color(surf["popups"]["text"]),
        "menu_bg": css_color(surf["menu"]["background"]),
        "menu_fg": css_color(surf["menu"]["text"]),
        "tip_bg": css_color(surf["tooltip"]["background"]),
        "tip_fg": css_color(surf["tooltip"]["text"]),
        "btn3_min_h": max(16, shared["btn_min_h"]),
        "menu_chk_size": max(12, m["box"] - 2 * nb),
        "sw3_track_w": max(0, m["track_w"] - 2 * nb),
        "sw3_track_h": max(0, m["track_h"] - 2 * nb),
        "sw3_knob_margin": max(0, m["knob_inset"] - nb),
        "chk3_size": max(0, m["box"] - 2 * nb),
        "paned_wide": m["paned_wide"],
        "menu_arrow_size": m["menu_arrow_size"],
    }
    theme_name = state.get("theme", "custom")
    header = f"/* Generated from scratch by omarchy-gtk-apply for GTK 3: {theme_name} ({tk['mode']}, radius {R}px) */\n"
    header += "".join(f"@define-color {name} {value};\n" for name, value in named_colors.items()) + "\n"
    return header + _render_css_dir("gtk3", ctx)


def _over(base: RGBA, top: RGBA) -> RGBA:
    """`top` composited over an opaque `base` (LibreOffice drops the alpha of the colors it reads)."""
    return mix_color(base, (*top[:3], 1.0), top[3])


def generate_libreoffice_css(state: dict) -> str:
    """GTK 3 add-on for the LibreOffice `gtk3` VCL plugin (loaded after omarchy.css)."""
    return _render_css_file("apps/libreoffice-gtk3.css", libreoffice_context(state))


def libreoffice_context(state: dict) -> dict:
    """Template values for apps/libreoffice-gtk3.css (also read by the tests to know the expected sizes and colors)."""
    tk = state["tokens"]
    ctrl = tk["controls"]
    pal = tk["palette"]
    roles = tk["roles"]
    s = tk["spacing"]
    derived = _derived_chrome_colors(tk)
    reserve, borders = _control_borders(tk, gtk4=False)
    fg = parse_hex_rgba(pal["foreground"])
    bg = parse_hex_rgba(pal["background"])
    normal_fill = parse_hex_rgba(ctrl["normal"]["fill"])
    bg_opaque = (bg[0], bg[1], bg[2], 1.0)
    fg_opaque = (fg[0], fg[1], fg[2], 1.0)
    accent = parse_hex_rgba(pal["accent"])
    popups = tk["surfaces"]["popups"]
    ctx = {
        "R": max(0, int(tk["radius"])),
        "fg": rgba_css(fg),
        # LibreOffice paints some fields itself, so the translucent fill is pre-composited over bg.
        "field_bg": rgba_css(mix_color(bg_opaque, (*normal_fill[:3], 1.0), normal_fill[3])),
        "dark_shadow": rgba_css(mix_color(bg_opaque, fg_opaque, 0.25)),
        "highlight_bg": rgba_css(mix_color(bg_opaque, (*accent[:3], 1.0), 0.18)),
        "accent_fill": derived["accent_fill"],
        "faint": css_color(roles["textFaint"]),
        "track": css_color(roles["track"]),
        "chevron": derived["chevron"],
        "normal_fill": rgba_css(normal_fill),
        "hover_fill": css_color(ctrl["hover"]["fill"]),
        "focus_fill": css_color(ctrl["focus"]["fill"]),
        "selected_fill": css_color(ctrl["selected"]["fill"]),
        "selected_text": css_color(ctrl["selected"]["text"]),
        "pressed": css_color(ctrl["pressed"]["fill"]),
        "popup_fg": css_color(popups["text"]),
        "tip_bg_opaque": rgba_css(_over(bg_opaque, parse_hex_rgba(tk["surfaces"]["tooltip"]["background"]))),
        "tip_fg": css_color(tk["surfaces"]["tooltip"]["text"]),
        "hover_opaque": rgba_css(_over(bg_opaque, parse_hex_rgba(ctrl["hover"]["fill"]))),
        "focus_opaque": rgba_css(_over(bg_opaque, parse_hex_rgba(ctrl["focus"]["fill"]))),
        "pressed_opaque": rgba_css(_over(bg_opaque, parse_hex_rgba(ctrl["pressed"]["fill"]))),
        "bg_opaque": rgba_css(bg_opaque),
        **_popup_row_spacing(s["popupRowHeight"], tk["font"]["body"], s["sm"]),
        # menuitem text inset (margin + padding) minus CellRendererText's 2px xpad
        "pop_row_pad_x": max(0, s["sm"] + s["controlPaddingX"] - 2),
        "s_sm": s["sm"],
        **borders,
        "inner_h": max(0, s["controlHeight"] - 2 * int(reserve[0])),
        "entry_h": _control_metrics(tk)["entry_h"],
        # Border colors as plain values, for controls whose border-width LibreOffice forces to 0 (drawn as an inset box-shadow).
        "bc_normal": css_color(ctrl["normal"]["border"]["color"]),
        "bc_hover": css_color(ctrl["hover"]["border"]["color"]),
        "bc_focus": css_color(ctrl["focus"]["border"]["color"]),
        "bw": max(1, int(reserve[0])),
        # Calc input line expand button: back over the inputbar.ui 1px column spacing plus the field border, so the borders coincide.
        "lo_join_overlap": 1 + max(1, int(reserve[0])),
        # Field scrollbar slider inset along its length: clear of the rounded corners, never flush with the border.
        "lo_slider_inset": max(2, int(tk["radius"])),
        "lo_expand_ml": s["controlPaddingX"] + max(1, int(reserve[3])),
        "lo_expand_mr": s["controlGap"] + max(1, int(reserve[1])),
        # Calc Name Box content height: sc inputwin.cxx sizes the input line beside it as text height + 7
        # (ScTextWndGroup::GetPixelHeightForLines); minus the 2px entry border gives text + 5.
        "lo_posbox_h": _line_height_px(tk["font"]["body"], tk["font"].get("resolvedFamily") or "monospace") + 5,
        "s_xxs": s["xxs"],
        "s_xs": s["xs"],
        "s_md": s["md"],
        "s_controlGap": s["controlGap"],
        "s_controlPaddingX": s["controlPaddingX"],
    }
    for name, suffix in _LO_TOOLBUTTON_STATES.items():
        ctx[f"tb_btn_{name}"] = ", ".join(sel + suffix for sel in _LO_TOOLBUTTONS)
    return ctx


def generate_xdg_portal_css(state: dict) -> str:
    """GTK 3 add-on for xdg-desktop-portal-gtk / GtkFileChooser (loaded after omarchy.css)."""
    tk = state["tokens"]
    pal = tk["palette"]
    roles = tk["roles"]
    s = tk["spacing"]
    bg = parse_hex_rgba(pal["background"])
    ctx = {
        "fg": css_color(pal["foreground"]),
        "chrome_bg": _chrome_bg(bg, rgba_css(bg)),
        "accent": css_color(pal["accent"]),
        "accent_fill": _derived_chrome_colors(tk)["accent_fill"],
        "dim": css_color(roles["textDim"]),
        "track": css_color(roles["track"]),
        "hover_fill": css_color(tk["controls"]["hover"]["fill"]),
        "row_h": s["popupRowHeight"] + s["sm"],
        "f_caption": tk["font"]["caption"],
        "s_xxs": s["xxs"],
        "s_xs": s["xs"],
        "s_sm": s["sm"],
        "s_md": s["md"],
        "s_controlGap": s["controlGap"],
        "s_controlPaddingX": s["controlPaddingX"],
    }
    return _render_css_file("apps/xdg-portal-gtk3.css", ctx)
