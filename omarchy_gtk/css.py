"""GTK 4, GTK 3 and app-specific CSS generators backed by css/ templates."""

from __future__ import annotations

import re
from pathlib import Path

from omarchy_gtk.tokens import (
    _line_height_px,
    _round_half_up,
    contrast_fg,
    darker_color,
    mix_color,
    parse_hex_rgba,
    rgba_css,
    with_alpha,
)

CSS_DIR = Path(__file__).resolve().parent.parent / "css"
_TPL_RE = re.compile(r"\{\{(\w+)\}\}")


def border_is_none(b: dict) -> bool:
    return max(b.get("widths", [0, 0, 0, 0])) <= 0


def border_max(b: dict) -> float:
    return max(b.get("widths", [0, 0, 0, 0]))


def border_with_width(b: dict, w: float) -> dict:
    return {**b, "widths": [w, w, w, w]}


def border_reserve(specs: list[dict]) -> list[float]:
    return [max(float(s.get("widths", [0, 0, 0, 0])[i]) for s in specs) for i in range(4)]


def _border_decl(
    b: dict,
    reserve: list[float] | None,
    allow_gradient: bool = True,
    var_name: str | None = None,
) -> str:
    """Format CSS border declarations for GTK 4 (via CSS vars) or GTK 3 (inline rgba)."""
    bw = [float(x) for x in b.get("widths", [0, 0, 0, 0])]
    w = [max(reserve[i], bw[i]) if reserve else bw[i] for i in range(4)]
    grad = b.get("gradient")
    is_grad = not border_is_none(b) and allow_gradient and grad and len(grad.get("colors", [])) > 1
    # GTK border-image stretches across every non-zero side with no per-side masking,
    # so keep the border's own widths here instead of `reserve`.
    use_w = bw if (is_grad and reserve) else w
    out = f"border-style: solid; border-width: {use_w[0]:g}px {use_w[1]:g}px {use_w[2]:g}px {use_w[3]:g}px; "
    if border_is_none(b):
        return out + "border-color: transparent; border-image: none;"
    col_css = f"var(--{var_name})" if var_name else rgba_css(parse_hex_rgba(b["color"]))
    if is_grad:
        stops = ", ".join(
            f"var(--{var_name}-{i})" if var_name else rgba_css(parse_hex_rgba(c))
            for i, c in enumerate(grad["colors"])
        )
        return out + f"border-color: {col_css}; border-image: linear-gradient({grad['angle'] + 90:g}deg, {stops}) 1;"
    if reserve and any(bw[i] < w[i] for i in range(4)):
        cols = [col_css if bw[i] > 0 else "transparent" for i in range(4)]
        return out + f"border-color: {cols[0]} {cols[1]} {cols[2]} {cols[3]}; border-image: none;"
    return out + f"border-color: {col_css}; border-image: none;"


def _border_decl_solid(widths: list[float], color_css: str) -> str:
    return (
        f"border-style: solid; border-width: {widths[0]:g}px {widths[1]:g}px {widths[2]:g}px {widths[3]:g}px; "
        f"border-color: {color_css}; border-image: none;"
    )


def border_decl_gtk4(b: dict, var_name: str, reserve: list[float] | None, allow_gradient: bool = True) -> str:
    return _border_decl(b, reserve, allow_gradient=allow_gradient, var_name=var_name)


def _border_decl_gtk3(b: dict, reserve: list[float] | None, allow_gradient: bool = True) -> str:
    return _border_decl(b, reserve, allow_gradient=allow_gradient, var_name=None)


def border_vars(name: str, b: dict, allow_gradient: bool = True) -> list[str]:
    lines = [f"  --{name}: {rgba_css(parse_hex_rgba(b['color']))};"]
    grad = b.get("gradient")
    if allow_gradient and grad and len(grad.get("colors", [])) > 1:
        for i, stop in enumerate(grad["colors"]):
            lines.append(f"  --{name}-{i}: {rgba_css(parse_hex_rgba(stop))};")
    return lines


