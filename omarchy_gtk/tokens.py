"""Token resolution from Omarchy colors.toml, shell.toml, Hyprland and fontconfig."""

from __future__ import annotations

import json
import math
import os
import re
import socket
import struct
import subprocess
from pathlib import Path

RGBA = tuple[int, int, int, float]

_LINE_HEIGHT_CACHE: dict[str, float] = {}
_FONT_FILE_CACHE: dict[str, Path | None] = {}


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _xdg_dir(env_key: str, default_rel: str) -> Path:
    raw = os.environ.get(env_key, "").strip()
    return Path(raw) if raw else Path.home() / default_rel


def _env_opt(suffix: str) -> str | None:
    """Read OMARCHY_GTK_<suffix>, falling back to OMARCHY_UI_<suffix> for omarchy-ui compatibility."""
    for prefix in ("OMARCHY_GTK_", "OMARCHY_UI_"):
        val = os.environ.get(f"{prefix}{suffix}")
        if val is not None and val.strip() != "":
            return val.strip()
    return None


def _round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5)) if x >= 0 else -int(math.floor(-x + 0.5))


def _parse_finite_float(raw: str | None, fallback: float) -> float:
    if raw is None:
        return fallback
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return fallback
    return val if math.isfinite(val) else fallback


_ANGLE_RE = re.compile(r"(-?\d+(?:\.\d+)?)deg", re.I)
_RGB_DEC = r"\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*"


def _from_hex(rgb: str, alpha: str | None = None) -> RGBA:
    return (int(rgb[0:2], 16), int(rgb[2:4], 16), int(rgb[4:6], 16), int(alpha, 16) / 255.0 if alpha else 1.0)


def _parse_color_token(raw: str | None) -> RGBA | None:
    """Parse `#rgb`, `#rrggbb[aa]`, Hyprland `0xaarrggbb` / `rgb[a](rrggbb[aa])`, and CSS `rgb()` / `rgba()`."""
    if not raw:
        return None
    s = raw.strip()
    if m := re.fullmatch(r"#([0-9a-f]{6})([0-9a-f]{2})?", s, re.I):
        return _from_hex(m[1], m[2])
    if m := re.fullmatch(r"#([0-9a-f]{3})", s, re.I):
        return _from_hex("".join(ch * 2 for ch in m[1]))
    if m := re.fullmatch(r"0x([0-9a-f]{2})([0-9a-f]{6})", s, re.I):
        return _from_hex(m[2], m[1])
    if m := re.fullmatch(r"rgba\(([0-9a-f]{6})([0-9a-f]{2})?\)", s, re.I):
        return _from_hex(m[1], m[2])
    if m := re.fullmatch(r"rgb\(([0-9a-f]{6})\)", s, re.I):
        return _from_hex(m[1])
    if m := re.fullmatch(rf"rgb\({_RGB_DEC}\)", s, re.I):
        return (min(255, int(m[1])), min(255, int(m[2])), min(255, int(m[3])), 1.0)
    if m := re.fullmatch(rf"rgba\({_RGB_DEC},\s*((?:\d+(?:\.\d+)?|\.\d+))\s*\)", s, re.I):
        return (min(255, int(m[1])), min(255, int(m[2])), min(255, int(m[3])), clamp(float(m[4]), 0.0, 1.0))
    return None


def parse_hex_rgba(s: str | None, default: RGBA = (0, 0, 0, 0.0)) -> RGBA:
    """Parse a color token; invalid or empty input yields `default`."""
    parsed = _parse_color_token(s)
    return parsed if parsed is not None else default


def rgba_css(c: RGBA, alpha_override: float | None = None) -> str:
    a = clamp(c[3] if alpha_override is None else alpha_override, 0.0, 1.0)
    return f"rgba({_round_half_up(c[0])}, {_round_half_up(c[1])}, {_round_half_up(c[2])}, {a:.4f})"


def rgba_hex(c: RGBA) -> str:
    """`#rrggbbaa` serialization used by the token JSON."""
    return f"#{int(c[0]):02x}{int(c[1]):02x}{int(c[2]):02x}{_round_half_up(clamp(c[3], 0.0, 1.0) * 255):02x}"


def with_alpha(c: RGBA, alpha: float) -> RGBA:
    return (c[0], c[1], c[2], clamp(alpha, 0.0, 1.0))


