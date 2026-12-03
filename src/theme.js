import Adw from 'gi://Adw?version=1';
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk?version=4.0';
import Pango from 'gi://Pango';
import PangoCairo from 'gi://PangoCairo';

import {DEFAULT_STRINGS, languageCode, resolveStrings} from './i18n.js';

function envOpt(suffix) {
    for (const prefix of ['OMARCHY_GTK_', 'OMARCHY_UI_']) {
        const val = GLib.getenv(`${prefix}${suffix}`);
        if (val !== null && val.trim() !== '') return val.trim();
    }
    return null;
}

// Fallback palette defaults from the Omarchy token spec when no colors.toml keys are present.
const DEFAULTS = {
    foreground: {r: 0xca, g: 0xcc, b: 0xcc, a: 1},
    background: {r: 0x10, g: 0x13, b: 0x15, a: 1},
    urgent: {r: 0xa5, g: 0x55, b: 0x55, a: 1},
    success: {r: 0x7f, g: 0x9f, b: 0x6f, a: 1},
    warning: {r: 0xc0, g: 0xa0, b: 0x60, a: 1},
};

function clamp(v, min, max) {
    return Math.min(max, Math.max(min, v));
}

function rgbaCss(c, alphaOverride = null) {
    const a = clamp(alphaOverride === null ? c.a : alphaOverride, 0, 1);
    return `rgba(${Math.round(c.r)}, ${Math.round(c.g)}, ${Math.round(c.b)}, ${a.toFixed(4)})`;
}

function byteHex(n) {
    return clamp(Math.round(n), 0, 255).toString(16).padStart(2, '0');
}

/** `#rrggbb` (opaque). */
function rgbaHex(c) {
    return `#${byteHex(c.r)}${byteHex(c.g)}${byteHex(c.b)}`;
}

/** `#rrggbbaa`, the token JSON serialization. */
function hexRgba(c) {
    return `${rgbaHex(c)}${byteHex(clamp(c.a, 0, 1) * 255)}`;
}

function withAlpha(c, a) {
    return {r: c.r, g: c.g, b: c.b, a: clamp(a, 0, 1)};
}

function mixColor(a, b, t) {
    const f = clamp(t, 0, 1);
    return {
        r: Math.round(a.r + (b.r - a.r) * f),
        g: Math.round(a.g + (b.g - a.g) * f),
        b: Math.round(a.b + (b.b - a.b) * f),
        a: (a.a ?? 1) + ((b.a ?? 1) - (a.a ?? 1)) * f,
    };
}

function relativeLuminance(c) {
    const lin = ch => {
        const v = clamp(ch / 255, 0, 1);
        return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
    };
    return 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
}