def _control_metrics(tk: dict) -> dict[str, int]:
    """Shared switch/slider/entry geometry derived from spacing and font tokens."""
    s = tk["spacing"]
    f = tk["font"]
    R = max(0, int(tk["radius"]))
    fam = f.get("resolvedFamily") or "monospace"
    space = lambda px: 0 if px <= 0 else max(1, _round_half_up(px * float(s["scale"])))
    track_h = max(22, _round_half_up(s["controlHeight"] * 0.55))
    knob = max(6, _round_half_up(track_h * 0.72))
    slider_track = max(4, _round_half_up(s["controlHeight"] * 0.11))
    slider_knob = max(14, _round_half_up(s["controlHeight"] * 0.38))
    # Same parity as the track, so knobs center on whole pixels instead of drifting half a pixel.
    knob += (track_h - knob) % 2
    slider_knob += (slider_knob - slider_track) % 2
    box = space(16)
    chk_icon = _round_half_up(box * 0.85)
    ring = max(1, space(2))
    return {
        "track_h": track_h,
        "track_w": _round_half_up(track_h * 1.9),
        "knob": knob,
        "knob_inset": max(1, (track_h - knob) // 2),
        "sw_r": (track_h + 1) // 2 if R > 0 else 0,
        "knob_r": (knob + 1) // 2 if R > 0 else 0,
        "slider_track": slider_track,
        "slider_knob": slider_knob,
        "scale_pad_y": (max(space(22), slider_knob + s["md"]) - slider_track) // 2,
        "mark_w": ring,
        "mark_h": slider_track + space(4),
        "ring": ring,
        "box": box,
        "chk_icon": chk_icon - (box - chk_icon) % 2,
        "space_24": max(s["scrollbarThickness"], space(24)),
        "space_6": space(6),
        "paned_wide": max(3, space(5)),
        "tab_close_size": max(12, space(14)),
        "menu_arrow_size": max(14, space(16)),
        "entry_h": _line_height_px(f["body"], fam) + 2 * s["inputPaddingY"],
    }


REDUCED_MOTION_CSS = "\n/* Hyprland animations disabled (or OMARCHY_GTK_REDUCE_MOTION=1): no GTK transitions. */\n* { transition: none; animation: none; }\n"


def _motion_css(tk: dict) -> str:
    return REDUCED_MOTION_CSS if tk.get("reduceMotion") else ""


def _render_template(text: str, ctx: dict[str, object]) -> str:
    return _TPL_RE.sub(lambda m: str(ctx[m.group(1)]), text)


def _render_css_dir(subdir: str, ctx: dict[str, object]) -> str:
    parts = [path.read_text(encoding="utf-8") for path in sorted((CSS_DIR / subdir).glob("*.css"))]
    return _render_template("\n".join(parts), ctx)


def _render_css_file(rel_path: str, ctx: dict[str, object]) -> str:
    return _render_template((CSS_DIR / rel_path).read_text(encoding="utf-8"), ctx)


def _derived_chrome_colors(tk: dict) -> dict[str, str]:
    """Compute mode-aware soft foreground tones and WCAG-checked contrast foregrounds."""
    pal = tk["palette"]
    is_dark = tk["mode"] != "light"
    fg = parse_hex_rgba(pal["foreground"])
    bg = parse_hex_rgba(pal["background"])
    ac = parse_hex_rgba(pal["accent"])
    ur = parse_hex_rgba(pal["urgent"])
    su = parse_hex_rgba(pal["success"])
    wa = parse_hex_rgba(pal["warning"])
    knob_off = darker_color(fg, 1.25) if is_dark else mix_color(fg, bg, 0.30)
    chevron = darker_color(fg, 1.2) if is_dark else mix_color(fg, bg, 0.25)
    return {
        "knob_off": rgba_css(knob_off),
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
    fam: str,
    chrome_bg: str,
    m: dict[str, int],
    reserve: list[float],
    nb: int,
    borders: dict[str, str],
) -> dict[str, object]:
    """Build the common token/metric/border placeholder context shared by GTK 3 and GTK 4."""
    f = tk["font"]
    s = tk["spacing"]
    R = max(0, int(tk["radius"]))
    r = min(4, R)
    slider_track, slider_knob, ring = m["slider_track"], m["slider_knob"], m["ring"]
    font_stack = "monospace" if fam == "monospace" else f'"{fam}", monospace'
    return {
        "R": R,
        "r": r,
        "font_stack": font_stack,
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
        "destructive_bw": " ".join(f"{max(1, w):g}px" for w in reserve),
        "sw_r": m["sw_r"],
        "knob": m["knob"],
        "knob_r": m["knob_r"],
        "sw_ring_offset": max(1, m["space_6"] - nb),
        "scale_pad_y": m["scale_pad_y"],
        "slider_knob_half": slider_knob // 2,
        "slider_track": slider_track,
        "slider_track_half": (slider_track + 1) // 2,
        "slider_knob_inner": slider_knob - 2 * ring,
        "slider_knob_margin": (slider_knob - slider_track) // 2,
        "ring": ring,
        "mark_w": m["mark_w"],
        "mark_h": m["mark_h"],
        "meter_r": min(r, (s["meterThickness"] + 1) // 2),
        "space_24": m["space_24"],
        "sb_thin": max(2, s["scrollbarThickness"] // 2),
        "tab_close_size": m["tab_close_size"],
        **borders,
    }


def generate_gtk4_css(state: dict) -> str:
    """Clean Omarchy GTK 4 / libadwaita CSS built from scratch by semantic layer."""
    tk = state["tokens"]
    pal = tk["palette"]
    roles = tk["roles"]
    ctrl = tk["controls"]
    surf = tk["surfaces"]
    f = tk["font"]
    R = max(0, int(tk["radius"]))
    theme_name = state.get("theme", "custom")
    fam = (f.get("resolvedFamily") or "monospace").replace('"', '\\"')

    fg = parse_hex_rgba(pal["foreground"])
    bg = parse_hex_rgba(pal["background"])
    urgent = parse_hex_rgba(pal["urgent"])
    bg_zero = rgba_css(bg, 0.0)
    derived = _derived_chrome_colors(tk)

    bg_translucent = bg[3] < 0.999
    chrome_bg = "transparent" if bg_translucent else "var(--om-bg)"

    allow_grad = R == 0
    vars_lines = [
        f"  --om-fg: {rgba_css(fg)};",
        f"  --om-bg: {rgba_css(bg)};",
        f"  --om-accent: {rgba_css(parse_hex_rgba(pal['accent']))};",
        f"  --om-accent-hover: {derived['accent_hover']};",
        f"  --om-accent-fg: {derived['accent_fg']};",
        f"  --om-urgent: {rgba_css(urgent)};",
        f"  --om-urgent-fg: {derived['urgent_fg']};",
        f"  --om-success: {rgba_css(parse_hex_rgba(pal['success']))};",
        f"  --om-success-fg: {derived['success_fg']};",
        f"  --om-warning: {rgba_css(parse_hex_rgba(pal['warning']))};",
        f"  --om-warning-fg: {derived['warning_fg']};",
        f"  --om-dim: {rgba_css(parse_hex_rgba(roles['textDim']))};",
        f"  --om-faint: {rgba_css(parse_hex_rgba(roles['textFaint']))};",
        f"  --om-track: {rgba_css(parse_hex_rgba(roles['track']))};",
        f"  --om-scrim: {rgba_css(parse_hex_rgba(roles['scrim']))};",
        f"  --om-normal-fill: {rgba_css(parse_hex_rgba(ctrl['normal']['fill']))};",
        *border_vars("om-normal-border", ctrl["normal"]["border"], allow_gradient=allow_grad),
        f"  --om-hover-fill: {rgba_css(parse_hex_rgba(ctrl['hover']['fill']))};",
        *border_vars("om-hover-border", ctrl["hover"]["border"], allow_gradient=allow_grad),
        f"  --om-hover-text: {rgba_css(parse_hex_rgba(ctrl['hover']['text']))};",
        f"  --om-focus-fill: {rgba_css(parse_hex_rgba(ctrl['focus']['fill']))};",
        *border_vars("om-focus-border", ctrl["focus"]["border"], allow_gradient=allow_grad),
        f"  --om-selected-fill: {rgba_css(parse_hex_rgba(ctrl['selected']['fill']))};",
        *([] if border_is_none(ctrl["selected"]["border"]) else border_vars("om-selected-border", ctrl["selected"]["border"], allow_gradient=allow_grad)),
        f"  --om-selected-text: {rgba_css(parse_hex_rgba(ctrl['selected']['text']))};",
        f"  --om-pressed: {rgba_css(parse_hex_rgba(ctrl['pressed']['fill']))};",
        f"  --om-selection: {rgba_css(parse_hex_rgba(ctrl['selection']['fill']))};",
        f"  --om-popup-bg: {rgba_css(parse_hex_rgba(surf['popups']['background']))};",
        f"  --om-popup-fg: {rgba_css(parse_hex_rgba(surf['popups']['text']))};",
        f"  --om-menu-bg: {rgba_css(parse_hex_rgba(surf['menu']['background']))};",
        f"  --om-menu-fg: {rgba_css(parse_hex_rgba(surf['menu']['text']))};",
        f"  --om-tooltip-bg: {rgba_css(parse_hex_rgba(surf['tooltip']['background']))};",
        f"  --om-tooltip-fg: {rgba_css(parse_hex_rgba(surf['tooltip']['text']))};",
        f"  --om-knob-off: {derived['knob_off']};",
        f"  --om-chevron: {derived['chevron']};",
        f"  --om-urgent-fill: {derived['urgent_fill']};",
        f"  --om-urgent-border: {derived['urgent_border']};",
        f"  --om-accent-fill: {derived['accent_fill']};",
        "  --disabled-opacity: 100%;",
        "  --window-bg-color: var(--om-bg);",
        "  --window-fg-color: var(--om-fg);",
        f"  --view-bg-color: {chrome_bg};",
        "  --view-fg-color: var(--om-fg);",
        f"  --headerbar-bg-color: {chrome_bg};",
        "  --headerbar-fg-color: var(--om-fg);",
        f"  --headerbar-backdrop-color: {chrome_bg};",
        "  --headerbar-border-color: var(--om-track);",
        f"  --headerbar-shade-color: {bg_zero};",
        f"  --headerbar-darker-shade-color: {bg_zero};",
        f"  --sidebar-bg-color: {chrome_bg};",
        "  --sidebar-fg-color: var(--om-fg);",
        f"  --sidebar-backdrop-color: {chrome_bg};",
        "  --sidebar-border-color: var(--om-track);",
        f"  --sidebar-shade-color: {bg_zero};",
        f"  --secondary-sidebar-bg-color: {chrome_bg};",
        "  --secondary-sidebar-fg-color: var(--om-fg);",
        f"  --secondary-sidebar-backdrop-color: {chrome_bg};",
        "  --secondary-sidebar-border-color: var(--om-track);",
        f"  --secondary-sidebar-shade-color: {bg_zero};",
        "  --card-bg-color: var(--om-normal-fill);",
        "  --card-fg-color: var(--om-fg);",
        f"  --card-shade-color: {bg_zero};",
        "  --dialog-bg-color: var(--om-bg);",
        "  --dialog-fg-color: var(--om-fg);",
        "  --popover-bg-color: var(--om-popup-bg);",
        "  --popover-fg-color: var(--om-popup-fg);",
        f"  --popover-shade-color: {bg_zero};",
        "  --overview-bg-color: var(--om-bg);",
        "  --overview-fg-color: var(--om-fg);",
        "  --thumbnail-bg-color: var(--om-bg);",
        "  --thumbnail-fg-color: var(--om-fg);",
        f"  --shade-color: {bg_zero};",
        "  --scrollbar-outline-color: var(--om-bg);",
        "  --border-color: var(--om-normal-border);",
        "  --accent-color: var(--om-accent);",
        "  --accent-bg-color: var(--om-accent);",
        "  --accent-fg-color: var(--om-accent-fg);",
        "  --destructive-color: var(--om-urgent);",
        "  --destructive-bg-color: var(--om-urgent);",
        "  --destructive-fg-color: var(--om-urgent-fg);",
        "  --success-color: var(--om-success);",
        "  --success-bg-color: var(--om-success);",
        "  --success-fg-color: var(--om-success-fg);",
        "  --warning-color: var(--om-warning);",
        "  --warning-bg-color: var(--om-warning);",
        "  --warning-fg-color: var(--om-warning-fg);",
        "  --error-color: var(--om-urgent);",
        "  --error-bg-color: var(--om-urgent);",
        "  --error-fg-color: var(--om-urgent-fg);",
        "  --active-toggle-bg-color: var(--om-selected-fill);",
        "  --active-toggle-fg-color: var(--om-selected-text);",
        "  --slider-border-color: var(--om-bg);",
    ]

    reserve = border_reserve([ctrl["normal"]["border"], ctrl["hover"]["border"], ctrl["focus"]["border"], ctrl["selected"]["border"]])
    b_normal = border_decl_gtk4(ctrl["normal"]["border"], "om-normal-border", reserve, allow_gradient=allow_grad)
    b_hover = border_decl_gtk4(ctrl["hover"]["border"], "om-hover-border", reserve, allow_gradient=allow_grad)
    b_focus = border_decl_gtk4(ctrl["focus"]["border"], "om-focus-border", reserve, allow_gradient=allow_grad)
    b_none = border_decl_gtk4({"color": "#00000000", "widths": [0, 0, 0, 0], "gradient": None}, "om-normal-border", reserve, allow_gradient=False)
    b_disabled = _border_decl_solid(reserve, "var(--om-track)")
    nb = _round_half_up(ctrl["normal"]["border"]["widths"][0])
    b_popup_thin = border_decl_gtk4(border_with_width(ctrl["normal"]["border"], 1), "om-normal-border", None, allow_gradient=False)
    tip_b = border_with_width(ctrl["normal"]["border"], max(1, _round_half_up(border_max(ctrl["normal"]["border"]))))
    b_tip = border_decl_gtk4(tip_b, "om-normal-border", None, allow_gradient=False)
    b_dialog = border_decl_gtk4(ctrl["normal"]["border"], "om-normal-border", None, allow_gradient=allow_grad)

    m = _control_metrics(tk)
    borders = {
        "b_normal": b_normal,
        "b_hover": b_hover,
        "b_focus": b_focus,
        "b_none": b_none,
        "b_disabled": b_disabled,
        "b_popup_thin": b_popup_thin,
        "b_tip": b_tip,
        "b_dialog": b_dialog,
    }
    ctx = {
        **_shared_css_ctx(tk, fam, chrome_bg, m, reserve, nb, borders),
        "sw_track_w": max(0, m["track_w"] - 2 * nb),
        "sw_track_h": max(0, m["track_h"] - 2 * nb),
        "sw_knob_margin": max(0, m["knob_inset"] - nb),
        "sel_border_css": "transparent" if border_is_none(ctrl["selected"]["border"]) else "var(--om-selected-border)",
        "chk_size": max(0, m["box"] - 2 * nb),
        "chk_icon_size": m["chk_icon"],
        "chk_border_css": "var(--om-normal-border)" if border_is_none(ctrl["selected"]["border"]) else "var(--om-selected-border)",
    }
    header = f"/* Generated from scratch by omarchy-gtk-apply for GTK 4: {theme_name} ({tk['mode']}, radius {R}px) */\n:root {{\n{chr(10).join(vars_lines)}\n}}\n\n"
    return header + _render_css_dir("gtk4", ctx) + "\n" + _motion_css(tk)


def generate_libreoffice_css(state: dict) -> str:
    """GTK 3 add-on for the LibreOffice `gtk3` VCL plugin (loaded after omarchy.css)."""
    tk = state["tokens"]
    ctrl = tk["controls"]
    pal = tk["palette"]
    roles = tk["roles"]
    s = tk["spacing"]
    R = max(0, int(tk["radius"]))
    reserve = border_reserve([ctrl["normal"]["border"], ctrl["hover"]["border"], ctrl["focus"]["border"], ctrl["selected"]["border"]])
    allow = R == 0
    b_none = _border_decl_gtk3({"color": "#00000000", "widths": [0, 0, 0, 0], "gradient": None}, reserve, allow_gradient=False)
    b_normal = _border_decl_gtk3(ctrl["normal"]["border"], reserve, allow_gradient=allow)
    b_popup_thin = _border_decl_gtk3(border_with_width(ctrl["normal"]["border"], 1), None, allow_gradient=False)
    nb_col = rgba_css(parse_hex_rgba(ctrl["normal"]["border"]["color"]))
    hb_col = rgba_css(parse_hex_rgba(ctrl["hover"]["border"]["color"]))
    fb_col = rgba_css(parse_hex_rgba(ctrl["focus"]["border"]["color"]))
    c = lambda v: rgba_css(parse_hex_rgba(v))
    derived = _derived_chrome_colors(tk)
    fg = c(pal["foreground"])
    faint = c(roles["textFaint"])
    track = c(roles["track"])
    normal_fill = c(ctrl["normal"]["fill"])
    hover_fill, focus_fill = c(ctrl["hover"]["fill"]), c(ctrl["focus"]["fill"])
    selected_fill, pressed = c(ctrl["selected"]["fill"]), c(ctrl["pressed"]["fill"])
    popup_bg, popup_fg = c(tk["surfaces"]["popups"]["background"]), c(tk["surfaces"]["popups"]["text"])
    ctl_h = s["controlHeight"]
    inner_h = max(0, ctl_h - 2 * int(reserve[0]))
    tb_btn = "toolbutton > button, toolbutton > button.flat, toolbutton > box > button, toolbutton > box > button.toggle"

    def states(suffix: str) -> str:
        return ", ".join(f"{sel}{suffix}" for sel in [x.strip() for x in tb_btn.split(",")])

    lo_ctx = {
        "R": R,
        "fg": fg,
        "faint": faint,
        "track": track,
        "chevron": derived["chevron"],
        "normal_fill": normal_fill,
        "hover_fill": hover_fill,
        "focus_fill": focus_fill,
        "selected_fill": selected_fill,
        "pressed": pressed,
        "accent_fill": derived["accent_fill"],
        "popup_bg": popup_bg,
        "popup_fg": popup_fg,
        "nb_col": nb_col,
        "hb_col": hb_col,
        "fb_col": fb_col,
        "b_none": b_none,
        "b_normal": b_normal,
        "b_popup_thin": b_popup_thin,
        "inner_h": inner_h,
        "entry_h": _line_height_px(tk["font"]["body"], tk["font"]["resolvedFamily"]) + 2 * s["inputPaddingY"],
        "s_xxs": s["xxs"],
        "s_xs": s["xs"],
        "s_md": s["md"],
        "s_controlGap": s["controlGap"],
        "s_controlPaddingX": s["controlPaddingX"],
        "tb_btn_base": states(""),
        "tb_btn_hover": states(":hover"),
        "tb_btn_focus": states(":focus"),
        "tb_btn_checked": states(":checked"),
        "tb_btn_checked_hover": states(":checked:hover"),
        "tb_btn_checked_focus": states(":checked:focus"),
        "tb_btn_active": states(":active"),
        "tb_btn_checked_active": states(":checked:active"),
        "tb_btn_disabled": states(":disabled"),
    }
    return _render_css_file("apps/libreoffice-gtk3.css", lo_ctx)


def generate_xdg_portal_css(state: dict) -> str:
    """GTK 3 add-on for xdg-desktop-portal-gtk / GtkFileChooser (loaded after omarchy.css)."""
    tk = state["tokens"]
    pal = tk["palette"]
    roles = tk["roles"]
    ctrl = tk["controls"]
    s = tk["spacing"]
    bg_c = parse_hex_rgba(pal["background"])
    derived = _derived_chrome_colors(tk)
    c = lambda v: rgba_css(parse_hex_rgba(v))
    fg, bg, accent = c(pal["foreground"]), rgba_css(bg_c), c(pal["accent"])
    chrome_bg = "transparent" if bg_c[3] < 0.999 else bg
    portal_ctx = {
        "fg": fg,
        "chrome_bg": chrome_bg,
        "accent": accent,
        "accent_fill": derived["accent_fill"],
        "dim": c(roles["textDim"]),
        "track": c(roles["track"]),
        "hover_fill": c(ctrl["hover"]["fill"]),
        "row_h": s["popupRowHeight"] + s["sm"],
        "f_caption": tk["font"]["caption"],
        "s_xxs": s["xxs"],
        "s_xs": s["xs"],
        "s_sm": s["sm"],
        "s_md": s["md"],
        "s_controlGap": s["controlGap"],
        "s_controlPaddingX": s["controlPaddingX"],
    }
    return _render_css_file("apps/xdg-portal-gtk3.css", portal_ctx)


def generate_gtk3_css(state: dict) -> str:
    """Clean Omarchy GTK 3 CSS built from scratch by semantic layer."""
    tk = state["tokens"]
    pal = tk["palette"]
    roles = tk["roles"]
    ctrl = tk["controls"]
    surf = tk["surfaces"]
    f = tk["font"]
    R = max(0, int(tk["radius"]))
    theme_name = state.get("theme", "custom")
    fam = (f.get("resolvedFamily") or "monospace").replace('"', '\\"')

    fg_c = parse_hex_rgba(pal["foreground"])
    bg_c = parse_hex_rgba(pal["background"])
    ac_c = parse_hex_rgba(pal["accent"])
    ur_c = parse_hex_rgba(pal["urgent"])
    derived = _derived_chrome_colors(tk)

    c = lambda v: rgba_css(parse_hex_rgba(v))
    fg = rgba_css(fg_c)
    bg = rgba_css(bg_c)
    accent = rgba_css(ac_c)
    urgent = rgba_css(ur_c)
    success = c(pal["success"])
    warning = c(pal["warning"])
    dim = c(roles["textDim"])
    faint = c(roles["textFaint"])
    track = c(roles["track"])

    normal_fill = c(ctrl["normal"]["fill"])
    normal_border = c(ctrl["normal"]["border"]["color"])
    hover_fill = c(ctrl["hover"]["fill"])
    hover_border = c(ctrl["hover"]["border"]["color"])
    hover_text = c(ctrl["hover"]["text"])
    focus_fill = c(ctrl["focus"]["fill"])
    selected_fill = c(ctrl["selected"]["fill"])
    selected_text = c(ctrl["selected"]["text"])
    pressed = c(ctrl["pressed"]["fill"])
    selection = c(ctrl["selection"]["fill"])

    popup_bg = c(surf["popups"]["background"])
    popup_fg = c(surf["popups"]["text"])
    menu_bg = c(surf["menu"]["background"])
    menu_fg = c(surf["menu"]["text"])
    tip_bg = c(surf["tooltip"]["background"])
    tip_fg = c(surf["tooltip"]["text"])

    chrome_bg = "transparent" if bg_c[3] < 0.999 else bg

    reserve = border_reserve([ctrl["normal"]["border"], ctrl["hover"]["border"], ctrl["focus"]["border"], ctrl["selected"]["border"]])
    b_normal = _border_decl_gtk3(ctrl["normal"]["border"], reserve, allow_gradient=(R == 0))
    b_hover = _border_decl_gtk3(ctrl["hover"]["border"], reserve, allow_gradient=(R == 0))
    b_focus = _border_decl_gtk3(ctrl["focus"]["border"], reserve, allow_gradient=(R == 0))
    b_none = _border_decl_gtk3({"color": "#00000000", "widths": [0, 0, 0, 0], "gradient": None}, reserve, allow_gradient=False)
    b_disabled = _border_decl_solid(reserve, track)
    nb = _round_half_up(ctrl["normal"]["border"]["widths"][0])
    b_popup_thin = _border_decl_gtk3(border_with_width(ctrl["normal"]["border"], 1), None, allow_gradient=False)
    b_tip = b_popup_thin

    m = _control_metrics(tk)
    borders = {
        "b_normal": b_normal,
        "b_hover": b_hover,
        "b_focus": b_focus,
        "b_none": b_none,
        "b_disabled": b_disabled,
        "b_popup_thin": b_popup_thin,
        "b_tip": b_tip,
    }
    shared = _shared_css_ctx(tk, fam, chrome_bg, m, reserve, nb, borders)
    sel_b_zero = border_is_none(ctrl["selected"]["border"])
    sel_b_col = "transparent" if sel_b_zero else rgba_css(parse_hex_rgba(ctrl["selected"]["border"]["color"]))
    chk_b_col = normal_border if sel_b_zero else rgba_css(parse_hex_rgba(ctrl["selected"]["border"]["color"]))

    return (
        f"""/* Generated from scratch by omarchy-gtk-apply for GTK 3: {theme_name} ({tk["mode"]}, radius {R}px) */
@define-color theme_fg_color {fg};
@define-color theme_bg_color {bg};
@define-color theme_text_color {fg};
@define-color theme_base_color {bg};
@define-color theme_selected_bg_color {derived["accent_fill"]};
@define-color theme_selected_fg_color {accent};
@define-color theme_unfocused_fg_color {fg};
@define-color theme_unfocused_bg_color {bg};
@define-color theme_unfocused_text_color {fg};
@define-color theme_unfocused_base_color {bg};
@define-color theme_unfocused_selected_bg_color {derived["accent_fill"]};
@define-color theme_unfocused_selected_fg_color {accent};
@define-color content_view_bg {chrome_bg};
@define-color insensitive_bg_color {bg};
@define-color insensitive_fg_color {faint};
@define-color insensitive_base_color {bg};
@define-color borders {track};
@define-color unfocused_borders {track};
@define-color warning_color {warning};
@define-color error_color {urgent};
@define-color success_color {success};
@define-color accent_color {accent};
@define-color link_color {accent};

"""
        + _render_css_dir(
            "gtk3",
            {
                **shared,
                "fg": fg,
                "bg": bg,
                "dim": dim,
                "faint": faint,
                "track": track,
                "accent": accent,
                "accent_hover": derived["accent_hover"],
                "accent_fg": derived["accent_fg"],
                "urgent": urgent,
                "success": success,
                "warning": warning,
                "selection": selection,
                "normal_fill": normal_fill,
                "hover_fill": hover_fill,
                "focus_fill": focus_fill,
                "selected_fill": selected_fill,
                "pressed": pressed,
                "accent_fill": derived["accent_fill"],
                "selected_text": selected_text,
                "hover_text": hover_text,
                "knob_off": derived["knob_off"],
                "normal_border": normal_border,
                "hover_border": hover_border,
                "urgent_border": derived["urgent_border"],
                "urgent_fill": derived["urgent_fill"],
                "sel_b_col": sel_b_col,
                "chk_b_col": chk_b_col,
                "chevron": derived["chevron"],
                "popup_bg": popup_bg,
                "popup_fg": popup_fg,
                "menu_bg": menu_bg,
                "menu_fg": menu_fg,
                "tip_bg": tip_bg,
                "tip_fg": tip_fg,
                "btn3_min_h": max(16, shared["btn_min_h"]),
                "menu_chk_size": max(12, m["box"] - 2 * nb),
                "sw3_track_w": max(0, m["track_w"] - 2 * nb),
                "sw3_track_h": max(0, m["track_h"] - 2 * nb),
                "sw3_knob_margin": max(0, m["knob_inset"] - nb),
                "chk3_size": max(0, m["box"] - 2 * nb),
                "paned_wide": m["paned_wide"],
                "menu_arrow_size": m["menu_arrow_size"],
            },
        )
        + _motion_css(tk)
    )