def times_alpha(c: RGBA, alpha: float) -> RGBA:
    """Scale the color's own alpha by `alpha`."""
    return (c[0], c[1], c[2], clamp(c[3] * clamp(alpha, 0.0, 1.0), 0.0, 1.0))


def relative_luminance(c: RGBA) -> float:
    """WCAG 2.1 relative luminance for sRGB channels."""
    def lin(ch: int) -> float:
        v = clamp(ch / 255.0, 0.0, 1.0)
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])


def contrast_ratio(a: RGBA, b: RGBA) -> float:
    la, lb = relative_luminance(a), relative_luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def contrast_fg(fill: RGBA, bg: RGBA, fg: RGBA) -> RGBA:
    """Pick an opaque high-contrast foreground for text over `fill` (Folio/Omarchy convention).

    Prefers the theme's opaque `bg` or `fg` when it achieves WCAG AA (>= 4.5:1),
    otherwise falls back to pure black/white by relative luminance (> 0.179).
    """
    bg_op = (bg[0], bg[1], bg[2], 1.0)
    fg_op = (fg[0], fg[1], fg[2], 1.0)
    cr_bg = contrast_ratio(fill, bg_op)
    cr_fg = contrast_ratio(fill, fg_op)
    best = bg_op if cr_bg >= cr_fg else fg_op
    if max(cr_bg, cr_fg) >= 4.5:
        return best
    return (0, 0, 0, 1.0) if relative_luminance(fill) > 0.179 else (255, 255, 255, 1.0)


def legible_text(c: RGBA, bg: RGBA, fg: RGBA, ratio: float = 4.5) -> RGBA:
    """`c` moved toward `fg` in 5% steps until it reads at `ratio`:1 on `bg` (opaque); unchanged when it already does."""
    bg_op, fg_op, c_op = (bg[0], bg[1], bg[2], 1.0), (fg[0], fg[1], fg[2], 1.0), (c[0], c[1], c[2], 1.0)
    for step in range(21):
        mixed = mix_color(c_op, fg_op, step / 20)
        if contrast_ratio(mixed, bg_op) >= ratio:
            return mixed
    return fg_op


def darker_color(c: RGBA, factor: float) -> RGBA:
    f = round(factor * 100)
    if f < 100:
        return c
    MAX = 65535.0
    r, g, b = (c[0] * 257.0 / MAX, c[1] * 257.0 / MAX, c[2] * 257.0 / MAX)
    mx, mn = max(r, g, b), min(r, g, b)
    delta = mx - mn
    value = round(mx * MAX)
    if delta <= 0.00001:
        hue, sat = 65535, 0
    else:
        sat = round((delta / mx) * MAX)
        if abs(r - mx) * 100000.0 <= min(abs(r), abs(mx)):
            h = (g - b) / delta
        elif abs(g - mx) * 100000.0 <= min(abs(g), abs(mx)):
            h = 2.0 + (b - r) / delta
        else:
            h = 4.0 + (r - g) / delta
        h *= 60.0
        if h < 0:
            h += 360.0
        hue = round(h * 100.0)
    v16 = (value * 100) // f
    hf = 0.0 if hue == 65535 else hue / 6000.0
    sf = sat / MAX
    vf = v16 / MAX
    if sf == 0.0:
        rr = gg = bb = vf
    else:
        i = int(hf)
        frac = hf - i
        p = vf * (1.0 - sf)
        if i & 1:
            q = vf * (1.0 - sf * frac)
            if i == 1:
                rr, gg, bb = q, vf, p
            elif i == 3:
                rr, gg, bb = p, q, vf
            else:
                rr, gg, bb = vf, p, q
        else:
            t = vf * (1.0 - sf * (1.0 - frac))
            if i == 0:
                rr, gg, bb = vf, t, p
            elif i == 2:
                rr, gg, bb = p, vf, t
            else:
                rr, gg, bb = t, p, vf
    to_byte = lambda x: int(round(clamp(round(x * MAX), 0, 65535) / 65535.0 * 255.0))
    return (to_byte(rr), to_byte(gg), to_byte(bb), c[3])


def mix_color(a: RGBA, b: RGBA, t: float) -> RGBA:
    f = clamp(t, 0.0, 1.0)
    return (
        _round_half_up(a[0] + (b[0] - a[0]) * f),
        _round_half_up(a[1] + (b[1] - a[1]) * f),
        _round_half_up(a[2] + (b[2] - a[2]) * f),
        a[3] + (b[3] - a[3]) * f,
    )


