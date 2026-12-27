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


def _to_float(raw: str) -> float:
    """`float()` that also rejects `inf`/`nan` with ValueError, so callers use their fallback."""
    val = float(raw)
    if not math.isfinite(val):
        raise ValueError(f"not a finite number: {raw!r}")
    return val


def _parse_color_token(raw: str | None) -> RGBA | None:
    if not raw:
        return None
    s = raw.strip()
    m = re.fullmatch(r"#([0-9a-fA-F]{6})([0-9a-fA-F]{2})?", s)
    if m:
        h = m.group(1)
        a = int(m.group(2), 16) / 255.0 if m.group(2) else 1.0
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)
    m = re.fullmatch(r"#([0-9a-fA-F]{3})", s)
    if m:
        h = m.group(1)
        return (int(h[0] * 2, 16), int(h[1] * 2, 16), int(h[2] * 2, 16), 1.0)
    m = re.fullmatch(r"0x([0-9a-fA-F]{8})", s, re.I)
    if m:
        h = m.group(1)
        return (int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16), int(h[0:2], 16) / 255.0)
    m = re.fullmatch(r"rgba\(([0-9a-fA-F]{6})([0-9a-fA-F]{2})?\)", s, re.I)
    if m:
        h = m.group(1)
        a = int(m.group(2), 16) / 255.0 if m.group(2) else 1.0
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)
    m = re.fullmatch(r"rgb\(([0-9a-fA-F]{6})\)", s, re.I)
    if m:
        h = m.group(1)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0)
    m = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", s, re.I)
    if m:
        return (
            int(clamp(int(m.group(1)), 0, 255)),
            int(clamp(int(m.group(2)), 0, 255)),
            int(clamp(int(m.group(3)), 0, 255)),
            1.0,
        )
    m = re.fullmatch(r"rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*((?:\d+(?:\.\d+)?|\.\d+))\s*\)", s, re.I)
    if m:
        return (
            int(clamp(int(m.group(1)), 0, 255)),
            int(clamp(int(m.group(2)), 0, 255)),
            int(clamp(int(m.group(3)), 0, 255)),
            clamp(float(m.group(4)), 0.0, 1.0),
        )
    return None


def parse_hex_rgba(s: str | None, default: RGBA = (0, 0, 0, 0.0)) -> RGBA:
    """Parse a color token; invalid or empty input yields `default`."""
    parsed = _parse_color_token(s)
    return parsed if parsed is not None else default


def rgba_css(c: RGBA, alpha_override: float | None = None) -> str:
    a = clamp(c[3] if alpha_override is None else alpha_override, 0.0, 1.0)
    return f"rgba({_round_half_up(c[0])}, {_round_half_up(c[1])}, {_round_half_up(c[2])}, {a:.4f})"


def with_alpha(c: RGBA, alpha: float) -> RGBA:
    return (c[0], c[1], c[2], clamp(alpha, 0.0, 1.0))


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


def darker_color(c: RGBA, factor: float) -> RGBA:
    f = _round_half_up(factor * 100)
    if f < 100:
        return c
    MAX = 65535.0
    r, g, b = (c[0] * 257.0 / MAX, c[1] * 257.0 / MAX, c[2] * 257.0 / MAX)
    mx, mn = max(r, g, b), min(r, g, b)
    delta = mx - mn
    value = _round_half_up(mx * MAX)
    if delta <= 0.00001:
        hue, sat = 65535, 0
    else:
        sat = _round_half_up((delta / mx) * MAX)
        if abs(r - mx) * 100000.0 <= min(abs(r), abs(mx)):
            h = (g - b) / delta
        elif abs(g - mx) * 100000.0 <= min(abs(g), abs(mx)):
            h = 2.0 + (b - r) / delta
        else:
            h = 4.0 + (r - g) / delta
        h *= 60.0
        if h < 0:
            h += 360.0
        hue = _round_half_up(h * 100.0)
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
    to_byte = lambda x: _round_half_up(clamp(_round_half_up(x * MAX), 0, 65535) / 65535.0 * 255.0)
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