function contrastRatio(a, b) {
    const la = relativeLuminance(a);
    const lb = relativeLuminance(b);
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

export function contrastFg(fill, bg, fg) {
    const bgOp = {r: bg.r, g: bg.g, b: bg.b, a: 1};
    const fgOp = {r: fg.r, g: fg.g, b: fg.b, a: 1};
    const crBg = contrastRatio(fill, bgOp);
    const crFg = contrastRatio(fill, fgOp);
    if (Math.max(crBg, crFg) >= 4.5) {
        return crBg >= crFg ? bgOp : fgOp;
    }
    return relativeLuminance(fill) > 0.179
        ? {r: 0, g: 0, b: 0, a: 1}
        : {r: 255, g: 255, b: 255, a: 1};
}

/** `c` moved toward `fg` in 5% steps until it reads at `ratio`:1 on `bg` (opaque); unchanged when it already does. */
function legibleText(c, bg, fg, ratio = 4.5) {
    const bgOp = {r: bg.r, g: bg.g, b: bg.b, a: 1};
    const fgOp = {r: fg.r, g: fg.g, b: fg.b, a: 1};
    const cOp = {r: c.r, g: c.g, b: c.b, a: 1};
    for (let step = 0; step <= 20; step++) {
        const mixed = mixColor(cOp, fgOp, step / 20);
        if (contrastRatio(mixed, bgOp) >= ratio) return mixed;
    }
    return fgOp;
}

function lerpRgbaHex(hexA, hexB, f) {
    if (f >= 1) return hexB;
    const a = parseColor(hexA) || {r: 0, g: 0, b: 0, a: 0};
    const b = parseColor(hexB) || {r: 0, g: 0, b: 0, a: 0};
    return hexRgba({
        r: a.r + (b.r - a.r) * f,
        g: a.g + (b.g - a.g) * f,
        b: a.b + (b.b - a.b) * f,
        a: a.a + (b.a - a.a) * f,
    });
}

function bezierAxis(a, b, t) {
    const u = 1 - t;
    return 3 * u * u * t * a + 3 * u * t * t * b + t * t * t;
}

function cubicBezier(p, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    let lo = 0;
    let hi = 1;
    let t = x;
    for (let i = 0; i < 40; i++) {
        t = (lo + hi) / 2;
        if (bezierAxis(p[0], p[2], t) < x) lo = t;
        else hi = t;
    }
    return bezierAxis(p[1], p[3], t);
}

/**
 * Qt-compatible QColor::darker(round(factor * 100)) for dark theme roles.
 */
function darkerColor(c, factor) {
    const f = Math.round(factor * 100);
    if (f < 100) return {...c};
    const MAX = 65535;
    const r = (Math.round(c.r) * 257) / MAX;
    const g = (Math.round(c.g) * 257) / MAX;
    const b = (Math.round(c.b) * 257) / MAX;
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    const delta = max - min;
    const value = Math.round(max * MAX);
    let hue = 65535;
    let sat = 0;
    if (delta > 0.00001) {
        sat = Math.round((delta / max) * MAX);
        let h;
        if (
            Math.abs(r - max) * 100000 <=
            Math.min(Math.abs(r), Math.abs(max))
        ) {
            h = (g - b) / delta;
        } else if (
            Math.abs(g - max) * 100000 <=
            Math.min(Math.abs(g), Math.abs(max))
        ) {
            h = 2 + (b - r) / delta;
        } else {
            h = 4 + (r - g) / delta;
        }
        h *= 60;
        if (h < 0) h += 360;
        hue = Math.round(h * 100);
    }
    const v16 = Math.floor((value * 100) / f);
    const hf = hue === 65535 ? 0 : hue / 6000;
    const sf = sat / MAX;
    const vf = v16 / MAX;
    let rr = vf;
    let gg = vf;
    let bb = vf;
    if (sf > 0) {
        const i = Math.floor(hf);
        const frac = hf - i;
        const p = vf * (1 - sf);
        if (i & 1) {
            const q = vf * (1 - sf * frac);
            if (i === 1) [rr, gg, bb] = [q, vf, p];
            else if (i === 3) [rr, gg, bb] = [p, q, vf];
            else [rr, gg, bb] = [vf, p, q];
        } else {
            const t = vf * (1 - sf * (1 - frac));
            if (i === 0) [rr, gg, bb] = [vf, t, p];
            else if (i === 2) [rr, gg, bb] = [p, vf, t];
            else [rr, gg, bb] = [t, p, vf];
        }
    }
    const toByte = x =>
        Math.round((clamp(Math.round(x * MAX), 0, MAX) / MAX) * 255);
    return {r: toByte(rr), g: toByte(gg), b: toByte(bb), a: c.a};
}

function fromHex(rgb, alpha) {
    return {
        r: parseInt(rgb.slice(0, 2), 16),
        g: parseInt(rgb.slice(2, 4), 16),
        b: parseInt(rgb.slice(4, 6), 16),
        a: alpha ? parseInt(alpha, 16) / 255 : 1,
    };
}

function fromDecimal(m, alpha = 1) {
    return {
        r: Math.min(255, Number(m[1])),
        g: Math.min(255, Number(m[2])),
        b: Math.min(255, Number(m[3])),
        a: alpha,
    };
}

const RGB_DEC = String.raw`\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*`;
const COLOR_PATTERNS = [
    [/^#([0-9a-f]{6})([0-9a-f]{2})?$/i, m => fromHex(m[1], m[2])],
    [/^#([0-9a-f]{3})$/i, m => fromHex(m[1].replace(/./g, '$&$&'))],
    // Hyprland: 0xAARRGGBB, rgba(RRGGBB[AA]) and rgb(RRGGBB).
    [/^0x([0-9a-f]{2})([0-9a-f]{6})$/i, m => fromHex(m[2], m[1])],
    [/^rgba\(([0-9a-f]{6})([0-9a-f]{2})?\)$/i, m => fromHex(m[1], m[2])],
    [/^rgb\(([0-9a-f]{6})\)$/i, m => fromHex(m[1])],
    [new RegExp(`^rgb\\(${RGB_DEC}\\)$`, 'i'), m => fromDecimal(m)],
    [
        new RegExp(
            `^rgba\\(${RGB_DEC},\\s*((?:\\d+(?:\\.\\d+)?|\\.\\d+))\\s*\\)$`,
            'i'
        ),
        m => fromDecimal(m, clamp(Number(m[4]), 0, 1)),
    ],
];

/** Parse `#rgb`, `#rrggbb[aa]`, Hyprland `0xaarrggbb` / `rgb[a](rrggbb[aa])`, and CSS `rgb()` / `rgba()`. */
export function parseColor(raw) {
    if (!raw) return null;
    const s = raw.trim();
    for (const [re, build] of COLOR_PATTERNS) {
        const m = s.match(re);
        if (m) return build(m);
    }
    return null;
}

function readTextFile(path) {
    try {
        if (!GLib.file_test(path, GLib.FileTest.EXISTS)) return null;
        const [ok, bytes] = GLib.file_get_contents(path);
        if (!ok) return null;
        return new TextDecoder().decode(bytes);
    } catch {
        return null;
    }
}

function stripTomlComment(rawLine) {
    let inQuote = null;
    for (let i = 0; i < rawLine.length; i++) {
        const ch = rawLine[i];
        if (ch === '"' || ch === "'") {
            if (!inQuote) inQuote = ch;
            else if (inQuote === ch) inQuote = null;
        } else if (ch === '#' && !inQuote) {
            return rawLine.slice(0, i).trim();
        }
    }
    return rawLine.trim();
}

function parseTomlFlat(text) {
    const out = {};
    if (!text) return out;
    let section = '';
    for (const rawLine of text.split(/\r?\n/)) {
        const line = stripTomlComment(rawLine);
        if (!line) continue;
        const sec = line.match(/^\[([^\]]+)\]$/);
        if (sec) {
            section = sec[1].trim().toLowerCase();
            continue;
        }
        const eq = line.indexOf('=');
        if (eq === -1) continue;
        const k = line.slice(0, eq).trim().toLowerCase();
        let v = line.slice(eq + 1).trim();
        if (
            v.length >= 2 &&
            v[0] === v[v.length - 1] &&
            (v[0] === '"' || v[0] === "'")
        ) {
            v = v.slice(1, -1);
        }
        out[section ? `${section}.${k}` : k] = v;
    }
    return out;
}

function runStdout(argv) {
    try {
        const proc = Gio.Subprocess.new(
            argv,
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE
        );
        const [ok, stdout] = proc.communicate_utf8(null, null);
        if (ok && proc.get_successful()) return stdout.trim();
    } catch {
        // Optional desktop helper unavailable.
    }
    return null;
}

function hyprSocketPath(sockName = '.socket.sock') {
    const xdgRuntime =
        GLib.getenv('XDG_RUNTIME_DIR') || GLib.get_user_runtime_dir();
    const base = GLib.build_filenamev([xdgRuntime, 'hypr']);
    const sig = GLib.getenv('HYPRLAND_INSTANCE_SIGNATURE');
    if (sig) {
        const cand = GLib.build_filenamev([base, sig, sockName]);
        if (GLib.file_test(cand, GLib.FileTest.EXISTS)) return cand;
    }
    if (!GLib.file_test(base, GLib.FileTest.IS_DIR)) return null;
    try {
        const dir = Gio.File.new_for_path(base);
        const iter = dir.enumerate_children(
            'standard::name,standard::type,time::modified',
            Gio.FileQueryInfoFlags.NONE,
            null
        );
        let bestPath = null;
        let bestMtime = -1;
        let info;
        while ((info = iter.next_file(null)) !== null) {
            if (info.get_file_type() !== Gio.FileType.DIRECTORY) continue;
            const cand = GLib.build_filenamev([
                base,
                info.get_name(),
                sockName,
            ]);
            if (!GLib.file_test(cand, GLib.FileTest.EXISTS)) continue;
            const mtime = info.get_attribute_uint64('time::modified');
            if (mtime > bestMtime) {
                bestMtime = mtime;
                bestPath = cand;
            }
        }
        iter.close(null);
        return bestPath;
    } catch {
        return null;
    }
}

function readHyprOption(option, fallback) {
    let raw = null;
    const sockPath = hyprSocketPath('.socket.sock');
    if (sockPath) {
        try {
            const client = new Gio.SocketClient();
            const conn = client.connect(
                Gio.UnixSocketAddress.new(sockPath),
                null
            );
            const out = conn.get_output_stream();
            const reqBytes = new TextEncoder().encode(`j/getoption ${option}`);
            out.write_all(reqBytes, null);
            out.flush(null);
            const ins = new Gio.DataInputStream({
                base_stream: conn.get_input_stream(),
            });
            const chunks = [];
            while (true) {
                const bytes = ins.read_bytes(4096, null);
                if (!bytes || bytes.get_size() === 0) break;
                chunks.push(new TextDecoder().decode(bytes.get_data()));
            }
            conn.close(null);
            raw = chunks.join('').trim();
        } catch {
            raw = null;
        }
    }
    if (!raw) {
        raw = runStdout(['hyprctl', '-j', 'getoption', option]);
    }
    if (!raw) return fallback;
    try {
        const parsed = JSON.parse(raw);
        if (typeof parsed.int === 'number') return parsed.int;
        if (typeof parsed.float === 'number') return parsed.float;
        if (typeof parsed.bool === 'boolean') return parsed.bool ? 1 : 0;
    } catch {
        // Ignore parse failures.
    }
    return fallback;
}

function parseWidthList(raw, fb) {
    if (!raw) return [...fb];
    const parts = raw.replace(/,/g, ' ').trim().split(/\s+/).filter(Boolean);
    const nums = [];
    for (const p of parts) {
        const n = Number(p);
        if (!Number.isFinite(n)) return [...fb];
        nums.push(Math.max(0, Math.round(n)));
    }
    if (nums.length === 1) return [nums[0], nums[0], nums[0], nums[0]];
    if (nums.length === 2) return [nums[0], nums[1], nums[0], nums[1]];
    if (nums.length === 3) return [nums[0], nums[1], nums[2], nums[1]];
    if (nums.length >= 4) return nums.slice(0, 4);
    return [...fb];
}

const _lineHeightRatioCache = new Map();
const _fontFileCache = new Map();

function ttfLineHeightRatio(filePath) {
    try {
        if (!filePath || !GLib.file_test(filePath, GLib.FileTest.IS_REGULAR))
            return null;
        const [ok, bytes] = GLib.file_get_contents(filePath);
        if (!ok || !bytes || bytes.length < 12) return null;
        const view = new DataView(
            bytes.buffer,
            bytes.byteOffset,
            bytes.byteLength
        );
        const numTables = view.getUint16(4, false);
        let headOff = -1;
        let headLen = 0;
        let hheaOff = -1;
        let hheaLen = 0;
        for (let i = 0; i < numTables; i++) {
            const rec = 12 + i * 16;
            if (rec + 16 > bytes.length) break;
            const tag = String.fromCharCode(
                bytes[rec],
                bytes[rec + 1],
                bytes[rec + 2],
                bytes[rec + 3]
            );
            const off = view.getUint32(rec + 8, false);
            const len = view.getUint32(rec + 12, false);
            if (off + len > bytes.length) continue;
            if (tag === 'head') {
                headOff = off;
                headLen = len;
            } else if (tag === 'hhea') {
                hheaOff = off;
                hheaLen = len;
            }
        }
        if (headOff < 0 || hheaOff < 0 || headLen < 20 || hheaLen < 10)
            return null;
        const upem = view.getUint16(headOff + 18, false);
        if (upem <= 0) return null;
        const ascent = view.getInt16(hheaOff + 4, false);
        const descent = view.getInt16(hheaOff + 6, false);
        const gap = view.getInt16(hheaOff + 8, false);
        const ratio = (ascent - descent + Math.max(0, gap)) / upem;
        return Number.isFinite(ratio) && ratio >= 0.8 && ratio < 3.0
            ? ratio
            : null;
    } catch {
        return null;
    }
}

function resolveFontInfo(query = 'monospace') {
    const out = runStdout(['fc-match', '-f', '%{family[0]}\n%{file}', query]);
    if (out) {
        const lines = out.split(/\r?\n/);
        const fam = (lines[0] || '').trim() || query;
        const file = (lines[1] || '').trim() || null;
        return {
            family: fam,
            file:
                file && GLib.file_test(file, GLib.FileTest.IS_REGULAR)
                    ? file
                    : null,
        };
    }
    return {family: query, file: null};
}

function measureLineHeightRatio(family) {
    const key = family || 'monospace';
    if (key === 'monospace') return 1.3;
    if (_lineHeightRatioCache.has(key)) return _lineHeightRatioCache.get(key);
    let fpath = _fontFileCache.get(key);
    if (!_fontFileCache.has(key)) {
        fpath = resolveFontInfo(key).file;
        _fontFileCache.set(key, fpath);
    }
    let ratio = ttfLineHeightRatio(fpath);
    if (ratio === null) {
        ratio = 1.3;
        try {
            const fm = PangoCairo.FontMap.get_default();
            const ctx = fm.create_context();
            const desc = new Pango.FontDescription();
            desc.set_family(key);
            desc.set_absolute_size(1000 * Pango.SCALE);
            const metrics = ctx.get_metrics(desc, null);
            const measured =
                (metrics.get_ascent() + metrics.get_descent()) /
                Pango.SCALE /
                1000;
            if (Number.isFinite(measured) && measured >= 0.8 && measured < 3.0)
                ratio = measured;
        } catch {
            ratio = 1.3;
        }
    }
    _lineHeightRatioCache.set(key, ratio);
    return ratio;
}

export function lineHeightPx(px, family) {
    const ratio = measureLineHeightRatio(family);
    return Math.max(1, Math.ceil(px * ratio - 1e-6));
}

function resolveMonospaceFamily() {
    const envFamily = envOpt('FONT_FAMILY');
    if (envFamily) return envFamily;
    const info = resolveFontInfo('monospace');
    _fontFileCache.set(info.family, info.file);
    return info.family;
}

const ANGLE_RE = /^(-?\d+(?:\.\d+)?)deg$/i;
const FALSY = ['false', '0', 'no', 'off'];
const TRANSPARENT = {r: 0, g: 0, b: 0, a: 0};

function xdgDir(envKey, ...defaultRel) {
    return (
        GLib.getenv(envKey) ||
        GLib.build_filenamev([GLib.get_home_dir(), ...defaultRel])
    );
}

const stateHomeDir = () => xdgDir('XDG_STATE_HOME', '.local', 'state');
const configHomeDir = () => xdgDir('XDG_CONFIG_HOME', '.config');

function timesAlpha(c, a) {
    return {r: c.r, g: c.g, b: c.b, a: clamp(c.a * clamp(a, 0, 1), 0, 1)};
}

/** Mirror of `resolve_state()` in omarchy_gtk/tokens.py (validated against tests/fixtures/expected). */
export function resolveFallbackState() {
    const pinnedDir = envOpt('THEME_DIR');
    const configHome = configHomeDir();
    const stateCurrent = GLib.build_filenamev([
        stateHomeDir(),
        'omarchy',
        'current',
    ]);
    const themeDir = pinnedDir || GLib.build_filenamev([stateCurrent, 'theme']);
    const colorsText = readTextFile(
        GLib.build_filenamev([themeDir, 'colors.toml'])
    );
    if (!colorsText) return null;

    const colors = parseTomlFlat(colorsText);
    const shell = {
        ...parseTomlFlat(
            readTextFile(GLib.build_filenamev([themeDir, 'shell.toml']))
        ),
        ...(pinnedDir
            ? {}
            : parseTomlFlat(
                  readTextFile(
                      GLib.build_filenamev([
                          configHome,
                          'omarchy',
                          'shell.toml',
                      ])
                  )
              )),
    };

    // Palette: Omarchy keys first, then the legacy colorN terminal keys, then built-in defaults.
    const pickColor = (keys, fallback) => {
        for (const k of keys) {
            const parsed = parseColor(colors[k]);
            if (parsed) return parsed;
        }
        return {...fallback};
    };
    const mode =
        (colors.mode || '').toLowerCase() === 'light' ? 'light' : 'dark';
    const isDark = mode === 'dark';
    const fg = pickColor(['foreground', 'color7'], DEFAULTS.foreground);
    const bg = pickColor(['background', 'color0'], DEFAULTS.background);
    const accent = pickColor(['accent', 'color4'], fg);
    const urgent = pickColor(['red', 'color1'], DEFAULTS.urgent);
    const muted = pickColor(['muted', 'color8'], fg);
    const success = pickColor(['green', 'color2'], DEFAULTS.success);
    const warning = pickColor(['yellow', 'color3'], DEFAULTS.warning);
    const textDim =
        parseColor(colors.dark_foreground || colors.dark_fg) ||
        (isDark ? darkerColor(fg, 1.5) : mixColor(fg, bg, 1 / 3));
    const textFaint =
        parseColor(colors.muted || colors.color8) ||
        (isDark ? darkerColor(fg, 2.0) : mixColor(fg, bg, 0.5));

    // Hyprland-driven shape and motion; a pinned fixture theme stays deterministic.
    const envRounding = envOpt('ROUNDING');
    let radius = 0;
    if (envRounding !== null) radius = Number(envRounding) || 0;
    else if (!pinnedDir) radius = readHyprOption('decoration:rounding', 0);
    radius = Math.max(0, Math.round(radius));
    const envReduce = envOpt('REDUCE_MOTION');
    const reduceMotion =
        envReduce !== null
            ? envReduce === '1'
            : !pinnedDir && readHyprOption('animations:enabled', 1) === 0;

    // Type and spacing scale.
    const baseSize = Math.max(
        1,
        Math.round(Number(shell['font.base-size'] ?? 12)) || 12
    );
    const scaleRaw = Number(shell['spacing.scale'] ?? 1);
    const scaleNum = Number.isFinite(scaleRaw) ? Math.max(0, scaleRaw) : 1;
    const scaleWithFont = !FALSY.includes(
        String(shell['spacing.scale-with-font'] || 'true').toLowerCase()
    );
    const spacingScale = scaleNum * (scaleWithFont ? baseSize / 12 : 1);
    const spaceScaled = px =>
        px <= 0 ? 0 : Math.max(1, Math.round(px * spacingScale));
    const explicitPx = raw => {
        if (raw === undefined || raw === '') return null;
        const n = Number(raw);
        return Number.isFinite(n) ? Math.round(n) : null;
    };
    const spTok = (key, basePx) => {
        const px = explicitPx(shell[`spacing.${key}`]);
        return px !== null ? Math.max(0, px) : spaceScaled(basePx);
    };
    const fpTok = (key, mult) => {
        const px = explicitPx(shell[`font.${key}`]);
        return Math.max(1, px !== null ? px : Math.round(baseSize * mult));
    };

    const themeName =
        (pinnedDir
            ? GLib.path_get_basename(pinnedDir)
            : readTextFile(
                  GLib.build_filenamev([stateCurrent, 'theme.name'])
              )?.trim()) || 'custom';

    // shell.toml lookups: `section.key` values may reference other keys, roles or literal colors.
    const rolesMap = {
        foreground: fg,
        text: fg,
        accent,
        urgent,
        muted,
        background: bg,
        transparent: TRANSPARENT,
    };
    const shellGet = (section, key) => {
        let val = shell[`${section}.${key}`];
        if (val === undefined && section === 'controls')
            val = shell[`style.${key}`];
        return (val || '').trim();
    };
    const resolveRef = raw => {
        let cur = raw.trim();
        const seen = new Set();
        while (
            cur &&
            cur.includes('.') &&
            !cur.includes(' ') &&
            !cur.startsWith('#')
        ) {
            const key = cur.toLowerCase();
            if (seen.has(key) || !(key in shell)) break;
            seen.add(key);
            cur = String(shell[key]).trim();
        }
        return cur;
    };
    const roleOrColor = raw => rolesMap[raw.toLowerCase()] || parseColor(raw);
    // First non-angle word of a gradient value (`accent 45deg` -> `accent`).
    const firstColorToken = raw => {
        const s = raw.trim();
        if (!s || parseColor(s)) return s;
        return s.split(/\s+/).find(word => !ANGLE_RE.test(word)) ?? s;
    };
    const shellColor = (section, key) =>
        firstColorToken(resolveRef(firstColorToken(shellGet(section, key))));
    const alphaOf = (section, key, fb) => {
        const raw = shellGet(section, key);
        if (!raw) return fb;
        const n = Number(raw);
        return Number.isFinite(n) ? clamp(n, 0, 1) : fb;
    };
    const composed = (section, key, alphaKey, fbCol, fbAlpha) =>
        timesAlpha(
            roleOrColor(shellColor(section, key)) || fbCol,
            alphaOf(section, alphaKey, fbAlpha)
        );
    const flatColor = (section, key, fbCol) =>
        roleOrColor(shellColor(section, key)) || fbCol;
    const stateColor = (key, fb) =>
        roleOrColor(resolveRef(shellGet('controls', key))) || fb;
    const gradientTokens = (text, opacity, fbCol) => {
        let angle = 0;
        const cols = [];
        for (const tok of text.trim().split(/\s+/).filter(Boolean)) {
            const mAng = tok.match(ANGLE_RE);
            if (mAng) {
                angle = Number(mAng[1]);
                continue;
            }
            const col = roleOrColor(tok);
            cols.push(col ? timesAlpha(col, opacity) : fbCol);
        }
        return [angle, cols];
    };
    const widthsFor = (section, prefix, fbWidths) => {
        const w = parseWidthList(shellGet(section, prefix), fbWidths);
        ['top', 'right', 'bottom', 'left'].forEach((side, idx) => {
            const px = explicitPx(shellGet(section, `${prefix}-${side}`));
            if (px !== null) w[idx] = Math.max(0, px);
        });
        return w;
    };
    // Border color, per-side widths and optional gradient (inline, or legacy `*-border-gradient`).
    const borderSpec = (section, prefix, fbCol, opacity, fbW) => {
        const widths = widthsFor(section, `${prefix}border-width`, [
            fbW,
            fbW,
            fbW,
            fbW,
        ]);
        let [angle, cols] = gradientTokens(
            resolveRef(shellGet(section, `${prefix}border`)),
            opacity,
            fbCol
        );
        if (cols.length === 0) cols = [timesAlpha(fbCol, opacity)];
        let gradCols = cols;
        if (cols.length < 2) {
            [angle, gradCols] = gradientTokens(
                shellGet(section, `${prefix}border-gradient`),
                opacity,
                cols[0]
            );
        }
        const gradient =
            gradCols.length > 1 ? {angle, colors: gradCols.map(hexRgba)} : null;
        return {color: hexRgba(cols[0]), widths, gradient};
    };

    // Control states: pressed > focus > hover-cursor > selected > normal (focus mirrors hover by default).
    const normalBase = stateColor('normal-color', fg);
    const hoverBase = stateColor('hover-cursor-color', fg);
    const focusRaw = shellGet('controls', 'focus-color').toLowerCase();
    const focusBase = ['', 'hover', 'hover-cursor', 'inherit'].includes(
        focusRaw
    )
        ? hoverBase
        : stateColor('focus-color', hoverBase);
    const selectedBase = stateColor('selected-color', fg);
    const pressedBase = stateColor('pressed-color', hoverBase);
    const selectionBase = stateColor('selection-color', fg);

    const normalW = widthsFor(
        'controls',
        'normal-border-width',
        [1, 1, 1, 1]
    )[0];
    const hoverW = widthsFor('controls', 'hover-cursor-border-width', [
        normalW,
        normalW,
        normalW,
        normalW,
    ])[0];
    const hoverFillA = alphaOf('controls', 'hover-cursor-fill-alpha', 0.08);
    const hoverBorderA = alphaOf('controls', 'hover-cursor-border-alpha', 0.25);
    const control = (base, fillKey, fillFb) =>
        hexRgba(timesAlpha(base, alphaOf('controls', fillKey, fillFb)));

    const normalBorder = borderSpec(
        'controls',
        'normal-',
        normalBase,
        alphaOf('controls', 'normal-border-alpha', 0.4),
        1
    );
    const hoverBorder = borderSpec(
        'controls',
        'hover-cursor-',
        hoverBase,
        hoverBorderA,
        normalW
    );
    const focusBorder = borderSpec(
        'controls',
        'focus-',
        focusBase,
        alphaOf('controls', 'focus-border-alpha', hoverBorderA),
        hoverW
    );
    const selectedBorder = borderSpec(
        'controls',
        'selected-',
        selectedBase,
        alphaOf('controls', 'selected-border-alpha', 1.0),
        0
    );

    // Floating surfaces.
    const surfDefaultW = Math.max(2, ...normalBorder.widths);
    const menuScrim = composed('menu', 'scrim', 'scrim-alpha', bg, 0.5);
    const surface = (section, borderFb, borderW) => ({
        background: hexRgba(
            composed(section, 'background', 'background-alpha', bg, 1.0)
        ),
        text: hexRgba(flatColor(section, 'text', fg)),
        border: borderSpec(
            section,
            '',
            borderFb,
            alphaOf(section, 'border-alpha', 1.0),
            borderW
        ),
    });
    const lang = pinnedDir
        ? 'en'
        : languageCode(
              readTextFile(
                  GLib.build_filenamev([configHome, 'omarchy', 'language'])
              )
          );

    return {
        theme: themeName,
        language: lang,
        strings: resolveStrings(lang),
        tokens: {
            mode,
            radius,
            reduceMotion,
            palette: {
                foreground: hexRgba(fg),
                background: hexRgba(bg),
                accent: hexRgba(accent),
                urgent: hexRgba(urgent),
                muted: hexRgba(muted),
                success: hexRgba(success),
                warning: hexRgba(warning),
            },
            roles: {
                textDim: hexRgba(textDim),
                textFaint: hexRgba(textFaint),
                track: hexRgba(timesAlpha(fg, 0.12)),
                scrim: hexRgba(menuScrim),
            },
            font: {
                resolvedFamily: resolveMonospaceFamily(),
                baseSize,
                caption: fpTok('caption', 0.833),
                bodySmall: fpTok('body-small', 0.917),
                body: fpTok('body', 1.0),
                subtitle: fpTok('subtitle', 1.083),
                title: fpTok('title', 1.167),
                heading: fpTok('heading', 1.333),
                display: fpTok('display', 2.0),
            },
            spacing: {
                scale: Number(spacingScale.toFixed(4)),
                hairline: Math.max(1, spaceScaled(1)),
                xxs: spTok('xxs', 2),
                xs: spTok('xs', 3),
                sm: spTok('sm', 4),
                md: spTok('md', 6),
                lg: spTok('lg', 8),
                controlGap: spTok('control-gap', 8),
                controlPaddingX: spTok('control-padding-x', 10),
                controlPaddingY: spTok('control-padding-y', 6),
                inputPaddingY: spTok('input-padding-y', 7),
                controlHeight: spTok('control-height', 28),
                popupRowHeight: spTok('popup-row-height', 28),
                rowGap: spTok('row-gap', 8),
                rowPaddingX: spTok('row-padding-x', 12),
                labelGap: spTok('label-gap', 4),
                panelGap: spTok('panel-gap', 14),
                panelPadding: spTok('panel-padding', 18),
                popupPadding: spTok('popup-padding', 14),
                meterThickness: spTok('meter-thickness', 6),
                scrollbarThickness: spTok('scrollbar-thickness', 6),
            },
            controls: {
                normal: {
                    fill: control(normalBase, 'normal-fill-alpha', 0.04),
                    border: normalBorder,
                    text: hexRgba(fg),
                },
                hover: {
                    fill: control(hoverBase, 'hover-cursor-fill-alpha', 0.08),
                    border: hoverBorder,
                    text: hexRgba(fg),
                },
                focus: {
                    fill: control(focusBase, 'focus-fill-alpha', hoverFillA),
                    border: focusBorder,
                    text: hexRgba(fg),
                },
                selected: {
                    fill: control(selectedBase, 'selected-fill-alpha', 0.18),
                    border: selectedBorder,
                    text: hexRgba(selectedBase),
                },
                pressed: {
                    fill: control(pressedBase, 'pressed-fill-alpha', 0.22),
                },
                selection: {
                    fill: control(selectionBase, 'selection-fill-alpha', 0.35),
                },
            },
            surfaces: {
                popups: surface('popups', accent, surfDefaultW),
                tooltip: surface('tooltip', fg, 1),
                menu: {
                    ...surface('menu', fg, surfDefaultW),
                    scrim: hexRgba(menuScrim),
                    selectedBackground: hexRgba(
                        composed(
                            'menu',
                            'selected-background',
                            'selected-background-alpha',
                            fg,
                            0.08
                        )
                    ),
                    selectedText: hexRgba(
                        flatColor('menu', 'selected-text', accent)
                    ),
                },
            },
            // Nominal durations, as omarchy-ui's canonical JSON has them; reduceMotion zeroes them where used.
            motion: {
                fast: 120,
                press: 160,
                theme: 280,
                easeOut: [0.23, 1.0, 0.32, 1.0],
                ease: [0.25, 0.1, 0.25, 1.0],
            },
        },
    };
}

// ---------------------------------------------------------------------------
// CSS templates (css/, shared with omarchy_gtk/css.py)
// ---------------------------------------------------------------------------

const CSS_DIR = GLib.build_filenamev([
    GLib.path_get_dirname(
        GLib.path_get_dirname(import.meta.url.replace('file://', ''))
    ),
    'css',
]);
const _templateCache = new Map();

/** A template file, or every `*.css` of a directory joined in name order (cached). */
function readTemplate(relPath) {
    if (_templateCache.has(relPath)) return _templateCache.get(relPath);
    const path = GLib.build_filenamev([CSS_DIR, relPath]);
    let text;
    if (GLib.file_test(path, GLib.FileTest.IS_DIR)) {
        const iter = Gio.File.new_for_path(path).enumerate_children(
            'standard::name',
            Gio.FileQueryInfoFlags.NONE,
            null
        );
        const names = [];
        let info;
        while ((info = iter.next_file(null)) !== null) {
            if (info.get_name().endsWith('.css')) names.push(info.get_name());
        }
        iter.close(null);
        text = names
            .sort()
            .map(name => readTextFile(GLib.build_filenamev([path, name])))
            .join('\n');
    } else {
        text = readTextFile(path);
    }
    _templateCache.set(relPath, text);
    return text;
}

function renderTemplate(relPath, ctx) {
    return readTemplate(relPath).replace(/\{\{(\w+)\}\}/g, (_, k) => {
        if (!(k in ctx)) {
            throw new Error(`Missing CSS template placeholder: {{${k}}}`);
        }
        return String(ctx[k]);
    });
}

/** libadwaita named colors mapped onto the --om-* tokens. */
function adwaitaVars(chromeBg, bgZero) {
    return renderTemplate('gtk4-adwaita-vars.css', {
        chrome_bg: chromeBg,
        bg_zero: bgZero,
    })
        .split('\n')
        .filter(line => line && !line.startsWith('/*'));
}

// ---------------------------------------------------------------------------
// Borders
// ---------------------------------------------------------------------------

const NO_BORDER = {color: '#00000000', widths: [0, 0, 0, 0], gradient: null};

function borderIsNone(b) {
    return Math.max(...(b.widths || [0, 0, 0, 0])) <= 0;
}

function borderMax(b) {
    return Math.max(...(b.widths || [0, 0, 0, 0]));
}

function borderWithWidth(b, w) {
    return {...b, widths: [w, w, w, w]};
}

function borderReserve(specs) {
    return [0, 1, 2, 3].map(i =>
        Math.max(...specs.map(s => Number((s.widths || [0, 0, 0, 0])[i]) || 0))
    );
}

function borderDecl(b, varName, reserve, allowGradient = true) {
    const bw = (b.widths || [0, 0, 0, 0]).map(x => Number(x) || 0);
    const w = [0, 1, 2, 3].map(i =>
        reserve ? Math.max(reserve[i], bw[i]) : bw[i]
    );
    let out = `border-style: solid; border-width: ${w[0]}px ${w[1]}px ${w[2]}px ${w[3]}px; `;
    if (borderIsNone(b)) {
        return out + 'border-color: transparent; border-image: none;';
    }
    const grad = b.gradient;
    if (
        allowGradient &&
        grad &&
        Array.isArray(grad.colors) &&
        grad.colors.length > 1
    ) {
        const stops = grad.colors
            .map((_, i) => `var(--${varName}-${i})`)
            .join(', ');
        out += `border-color: var(--${varName}); border-image: linear-gradient(${grad.angle + 90}deg, ${stops}) 1; `;
        if (reserve) {
            out += `border-width: ${bw[0]}px ${bw[1]}px ${bw[2]}px ${bw[3]}px;`;
        }
        return out;
    }
    if (reserve && [0, 1, 2, 3].some(i => bw[i] < w[i])) {
        const cols = [0, 1, 2, 3].map(i =>
            bw[i] > 0 ? `var(--${varName})` : 'transparent'
        );
        return (
            out +
            `border-color: ${cols[0]} ${cols[1]} ${cols[2]} ${cols[3]}; border-image: none;`
        );
    }
    return out + `border-color: var(--${varName}); border-image: none;`;
}

function borderVars(name, b, allowGradient = true) {
    const lines = [`  --${name}: ${rgbaCss(parseColor(b.color))};`];
    if (
        allowGradient &&
        b.gradient &&
        Array.isArray(b.gradient.colors) &&
        b.gradient.colors.length > 1
    ) {
        b.gradient.colors.forEach((stop, i) => {
            lines.push(`  --${name}-${i}: ${rgbaCss(parseColor(stop))};`);
        });
    }
    return lines;
}

export function buildColorsCss(state) {
    const tk = state.tokens;
    const pal = tk.palette;
    const roles = tk.roles;
    const ctrl = tk.controls;
    const surf = tk.surfaces;
    const isDark = tk.mode !== 'light';

    const fg = parseColor(pal.foreground);
    const bg = parseColor(pal.background);
    const accent = parseColor(pal.accent);
    const urgent = parseColor(pal.urgent);
    const success = parseColor(pal.success);
    const warning = parseColor(pal.warning);
    const bgZero = rgbaCss(bg, 0);
    const chromeBg = bg.a < 0.999 ? 'transparent' : 'var(--om-bg)';
    const R = Math.max(0, Math.round(tk.radius || 0));
    const allowGrad = R === 0;
    const knobOff = isDark ? darkerColor(fg, 1.25) : mixColor(fg, bg, 0.3);
    const chevron = isDark ? darkerColor(fg, 1.2) : mixColor(fg, bg, 0.25);

    const lines = [
        `  --om-fg: ${rgbaCss(fg)};`,
        `  --om-bg: ${rgbaCss(bg)};`,
        `  --om-accent: ${rgbaCss(accent)};`,
        `  --om-accent-hover: ${rgbaCss(mixColor(accent, fg, 0.15))};`,
        `  --om-accent-fg: ${rgbaCss(contrastFg(accent, bg, fg))};`,
        `  --om-urgent: ${rgbaCss(urgent)};`,
        `  --om-urgent-fg: ${rgbaCss(contrastFg(urgent, bg, fg))};`,
        `  --om-success: ${rgbaCss(success)};`,
        `  --om-success-fg: ${rgbaCss(contrastFg(success, bg, fg))};`,
        `  --om-warning: ${rgbaCss(warning)};`,
        `  --om-warning-fg: ${rgbaCss(contrastFg(warning, bg, fg))};`,
        `  --om-dim: ${rgbaCss(parseColor(roles.textDim))};`,
        `  --om-tab-text: ${rgbaCss(legibleText(parseColor(roles.textDim), bg, fg))};`,
        `  --om-faint: ${rgbaCss(parseColor(roles.textFaint))};`,
        `  --om-track: ${rgbaCss(parseColor(roles.track))};`,
        `  --om-scrim: ${rgbaCss(parseColor(roles.scrim))};`,
        `  --om-normal-fill: ${rgbaCss(parseColor(ctrl.normal.fill))};`,
        ...borderVars('om-normal-border', ctrl.normal.border, allowGrad),
        `  --om-hover-fill: ${rgbaCss(parseColor(ctrl.hover.fill))};`,
        ...borderVars('om-hover-border', ctrl.hover.border, allowGrad),
        `  --om-hover-text: ${rgbaCss(parseColor(ctrl.hover.text))};`,
        `  --om-focus-fill: ${rgbaCss(parseColor(ctrl.focus.fill))};`,
        ...borderVars('om-focus-border', ctrl.focus.border, allowGrad),
        `  --om-selected-fill: ${rgbaCss(parseColor(ctrl.selected.fill))};`,
        ...(borderIsNone(ctrl.selected.border)
            ? []
            : borderVars(
                  'om-selected-border',
                  ctrl.selected.border,
                  allowGrad
              )),
        `  --om-selected-text: ${rgbaCss(parseColor(ctrl.selected.text))};`,
        `  --om-pressed: ${rgbaCss(parseColor(ctrl.pressed.fill))};`,
        `  --om-selection: ${rgbaCss(parseColor(ctrl.selection.fill))};`,
        `  --om-popup-bg: ${rgbaCss(parseColor(surf.popups.background))};`,
        `  --om-popup-fg: ${rgbaCss(parseColor(surf.popups.text))};`,
        `  --om-menu-bg: ${rgbaCss(parseColor(surf.menu.background))};`,
        `  --om-menu-fg: ${rgbaCss(parseColor(surf.menu.text))};`,
        `  --om-tooltip-bg: ${rgbaCss(parseColor(surf.tooltip.background))};`,
        `  --om-tooltip-fg: ${rgbaCss(parseColor(surf.tooltip.text))};`,
        `  --om-knob-off: ${rgbaCss(knobOff)};`,
        `  --om-chevron: ${rgbaCss(chevron)};`,
        `  --om-urgent-fill: ${rgbaCss(withAlpha(urgent, 0.22))};`,
        `  --om-urgent-border: ${rgbaCss(withAlpha(urgent, 0.56))};`,
        `  --om-accent-fill: ${rgbaCss(withAlpha(accent, 0.18))};`,
        ...adwaitaVars(chromeBg, bgZero),
    ];
    return `:root {\n${lines.join('\n')}\n}\n`;
}

export function buildStructureCss(state) {
    const tk = state.tokens;
    const ctrl = tk.controls;
    const f = tk.font;
    const s = tk.spacing;
    const R = Math.max(0, Math.round(tk.radius || 0));
    const r = Math.min(4, R);
    const fam = (f.resolvedFamily || 'monospace').replace(/"/g, '\\"');

    const reserve = borderReserve(
        ['normal', 'hover', 'focus', 'selected'].map(k => ctrl[k].border)
    );
    const allowGrad = R === 0;
    const bNormal = borderDecl(
        ctrl.normal.border,
        'om-normal-border',
        reserve,
        allowGrad
    );
    const bHover = borderDecl(
        ctrl.hover.border,
        'om-hover-border',
        reserve,
        allowGrad
    );
    const bFocus = borderDecl(
        ctrl.focus.border,
        'om-focus-border',
        reserve,
        allowGrad
    );
    const bNone = borderDecl(NO_BORDER, 'om-normal-border', reserve, false);
    const selBorderNone = borderIsNone(ctrl.selected.border);

    const nb = Math.round(ctrl.normal.border.widths[0] || 0);
    const chromeBg =
        parseColor(tk.palette.background).a < 0.999
            ? 'transparent'
            : 'var(--om-bg)';
    const bPopupThin = borderDecl(
        borderWithWidth(ctrl.normal.border, 1),
        'om-normal-border',
        null,
        false
    );
    const tipBorder = borderWithWidth(
        ctrl.normal.border,
        Math.max(1, Math.round(borderMax(ctrl.normal.border)))
    );
    const bTip = borderDecl(tipBorder, 'om-normal-border', null, false);
    const bDialog = borderDecl(
        ctrl.normal.border,
        'om-normal-border',
        null,
        allowGrad
    );

    const space = px =>
        px <= 0 ? 0 : Math.max(1, Math.round(px * Number(s.scale || 1)));
    const trackH = Math.max(22, Math.round(s.controlHeight * 0.55));
    const trackW = Math.round(trackH * 1.9);
    const knob = Math.max(6, Math.round(trackH * 0.72));
    const knobInset = Math.max(1, Math.round((trackH - knob) / 2));
    const swR = R > 0 ? Math.floor(trackH / 2) : 0;
    const knobR = R > 0 ? Math.floor(knob / 2) : 0;
    const sliderTrack = Math.max(4, Math.round(s.controlHeight * 0.11));
    const sliderKnob = Math.max(14, Math.round(s.controlHeight * 0.38));
    const scalePadY = Math.floor(
        (Math.max(space(22), sliderKnob + s.md) - sliderTrack) / 2
    );
    const ring = Math.max(1, space(2));
    const markW = ring;
    const markH = sliderTrack + space(4);
    const space24 = Math.max(s.scrollbarThickness, space(24));
    const box = space(16);
    const entryH = lineHeightPx(f.body, f.resolvedFamily) + 2 * s.inputPaddingY;
    const btnMinH = Math.max(
        0,
        s.controlHeight - 2 * Math.round(reserve[0]) - 2 * s.controlPaddingY
    );
    const btnMinW = Math.max(
        0,
        s.controlHeight - 2 * Math.round(reserve[3]) - 2 * s.controlPaddingX
    );
    const swRingOffset = Math.max(1, space(6) - nb);
    const meterR = Math.min(r, Math.floor(s.meterThickness / 2));
    const tabCloseSize = Math.max(12, space(14));
    const selBorderCss = selBorderNone
        ? 'transparent'
        : 'var(--om-selected-border)';
    const chkBorderCss = selBorderNone
        ? 'var(--om-normal-border)'
        : 'var(--om-selected-border)';

    const fontStack = fam === 'monospace' ? 'monospace' : `"${fam}", monospace`;
    const ctx = {
        R,
        r,
        font_stack: fontStack,
        chrome_bg: chromeBg,
        f_body: f.body,
        f_bodySmall: f.bodySmall,
        f_caption: f.caption,
        f_subtitle: f.subtitle,
        f_title: f.title,
        f_heading: f.heading,
        f_display: f.display,
        s_xxs: s.xxs,
        s_xs: s.xs,
        s_sm: s.sm,
        s_md: s.md,
        s_rowGap: s.rowGap,
        // State changes recolor over motion.fast on easeOut (omarchy-ui's restyle.css); none under reduced motion.
        motion_fast: tk.reduceMotion ? 0 : Number(tk.motion.fast),
        ease_out: `cubic-bezier(${tk.motion.easeOut.join(', ')})`,
        s_rowPaddingX: s.rowPaddingX,
        s_controlGap: s.controlGap,
        s_controlPaddingX: s.controlPaddingX,
        s_controlPaddingY: s.controlPaddingY,
        s_popupRowHeight: s.popupRowHeight,
        s_meterThickness: s.meterThickness,
        s_scrollbarThickness: s.scrollbarThickness,
        header_min_h: Math.max(48, s.controlHeight + 2 * s.sm),
        win_ctrl_size: Math.max(
            0,
            s.controlHeight - 2 * Math.round(reserve[0])
        ),
        spin_btn_size: Math.max(0, s.controlHeight - 2 * nb - 2),
        btn_min_h: btnMinH,
        btn_min_w: btnMinW,
        entry_h: entryH,
        nb,
        b_normal: bNormal,
        b_hover: bHover,
        b_focus: bFocus,
        b_none: bNone,
        b_popup_thin: bPopupThin,
        b_tip: bTip,
        b_dialog: bDialog,
        sw_track_w: Math.max(0, trackW - 2 * nb),
        sw_track_h: Math.max(0, trackH - 2 * nb),
        sw_r: swR,
        knob,
        sw_knob_margin: Math.max(0, knobInset - nb),
        knob_r: knobR,
        sel_border_css: selBorderCss,
        sw_ring_offset: swRingOffset,
        chk_size: Math.max(0, box - 2 * nb),
        chk_icon_size: Math.round(box * 0.85),
        chk_border_css: chkBorderCss,
        scale_pad_y: scalePadY,
        slider_knob_half: Math.floor(sliderKnob / 2),
        slider_track: sliderTrack,
        slider_track_half: Math.floor(sliderTrack / 2),
        slider_knob_inner: sliderKnob - 2 * ring,
        slider_knob_margin: Math.floor((sliderKnob - sliderTrack) / 2),
        ring,
        mark_w: markW,
        mark_h: markH,
        meter_r: meterR,
        space_24: space24,
        sb_thin: Math.max(2, Math.floor(s.scrollbarThickness / 2)),
        tab_close_size: tabCloseSize,
    };
    return renderTemplate('gtk4', ctx);
}

function lerpBorder(a, b, f) {
    const grad =
        a?.gradient &&
        b?.gradient &&
        a.gradient.colors?.length === b.gradient.colors?.length
            ? {
                  ...b.gradient,
                  colors: b.gradient.colors.map((c, i) =>
                      lerpRgbaHex(a.gradient.colors[i], c, f)
                  ),
              }
            : b.gradient;
    return {
        ...b,
        color: lerpRgbaHex(a.color, b.color, f),
        gradient: grad,
    };
}

function lerpColorMap(a, b, f) {
    const out = {};
    for (const k of Object.keys(b)) {
        out[k] = lerpRgbaHex(a[k], b[k], f);
    }
    return out;
}

function lerpControlState(a, b, f) {
    return {
        ...b,
        fill: lerpRgbaHex(a.fill, b.fill, f),
        ...(b.border ? {border: lerpBorder(a.border, b.border, f)} : {}),
        ...(b.text ? {text: lerpRgbaHex(a.text, b.text, f)} : {}),
    };
}

function lerpSurface(a, b, f) {
    const out = {...b, border: lerpBorder(a.border, b.border, f)};
    for (const k of [
        'background',
        'text',
        'scrim',
        'selectedBackground',
        'selectedText',
    ]) {
        if (k in b) out[k] = lerpRgbaHex(a[k], b[k], f);
    }
    return out;
}

function lerpTokensState(fromState, toState, f) {
    if (f >= 1 || !fromState) return toState;
    const a = fromState.tokens;
    const b = toState.tokens;
    const controls = {};
    for (const k of Object.keys(b.controls)) {
        controls[k] = lerpControlState(a.controls[k], b.controls[k], f);
    }
    const surfaces = {};
    for (const k of ['popups', 'tooltip', 'menu']) {
        surfaces[k] = lerpSurface(a.surfaces[k], b.surfaces[k], f);
    }
    return {
        ...toState,
        tokens: {
            ...b,
            palette: lerpColorMap(a.palette, b.palette, f),
            roles: lerpColorMap(a.roles, b.roles, f),
            controls,
            surfaces: {...b.surfaces, ...surfaces},
        },
    };
}

const DEFAULT_SPACING = {
    xxs: 2,
    xs: 3,
    sm: 4,
    md: 6,
    lg: 8,
    labelGap: 4,
    controlGap: 8,
    rowGap: 8,
    rowPaddingX: 12,
    panelGap: 14,
    panelPadding: 18,
    popupPadding: 14,
};

function snapshotFromState(state, source, revision) {
    const tk = state.tokens;
    const sp = tk.spacing || {};
    return {
        source,
        revision,
        themeName: state.theme || 'custom',
        language: state.language || 'en',
        mode: tk.mode === 'light' ? 'light' : 'dark',
        radius: Math.max(0, Math.round(tk.radius || 0)),
        reduceMotion: Boolean(tk.reduceMotion),
        fontFamily: tk.font?.resolvedFamily || 'monospace',
        foregroundHex: rgbaHex(parseColor(tk.palette.foreground)),
        accentHex: rgbaHex(parseColor(tk.palette.accent)),
        urgentHex: rgbaHex(parseColor(tk.palette.urgent)),
        successHex: rgbaHex(parseColor(tk.palette.success)),
        spacing: Object.fromEntries(
            Object.entries(DEFAULT_SPACING).map(([k, v]) => [k, sp[k] ?? v])
        ),
        strings: {...DEFAULT_STRINGS, ...(state.strings || {})},
    };
}

/**
 * Recolor an SVG that uses `fill="currentColor"` to a concrete hex color.
 */
export function recolorSvgTexture(svgPath, hexColor) {
    const raw = readTextFile(svgPath);
    if (!raw) return null;
    const tinted = raw.replace(/currentColor/g, hexColor);
    const bytes = new GLib.Bytes(new TextEncoder().encode(tinted));
    try {
        return Gdk.Texture.new_from_bytes(bytes);
    } catch {
        return Gtk.Image.new_from_file(svgPath).get_paintable();
    }
}

class ThemeController {
    constructor() {
        this._listeners = new Set();
        this._monitors = [];
        this._themeDirMonitor = null;
        this._coalesceId = 0;
        this._fadeId = 0;
        this._fadeStartUs = 0;
        this._revision = 0;
        this._current = null;
        this._targetState = null;
        this._paintState = null;
        this._fromState = null;
        this._lastStateJson = null;
        this._lastStructureCss = null;
        this._dumpedColors = false;
        this._baseProvider = null;
        this._colorsProvider = null;
        this._structureProvider = null;
        this._hyprCancel = null;
        this._hyprConn = null;
        this._hyprStream = null;
        this._hyprRetryId = 0;
        this._pendingRearm = false;
        this._disposed = false;
    }

    init(fallbackCssPath) {
        this._disposed = false;
        const display = Gdk.Display.get_default();

        // Arm watchers before initial load so no change falls in between startup and watching.
        this._watchFallback();
        this._reloadFallback(false);

        // Last-resort static baseline CSS if no live or pinned theme resolved.
        if (!this._targetState) {
            const baseProvider = new Gtk.CssProvider();
            try {
                baseProvider.load_from_path(fallbackCssPath);
                if (display) {
                    Gtk.StyleContext.add_provider_for_display(
                        display,
                        baseProvider,
                        Gtk.STYLE_PROVIDER_PRIORITY_USER + 1
                    );
                    this._baseProvider = baseProvider;
                }
            } catch (e) {
                logError(
                    e,
                    `Failed to load stylesheet from: ${fallbackCssPath}`
                );
            }
        }
        return this.state;
    }

    _ensureProviders() {
        const display = Gdk.Display.get_default();
        if (this._baseProvider && display) {
            Gtk.StyleContext.remove_provider_for_display(
                display,
                this._baseProvider
            );
            this._baseProvider = null;
        }
        if (this._structureProvider && this._colorsProvider) return;
        this._structureProvider = new Gtk.CssProvider();
        this._colorsProvider = new Gtk.CssProvider();
        if (GLib.getenv('OMARCHY_GTK_DEBUG_CSS')) {
            const onParseError = (_provider, section, error) => {
                printerr(
                    `omarchy-gtk css: ${section.to_string()}: ${error.message}\n`
                );
            };
            this._structureProvider.connect('parsing-error', onParseError);
            this._colorsProvider.connect('parsing-error', onParseError);
        }
        if (display) {
            // Above ~/.config/gtk-4.0/gtk.css (USER) so the showcase previews fixtures, rounding and fades live.
            Gtk.StyleContext.add_provider_for_display(
                display,
                this._structureProvider,
                Gtk.STYLE_PROVIDER_PRIORITY_USER + 1
            );
            Gtk.StyleContext.add_provider_for_display(
                display,
                this._colorsProvider,
                Gtk.STYLE_PROVIDER_PRIORITY_USER + 1
            );
        }
    }

    get fading() {
        return this._fadeId !== 0;
    }

    get state() {
        return (
            this._current || {
                source: 'bundled-css',
                revision: 0,
                themeName: 'tokyo-night',
                language: 'en',
                mode: 'dark',
                radius: 0,
                reduceMotion: false,
                fontFamily: 'monospace',
                foregroundHex: '#a9b1d6',
                accentHex: '#7aa2f7',
                urgentHex: '#f7768e',
                successHex: '#9ece6a',
                spacing: {...DEFAULT_SPACING},
                strings: {...DEFAULT_STRINGS},
            }
        );
    }

    subscribe(callback) {
        this._listeners.add(callback);
        return () => this._listeners.delete(callback);
    }

    _closeHyprSocket() {
        if (this._hyprCancel) {
            this._hyprCancel.cancel();
            this._hyprCancel = null;
        }
        if (this._hyprConn) {
            try {
                this._hyprConn.close(null);
            } catch {
                // Ignore close errors during shutdown.
            }
            this._hyprConn = null;
        }
        this._hyprStream = null;
    }

    dispose() {
        this._disposed = true;
        this._stopFade();
        if (this._coalesceId) {
            GLib.source_remove(this._coalesceId);
            this._coalesceId = 0;
        }
        if (this._hyprRetryId) {
            GLib.source_remove(this._hyprRetryId);
            this._hyprRetryId = 0;
        }
        this._closeHyprSocket();
        for (const m of this._monitors) m.cancel();
        this._monitors = [];
        if (this._themeDirMonitor) {
            this._themeDirMonitor.cancel();
            this._themeDirMonitor = null;
        }
        const display = Gdk.Display.get_default();
        if (display) {
            for (const key of [
                '_baseProvider',
                '_structureProvider',
                '_colorsProvider',
            ]) {
                if (this[key]) {
                    Gtk.StyleContext.remove_provider_for_display(
                        display,
                        this[key]
                    );
                    this[key] = null;
                }
            }
        }
        this._lastStructureCss = null;
    }

    _emit() {
        const snapshot = this.state;
        for (const cb of this._listeners) {
            try {
                cb(snapshot);
            } catch (e) {
                logError(e, 'Theme subscriber error');
            }
        }
    }

    _stopFade() {
        if (this._fadeId) {
            GLib.source_remove(this._fadeId);
            this._fadeId = 0;
        }
    }

    _applyState(state, source, animate) {
        const serialized = JSON.stringify({
            theme: state.theme || '',
            language: state.language || '',
            tokens: state.tokens,
        });
        if (this._lastStateJson === serialized) {
            return;
        }
        const hadInitial = this._targetState !== null;
        if (hadInitial) this._revision += 1;

        const onScreen = this._paintState;
        this._targetState = state;
        this._lastStateJson = serialized;

        const tk = state.tokens;
        const isDark = tk.mode !== 'light';
        Adw.StyleManager.get_default().set_color_scheme(
            isDark ? Adw.ColorScheme.FORCE_DARK : Adw.ColorScheme.FORCE_LIGHT
        );
        const gtkSettings = Gtk.Settings.get_default();
        if (gtkSettings) {
            gtkSettings.gtk_enable_animations = !Boolean(tk.reduceMotion);
        }

        this._ensureProviders();

        const structureCss = buildStructureCss(state);
        if (structureCss !== this._lastStructureCss) {
            this._lastStructureCss = structureCss;
            if (GLib.getenv('OMARCHY_GTK_DUMP_CSS')) {
                print(structureCss);
            }
            try {
                this._structureProvider.load_from_string(structureCss);
            } catch (e) {
                logError(e, 'Failed to apply structure CSS');
            }
        }

        this._stopFade();
        const themeDuration = Number(tk.motion?.theme ?? 280);
        const reduceMotion = Boolean(tk.reduceMotion);
        const colorsChanged =
            !onScreen || buildColorsCss(onScreen) !== buildColorsCss(state);
        const canFade =
            animate &&
            hadInitial &&
            !reduceMotion &&
            themeDuration > 0 &&
            onScreen &&
            colorsChanged;

        if (!canFade) {
            this._paintState = state;
            this._loadColorsCss(state);
        }

        this._current = snapshotFromState(state, source, this._revision);
        if (hadInitial) this._emit();

        if (canFade) {
            this._fromState = onScreen;
            this._fadeStartUs = GLib.get_monotonic_time();
            const curve = tk.motion?.ease || [0.25, 0.1, 0.25, 1.0];
            this._fadeId = GLib.timeout_add(
                GLib.PRIORITY_HIGH_IDLE + 10,
                8,
                () => {
                    const x =
                        (GLib.get_monotonic_time() - this._fadeStartUs) /
                        (Math.max(1, themeDuration) * 1000);
                    if (x >= 1) {
                        this._fadeId = 0;
                        this._paintState = this._targetState;
                        this._loadColorsCss(this._paintState);
                        return GLib.SOURCE_REMOVE;
                    }
                    this._paintState = lerpTokensState(
                        this._fromState,
                        this._targetState,
                        cubicBezier(curve, x)
                    );
                    this._loadColorsCss(this._paintState);
                    return GLib.SOURCE_CONTINUE;
                }
            );
        }
    }

    _loadColorsCss(state) {
        const css = buildColorsCss(state);
        if (GLib.getenv('OMARCHY_GTK_DUMP_CSS') && !this._dumpedColors) {
            this._dumpedColors = true;
            print(css);
        }
        try {
            this._colorsProvider.load_from_string(css);
        } catch (e) {
            logError(e, 'Failed to apply colors CSS');
        }
    }

    _reloadFallback(animate) {
        const resolved = resolveFallbackState();
        if (!resolved) {
            // Keep the last valid theme during transient mid-switch directory swaps.
            if (this._targetState) return;
            Adw.StyleManager.get_default().set_color_scheme(
                Adw.ColorScheme.FORCE_DARK
            );
            this._current = null;
            this._emit();
            return;
        }
        const source = envOpt('THEME_DIR') ? 'fixture' : 'live-toml';
        this._applyState(resolved, source, animate);
    }

    _armThemeDirWatch(scheduleReload) {
        if (this._themeDirMonitor) {
            this._themeDirMonitor.cancel();
            this._themeDirMonitor = null;
        }
        if (envOpt('THEME_DIR')) return;
        const themeDir = GLib.build_filenamev([
            stateHomeDir(),
            'omarchy',
            'current',
            'theme',
        ]);
        if (!GLib.file_test(themeDir, GLib.FileTest.IS_DIR)) return;
        try {
            this._themeDirMonitor = Gio.File.new_for_path(
                themeDir
            ).monitor_directory(Gio.FileMonitorFlags.NONE, null);
            this._themeDirMonitor.connect('changed', (_m, f, o) =>
                scheduleReload(f, o)
            );
        } catch {
            // Ignore unwatcheable optional directory.
        }
    }

    _watchFallback() {
        const pinnedDir = envOpt('THEME_DIR');
        const stateHome = stateHomeDir();
        const configHome = configHomeDir();
        const relevantNames = {
            pinned: new Set(['colors.toml', 'shell.toml']),
            current: new Set(['theme', 'theme.name']),
            theme: new Set(['colors.toml', 'shell.toml']),
            config_omarchy: new Set(['shell.toml', 'language']),
        };
        const isEventRelevant = (kind, gfile, other) => {
            const names = [gfile, other]
                .filter(Boolean)
                .map(f => f.get_basename())
                .filter(Boolean);
            if (names.length === 0) return true;
            if (kind in relevantNames) {
                return names.some(n => relevantNames[kind].has(n));
            }
            if (kind === 'fontconfig') {
                return names.some(n => n.endsWith('.conf') || n === 'conf.d');
            }
            if (kind === 'hypr') {
                return names.some(
                    n => n.endsWith('.conf') || n.endsWith('.lua')
                );
            }
            return true;
        };

        const watchSpecs = pinnedDir
            ? [[pinnedDir, 'pinned']]
            : [
                  [
                      GLib.build_filenamev([stateHome, 'omarchy', 'current']),
                      'current',
                  ],
                  [
                      GLib.build_filenamev([configHome, 'omarchy']),
                      'config_omarchy',
                  ],
                  [
                      GLib.build_filenamev([configHome, 'fontconfig']),
                      'fontconfig',
                  ],
                  [
                      GLib.build_filenamev([
                          configHome,
                          'fontconfig',
                          'conf.d',
                      ]),
                      'fontconfig',
                  ],
                  [GLib.build_filenamev([configHome, 'hypr']), 'hypr'],
                  [
                      GLib.build_filenamev([
                          stateHome,
                          'omarchy',
                          'toggles',
                          'hypr',
                      ]),
                      'hypr',
                  ],
              ];

        // Hyprland reloads its config itself and then emits `configreloaded`; a config file event waits long
        // enough to merge with it and read the reloaded options (same as omarchy_gtk/watch.py).
        const scheduleReload = (rearmTheme = false, delayMs = 150) => {
            this._pendingRearm = this._pendingRearm || rearmTheme;
            if (this._coalesceId) GLib.source_remove(this._coalesceId);
            this._coalesceId = GLib.timeout_add(
                GLib.PRIORITY_DEFAULT,
                delayMs,
                () => {
                    this._coalesceId = 0;
                    if (this._disposed) return GLib.SOURCE_REMOVE;
                    const shouldRearm =
                        this._pendingRearm ||
                        (!pinnedDir && !this._themeDirMonitor);
                    this._pendingRearm = false;
                    if (shouldRearm)
                        this._armThemeDirWatch((f, o) => {
                            if (isEventRelevant('theme', f, o))
                                scheduleReload(false);
                        });
                    this._reloadFallback(true);
                    return GLib.SOURCE_REMOVE;
                }
            );
        };

        for (const [dir, kind] of watchSpecs) {
            if (!GLib.file_test(dir, GLib.FileTest.IS_DIR)) continue;
            try {
                const isCurrent = kind === 'current';
                const monitor = Gio.File.new_for_path(dir).monitor_directory(
                    Gio.FileMonitorFlags.NONE,
                    null
                );
                monitor.connect('changed', (_m, f, o) => {
                    if (isEventRelevant(kind, f, o))
                        scheduleReload(isCurrent, kind === 'hypr' ? 600 : 150);
                });
                this._monitors.push(monitor);
            } catch {
                // Ignore unwatcheable optional directories.
            }
        }
        if (!pinnedDir) {
            this._armThemeDirWatch((f, o) => {
                if (isEventRelevant('theme', f, o)) scheduleReload(false);
            });

            const scheduleHyprReconnect = () => {
                if (this._disposed || this._hyprRetryId) return;
                this._hyprRetryId = GLib.timeout_add_seconds(
                    GLib.PRIORITY_DEFAULT,
                    2,
                    () => {
                        this._hyprRetryId = 0;
                        connectHyprSocket();
                        return GLib.SOURCE_REMOVE;
                    }
                );
            };

            const connectHyprSocket = () => {
                if (this._disposed) return;
                this._closeHyprSocket();
                const sock2 = hyprSocketPath('.socket2.sock');
                if (!sock2) {
                    scheduleHyprReconnect();
                    return;
                }
                try {
                    const cancel = new Gio.Cancellable();
                    this._hyprCancel = cancel;
                    const client = new Gio.SocketClient();
                    const conn = client.connect(
                        Gio.UnixSocketAddress.new(sock2),
                        cancel
                    );
                    this._hyprConn = conn;
                    this._hyprStream = new Gio.DataInputStream({
                        base_stream: conn.get_input_stream(),
                    });
                    const readNext = () => {
                        this._hyprStream.read_line_async(
                            GLib.PRIORITY_DEFAULT,
                            cancel,
                            (src, res) => {
                                try {
                                    const [lineBytes] =
                                        src.read_line_finish_utf8(res);
                                    if (lineBytes === null) {
                                        if (
                                            !this._disposed &&
                                            !cancel.is_cancelled()
                                        ) {
                                            this._closeHyprSocket();
                                            scheduleHyprReconnect();
                                        }
                                        return;
                                    }
                                    if (
                                        lineBytes.startsWith('configreloaded>>')
                                    ) {
                                        scheduleReload(false);
                                    }
                                    readNext();
                                } catch (err) {
                                    if (
                                        !this._disposed &&
                                        !cancel.is_cancelled() &&
                                        !err.matches?.(
                                            Gio.IOErrorEnum,
                                            Gio.IOErrorEnum.CANCELLED
                                        )
                                    ) {
                                        this._closeHyprSocket();
                                        scheduleHyprReconnect();
                                    }
                                }
                            }
                        );
                    };
                    readNext();
                } catch {
                    this._closeHyprSocket();
                    scheduleHyprReconnect();
                }
            };
            connectHyprSocket();
        }
    }
}

export const themeController = new ThemeController();
export {ThemeController};