def _strip_comment(raw: str) -> str:
    in_quote: str | None = None
    for idx, ch in enumerate(raw):
        if ch in ('"', "'"):
            if in_quote is None:
                in_quote = ch
            elif in_quote == ch:
                in_quote = None
        elif ch == "#" and in_quote is None:
            return raw[:idx].strip()
    return raw.strip()


def parse_toml_flat(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    section = ""
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = _strip_comment(raw)
        if not line:
            continue
        sec = re.fullmatch(r"\[([^\]]+)\]", line)
        if sec:
            section = sec.group(1).strip().lower()
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            val = v.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1]
            key = k.strip().lower()
            out[f"{section}.{key}" if section else key] = val
    return out


def _ttf_line_height_ratio(path: Path) -> float | None:
    """Read (ascent - descent + max(0, lineGap)) / unitsPerEm from TTF/OTF head+hhea tables."""
    try:
        b = path.read_bytes()
        if len(b) < 12:
            return None
        num_tables = struct.unpack_from(">H", b, 4)[0]
        tables: dict[bytes, bytes] = {}
        for i in range(num_tables):
            rec = 12 + i * 16
            if rec + 16 > len(b):
                break
            tag, _, off, length = struct.unpack_from(">4sIII", b, rec)
            if tag in (b"head", b"hhea") and off + length <= len(b):
                tables[tag] = b[off : off + length]
        head = tables.get(b"head")
        hhea = tables.get(b"hhea")
        if not head or not hhea or len(head) < 20 or len(hhea) < 10:
            return None
        upem = struct.unpack_from(">H", head, 18)[0]
        ascent, descent, gap = struct.unpack_from(">hhh", hhea, 4)
        if upem <= 0:
            return None
        ratio = (ascent - descent + max(0, gap)) / float(upem)
        return ratio if 0.8 <= ratio < 3.0 else None
    except Exception:
        return None


def _resolve_font_info(query: str = "monospace") -> tuple[str, Path | None]:
    try:
        res = subprocess.run(
            ["fc-match", "-f", "%{family[0]}\n%{file}", query],
            capture_output=True,
            text=True,
            timeout=1,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            lines = res.stdout.splitlines()
            fam = lines[0].strip() or query
            fpath = Path(lines[1].strip()) if len(lines) > 1 and lines[1].strip() else None
            if fpath is not None and not fpath.is_file():
                fpath = None
            return fam, fpath
    except Exception:
        pass
    return query, None


def _font_line_height_ratio(family: str) -> float:
    key = family or "monospace"
    if key == "monospace":
        return 1.3
    if key in _LINE_HEIGHT_CACHE:
        return _LINE_HEIGHT_CACHE[key]
    fpath = _FONT_FILE_CACHE.get(key)
    if key not in _FONT_FILE_CACHE:
        _, fpath = _resolve_font_info(key)
        _FONT_FILE_CACHE[key] = fpath
    ratio = _ttf_line_height_ratio(fpath) if fpath is not None else None
    if ratio is None:
        ratio = 1.3
        try:
            import cairo
            import gi

            gi.require_version("Pango", "1.0")
            gi.require_version("PangoCairo", "1.0")
            from gi.repository import Pango, PangoCairo

            fm = PangoCairo.FontMap.get_default()
            ctx = fm.create_context()
            fo = cairo.FontOptions()
            fo.set_hint_metrics(cairo.HintMetrics.OFF)
            PangoCairo.context_set_font_options(ctx, fo)
            desc = Pango.FontDescription()
            desc.set_family(key)
            desc.set_absolute_size(1000 * Pango.SCALE)
            metrics = ctx.get_metrics(desc, None)
            measured = (metrics.get_ascent() + metrics.get_descent()) / float(Pango.SCALE) / 1000.0
            if 0.8 <= measured < 3.0:
                ratio = measured
        except Exception:
            ratio = 1.3
    _LINE_HEIGHT_CACHE[key] = ratio
    return ratio


def _line_height_px(px: int, family: str) -> int:
    return max(1, int(math.ceil(px * _font_line_height_ratio(family) - 1e-6)))


def _hypr_socket_path(sock_name: str = ".socket.sock") -> str | None:
    xdg_runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    base = Path(xdg_runtime) / "hypr"
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if sig:
        cand = base / sig / sock_name
        if cand.exists():
            return str(cand)
    if not base.is_dir():
        return None
    best_path: str | None = None
    best_mtime = -1.0
    try:
        for entry in base.iterdir():
            if not entry.is_dir():
                continue
            cand = entry / sock_name
            if not cand.exists():
                continue
            try:
                mtime = entry.stat().st_mtime
            except OSError:
                mtime = 0.0
            if mtime > best_mtime:
                best_mtime = mtime
                best_path = str(cand)
    except OSError:
        return None
    return best_path


def read_hypr_option(option: str, fallback: int | float) -> int | float:
    raw = ""
    sock_path = _hypr_socket_path(".socket.sock")
    if sock_path:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                s.connect(sock_path)
                s.sendall(f"j/getoption {option}".encode("utf-8"))
                chunks = []
                while True:
                    data = s.recv(4096)
                    if not data:
                        break
                    chunks.append(data)
                raw = b"".join(chunks).decode("utf-8", errors="replace").strip()
        except OSError:
            raw = ""
    if not raw:
        try:
            res = subprocess.run(
                ["hyprctl", "-j", "getoption", option],
                capture_output=True,
                text=True,
                timeout=1,
                check=False,
            )
            if res.returncode == 0:
                raw = res.stdout.strip()
        except Exception:
            raw = ""
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed.get("int"), (int, float)):
                return parsed["int"]
            if isinstance(parsed.get("float"), (int, float)):
                return parsed["float"]
            if isinstance(parsed.get("bool"), bool):
                return 1 if parsed["bool"] else 0
        except Exception:
            pass
    return fallback