def _hypr_request(*args: str) -> str:
    """Raw JSON reply for `hyprctl -j <args>`, over the IPC socket when possible ("" if unavailable)."""
    raw = ""
    sock_path = _hypr_socket_path(".socket.sock")
    if sock_path:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                s.connect(sock_path)
                s.sendall(f"j/{' '.join(args)}".encode("utf-8"))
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
                ["hyprctl", "-j", *args],
                capture_output=True,
                text=True,
                timeout=1,
                check=False,
            )
            if res.returncode == 0:
                raw = res.stdout.strip()
        except Exception:
            raw = ""
    return raw


def has_fractional_scale() -> bool | None:
    """True if any active Hyprland monitor uses a non-integer scale; None when it cannot be determined."""
    try:
        scales = [float(m["scale"]) for m in json.loads(_hypr_request("monitors")) if not m.get("disabled")]
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
    return any(abs(s - round(s)) > 0.001 for s in scales) if scales else None


def read_hypr_option(option: str, fallback: int | float) -> int | float:
    raw = _hypr_request("getoption", option)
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
        try:
            nums.append(max(0, _round_half_up(_to_float(p))))
        except ValueError:
            return list(fb)
    if len(nums) == 1:
        return [nums[0]] * 4
    if len(nums) == 2:
        return [nums[0], nums[1], nums[0], nums[1]]
    if len(nums) == 3:
        return [nums[0], nums[1], nums[2], nums[1]]
    if len(nums) >= 4:
        return nums[:4]
    return list(fb)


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

    def pick_color(keys: tuple[str, ...], fallback: RGBA) -> RGBA:
        """First key holding a valid color; an invalid value falls through to the next key."""
        return next((c for c in (_parse_color_token(kv.get(k)) for k in keys) if c is not None), fallback)

    fg = pick_color(("foreground", "color7"), (202, 204, 204, 1.0))
    bg = pick_color(("background", "color0"), (16, 19, 21, 1.0))
    ac = pick_color(("accent", "color4"), fg)
    ur = pick_color(("red", "color1"), (165, 85, 85, 1.0))
    mu = pick_color(("muted", "color8"), fg)
    su = pick_color(("green", "color2"), (127, 159, 111, 1.0))
    wa = pick_color(("yellow", "color3"), (192, 160, 96, 1.0))
    mode = "light" if kv.get("mode", "").lower() == "light" else "dark"
    is_dark = mode == "dark"
    dim = _parse_color_token(kv.get("dark_foreground") or kv.get("dark_fg")) or (
        darker_color(fg, 1.5) if is_dark else mix_color(fg, bg, 1.0 / 3.0)
    )
    faint = _parse_color_token(kv.get("muted") or kv.get("color8")) or (
        darker_color(fg, 2.0) if is_dark else mix_color(fg, bg, 0.5)
    )
    hex_rgba = lambda c: f"#{int(c[0]):02x}{int(c[1]):02x}{int(c[2]):02x}{_round_half_up(clamp(c[3], 0.0, 1.0) * 255):02x}"
    times_alpha = lambda c, a: (c[0], c[1], c[2], clamp(c[3] * clamp(a, 0.0, 1.0), 0.0, 1.0))

    r_env = _env_opt("ROUNDING")
    if r_env is not None:
        try:
            radius = max(0, _round_half_up(_to_float(r_env)))
        except ValueError:
            radius = 0
    else:
        radius = 0 if pinned else max(0, _round_half_up(float(read_hypr_option("decoration:rounding", 0))))
    rm_env = _env_opt("REDUCE_MOTION")
    reduce_motion = (
        (rm_env == "1")
        if rm_env is not None
        else (False if pinned else (read_hypr_option("animations:enabled", 1) == 0))
    )
    try:
        base_size = max(1, _round_half_up(_to_float(shell.get("font.base-size", "12"))))
    except ValueError:
        base_size = 12
    try:
        sc = max(0.0, _to_float(shell.get("spacing.scale", "1")))
    except ValueError:
        sc = 1.0
    scale_with_font = shell.get("spacing.scale-with-font", "true").lower() not in ("false", "0", "no", "off")
    eff_scale = sc * (base_size / 12.0 if scale_with_font else 1.0)
    sp_scaled = lambda px: 0 if px <= 0 else max(1, _round_half_up(px * eff_scale))

    def sp_tok(key: str, base_px: int) -> int:
        raw = shell.get(f"spacing.{key}")
        if raw is not None:
            try:
                return max(0, _round_half_up(_to_float(raw)))
            except ValueError:
                pass
        return sp_scaled(base_px)

    def fp_tok(key: str, mult: float) -> int:
        raw = shell.get(f"font.{key}")
        if raw is not None:
            try:
                return max(1, _round_half_up(_to_float(raw)))
            except ValueError:
                pass
        return max(1, _round_half_up(base_size * mult))

    roles_map = {
        "foreground": fg,
        "text": fg,
        "accent": ac,
        "urgent": ur,
        "muted": mu,
        "background": bg,
        "transparent": (0, 0, 0, 0.0),
    }

    def resolve_ref(raw: str | None) -> str:
        cur = (raw or "").strip()
        seen: set[str] = set()
        while cur and "." in cur and " " not in cur and not cur.startswith("#"):
            key = cur.lower()
            if key in seen or key not in shell:
                break
            seen.add(key)
            cur = shell[key].strip()
        return cur

    def shell_get(section: str, key: str) -> str:
        val = shell.get(f"{section}.{key}")
        if val is None and section == "controls":
            val = shell.get(f"style.{key}")
        return (val or "").strip()

    def alpha_of(section: str, key: str, fb: float) -> float:
        raw = shell_get(section, key)
        if not raw:
            return fb
        try:
            return clamp(_to_float(raw), 0.0, 1.0)
        except ValueError:
            return fb

    def _first_color_token(raw: str) -> str:
        s = raw.strip()
        if not s or _parse_color_token(s) is not None:
            return s
        for word in s.split():
            if not re.fullmatch(r"-?\d+(?:\.\d+)?deg", word, re.I):
                return word
        return s

    def composed(section: str, key: str, alpha_key: str, fb_col: RGBA, fb_alpha: float) -> RGBA:
        a = alpha_of(section, alpha_key, fb_alpha)
        raw = _first_color_token(resolve_ref(_first_color_token(shell_get(section, key))))
        role = raw.lower()
        if role in roles_map:
            return times_alpha(roles_map[role], a)
        parsed = _parse_color_token(raw)
        if parsed is not None:
            return times_alpha(parsed, a)
        return times_alpha(fb_col, a)

    def flat_color(section: str, key: str, fb_col: RGBA) -> RGBA:
        raw = _first_color_token(resolve_ref(_first_color_token(shell_get(section, key))))
        if raw.lower() in roles_map:
            return roles_map[raw.lower()]
        parsed = _parse_color_token(raw)
        return parsed if parsed is not None else fb_col

    def css_color(raw: str, opacity: float, fb_col: RGBA) -> RGBA | None:
        s = raw.strip()
        if not s:
            return None
        role = s.lower()
        if role in roles_map:
            return times_alpha(roles_map[role], opacity)
        parsed = _parse_color_token(s)
        if parsed is not None:
            return times_alpha(parsed, opacity)
        return fb_col

    def parse_border_value(raw: str, fb_col: RGBA, opacity: float, widths: list[int], legacy_grad: str = "") -> dict:
        fb_rgba = times_alpha(fb_col, opacity)
        cleaned = raw.strip()
        if not cleaned:
            colors = [fb_rgba]
            angle = 0.0
        else:
            angle = 0.0
            colors = []
            for tok in cleaned.split():
                m_ang = re.fullmatch(r"(-?\d+(?:\.\d+)?)deg", tok, re.I)
                if m_ang:
                    angle = float(m_ang.group(1))
                    continue
                col = css_color(tok, opacity, fb_col)
                if col is not None:
                    colors.append(col)
            if not colors:
                colors = [fb_rgba]
        grad = {"angle": angle, "colors": [hex_rgba(c) for c in colors]} if len(colors) > 1 else None
        if grad is None and legacy_grad.strip():
            leg_colors: list[RGBA] = []
            leg_angle = 0.0
            for tok in legacy_grad.strip().split():
                m_ang = re.fullmatch(r"(-?\d+(?:\.\d+)?)deg", tok, re.I)
                if m_ang:
                    leg_angle = float(m_ang.group(1))
                    continue
                col = css_color(tok, opacity, colors[0])
                if col is not None:
                    leg_colors.append(col)
            if len(leg_colors) > 1:
                grad = {"angle": leg_angle, "colors": [hex_rgba(c) for c in leg_colors]}
        return {"color": hex_rgba(colors[0]), "widths": widths, "gradient": grad}

    def widths_for(section: str, prefix: str, fb_widths: list[int]) -> list[int]:
        w = _parse_width_list(shell_get(section, prefix), fb_widths)
        for idx, side in enumerate(("top", "right", "bottom", "left")):
            sval = shell_get(section, f"{prefix}-{side}")
            if sval:
                try:
                    w[idx] = max(0, _round_half_up(_to_float(sval)))
                except ValueError:
                    pass
        return w

    def state_color(key: str, fb: RGBA) -> RGBA:
        raw = resolve_ref(shell_get("controls", key))
        val = raw.lower()
        if val in roles_map:
            return roles_map[val]
        parsed = _parse_color_token(raw)
        return parsed if parsed is not None else fb

    def control_border(prefix: str, fb_col: RGBA, opacity: float, fb_w: int) -> dict:
        raw = resolve_ref(shell_get("controls", f"{prefix}-border"))
        legacy = shell_get("controls", f"{prefix}-border-gradient")
        w = widths_for("controls", f"{prefix}-border-width", [fb_w] * 4)
        return parse_border_value(raw, fb_col, opacity, w, legacy)

    def surface_border(section: str, fb_col: RGBA, fb_w: int) -> dict:
        opacity = alpha_of(section, "border-alpha", 1.0)
        raw = resolve_ref(shell_get(section, "border"))
        legacy = shell_get(section, "border-gradient")
        w = widths_for(section, "border-width", [fb_w] * 4)
        return parse_border_value(raw, fb_col, opacity, w, legacy)

    normal_base = state_color("normal-color", fg)
    hover_base = state_color("hover-cursor-color", fg)
    focus_raw = shell_get("controls", "focus-color").lower()
    focus_base = hover_base if focus_raw in ("", "hover", "hover-cursor", "inherit") else state_color("focus-color", hover_base)
    selected_base = state_color("selected-color", fg)
    pressed_base = state_color("pressed-color", hover_base)
    selection_base = state_color("selection-color", fg)

    normal_w_base = widths_for("controls", "normal-border-width", [1, 1, 1, 1])[0]
    hover_w_base = widths_for("controls", "hover-cursor-border-width", [normal_w_base] * 4)[0]

    normal_fill_a = alpha_of("controls", "normal-fill-alpha", 0.04)
    normal_b_a = alpha_of("controls", "normal-border-alpha", 0.40)
    hover_fill_a = alpha_of("controls", "hover-cursor-fill-alpha", 0.08)
    hover_b_a = alpha_of("controls", "hover-cursor-border-alpha", 0.25)
    focus_fill_a = alpha_of("controls", "focus-fill-alpha", hover_fill_a)
    focus_b_a = alpha_of("controls", "focus-border-alpha", hover_b_a)
    selected_fill_a = alpha_of("controls", "selected-fill-alpha", 0.18)
    selected_b_a = alpha_of("controls", "selected-border-alpha", 1.0)
    pressed_fill_a = alpha_of("controls", "pressed-fill-alpha", 0.22)
    selection_fill_a = alpha_of("controls", "selection-fill-alpha", 0.35)

    normal_border_spec = control_border("normal", normal_base, normal_b_a, 1)
    hover_border_spec = control_border("hover-cursor", hover_base, hover_b_a, normal_w_base)
    focus_border_spec = control_border("focus", focus_base, focus_b_a, hover_w_base)
    selected_border_spec = control_border("selected", selected_base, selected_b_a, 0)

    surf_default_w = max(2, max(normal_border_spec["widths"]))
    menu_scrim = composed("menu", "scrim", "scrim-alpha", bg, 0.5)
    theme_name = (
        theme_dir.resolve().name
        if pinned
        else (
            (state_current / "theme.name").read_text(encoding="utf-8", errors="replace").strip()
            if (state_current / "theme.name").is_file()
            else "custom"
        )
    )
    return {
        "theme": theme_name or "custom",
        "iconTheme": resolve_icon_theme(theme_dir),
        "tokens": {
            "mode": mode,
            "radius": radius,
            "reduceMotion": reduce_motion,
            "palette": {
                "foreground": hex_rgba(fg),
                "background": hex_rgba(bg),
                "accent": hex_rgba(ac),
                "urgent": hex_rgba(ur),
                "muted": hex_rgba(mu),
                "success": hex_rgba(su),
                "warning": hex_rgba(wa),
            },
            "roles": {
                "textDim": hex_rgba(dim),
                "textFaint": hex_rgba(faint),
                "track": hex_rgba(times_alpha(fg, 0.12)),
                "scrim": hex_rgba(menu_scrim),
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
                "normal": {"fill": hex_rgba(times_alpha(normal_base, normal_fill_a)), "border": normal_border_spec, "text": hex_rgba(fg)},
                "hover": {"fill": hex_rgba(times_alpha(hover_base, hover_fill_a)), "border": hover_border_spec, "text": hex_rgba(fg)},
                "focus": {"fill": hex_rgba(times_alpha(focus_base, focus_fill_a)), "border": focus_border_spec, "text": hex_rgba(fg)},
                "selected": {"fill": hex_rgba(times_alpha(selected_base, selected_fill_a)), "border": selected_border_spec, "text": hex_rgba(selected_base)},
                "pressed": {"fill": hex_rgba(times_alpha(pressed_base, pressed_fill_a))},
                "selection": {"fill": hex_rgba(times_alpha(selection_base, selection_fill_a))},
            },
            "surfaces": {
                "popups": {"background": hex_rgba(composed("popups", "background", "background-alpha", bg, 1.0)), "text": hex_rgba(flat_color("popups", "text", fg)), "border": surface_border("popups", ac, surf_default_w)},
                "tooltip": {"background": hex_rgba(composed("tooltip", "background", "background-alpha", bg, 1.0)), "text": hex_rgba(flat_color("tooltip", "text", fg)), "border": surface_border("tooltip", fg, 1)},
                "menu": {"background": hex_rgba(composed("menu", "background", "background-alpha", bg, 1.0)), "text": hex_rgba(flat_color("menu", "text", fg)), "border": surface_border("menu", fg, surf_default_w), "scrim": hex_rgba(menu_scrim), "selectedBackground": hex_rgba(composed("menu", "selected-background", "selected-background-alpha", fg, 0.08)), "selectedText": hex_rgba(flat_color("menu", "selected-text", ac))},
            },
            "motion": {"theme": 280, "ease": [0.25, 0.1, 0.25, 1.0]},
        },
    }