def resolve_font_family() -> str:
    env_family = _env_opt("FONT_FAMILY")
    if env_family:
        return env_family
    fam, fpath = _resolve_font_info("monospace")
    _FONT_FILE_CACHE[fam] = fpath
    return fam


def _parse_width_list(raw: str | None, fb: list[int]) -> list[int]:
    if not raw:
        return list(fb)
    parts = raw.replace(",", " ").split()
    nums: list[int] = []
    for p in parts:
        val = _parse_finite_float(p, float("nan"))
        if not math.isfinite(val):
            return list(fb)
        nums.append(max(0, _round_half_up(val)))
    if len(nums) == 1:
        return [nums[0]] * 4
    if len(nums) == 2:
        return [nums[0], nums[1], nums[0], nums[1]]
    if len(nums) == 3:
        return [nums[0], nums[1], nums[2], nums[1]]
    if len(nums) >= 4:
        return nums[:4]
    return list(fb)


_TRANSPARENT: RGBA = (0, 0, 0, 0.0)
_FALSY = ("false", "0", "no", "off")


def _read_theme_name(theme_dir: Path, state_current: Path, pinned: bool) -> str:
    if pinned:
        return theme_dir.resolve().name
    name_file = state_current / "theme.name"
    if name_file.is_file():
        return name_file.read_text(encoding="utf-8", errors="replace").strip()
    return "custom"


def resolve_state() -> dict:
    """Resolve design tokens from colors.toml, shell.toml, Hyprland and fontconfig."""
    from omarchy_gtk.icons import resolve_icon_theme

    pinned = _env_opt("THEME_DIR")
    state_current = _xdg_dir("XDG_STATE_HOME", ".local/state") / "omarchy/current"
    theme_dir = Path(pinned) if pinned else state_current / "theme"
    kv = parse_toml_flat(theme_dir / "colors.toml")
    shell = parse_toml_flat(theme_dir / "shell.toml")
    if not pinned:
        shell.update(parse_toml_flat(_xdg_dir("XDG_CONFIG_HOME", ".config") / "omarchy/shell.toml"))

    # Palette: Omarchy keys first, then the legacy colorN terminal keys, then built-in defaults.
    mode = "light" if kv.get("mode", "").lower() == "light" else "dark"
    is_dark = mode == "dark"
    fg_hex = kv.get("foreground") or kv.get("color7") or "#cacccc"
    muted_raw = kv.get("muted") or kv.get("color8")
    fg = parse_hex_rgba(fg_hex, (202, 204, 204, 1.0))
    bg = parse_hex_rgba(kv.get("background") or kv.get("color0") or "#101315", (16, 19, 21, 1.0))
    ac = parse_hex_rgba(kv.get("accent") or kv.get("color4") or fg_hex, fg)
    ur = parse_hex_rgba(kv.get("red") or kv.get("color1") or "#a55555", (165, 85, 85, 1.0))
    mu = parse_hex_rgba(muted_raw or fg_hex, fg)
    su = parse_hex_rgba(kv.get("green") or kv.get("color2") or "#7f9f6f", (127, 159, 111, 1.0))
    wa = parse_hex_rgba(kv.get("yellow") or kv.get("color3") or "#c0a060", (192, 160, 96, 1.0))
    dim_raw = kv.get("dark_foreground") or kv.get("dark_fg")
    dim = parse_hex_rgba(dim_raw, fg) if dim_raw else (darker_color(fg, 1.5) if is_dark else mix_color(fg, bg, 1.0 / 3.0))
    faint = parse_hex_rgba(muted_raw, fg) if muted_raw else (darker_color(fg, 2.0) if is_dark else mix_color(fg, bg, 0.5))

    # Hyprland-driven shape and motion; a pinned fixture theme stays deterministic.
    r_env = _env_opt("ROUNDING")
    if r_env is not None:
        radius = max(0, _round_half_up(_parse_finite_float(r_env, 0.0)))
    elif pinned:
        radius = 0
    else:
        radius = max(0, _round_half_up(_parse_finite_float(str(read_hypr_option("decoration:rounding", 0)), 0.0)))
    rm_env = _env_opt("REDUCE_MOTION")
    if rm_env is not None:
        reduce_motion = rm_env == "1"
    else:
        reduce_motion = not pinned and read_hypr_option("animations:enabled", 1) == 0

    # Type and spacing scale.
    base_size = max(1, _round_half_up(_parse_finite_float(shell.get("font.base-size"), 12.0)))
    scale = max(0.0, _parse_finite_float(shell.get("spacing.scale"), 1.0))
    scale_with_font = shell.get("spacing.scale-with-font", "true").lower() not in _FALSY
    eff_scale = scale * (base_size / 12.0 if scale_with_font else 1.0)

    def sp_scaled(px: int) -> int:
        return 0 if px <= 0 else max(1, _round_half_up(px * eff_scale))

    def explicit_px(raw: str | None) -> int | None:
        val = _parse_finite_float(raw, float("nan")) if raw is not None else float("nan")
        return _round_half_up(val) if math.isfinite(val) else None

    def sp_tok(key: str, base_px: int) -> int:
        px = explicit_px(shell.get(f"spacing.{key}"))
        return max(0, px) if px is not None else sp_scaled(base_px)

    def fp_tok(key: str, mult: float) -> int:
        px = explicit_px(shell.get(f"font.{key}"))
        return max(1, px if px is not None else _round_half_up(base_size * mult))

    # shell.toml lookups: `section.key` values may reference other keys, roles or literal colors.
    roles_map = {
        "foreground": fg,
        "text": fg,
        "accent": ac,
        "urgent": ur,
        "muted": mu,
        "background": bg,
        "transparent": _TRANSPARENT,
    }

    def shell_get(section: str, key: str) -> str:
        val = shell.get(f"{section}.{key}")
        if val is None and section == "controls":
            val = shell.get(f"style.{key}")
        return (val or "").strip()

    def resolve_ref(raw: str) -> str:
        cur = raw.strip()
        seen: set[str] = set()
        while cur and "." in cur and " " not in cur and not cur.startswith("#"):
            key = cur.lower()
            if key in seen or key not in shell:
                break
            seen.add(key)
            cur = shell[key].strip()
        return cur

    def role_or_color(raw: str) -> RGBA | None:
        return roles_map.get(raw.lower()) or _parse_color_token(raw)

    def first_color_token(raw: str) -> str:
        """First non-angle word of a gradient value (`accent 45deg` -> `accent`)."""
        s = raw.strip()
        if not s or _parse_color_token(s) is not None:
            return s
        return next((word for word in s.split() if not _ANGLE_RE.fullmatch(word)), s)

    def shell_color(section: str, key: str) -> str:
        return first_color_token(resolve_ref(first_color_token(shell_get(section, key))))

    def alpha_of(section: str, key: str, fb: float) -> float:
        raw = shell_get(section, key)
        return clamp(_parse_finite_float(raw, fb), 0.0, 1.0) if raw else fb

    def composed(section: str, key: str, alpha_key: str, fb_col: RGBA, fb_alpha: float) -> RGBA:
        return times_alpha(role_or_color(shell_color(section, key)) or fb_col, alpha_of(section, alpha_key, fb_alpha))

    def flat_color(section: str, key: str, fb_col: RGBA) -> RGBA:
        return role_or_color(shell_color(section, key)) or fb_col

    def state_color(key: str, fb: RGBA) -> RGBA:
        return role_or_color(resolve_ref(shell_get("controls", key))) or fb

    def gradient_tokens(text: str, opacity: float, fb_col: RGBA) -> tuple[float, list[RGBA]]:
        angle, colors = 0.0, []
        for tok in text.split():
            if m := _ANGLE_RE.fullmatch(tok):
                angle = float(m[1])
                continue
            col = role_or_color(tok)
            colors.append(times_alpha(col, opacity) if col is not None else fb_col)
        return angle, colors

    def widths_for(section: str, prefix: str, fb_widths: list[int]) -> list[int]:
        widths = _parse_width_list(shell_get(section, prefix), fb_widths)
        for idx, side in enumerate(("top", "right", "bottom", "left")):
            px = explicit_px(shell_get(section, f"{prefix}-{side}") or None)
            if px is not None:
                widths[idx] = max(0, px)
        return widths

    def border_spec(section: str, prefix: str, fb_col: RGBA, opacity: float, fb_w: int) -> dict:
        """Border color, per-side widths and optional gradient (inline, or legacy `*-border-gradient`)."""
        widths = widths_for(section, f"{prefix}border-width", [fb_w] * 4)
        angle, colors = gradient_tokens(resolve_ref(shell_get(section, f"{prefix}border")), opacity, fb_col)
        colors = colors or [times_alpha(fb_col, opacity)]
        if len(colors) < 2:
            angle, colors_grad = gradient_tokens(shell_get(section, f"{prefix}border-gradient"), opacity, colors[0])
        else:
            colors_grad = colors
        gradient = {"angle": angle, "colors": [rgba_hex(c) for c in colors_grad]} if len(colors_grad) > 1 else None
        return {"color": rgba_hex(colors[0]), "widths": widths, "gradient": gradient}

    # Control states: pressed > focus > hover-cursor > selected > normal (focus mirrors hover by default).
    normal_base = state_color("normal-color", fg)
    hover_base = state_color("hover-cursor-color", fg)
    focus_raw = shell_get("controls", "focus-color").lower()
    focus_base = hover_base if focus_raw in ("", "hover", "hover-cursor", "inherit") else state_color("focus-color", hover_base)
    selected_base = state_color("selected-color", fg)
    pressed_base = state_color("pressed-color", hover_base)
    selection_base = state_color("selection-color", fg)

    normal_w = widths_for("controls", "normal-border-width", [1] * 4)[0]
    hover_w = widths_for("controls", "hover-cursor-border-width", [normal_w] * 4)[0]
    hover_fill_a = alpha_of("controls", "hover-cursor-fill-alpha", 0.08)
    hover_border_a = alpha_of("controls", "hover-cursor-border-alpha", 0.25)

    def control(base: RGBA, fill_key: str, fill_fb: float) -> str:
        return rgba_hex(times_alpha(base, alpha_of("controls", fill_key, fill_fb)))

    normal_border = border_spec("controls", "normal-", normal_base, alpha_of("controls", "normal-border-alpha", 0.40), 1)
    hover_border = border_spec("controls", "hover-cursor-", hover_base, hover_border_a, normal_w)
    focus_border = border_spec("controls", "focus-", focus_base, alpha_of("controls", "focus-border-alpha", hover_border_a), hover_w)
    selected_border = border_spec("controls", "selected-", selected_base, alpha_of("controls", "selected-border-alpha", 1.0), 0)

    # Floating surfaces.
    surf_default_w = max(2, *normal_border["widths"])
    menu_scrim = composed("menu", "scrim", "scrim-alpha", bg, 0.5)

    def surface(section: str, border_fb: RGBA, border_w: int) -> dict:
        return {
            "background": rgba_hex(composed(section, "background", "background-alpha", bg, 1.0)),
            "text": rgba_hex(flat_color(section, "text", fg)),
            "border": border_spec(section, "", border_fb, alpha_of(section, "border-alpha", 1.0), border_w),
        }

    return {
        "theme": _read_theme_name(theme_dir, state_current, bool(pinned)) or "custom",
        "iconTheme": resolve_icon_theme(theme_dir),
        "tokens": {
            "mode": mode,
            "radius": radius,
            "reduceMotion": reduce_motion,
            "palette": {
                "foreground": rgba_hex(fg),
                "background": rgba_hex(bg),
                "accent": rgba_hex(ac),
                "urgent": rgba_hex(ur),
                "muted": rgba_hex(mu),
                "success": rgba_hex(su),
                "warning": rgba_hex(wa),
            },
            "roles": {
                "textDim": rgba_hex(dim),
                "textFaint": rgba_hex(faint),
                "track": rgba_hex(times_alpha(fg, 0.12)),
                "scrim": rgba_hex(menu_scrim),
            },
            "font": {
                "resolvedFamily": resolve_font_family(),
                "baseSize": base_size,
                "caption": fp_tok("caption", 0.833),
                "bodySmall": fp_tok("body-small", 0.917),
                "body": fp_tok("body", 1.0),
                "subtitle": fp_tok("subtitle", 1.083),
                "title": fp_tok("title", 1.167),
                "heading": fp_tok("heading", 1.333),
                "display": fp_tok("display", 2.0),
            },
            "spacing": {
                "scale": round(eff_scale, 4),
                "hairline": max(1, sp_scaled(1)),
                "xxs": sp_tok("xxs", 2),
                "xs": sp_tok("xs", 3),
                "sm": sp_tok("sm", 4),
                "md": sp_tok("md", 6),
                "lg": sp_tok("lg", 8),
                "controlGap": sp_tok("control-gap", 8),
                "controlPaddingX": sp_tok("control-padding-x", 10),
                "controlPaddingY": sp_tok("control-padding-y", 6),
                "inputPaddingY": sp_tok("input-padding-y", 7),
                "controlHeight": sp_tok("control-height", 28),
                "popupRowHeight": sp_tok("popup-row-height", 28),
                "rowGap": sp_tok("row-gap", 8),
                "rowPaddingX": sp_tok("row-padding-x", 12),
                "labelGap": sp_tok("label-gap", 4),
                "panelGap": sp_tok("panel-gap", 14),
                "panelPadding": sp_tok("panel-padding", 18),
                "popupPadding": sp_tok("popup-padding", 14),
                "meterThickness": sp_tok("meter-thickness", 6),
                "scrollbarThickness": sp_tok("scrollbar-thickness", 6),
            },
            "controls": {
                "normal": {"fill": control(normal_base, "normal-fill-alpha", 0.04), "border": normal_border, "text": rgba_hex(fg)},
                "hover": {"fill": control(hover_base, "hover-cursor-fill-alpha", 0.08), "border": hover_border, "text": rgba_hex(fg)},
                "focus": {"fill": control(focus_base, "focus-fill-alpha", hover_fill_a), "border": focus_border, "text": rgba_hex(fg)},
                "selected": {"fill": control(selected_base, "selected-fill-alpha", 0.18), "border": selected_border, "text": rgba_hex(selected_base)},
                "pressed": {"fill": control(pressed_base, "pressed-fill-alpha", 0.22)},
                "selection": {"fill": control(selection_base, "selection-fill-alpha", 0.35)},
            },
            "surfaces": {
                "popups": surface("popups", ac, surf_default_w),
                "tooltip": surface("tooltip", fg, 1),
                "menu": {
                    **surface("menu", fg, surf_default_w),
                    "scrim": rgba_hex(menu_scrim),
                    "selectedBackground": rgba_hex(composed("menu", "selected-background", "selected-background-alpha", fg, 0.08)),
                    "selectedText": rgba_hex(flat_color("menu", "selected-text", ac)),
                },
            },
            # Nominal durations, as omarchy-ui's canonical JSON has them; `reduceMotion` zeroes them where they are used.
            "motion": {"fast": 120, "press": 160, "theme": 280, "easeOut": [0.23, 1.0, 0.32, 1.0], "ease": [0.25, 0.1, 0.25, 1.0]},
        },
    }
