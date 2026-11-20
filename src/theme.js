import Adw from 'gi://Adw?version=1';
import Gdk from 'gi://Gdk?version=4.0';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk?version=4.0';
import Pango from 'gi://Pango';
import PangoCairo from 'gi://PangoCairo';

// Fallback palette defaults from omarchy-ui spec/tokens.md when no colors.toml keys are present.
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

export function rgbaHex(c) {
    const h = n => clamp(Math.round(n), 0, 255).toString(16).padStart(2, '0');
    return `#${h(c.r)}${h(c.g)}${h(c.b)}`;
}

function hexRgba(c) {
    const h = n => clamp(Math.round(n), 0, 255).toString(16).padStart(2, '0');
    return `#${h(c.r)}${h(c.g)}${h(c.b)}${h(clamp(c.a, 0, 1) * 255)}`;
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
 * Qt-compatible QColor::darker(round(factor * 100)) for dark theme roles,
 * matching crates/omarchy-theme/src/color.rs.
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
        if (Math.abs(r - max) * 100000 <= Math.min(Math.abs(r), Math.abs(max))) {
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
    const toByte = x => Math.round((clamp(Math.round(x * MAX), 0, MAX) / MAX) * 255);
    return {r: toByte(rr), g: toByte(gg), b: toByte(bb), a: c.a};
}

export function parseColor(raw) {
    if (!raw) return null;
    const s = raw.trim();
    const hex = s.match(/^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$/);
    if (hex) {
        const v = hex[1];
        if (v.length === 3) {
            return {
                r: parseInt(v[0] + v[0], 16),
                g: parseInt(v[1] + v[1], 16),
                b: parseInt(v[2] + v[2], 16),
                a: 1,
            };
        }
        return {
            r: parseInt(v.slice(0, 2), 16),
            g: parseInt(v.slice(2, 4), 16),
            b: parseInt(v.slice(4, 6), 16),
            a: v.length === 8 ? parseInt(v.slice(6, 8), 16) / 255 : 1,
        };
    }
    const hex0x = s.match(/^0x([0-9a-fA-F]{8})$/i);
    if (hex0x) {
        const v = hex0x[1];
        return {
            r: parseInt(v.slice(2, 4), 16),
            g: parseInt(v.slice(4, 6), 16),
            b: parseInt(v.slice(6, 8), 16),
            a: parseInt(v.slice(0, 2), 16) / 255,
        };
    }
    const hyprHex = s.match(/^rgba?\(([0-9a-fA-F]{6})([0-9a-fA-F]{2})?\)$/i);
    if (hyprHex) {
        const v = hyprHex[1];
        if (s.toLowerCase().startsWith('rgb(') && hyprHex[2]) return null;
        return {
            r: parseInt(v.slice(0, 2), 16),
            g: parseInt(v.slice(2, 4), 16),
            b: parseInt(v.slice(4, 6), 16),
            a: hyprHex[2] ? parseInt(hyprHex[2], 16) / 255 : 1,
        };
    }
    const rgb3 = s.match(/^rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)$/i);
    if (rgb3) {
        return {
            r: clamp(Number(rgb3[1]), 0, 255),
            g: clamp(Number(rgb3[2]), 0, 255),
            b: clamp(Number(rgb3[3]), 0, 255),
            a: 1,
        };
    }
    const rgba = s.match(
        /^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([0-9.]+))?\s*\)$/i
    );
    if (rgba) {
        return {
            r: clamp(Number(rgba[1]), 0, 255),
            g: clamp(Number(rgba[2]), 0, 255),
            b: clamp(Number(rgba[3]), 0, 255),
            a: rgba[4] !== undefined ? clamp(Number(rgba[4]), 0, 1) : 1,
        };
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
        // Optional desktop helper unavailable
    }
    return null;
}

function findOmarchyThemeBinary() {
    const envUiDir = GLib.getenv('OMARCHY_UI_DIR');
    if (envUiDir && envUiDir.trim()) {
        const fromEnv = GLib.build_filenamev([
            envUiDir.trim(),
            'target',
            'release',
            'omarchy-theme',
        ]);
        if (
            GLib.file_test(fromEnv, GLib.FileTest.IS_REGULAR) &&
            GLib.file_test(fromEnv, GLib.FileTest.IS_EXECUTABLE)
        ) {
            return fromEnv;
        }
    }

    const fromPath = GLib.find_program_in_path('omarchy-theme');
    if (fromPath) return fromPath;

    const scriptPath = import.meta.url.replace('file://', '');
    const projectRoot = GLib.path_get_dirname(GLib.path_get_dirname(scriptPath));
    const workRoot = GLib.path_get_dirname(projectRoot);

    const candidates = [
        GLib.build_filenamev([GLib.get_home_dir(), '.local', 'bin', 'omarchy-theme']),
        '/usr/bin/omarchy-theme',
        GLib.build_filenamev([workRoot, 'omarchy-ui', 'target', 'release', 'omarchy-theme']),
    ];
    for (const cand of candidates) {
        if (
            GLib.file_test(cand, GLib.FileTest.IS_REGULAR) &&
            GLib.file_test(cand, GLib.FileTest.IS_EXECUTABLE)
        ) {
            return cand;
        }
    }
    return null;
}

function hyprSocketPath(sockName = '.socket.sock') {
    const xdgRuntime =
        GLib.getenv('XDG_RUNTIME_DIR') || `/run/user/${GLib.get_user_name()}`;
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
            const cand = GLib.build_filenamev([base, info.get_name(), sockName]);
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
            const conn = client.connect(Gio.UnixSocketAddress.new(sockPath), null);
            const out = conn.get_output_stream();
            const reqBytes = new TextEncoder().encode(`j/getoption ${option}`);
            out.write_all(reqBytes, null);
            out.flush(null);
            const ins = new Gio.DataInputStream({base_stream: conn.get_input_stream()});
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
        // Ignore parse failures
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

export function measureLineHeightRatio(family) {
    const key = family || 'monospace';
    if (_lineHeightRatioCache.has(key)) return _lineHeightRatioCache.get(key);
    let ratio = 1.3;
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
        if (Number.isFinite(measured) && measured >= 0.8 && measured < 3.0) {
            ratio = measured;
        }
    } catch {
        ratio = 1.3;
    }
    _lineHeightRatioCache.set(key, ratio);
    return ratio;
}

export function lineHeightPx(px, family) {
    const ratio = measureLineHeightRatio(family);
    return Math.max(1, Math.ceil(px * ratio - 1e-6));
}

function resolveMonospaceFamily() {
    const envFamily = GLib.getenv('OMARCHY_UI_FONT_FAMILY');
    if (envFamily && envFamily.trim()) return envFamily.trim();
    return runStdout(['fc-match', '-f', '%{family[0]}', 'monospace']) || 'monospace';
}

export function resolveFallbackState() {
    const pinnedDir = GLib.getenv('OMARCHY_UI_THEME_DIR');
    const home = GLib.get_home_dir();
    const stateCurrent = GLib.build_filenamev([
        home,
        '.local',
        'state',
        'omarchy',
        'current',
    ]);
    const themeDir = pinnedDir || GLib.build_filenamev([stateCurrent, 'theme']);
    const colorsPath = GLib.build_filenamev([themeDir, 'colors.toml']);
    const colorsText = readTextFile(colorsPath);
    if (!colorsText) return null;

    const colors = parseTomlFlat(colorsText);
    const themeShell = parseTomlFlat(
        readTextFile(GLib.build_filenamev([themeDir, 'shell.toml']))
    );
    const userShell = pinnedDir
        ? {}
        : parseTomlFlat(
              readTextFile(
                  GLib.build_filenamev([home, '.config', 'omarchy', 'shell.toml'])
              )
          );
    const shell = {...themeShell, ...userShell};

    const pickColor = (keys, fallback) => {
        for (const k of keys) {
            const parsed = parseColor(colors[k]);
            if (parsed) return parsed;
        }
        return {...fallback};
    };

    const mode = (colors.mode || '').toLowerCase() === 'light' ? 'light' : 'dark';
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

    const envRounding = GLib.getenv('OMARCHY_UI_ROUNDING');
    const radius = Math.max(
        0,
        Math.round(
            envRounding !== null
                ? Number(envRounding) || 0
                : pinnedDir
                  ? 0
                  : readHyprOption('decoration:rounding', 0)
        )
    );

    const envReduce = GLib.getenv('OMARCHY_UI_REDUCE_MOTION');
    const reduceMotion =
        envReduce !== null
            ? envReduce.trim() === '1'
            : pinnedDir
              ? false
              : readHyprOption('animations:enabled', 1) === 0;

    const baseSize = Math.max(1, Math.round(Number(shell['font.base-size'] ?? 12)) || 12);
    const scaleRaw = Number(shell['spacing.scale'] ?? 1);
    const scaleNum = Number.isFinite(scaleRaw) ? Math.max(0, scaleRaw) : 1;
    const scaleWithFont = !['false', '0', 'no', 'off'].includes(
        String(shell['spacing.scale-with-font'] || 'true').toLowerCase()
    );
    const spacingScale = scaleNum * (scaleWithFont ? baseSize / 12 : 1);
    const spaceScaled = px => (px <= 0 ? 0 : Math.max(1, Math.round(px * spacingScale)));
    const spTok = (key, basePx) => {
        const raw = shell[`spacing.${key}`];
        if (raw !== undefined) {
            const n = Number(raw);
            if (Number.isFinite(n)) return Math.max(0, Math.round(n));
        }
        return spaceScaled(basePx);
    };
    const fpTok = (key, mult) => {
        const raw = shell[`font.${key}`];
        if (raw !== undefined) {
            const n = Number(raw);
            if (Number.isFinite(n)) return Math.max(1, Math.round(n));
        }
        return Math.max(1, Math.round(baseSize * mult));
    };

    const themeName =
        (pinnedDir
            ? GLib.path_get_basename(pinnedDir)
            : readTextFile(GLib.build_filenamev([stateCurrent, 'theme.name']))?.trim()) ||
        'custom';

    const timesAlpha = (c, a) => ({
        r: c.r,
        g: c.g,
        b: c.b,
        a: clamp(c.a * clamp(a, 0, 1), 0, 1),
    });

    const rolesMap = {
        foreground: fg,
        text: fg,
        accent,
        urgent,
        muted,
        background: bg,
        transparent: {r: 0, g: 0, b: 0, a: 0},
    };

    const resolveRef = raw => {
        let cur = (raw || '').trim();
        const seen = new Set();
        while (cur && cur.includes('.') && !cur.includes(' ') && !cur.startsWith('#')) {
            const key = cur.toLowerCase();
            if (seen.has(key) || !(key in shell)) break;
            seen.add(key);
            cur = String(shell[key]).trim();
        }
        return cur;
    };

    const shellGet = (section, key) => {
        let val = shell[`${section}.${key}`];
        if (val === undefined && section === 'controls') val = shell[`style.${key}`];
        return (val || '').trim();
    };

    const alphaOf = (section, key, fb) => {
        const raw = shellGet(section, key);
        if (!raw) return fb;
        const n = Number(raw);
        return Number.isFinite(n) ? clamp(n, 0, 1) : fb;
    };

    const composed = (section, key, alphaKey, fbCol, fbAlpha) => {
        const a = alphaOf(section, alphaKey, fbAlpha);
        const raw = resolveRef(shellGet(section, key));
        const role = raw.toLowerCase();
        if (role in rolesMap) return timesAlpha(rolesMap[role], a);
        const parsed = parseColor(raw);
        if (parsed) return timesAlpha(parsed, a);
        return timesAlpha(fbCol, a);
    };

    const flatColor = (section, key, fbCol) => {
        const raw = resolveRef(shellGet(section, key));
        const role = raw.toLowerCase();
        if (role in rolesMap) return rolesMap[role];
        return parseColor(raw) || fbCol;
    };

    const cssColor = (raw, opacity, fbCol) => {
        const s = raw.trim();
        if (!s) return null;
        const role = s.toLowerCase();
        if (role in rolesMap) return timesAlpha(rolesMap[role], opacity);
        const parsed = parseColor(s);
        if (parsed) return timesAlpha(parsed, opacity);
        return fbCol;
    };

    const parseBorderValue = (raw, fbCol, opacity, widths, legacyGrad = '') => {
        const fbRgba = timesAlpha(fbCol, opacity);
        const cleaned = raw.trim();
        let angle = 0;
        const cols = [];
        if (!cleaned) {
            cols.push(fbRgba);
        } else {
            for (const tok of cleaned.split(/\s+/)) {
                const mAng = tok.match(/^(-?\d+(?:\.\d+)?)deg$/i);
                if (mAng) {
                    angle = Number(mAng[1]);
                    continue;
                }
                const col = cssColor(tok, opacity, fbCol);
                if (col) cols.push(col);
            }
            if (cols.length === 0) cols.push(fbRgba);
        }
        let gradient = cols.length > 1 ? {angle, colors: cols.map(hexRgba)} : null;
        if (!gradient && legacyGrad.trim()) {
            let legAngle = 0;
            const legCols = [];
            for (const tok of legacyGrad.trim().split(/\s+/)) {
                const mAng = tok.match(/^(-?\d+(?:\.\d+)?)deg$/i);
                if (mAng) {
                    legAngle = Number(mAng[1]);
                    continue;
                }
                const col = cssColor(tok, opacity, cols[0]);
                if (col) legCols.push(col);
            }
            if (legCols.length > 1) {
                gradient = {angle: legAngle, colors: legCols.map(hexRgba)};
            }
        }
        return {color: hexRgba(cols[0]), widths, gradient};
    };

    const widthsFor = (section, prefix, fbWidths) => {
        const w = parseWidthList(shellGet(section, prefix), fbWidths);
        const sides = ['top', 'right', 'bottom', 'left'];
        sides.forEach((side, idx) => {
            const sval = shellGet(section, `${prefix}-${side}`);
            if (sval) {
                const n = Number(sval);
                if (Number.isFinite(n)) w[idx] = Math.max(0, Math.round(n));
            }
        });
        return w;
    };

    const stateColor = (key, fb) => {
        const raw = resolveRef(shellGet('controls', key));
        const val = raw.toLowerCase();
        if (val in rolesMap) return rolesMap[val];
        return parseColor(raw) || fb;
    };

    const controlBorder = (prefix, fbCol, opacity, fbW) => {
        const raw = resolveRef(shellGet('controls', `${prefix}-border`));
        const legacy = shellGet('controls', `${prefix}-border-gradient`);
        const w = widthsFor('controls', `${prefix}-border-width`, [fbW, fbW, fbW, fbW]);
        return parseBorderValue(raw, fbCol, opacity, w, legacy);
    };

    const surfaceBorder = (section, fbCol, fbW) => {
        const opacity = alphaOf(section, 'border-alpha', 1.0);
        const raw = resolveRef(shellGet(section, 'border'));
        const legacy = shellGet(section, 'border-gradient');
        const w = widthsFor(section, 'border-width', [fbW, fbW, fbW, fbW]);
        return parseBorderValue(raw, fbCol, opacity, w, legacy);
    };

    const normalBase = stateColor('normal-color', fg);
    const hoverBase = stateColor('hover-cursor-color', fg);
    const focusRaw = shellGet('controls', 'focus-color').toLowerCase();
    const focusBase = ['hover', 'hover-cursor', 'inherit', ''].includes(focusRaw)
        ? hoverBase
        : stateColor('focus-color', hoverBase);
    const selectedBase = stateColor('selected-color', fg);
    const pressedBase = stateColor('pressed-color', hoverBase);
    const selectionBase = stateColor('selection-color', fg);

    const normalWBase = widthsFor('controls', 'normal-border-width', [1, 1, 1, 1])[0];
    const hoverWBase = widthsFor('controls', 'hover-cursor-border-width', [normalWBase, normalWBase, normalWBase, normalWBase])[0];

    const normalFillA = alphaOf('controls', 'normal-fill-alpha', 0.04);
    const normalBA = alphaOf('controls', 'normal-border-alpha', 0.4);
    const hoverFillA = alphaOf('controls', 'hover-cursor-fill-alpha', 0.08);
    const hoverBA = alphaOf('controls', 'hover-cursor-border-alpha', 0.25);
    const focusFillA = alphaOf('controls', 'focus-fill-alpha', hoverFillA);
    const focusBA = alphaOf('controls', 'focus-border-alpha', hoverBA);
    const selectedFillA = alphaOf('controls', 'selected-fill-alpha', 0.18);
    const selectedBA = alphaOf('controls', 'selected-border-alpha', 1.0);
    const pressedFillA = alphaOf('controls', 'pressed-fill-alpha', 0.22);
    const selectionFillA = alphaOf('controls', 'selection-fill-alpha', 0.35);

    const normalBorderSpec = controlBorder('normal', normalBase, normalBA, 1);
    const hoverBorderSpec = controlBorder('hover-cursor', hoverBase, hoverBA, normalWBase);
    const focusBorderSpec = controlBorder('focus', focusBase, focusBA, hoverWBase);
    const selectedBorderSpec = controlBorder('selected', selectedBase, selectedBA, 0);

    const surfDefaultW = Math.max(2, ...normalBorderSpec.widths);
    const menuScrim = composed('menu', 'scrim', 'scrim-alpha', bg, 0.5);

    return {
        theme: themeName,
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
                    fill: hexRgba(timesAlpha(normalBase, normalFillA)),
                    border: normalBorderSpec,
                    text: hexRgba(fg),
                },
                hover: {
                    fill: hexRgba(timesAlpha(hoverBase, hoverFillA)),
                    border: hoverBorderSpec,
                    text: hexRgba(fg),
                },
                focus: {
                    fill: hexRgba(timesAlpha(focusBase, focusFillA)),
                    border: focusBorderSpec,
                    text: hexRgba(fg),
                },
                selected: {
                    fill: hexRgba(timesAlpha(selectedBase, selectedFillA)),
                    border: selectedBorderSpec,
                    text: hexRgba(selectedBase),
                },
                pressed: {
                    fill: hexRgba(timesAlpha(pressedBase, pressedFillA)),
                },
                selection: {
                    fill: hexRgba(timesAlpha(selectionBase, selectionFillA)),
                },
            },
            surfaces: {
                popups: {
                    background: hexRgba(composed('popups', 'background', 'background-alpha', bg, 1.0)),
                    text: hexRgba(flatColor('popups', 'text', fg)),
                    border: surfaceBorder('popups', accent, surfDefaultW),
                },
                tooltip: {
                    background: hexRgba(composed('tooltip', 'background', 'background-alpha', bg, 1.0)),
                    text: hexRgba(flatColor('tooltip', 'text', fg)),
                    border: surfaceBorder('tooltip', fg, 1),
                },
                menu: {
                    background: hexRgba(composed('menu', 'background', 'background-alpha', bg, 1.0)),
                    text: hexRgba(flatColor('menu', 'text', fg)),
                    border: surfaceBorder('menu', fg, surfDefaultW),
                    scrim: hexRgba(menuScrim),
                    selectedBackground: hexRgba(
                        composed('menu', 'selected-background', 'selected-background-alpha', fg, 0.08)
                    ),
                    selectedText: hexRgba(flatColor('menu', 'selected-text', accent)),
                },
            },
            motion: {
                theme: 280,
                ease: [0.25, 0.1, 0.25, 1.0],
            },
        },
    };
}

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
    return [0, 1, 2, 3].map(i => Math.max(...specs.map(s => Number((s.widths || [0, 0, 0, 0])[i]) || 0)));
}

function borderDecl(b, varName, reserve, allowGradient = true) {
    const bw = (b.widths || [0, 0, 0, 0]).map(x => Number(x) || 0);
    const w = [0, 1, 2, 3].map(i => (reserve ? Math.max(reserve[i], bw[i]) : bw[i]));
    let out = `border-style: solid; border-width: ${w[0]}px ${w[1]}px ${w[2]}px ${w[3]}px; `;
    if (borderIsNone(b)) {
        return out + 'border-color: transparent; border-image: none;';
    }
    const grad = b.gradient;
    if (allowGradient && grad && Array.isArray(grad.colors) && grad.colors.length > 1) {
        const stops = grad.colors.map((_, i) => `var(--${varName}-${i})`).join(', ');
        out += `border-color: var(--${varName}); border-image: linear-gradient(${grad.angle + 90}deg, ${stops}) 1; `;
        if (reserve) {
            out += `border-width: ${bw[0]}px ${bw[1]}px ${bw[2]}px ${bw[3]}px;`;
        }
        return out;
    }
    if (reserve && [0, 1, 2, 3].some(i => bw[i] < w[i])) {
        const cols = [0, 1, 2, 3].map(i => (bw[i] > 0 ? `var(--${varName})` : 'transparent'));
        return out + `border-color: ${cols[0]} ${cols[1]} ${cols[2]} ${cols[3]}; border-image: none;`;
    }
    return out + `border-color: var(--${varName}); border-image: none;`;
}

function borderVars(name, b, allowGradient = true) {
    const lines = [`  --${name}: ${rgbaCss(parseColor(b.color))};`];
    if (allowGradient && b.gradient && Array.isArray(b.gradient.colors) && b.gradient.colors.length > 1) {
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

    const fg = parseColor(pal.foreground);
    const bg = parseColor(pal.background);
    const urgent = parseColor(pal.urgent);
    const bgZero = rgbaCss(bg, 0);
    const allowGrad = Math.max(0, Math.round(tk.radius || 0)) === 0;
    const chromeBg = bg.a < 0.999 ? 'transparent' : 'var(--om-bg)';

    const lines = [
        `  --om-fg: ${rgbaCss(fg)};`,
        `  --om-bg: ${rgbaCss(bg)};`,
        `  --om-accent: ${rgbaCss(parseColor(pal.accent))};`,
        `  --om-urgent: ${rgbaCss(urgent)};`,
        `  --om-success: ${rgbaCss(parseColor(pal.success))};`,
        `  --om-warning: ${rgbaCss(parseColor(pal.warning))};`,
        `  --om-dim: ${rgbaCss(parseColor(roles.textDim))};`,
        `  --om-faint: ${rgbaCss(parseColor(roles.textFaint))};`,
        `  --om-track: ${rgbaCss(parseColor(roles.track))};`,
        `  --om-scrim: ${rgbaCss(parseColor(roles.scrim))};`,
        `  --om-normal-fill: ${rgbaCss(parseColor(ctrl.normal.fill))};`,
        ...borderVars('om-normal-border', ctrl.normal.border),
        `  --om-hover-fill: ${rgbaCss(parseColor(ctrl.hover.fill))};`,
        ...borderVars('om-hover-border', ctrl.hover.border),
        `  --om-hover-text: ${rgbaCss(parseColor(ctrl.hover.text))};`,
        `  --om-focus-fill: ${rgbaCss(parseColor(ctrl.focus.fill))};`,
        ...borderVars('om-focus-border', ctrl.focus.border),
        `  --om-selected-fill: ${rgbaCss(parseColor(ctrl.selected.fill))};`,
        ...(borderIsNone(ctrl.selected.border) ? [] : borderVars('om-selected-border', ctrl.selected.border)),
        `  --om-selected-text: ${rgbaCss(parseColor(ctrl.selected.text))};`,
        `  --om-pressed: ${rgbaCss(parseColor(ctrl.pressed.fill))};`,
        `  --om-selection: ${rgbaCss(parseColor(ctrl.selection.fill))};`,
        `  --om-popup-bg: ${rgbaCss(parseColor(surf.popups.background))};`,
        `  --om-popup-fg: ${rgbaCss(parseColor(surf.popups.text))};`,
        ...borderVars('om-popup-border', surf.popups.border, allowGrad),
        `  --om-menu-bg: ${rgbaCss(parseColor(surf.menu.background))};`,
        `  --om-menu-fg: ${rgbaCss(parseColor(surf.menu.text))};`,
        ...borderVars('om-menu-border', surf.menu.border, allowGrad),
        `  --om-tooltip-bg: ${rgbaCss(parseColor(surf.tooltip.background))};`,
        `  --om-tooltip-fg: ${rgbaCss(parseColor(surf.tooltip.text))};`,
        ...borderVars('om-tooltip-border', surf.tooltip.border, allowGrad),
        `  --om-menu-selected-fg: ${rgbaCss(parseColor(surf.menu.selectedText))};`,
        `  --om-knob-off: ${rgbaCss(darkerColor(fg, 1.25))};`,
        `  --om-fg-darker-14: ${rgbaCss(darkerColor(fg, 1.4))};`,
        `  --om-fg-darker-12: ${rgbaCss(darkerColor(fg, 1.2))};`,
        `  --om-urgent-fill: ${rgbaCss(withAlpha(urgent, 0.22))};`,
        `  --om-urgent-border: ${rgbaCss(withAlpha(urgent, 0.56))};`,
        `  --om-accent-fill: ${rgbaCss(withAlpha(parseColor(pal.accent), 0.18))};`,
        `  --om-fg-rule: ${rgbaCss(withAlpha(fg, 0.1))};`,
        `  --om-fg-38: ${rgbaCss(withAlpha(fg, 0.38))};`,
        '  --window-bg-color: var(--om-bg);',
        '  --window-fg-color: var(--om-fg);',
        `  --view-bg-color: ${chromeBg};`,
        '  --view-fg-color: var(--om-fg);',
        `  --headerbar-bg-color: ${chromeBg};`,
        '  --headerbar-fg-color: var(--om-fg);',
        `  --headerbar-backdrop-color: ${chromeBg};`,
        '  --headerbar-border-color: var(--om-track);',
        `  --headerbar-shade-color: ${bgZero};`,
        `  --headerbar-darker-shade-color: ${bgZero};`,
        `  --sidebar-bg-color: ${chromeBg};`,
        '  --sidebar-fg-color: var(--om-fg);',
        `  --sidebar-backdrop-color: ${chromeBg};`,
        '  --sidebar-border-color: var(--om-track);',
        `  --sidebar-shade-color: ${bgZero};`,
        `  --secondary-sidebar-bg-color: ${chromeBg};`,
        '  --secondary-sidebar-fg-color: var(--om-fg);',
        `  --secondary-sidebar-backdrop-color: ${chromeBg};`,
        '  --secondary-sidebar-border-color: var(--om-track);',
        `  --secondary-sidebar-shade-color: ${bgZero};`,
        '  --card-bg-color: var(--om-normal-fill);',
        '  --card-fg-color: var(--om-fg);',
        `  --card-shade-color: ${bgZero};`,
        '  --dialog-bg-color: var(--om-bg);',
        '  --dialog-fg-color: var(--om-fg);',
        '  --popover-bg-color: var(--om-popup-bg);',
        '  --popover-fg-color: var(--om-popup-fg);',
        `  --popover-shade-color: ${bgZero};`,
        '  --overview-bg-color: var(--om-bg);',
        '  --overview-fg-color: var(--om-fg);',
        '  --thumbnail-bg-color: var(--om-bg);',
        '  --thumbnail-fg-color: var(--om-fg);',
        `  --shade-color: ${bgZero};`,
        '  --scrollbar-outline-color: var(--om-bg);',
        '  --border-color: var(--om-normal-border);',
        '  --accent-color: var(--om-accent);',
        '  --accent-bg-color: var(--om-accent);',
        '  --accent-fg-color: var(--om-bg);',
        '  --destructive-color: var(--om-urgent);',
        '  --destructive-bg-color: var(--om-urgent);',
        '  --destructive-fg-color: var(--om-bg);',
        '  --success-color: var(--om-success);',
        '  --success-bg-color: var(--om-success);',
        '  --success-fg-color: var(--om-bg);',
        '  --warning-color: var(--om-warning);',
        '  --warning-bg-color: var(--om-warning);',
        '  --warning-fg-color: var(--om-bg);',
        '  --error-color: var(--om-urgent);',
        '  --error-bg-color: var(--om-urgent);',
        '  --error-fg-color: var(--om-bg);',
        '  --active-toggle-bg-color: var(--om-selected-fill);',
        '  --active-toggle-fg-color: var(--om-selected-text);',
        '  --slider-border-color: var(--om-popup-bg);',
    ];
    return `:root {\n${lines.join('\n')}\n}\n`;
}

export function buildStructureCss(state) {
    const tk = state.tokens;
    const ctrl = tk.controls;
    const surf = tk.surfaces;
    const f = tk.font;
    const s = tk.spacing;
    const R = Math.max(0, Math.round(tk.radius || 0));
    const r = Math.min(4, R);
    const fam = (f.resolvedFamily || 'monospace').replace(/"/g, '\\"');

    const reserve = borderReserve([
        ctrl.normal.border,
        ctrl.hover.border,
        ctrl.focus.border,
        ctrl.selected.border,
    ]);
    const bNormal = borderDecl(ctrl.normal.border, 'om-normal-border', reserve);
    const bHover = borderDecl(ctrl.hover.border, 'om-hover-border', reserve);
    const bFocus = borderDecl(ctrl.focus.border, 'om-focus-border', reserve);
    const bNone = borderDecl(
        {color: '#00000000', widths: [0, 0, 0, 0], gradient: null},
        'om-normal-border',
        reserve
    );
    const bSelected = borderIsNone(ctrl.selected.border)
        ? borderDecl(ctrl.normal.border, 'om-normal-border', reserve)
        : borderDecl(ctrl.selected.border, 'om-selected-border', reserve);

    const nb = Math.round(ctrl.normal.border.widths[0] || 0);
    const chromeBg = parseColor(tk.palette.background).a < 0.999 ? 'transparent' : 'var(--om-bg)';
    const bPopupThin = borderDecl(
        borderWithWidth(ctrl.normal.border, Math.max(1, nb)),
        'om-normal-border',
        null,
        false
    );
    const tipBorder = borderWithWidth(
        ctrl.normal.border,
        Math.max(1, Math.round(borderMax(ctrl.normal.border)))
    );
    const bTip = borderDecl(tipBorder, 'om-normal-border', null, false);
    const bPlain = borderDecl(ctrl.normal.border, 'om-normal-border', null);
    const bDialog = borderDecl(ctrl.normal.border, 'om-normal-border', null);

    const space = px => (px <= 0 ? 0 : Math.max(1, Math.round(px * Number(s.scale || 1))));
    const trackH = Math.max(22, Math.round(s.controlHeight * 0.55));
    const trackW = Math.round(trackH * 1.9);
    const knob = Math.max(6, Math.round(trackH * 0.72));
    const knobInset = Math.max(1, Math.round((trackH - knob) / 2));
    const swR = R > 0 ? Math.floor(trackH / 2) : 0;
    const knobR = R > 0 ? Math.floor(knob / 2) : 0;
    const sliderTrack = Math.max(4, Math.round(s.controlHeight * 0.11));
    const sliderKnob = Math.max(14, Math.round(s.controlHeight * 0.38));
    const ring = Math.max(1, space(2));
    const box = space(16);
    const entryH = lineHeightPx(f.body, f.resolvedFamily) + 2 * s.inputPaddingY;
    const btnMinH = Math.max(0, s.controlHeight - 2 * Math.round(reserve[0]) - 2 * s.controlPaddingY);
    const btnMinW = Math.max(0, s.controlHeight - 2 * Math.round(reserve[3]) - 2 * s.controlPaddingX);
    const selBorderCss = borderIsNone(ctrl.selected.border)
        ? 'transparent'
        : 'var(--om-selected-border)';
    const chkBorderCss = borderIsNone(ctrl.selected.border)
        ? 'var(--om-normal-border)'
        : 'var(--om-selected-border)';
    const swRingOffset = Math.max(1, space(6) - nb);
    const meterR = Math.min(r, Math.floor(s.meterThickness / 2));

    return `/* Layer 0: Base reset — single monospace font, flat, padding-box fill */
* { font-family: "${fam}", monospace; background-clip: padding-box; -gtk-icon-shadow: none; text-shadow: none; box-shadow: none; outline: none; }
*:focus-visible { outline: none; }
window, popover, tooltip, dialog { font-size: ${f.body}px; font-weight: normal; }
window, window.background, dialog.background, .background { background-color: var(--om-bg); color: var(--om-fg); }
window.csd, window.csd:backdrop, window.csd.tiled, window.solid-csd, window.solid-csd:backdrop, window.dialog, window.messagedialog, window.messagedialog.csd:not(.solid-csd), window.dialog-window.alert.csd:not(.solid-csd), dialog.floating sheet, bottom-sheet > sheet, bottom-sheet > sheet > outline { border-radius: ${R}px; box-shadow: none; outline: none; }

/* Typography scale */
.title-1, .large-title { font-size: ${f.display}px; font-weight: bold; }
.title-2 { font-size: ${f.heading}px; font-weight: bold; }
.title-3 { font-size: ${f.title}px; font-weight: bold; }
.title-4 { font-size: ${f.subtitle}px; font-weight: bold; }
.heading, .title, windowtitle .title { font-weight: bold; font-size: ${f.body}px; }
.caption, .subtitle, windowtitle .subtitle, .caption-heading { font-size: ${f.caption}px; }
.caption-heading { font-weight: bold; }
.body, .monospace { font-size: ${f.body}px; }
.dim-label, .subtitle, label.dim-label, row .subtitle, .dimmed { color: var(--om-dim); opacity: 1; }
label:disabled, *:disabled > label { color: var(--om-faint); }
selection, *:selected selection, text selection, label selection, entry selection { background-color: var(--om-selection); color: var(--om-fg); }
link, .link { color: var(--om-accent); }

/* Layer 1: In-window surfaces — omarchy-ui (gtk/src/omarchy-css.c) */
separator { background-color: var(--om-track); min-width: 1px; min-height: 1px; }
paned > separator, navigation-split-view > separator, overlay-split-view > separator { background: var(--om-track); min-width: 1px; min-height: 1px; }
headerbar { background: ${chromeBg}; background-clip: border-box; color: var(--om-fg); border-bottom: 1px solid var(--om-track); min-height: ${Math.max(48, s.controlHeight + 2 * s.sm)}px; padding: ${s.xxs}px ${s.sm}px; border-radius: ${R}px ${R}px 0 0; }
headerbar.flat, headerbar:backdrop { background: ${chromeBg}; }
toolbarview > .top-bar, toolbarview > .bottom-bar, actionbar > revealer > box { background: ${chromeBg}; background-clip: border-box; }
toolbarview > .top-bar.raised { box-shadow: none; border-bottom: 1px solid var(--om-track); }
toolbarview > .bottom-bar.raised { box-shadow: none; border-top: 1px solid var(--om-track); }
frame, frame > border, .frame { border: 1px solid var(--om-normal-border); border-radius: ${R}px; }
scrolledwindow, viewport, scrolledwindow.frame, list.boxed-list frame, list.boxed-list .frame, frame.flat, .frame.flat { border: none; border-radius: ${R}px; }
undershoot.top, undershoot.bottom, undershoot.left, undershoot.right { background: none; }
.card { background: var(--om-normal-fill); color: var(--om-fg); border-radius: ${R}px; ${bPlain} }
.card:hover.activatable { background: var(--om-hover-fill); }

/* Floating surfaces: popups, menus, tooltips, dialogs, toasts, banners */
popover, popover.background { background: transparent; border: none; }
popover > contents, popover.background > contents { background: var(--om-popup-bg); color: var(--om-popup-fg); border-radius: ${R}px; padding: ${s.hairline}px; ${bPopupThin} }
popover.menu > contents { background: var(--om-menu-bg); color: var(--om-menu-fg); padding: ${s.hairline}px; }
popover.menu box.vertical { padding: 0; margin: 0; }
popover > arrow, popover.background > arrow, popover.menu > arrow { background: transparent; border: none; border-image: none; min-height: 0; min-width: 0; margin: 0; padding: 0; }
tooltip, tooltip.background { background: var(--om-tooltip-bg); color: var(--om-tooltip-fg); border-radius: ${R}px; padding: ${s.controlPaddingY}px ${s.controlPaddingX}px; font-size: ${f.bodySmall}px; ${bTip} }
tooltip > box { padding: 0; }
toast { background: var(--om-popup-bg); color: var(--om-popup-fg); border-radius: ${R}px; ${bPopupThin} }
floating-sheet > dimming { background: var(--om-scrim); }
dialog.alert > sheet, dialog sheet, floating-sheet > sheet.background, sheet, sheet.background, window.messagedialog, dialog.floating > sheet, window.dialog.message { background: var(--om-bg); border-radius: ${R}px; ${bDialog} }
dialog.alert .message-area .heading, window.messagedialog .title { font-size: ${f.title}px; font-weight: bold; }
dialog.alert .response-area > button, window.messagedialog .dialog-action-area > button { border-radius: 0; font-size: ${f.caption}px; }
dialog.alert .response-area > button.suggested { background: var(--om-selected-fill); color: var(--om-selected-text); font-weight: bold; }
dialog.alert .response-area > button.destructive { background: transparent; color: var(--om-urgent); border-color: var(--om-urgent-border); }
dialog.alert .response-area > button.destructive:hover, dialog.alert .response-area > button.destructive:focus-visible { background: var(--om-urgent-fill); border-color: var(--om-urgent); }
banner > revealer > widget, infobar > revealer > box { background: var(--om-normal-fill); color: var(--om-fg); border: none; }
infobar > revealer > box { padding: ${s.md}px ${s.rowPaddingX}px; }
infobar.info > revealer > box { border-left: 2px solid var(--om-accent); }
infobar.warning > revealer > box { border-left: 2px solid var(--om-warning); }
infobar.error > revealer > box { border-left: 2px solid var(--om-urgent); }

/* Layer 2: Controls — omarchy-ui foreground glass */
button { min-height: ${btnMinH}px; min-width: ${btnMinW}px; padding: ${s.controlPaddingY}px ${s.controlPaddingX}px; border-radius: ${R}px; background: var(--om-normal-fill); color: var(--om-fg); font-weight: normal; ${bNormal} }
button.flat, headerbar button:not(.suggested-action):not(.destructive-action), toolbarview > .bottom-bar button:not(.suggested-action):not(.destructive-action), .toolbar button, button.image-button.flat, actionbar button, searchbar button, popover button.flat, .linked.flat button, menubutton.flat > button, calendar > header > button { background: transparent; ${bNone} }
button:hover, button:focus-visible, button.flat:hover, button.flat:focus-visible, headerbar button:not(.suggested-action):not(.destructive-action):hover, headerbar button:not(.suggested-action):not(.destructive-action):focus-visible, toolbarview > .bottom-bar button:not(.suggested-action):not(.destructive-action):hover, toolbarview > .bottom-bar button:not(.suggested-action):not(.destructive-action):focus-visible, .toolbar button:hover, actionbar button:hover, menubutton.flat > button:hover, calendar > header > button:hover { background: var(--om-hover-fill); ${bHover} }
button:checked, togglebutton:checked, button.flat:checked, headerbar button:not(.suggested-action):not(.destructive-action):checked, toolbarview > .bottom-bar button:not(.suggested-action):not(.destructive-action):checked, .toolbar button:checked, popover button.flat:checked, button.suggested-action, button.default { background: var(--om-selected-fill); color: var(--om-selected-text); font-weight: bold; ${bSelected} }
button:checked:hover, button:checked:focus-visible, button.suggested-action:hover, button.suggested-action:focus-visible, headerbar button:not(.suggested-action):not(.destructive-action):checked:hover, headerbar button:not(.suggested-action):not(.destructive-action):checked:focus-visible, toolbarview > .bottom-bar button:not(.suggested-action):not(.destructive-action):checked:hover, toolbarview > .bottom-bar button:not(.suggested-action):not(.destructive-action):checked:focus-visible { background: var(--om-hover-fill); ${bHover} }
button:active, button:checked:active, button.flat:active, headerbar button:not(.suggested-action):not(.destructive-action):active, toolbarview > .bottom-bar button:not(.suggested-action):not(.destructive-action):active { background: var(--om-pressed); }
button:disabled { background: transparent; color: var(--om-faint); }
button.destructive-action { background: transparent; color: var(--om-urgent); border-style: solid; border-color: var(--om-urgent-border); border-image: none; }
button.destructive-action:hover, button.destructive-action:focus-visible { background: var(--om-urgent-fill); border-color: var(--om-urgent); }
button.circular, button.pill, menubutton.circular > button, menubutton.pill > button, menubutton.suggested-action, menubutton.opaque, menubutton.card > button { border-radius: ${R}px; }
button.image-button { min-width: ${btnMinH}px; padding-left: ${s.controlPaddingY}px; padding-right: ${s.controlPaddingY}px; }
windowcontrols > button, windowcontrols > button.image-button { min-width: ${s.controlHeight - 2 * Math.round(reserve[0])}px; min-height: ${s.controlHeight - 2 * Math.round(reserve[0])}px; padding: 0; margin: 0 ${s.xxs}px; border-radius: ${r}px; }
windowcontrols > button > image { background: none; padding: 0; border-radius: 0; }
.linked > button, .linked > button:first-child, .linked > button:last-child, .linked > entry, .linked > entry:first-child, .linked > entry:last-child, .linked > spinbutton, .linked > spinbutton:first-child, .linked > spinbutton:last-child, .linked > menubutton > button, .linked > dropdown > button { border-radius: ${R}px; }
.linked:not(.vertical) > button:not(:first-child):not(.combo), .linked:not(.vertical) > menubutton:not(:first-child) > button, .linked:not(.vertical) > entry:not(:first-child), .linked:not(.vertical) > spinbutton:not(:first-child), .linked:not(.vertical) > dropdown:not(:first-child), .linked:not(.vertical) > combobox:not(:first-child) { margin-left: ${s.md}px; }
.linked.vertical > button:not(:first-child), .linked.vertical > menubutton:not(:first-child) > button, .linked.vertical > entry:not(:first-child), .linked.vertical > spinbutton:not(:first-child), .linked.vertical > dropdown:not(:first-child), .linked.vertical > combobox:not(:first-child) { margin-top: ${s.md}px; }
splitbutton, toggle-group, toggle-group > toggle, toggle-group.round, toggle-group.round toggle { border-radius: ${R}px; }
toggle-group.flat { background: transparent; box-shadow: none; }
splitbutton > button, splitbutton > button:hover, splitbutton > button:focus-visible, splitbutton > button:checked, splitbutton > button:active, splitbutton > button:disabled { border-right-width: 0; border-top-right-radius: 0; border-bottom-right-radius: 0; }
splitbutton > menubutton > button { border-top-left-radius: 0; border-bottom-left-radius: 0; }
splitbutton > separator { min-width: 0; background: transparent; }
colorswatch, colorswatch > overlay, colorswatch.top, colorswatch.top > overlay, colorswatch.bottom, colorswatch.bottom > overlay, colorswatch.left, colorswatch.right, colorswatch#add-color-button > overlay, button.color > colorswatch:only-child, button.color > colorswatch:only-child > overlay { border-radius: ${r}px; }
menubutton > button > box > arrow, dropdown arrow, combobox arrow, expander-widget > title > expander { color: var(--om-fg-darker-12); }

/* Inputs: bordered at rest */
entry, spinbutton, passwordentry, searchentry, .entry { min-height: ${entryH}px; padding: 0 ${s.controlPaddingX}px; border-radius: ${R}px; background: var(--om-normal-fill); color: var(--om-fg); caret-color: var(--om-fg); ${bNormal} }
headerbar entry { padding: 0 ${s.md}px; }
headerbar entry + label, headerbar label + entry { margin-left: ${s.md}px; }
entry:hover, spinbutton:hover, searchentry:hover, passwordentry:hover, .entry:hover { background: var(--om-hover-fill); ${bHover} }
entry:focus-within, spinbutton:focus-within, searchentry:focus-within, passwordentry:focus-within, .entry:focus-within { background: var(--om-focus-fill); ${bFocus} }
entry:disabled, spinbutton:disabled { color: var(--om-faint); }
text > placeholder, entry > text > placeholder, entry placeholder { color: var(--om-faint); opacity: 1; }
entry image, searchentry image { color: var(--om-dim); }
entry button, passwordentry button, searchentry button, row.entry button,
entry button:hover, entry button:focus-visible, entry button:active, entry button:disabled,
passwordentry button:hover, passwordentry button:focus-visible, passwordentry button:active, passwordentry button:disabled,
searchentry button:hover, searchentry button:focus-visible, searchentry button:active, searchentry button:disabled,
row.entry button:hover, row.entry button:focus-visible, row.entry button:active, row.entry button:disabled { border: none; border-image: none; background: transparent; min-height: 0; padding: 0 ${s.sm}px; }
entry button:hover, passwordentry button:hover, searchentry button:hover, row.entry button:hover { background: var(--om-hover-fill); }
entry button:active, passwordentry button:active, searchentry button:active, row.entry button:active { background: var(--om-pressed); }
spinbutton { padding: 0; }
spinbutton > text { padding: 0 ${s.controlPaddingX}px; border: none; background: transparent; }
spinbutton.vertical > text { padding: ${s.controlPaddingY}px ${s.xs}px; min-height: ${entryH}px; }
spinbutton > button, spinbutton > button.image-button,
spinbutton > button:hover, spinbutton > button:focus-visible, spinbutton > button:active, spinbutton > button:checked, spinbutton > button:disabled,
spinbutton > button.image-button:hover, spinbutton > button.image-button:focus-visible, spinbutton > button.image-button:active, spinbutton > button.image-button:checked, spinbutton > button.image-button:disabled { border: none; border-image: none; background: transparent; min-width: ${s.controlHeight - 2 * nb - 2}px; min-height: 0; padding: 0; border-radius: ${r}px; margin: ${nb}px; }
spinbutton.vertical > button, spinbutton.vertical > button.image-button { min-width: ${s.controlHeight - 2 * nb - 2}px; min-height: ${s.controlHeight - 2 * nb - 2}px; }
spinbutton > button:hover, spinbutton > button.image-button:hover { background: var(--om-hover-fill); }
spinbutton > button:active, spinbutton > button.image-button:active { background: var(--om-pressed); }
combobox, combobox > box.linked { border: none; background: transparent; }
combobox > box.linked:not(.vertical) > button.combo:not(:first-child), combobox > .linked:not(.vertical) > button.combo:not(:first-child) { margin-left: 0; }
combobox > box.linked > entry:not(:only-child), combobox > .linked > entry:not(:only-child) { border-top-right-radius: 0; border-bottom-right-radius: 0; }
combobox > box.linked > entry:focus-within + button.combo, combobox > .linked > entry:focus-within + button.combo { background: var(--om-focus-fill); ${bFocus} }
combobox > box.linked > entry + button.combo, combobox > box.linked > entry + button.combo:hover, combobox > box.linked > entry + button.combo:focus-visible, combobox > box.linked > entry + button.combo:checked, combobox > box.linked > entry + button.combo:active, combobox > box.linked > entry + button.combo:disabled,
combobox > box.linked > entry:focus-within + button.combo, combobox > box.linked > entry:focus-within + button.combo:hover, combobox > box.linked > entry:focus-within + button.combo:focus-visible, combobox > box.linked > entry:focus-within + button.combo:checked, combobox > box.linked > entry:focus-within + button.combo:active,
combobox > .linked > entry + button.combo, combobox > .linked > entry + button.combo:hover, combobox > .linked > entry + button.combo:focus-visible, combobox > .linked > entry + button.combo:checked, combobox > .linked > entry + button.combo:active, combobox > .linked > entry + button.combo:disabled,
combobox > .linked > entry:focus-within + button.combo, combobox > .linked > entry:focus-within + button.combo:hover, combobox > .linked > entry:focus-within + button.combo:focus-visible, combobox > .linked > entry:focus-within + button.combo:checked, combobox > .linked > entry:focus-within + button.combo:active { border-left-width: 0; border-top-left-radius: 0; border-bottom-left-radius: 0; }
textview, textview > text { background: transparent; color: var(--om-fg); caret-color: var(--om-fg); }
textview.view, .frame > textview { background: var(--om-normal-fill); border-radius: ${R}px; ${bNormal} padding: ${s.controlPaddingY}px ${s.controlPaddingX}px; }
textview.view:focus-within, textview.view:focus, .frame > textview:focus-within, .frame > textview:focus { background: var(--om-focus-fill); ${bFocus} }
frame textview.view, frame textview.view:focus-within, frame textview.view:focus,
list.boxed-list textview.view, list.boxed-list textview.view:focus-within, list.boxed-list textview.view:focus,
.card textview.view, .card textview.view:focus-within, .card textview.view:focus { border: none; border-image: none; border-radius: 0; }

/* Switch, Check, Radio */
switch { min-width: ${trackW - 2 * nb}px; min-height: ${trackH - 2 * nb}px; padding: 0; border-radius: ${swR}px; background: var(--om-normal-fill); border: ${nb}px solid var(--om-normal-border); border-image: none; }
switch:checked { background: var(--om-selected-fill); border-color: ${selBorderCss}; }
switch > slider { min-width: ${knob}px; min-height: ${knob}px; margin: ${Math.max(0, knobInset - nb)}px; border-radius: ${knobR}px; background: var(--om-knob-off); border: none; }
switch:checked > slider { background: var(--om-selected-text); }
switch > image { color: transparent; }
switch:hover, switch:focus-visible { outline: 1px solid var(--om-hover-border); outline-offset: ${swRingOffset}px; }
switch:disabled { opacity: 0.5; }

check, radio { min-width: ${box - 2 * nb}px; min-height: ${box - 2 * nb}px; margin: 0 ${s.rowGap}px 0 0; padding: 0; background: var(--om-normal-fill); color: var(--om-accent); -gtk-icon-size: ${Math.round(box * 0.85)}px; border: ${nb}px solid var(--om-normal-border); border-image: none; border-radius: ${r}px; }
radio { border-radius: 50%; }
check:checked, radio:checked, check:indeterminate { background: var(--om-selected-fill); border-color: ${chkBorderCss}; color: var(--om-accent); }
check:hover, radio:hover, checkbutton:hover check, checkbutton:hover radio, checkbutton:focus-visible check, checkbutton:focus-visible radio { background: var(--om-hover-fill); border-color: var(--om-hover-border); }
check:disabled, radio:disabled { background: transparent; color: var(--om-faint); border-color: var(--om-track); }
checkbutton { padding: 0; border-radius: ${r}px; }
checkbutton > label { margin-left: 0; }

/* Scale, ProgressBar, Scrollbar */
scale { padding: ${Math.floor((Math.max(space(22), sliderKnob + s.md) - sliderTrack) / 2)}px ${Math.floor(sliderKnob / 2)}px; min-height: ${sliderTrack}px; }
scale > trough { min-height: ${sliderTrack}px; min-width: ${sliderTrack}px; border-radius: ${Math.floor(sliderTrack / 2)}px; background: var(--om-selected-fill); border: none; }
scale > trough > highlight { background: var(--om-fg); border-radius: ${Math.floor(sliderTrack / 2)}px; border: none; margin: 0; min-height: ${sliderTrack}px; }
scale > trough > fill { background: transparent; }
scale > trough > slider { min-width: ${sliderKnob - 2 * ring}px; min-height: ${sliderKnob - 2 * ring}px; margin: -${Math.floor((sliderKnob - sliderTrack) / 2)}px; border-radius: 50%; background: var(--om-fg); border: ${ring}px solid var(--om-popup-bg); }
scale > marks > mark > indicator { background: var(--om-popup-bg); min-width: ${Math.max(1, space(2))}px; min-height: ${sliderTrack + space(4)}px; }
scale value { color: var(--om-dim); font-size: ${f.bodySmall}px; }

progressbar > trough, levelbar > trough { min-height: ${s.meterThickness}px; border-radius: ${meterR}px; background: var(--om-track); border: none; padding: 0; }
progressbar > trough > progress, progressbar > trough > progress.left, progressbar > trough > progress.right, progressbar > trough > progress.top, progressbar > trough > progress.bottom { min-height: ${s.meterThickness}px; border-radius: ${meterR}px; background: var(--om-accent); border: none; margin: 0; }
levelbar > trough > block { border: none; border-radius: ${meterR}px; }
levelbar > trough > block.filled { background: var(--om-fg); border-radius: ${meterR}px; }
levelbar > trough > block.empty { background: transparent; }
levelbar > trough > block.low { background: var(--om-warning); }
levelbar > trough > block.high, levelbar > trough > block.full { background: var(--om-success); }
progressbar > text { color: var(--om-dim); font-size: ${f.caption}px; }

scrollbar { background: transparent; border: none; }
scrollbar > range > trough { background: var(--om-track); border-radius: ${r}px; min-width: ${s.scrollbarThickness}px; min-height: ${s.scrollbarThickness}px; }
scrollbar > range > trough > slider { background: var(--om-normal-border); border-radius: ${r}px; min-width: ${s.scrollbarThickness}px; min-height: ${s.scrollbarThickness}px; margin: 0; border: none; }
scrollbar.vertical > range > trough > slider { min-height: ${Math.max(s.scrollbarThickness, space(24))}px; }
scrollbar.horizontal > range > trough > slider { min-width: ${Math.max(s.scrollbarThickness, space(24))}px; }
scrollbar > range > trough > slider:hover, scrollbar > range > trough > slider:active { background: var(--om-dim); }
scrollbar.overlay-indicator:not(.hovering) > range > trough { background: transparent; }
scrollbar.overlay-indicator.vertical:not(.hovering) > range > trough > slider { min-width: ${Math.max(2, Math.floor(s.scrollbarThickness / 2))}px; }
scrollbar.overlay-indicator.horizontal:not(.hovering) > range > trough > slider { min-height: ${Math.max(2, Math.floor(s.scrollbarThickness / 2))}px; }

/* Layer 3: Lists, Menus, Tabs, Sidebars, Calendar */
list, listview, columnview, gridview, treeview { background: transparent; color: var(--om-fg); border: none; }
list.boxed-list, listview.boxed-list, list.content, list.boxed-list-separate > row { background: var(--om-normal-fill); color: var(--om-fg); border-radius: ${R}px; ${bPlain} }
list > row, listview > row, gridview > child, columnview > listview > row, flowbox > flowboxchild { border-radius: ${R}px; padding: 0; min-height: ${s.popupRowHeight}px; background: transparent; border: none; }
list.boxed-list > row, list.boxed-list > row:first-child, list.boxed-list > row:last-child, list.boxed-list > row:only-child, list.content > row, list.content > row:first-child, list.content > row:last-child, list.content > row:only-child { border-radius: 0; border-bottom: 1px solid var(--om-track); padding: ${s.md}px ${s.rowPaddingX}px; }
list.boxed-list > row:last-child, list.content > row:last-child { border-bottom: none; }
list.boxed-list > row.entry, list.content > row.entry { margin: ${s.xxs}px 0; ${bNone} }
list.boxed-list > row.entry:hover, list.content > row.entry:hover { ${bHover} }
list.boxed-list > row.entry:focus-within, list.content > row.entry:focus-within { ${bFocus} }
list > row:hover, listview > row:hover, gridview > child:hover, flowbox > flowboxchild:hover, list > row:focus-visible, listview > row:focus-visible, gridview > child:focus-visible, flowbox > flowboxchild:focus-visible { background: var(--om-hover-fill); }
list > row:selected, listview > row:selected, gridview > child:selected, flowbox > flowboxchild:selected, columnview > listview > row:selected { background: var(--om-selected-fill); color: var(--om-selected-text); }
list > row:active, listview > row:active, flowbox > flowboxchild:active { background: var(--om-pressed); }
row.expander list.nested { background: transparent; }
row.expander list.nested > row { border: none; }
row .title, row label.title { font-weight: normal; font-size: ${f.body}px; }
row.property .subtitle { color: var(--om-fg); }
row.property .title { color: var(--om-dim); }
preferencesgroup > box > label.heading, .preferences-group-title, stacksidebar row label { font-size: ${f.caption}px; }
preferencesgroup .header label.heading, preferencesgroup .header .heading, preferencesgroup > box > box > label.heading { color: var(--om-dim); font-weight: bold; font-size: ${f.caption}px; }
columnview > header > button { background: transparent; border: none; border-image: none; color: var(--om-dim); font-weight: bold; font-size: ${f.caption}px; border-bottom: 1px solid var(--om-track); }
columnview > header > button:hover { background: var(--om-hover-fill); color: var(--om-fg); }

popover.menu modelbutton, popover.menu menuitem, popover modelbutton { min-height: ${s.popupRowHeight}px; padding: 0 ${s.controlPaddingX}px; border-radius: ${R}px; color: var(--om-popup-fg); background: transparent; }
popover.menu modelbutton:hover, popover.menu modelbutton:selected, popover.menu modelbutton:focus-visible, popover modelbutton:hover, popover.menu menuitem:hover { background: var(--om-accent-fill); color: var(--om-hover-text); }
popover.menu modelbutton:active { background: var(--om-pressed); }
popover.menu check, popover.menu radio { background: transparent; border: none; border-image: none; color: var(--om-accent); }
popover.menu separator { margin: ${s.xxs}px 0; }
popover.menu accelerator, modelbutton accelerator { color: var(--om-dim); }
dropdown > popover listview > row, combobox popover row { min-height: ${s.popupRowHeight}px; padding: 0 ${s.controlPaddingX}px; border-radius: ${R}px; }
dropdown > popover listview > row:selected { background: transparent; color: var(--om-popup-fg); }
dropdown > popover listview > row:hover, dropdown > popover listview > row:focus-visible { background: var(--om-accent-fill); }
dropdown > button, combobox > button, combobox > box > button.combo { min-height: ${entryH}px; padding: 0 ${s.controlGap}px 0 ${s.controlPaddingX}px; }
dropdown > button:checked, combobox > button:checked, combobox > box > button.combo:checked, dropdown > button:checked:hover, combobox > button:checked:hover, combobox > box > button.combo:checked:hover { background: var(--om-focus-fill); color: var(--om-fg); font-weight: normal; ${bFocus} }
dropdown:disabled arrow, combobox:disabled arrow { color: var(--om-faint); }
dropdown > popover check, dropdown > popover row image { color: var(--om-accent); }

notebook, notebook.frame, notebook > header, notebook > stack { background: transparent; border: none; padding: 0; }
notebook > header.top { border-bottom: 1px solid var(--om-track); }
notebook > header.bottom { border-top: 1px solid var(--om-track); }
notebook > header.left { border-right: 1px solid var(--om-track); }
notebook > header.right { border-left: 1px solid var(--om-track); }
notebook > header > tabs { margin: 0; padding: 0; }
notebook > header > tabs > tab, stackswitcher > button, stackswitcher > button:active, stackswitcher > button:disabled, headerbar stackswitcher > button:not(.suggested-action):not(.destructive-action), headerbar stackswitcher > button:not(.suggested-action):not(.destructive-action):active, headerbar stackswitcher > button:not(.suggested-action):not(.destructive-action):disabled, viewswitcher button, viewswitcher button:active, viewswitcher button:disabled, headerbar viewswitcher button:not(.suggested-action):not(.destructive-action), headerbar viewswitcher button:not(.suggested-action):not(.destructive-action):active, headerbar viewswitcher button:not(.suggested-action):not(.destructive-action):disabled, inline-view-switcher > toggle-group > toggle, inline-view-switcher > toggle-group > toggle:active, inline-view-switcher > toggle-group > toggle:disabled, toggle-group.flat > toggle, toggle-group.flat > toggle:active, toggle-group.flat > toggle:disabled, tabbar tab { padding: ${s.controlPaddingY}px ${s.controlPaddingX}px; margin: 0 ${s.xxs}px 0 0; border-radius: ${r}px; background: transparent; color: var(--om-dim); border: none; border-image: none; box-shadow: none; outline: none; min-height: 0; }
notebook > header > tabs > tab:hover, stackswitcher > button:hover, headerbar stackswitcher > button:not(.suggested-action):not(.destructive-action):hover, headerbar stackswitcher > button:not(.suggested-action):not(.destructive-action):focus-visible, viewswitcher button:hover, headerbar viewswitcher button:not(.suggested-action):not(.destructive-action):hover, headerbar viewswitcher button:not(.suggested-action):not(.destructive-action):focus-visible, inline-view-switcher > toggle-group > toggle:hover, inline-view-switcher > toggle-group > toggle:focus-visible, toggle-group.flat > toggle:hover, toggle-group.flat > toggle:focus-visible, tabbar tab:hover { background: var(--om-hover-fill); color: var(--om-fg); border: none; border-image: none; box-shadow: none; outline: none; }
notebook > header > tabs > tab:checked, stackswitcher > button:checked, stackswitcher > button.toggle:checked, stackswitcher > button:checked:hover, stackswitcher > button:checked:focus-visible, headerbar stackswitcher > button:not(.suggested-action):not(.destructive-action):checked, headerbar stackswitcher > button:not(.suggested-action):not(.destructive-action):checked:hover, headerbar stackswitcher > button:not(.suggested-action):not(.destructive-action):checked:focus-visible, viewswitcher button:checked, viewswitcher button.flat:checked, viewswitcher button:checked:hover, viewswitcher button:checked:focus-visible, headerbar viewswitcher button:not(.suggested-action):not(.destructive-action):checked, headerbar viewswitcher button:not(.suggested-action):not(.destructive-action):checked:hover, headerbar viewswitcher button:not(.suggested-action):not(.destructive-action):checked:focus-visible, toolbarview > .bottom-bar viewswitcher button:not(.suggested-action):not(.destructive-action):checked, toolbarview > .bottom-bar viewswitcher button:not(.suggested-action):not(.destructive-action):checked:hover, toolbarview > .bottom-bar viewswitcher button:not(.suggested-action):not(.destructive-action):checked:focus-visible, inline-view-switcher > toggle-group > toggle:checked, inline-view-switcher > toggle-group > toggle:checked:hover, inline-view-switcher > toggle-group > toggle:checked:focus-visible, toggle-group.flat > toggle:checked, toggle-group.flat > toggle:checked:hover, toggle-group.flat > toggle:checked:focus-visible, tabbar tab:selected { color: var(--om-selected-text); font-weight: bold; background: transparent; border: none; border-image: none; outline: none; box-shadow: inset 0 -${s.xxs}px var(--om-accent); }

.navigation-sidebar > row, stacksidebar row, placessidebar row { min-height: ${s.popupRowHeight}px; padding: 0 ${s.controlPaddingX}px; border-radius: ${R}px; }
.navigation-sidebar > child, .navigation-sidebar > flowboxchild { border-radius: ${R}px; }
.navigation-sidebar > row:selected, .navigation-sidebar > row:selected .title, .navigation-sidebar > row:selected label, stacksidebar row:selected, stacksidebar row:selected label, placessidebar row:selected, placessidebar row:selected label { background: var(--om-selected-fill); color: var(--om-selected-text); font-weight: bold; }
.navigation-sidebar > row:selected .title, .navigation-sidebar > row:selected label, stacksidebar row:selected label, placessidebar row:selected label { background: transparent; }

calendar { color: var(--om-fg); border: 1px solid var(--om-normal-border); border-radius: ${R}px; }
calendar > header { border: none; }
calendar > grid > label { border-radius: ${r}px; }
calendar > grid > label.today { color: var(--om-accent); font-weight: bold; box-shadow: none; }
calendar > grid > label:selected { background: var(--om-selected-fill); color: var(--om-selected-text); border-radius: ${r}px; }
spinner { color: var(--om-fg); }
statuspage > scrolledwindow > viewport > box > clamp > box > .title { font-size: ${f.heading}px; }
statuspage .description { color: var(--om-dim); }
avatar { background: var(--om-selected-fill); color: var(--om-fg); border-radius: ${R}px; }
label.osd, .osd, button.osd, .toolbar.osd, video image.osd, searchbar > revealer > box .close { background: var(--om-popup-bg); color: var(--om-popup-fg); border-radius: ${R}px; }
checkbutton.grouped, checkbutton.selection-mode, checkbutton.selection-mode check, checkbutton.selection-mode radio, shortcut-label, shortcut-label .keycap, tabbar tab button.image-button, dnd tab, dnd tab button.image-button, tabthumbnail, tabthumbnail .card picture, tabthumbnail button, tabthumbnail button > image, view-switcher-sidebar .indicator, indicatorbin > indicator, indicatorbin > mask, .view:selected, .view:selected:focus, textview > text:selected, iconview:selected, window.about .main-page .app-version, dialog.about .main-page .app-version { border-radius: ${r}px; }
menubar > item:hover, menubar > item:selected { background: var(--om-hover-fill); border-radius: ${R}px; }

/* libomarchy-gtk-1 kit widget guards (prevent PRIORITY_USER rules from clobbering Omarchy* widgets) */
omarchy-text-field > text, omarchy-number-field text, omarchy-text-area textview, omarchy-text-area textview > text, omarchy-password-field > text, omarchy-search-field > text { background: transparent; color: var(--om-fg); caret-color: var(--om-fg); font-size: ${f.body}px; padding: 0; border: none; border-image: none; min-height: 0; }
omarchy-text-field > text > placeholder, omarchy-password-field > text > placeholder, omarchy-search-field > text > placeholder, omarchy-text-area placeholder { color: var(--om-faint); }
omarchy-text-field selection, omarchy-number-field selection, omarchy-text-area selection, omarchy-password-field selection, omarchy-search-field selection { background-color: var(--om-selection); color: var(--om-fg); }
omarchy-number-field text { color: var(--om-fg); }
omarchy-popup, popover.omarchy-popup > contents { background: transparent; border: none; border-image: none; padding: 0; border-radius: 0; }
popover.omarchy-popup { background: transparent; }
popover.omarchy-popup > arrow { background: transparent; border: none; border-image: none; min-height: 0; min-width: 0; }
`;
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
    return {
        ...b,
        background: lerpRgbaHex(a.background, b.background, f),
        text: lerpRgbaHex(a.text, b.text, f),
        border: lerpBorder(a.border, b.border, f),
        ...(b.scrim ? {scrim: lerpRgbaHex(a.scrim, b.scrim, f)} : {}),
        ...(b.selectedBackground
            ? {selectedBackground: lerpRgbaHex(a.selectedBackground, b.selectedBackground, f)}
            : {}),
        ...(b.selectedText
            ? {selectedText: lerpRgbaHex(a.selectedText, b.selectedText, f)}
            : {}),
    };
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

const DEFAULT_STRINGS = {
    'common.cancel': 'Cancel',
    'common.confirm': 'Confirm',
    'common.search': 'Search...',
};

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
        mode: tk.mode === 'light' ? 'light' : 'dark',
        radius: Math.max(0, Math.round(tk.radius || 0)),
        reduceMotion: Boolean(tk.reduceMotion),
        fontFamily: tk.font?.resolvedFamily || 'monospace',
        foregroundHex: rgbaHex(parseColor(tk.palette.foreground)),
        accentHex: rgbaHex(parseColor(tk.palette.accent)),
        urgentHex: rgbaHex(parseColor(tk.palette.urgent)),
        successHex: rgbaHex(parseColor(tk.palette.success)),
        spacing: {
            xxs: sp.xxs ?? DEFAULT_SPACING.xxs,
            xs: sp.xs ?? DEFAULT_SPACING.xs,
            sm: sp.sm ?? DEFAULT_SPACING.sm,
            md: sp.md ?? DEFAULT_SPACING.md,
            lg: sp.lg ?? DEFAULT_SPACING.lg,
            labelGap: sp.labelGap ?? DEFAULT_SPACING.labelGap,
            controlGap: sp.controlGap ?? DEFAULT_SPACING.controlGap,
            rowGap: sp.rowGap ?? DEFAULT_SPACING.rowGap,
            rowPaddingX: sp.rowPaddingX ?? DEFAULT_SPACING.rowPaddingX,
            panelGap: sp.panelGap ?? DEFAULT_SPACING.panelGap,
            panelPadding: sp.panelPadding ?? DEFAULT_SPACING.panelPadding,
            popupPadding: sp.popupPadding ?? DEFAULT_SPACING.popupPadding,
        },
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
        this._nativeTheme = null;
        this._nativeChangedId = 0;
        this._colorsProvider = null;
        this._structureProvider = null;
        this._watchProc = null;
        this._watchCancel = null;
        this._hyprCancel = null;
        this._hyprStream = null;
    }

    init(fallbackCssPath, nativeOmarchy = null) {
        const display = Gdk.Display.get_default();

        // 1. Prefer omarchy-ui's native libomarchy-gtk-1 (via GObject Introspection) when installed
        if (nativeOmarchy && typeof nativeOmarchy.init === 'function') {
            this._nativeTheme = nativeOmarchy.init();
            this._syncFromNative();
            this._nativeChangedId = this._nativeTheme.connect('changed', () => {
                this._syncFromNative();
                this._emit();
            });
            return this.state;
        }

        // 2. Prefer canonical `omarchy-theme` CLI from omarchy-ui when available
        const omarchyThemeBin = findOmarchyThemeBinary();
        if (omarchyThemeBin && this._initCanonical(omarchyThemeBin)) {
            return this.state;
        }

        // 3. Fallback: standalone TOML/Hyprland/fontconfig resolver + file watches
        this._reloadFallback(false);
        this._watchFallback();

        // 4. Last-resort static baseline CSS if no live or pinned theme resolved
        if (!this._targetState) {
            const baseProvider = new Gtk.CssProvider();
            try {
                baseProvider.load_from_path(fallbackCssPath);
                if (display) {
                    Gtk.StyleContext.add_provider_for_display(
                        display,
                        baseProvider,
                        Gtk.STYLE_PROVIDER_PRIORITY_SETTINGS
                    );
                }
            } catch (e) {
                logError(e, `Failed to load stylesheet from: ${fallbackCssPath}`);
            }
        }
        return this.state;
    }

    _ensureProviders() {
        if (this._structureProvider && this._colorsProvider) return;
        const display = Gdk.Display.get_default();
        this._structureProvider = new Gtk.CssProvider();
        this._colorsProvider = new Gtk.CssProvider();
        if (display) {
            // Same priority as omarchy-ui (gtk/src/omarchy-css.c): above Adwaita, below app/user CSS.
            Gtk.StyleContext.add_provider_for_display(
                display,
                this._structureProvider,
                Gtk.STYLE_PROVIDER_PRIORITY_SETTINGS
            );
            Gtk.StyleContext.add_provider_for_display(
                display,
                this._colorsProvider,
                Gtk.STYLE_PROVIDER_PRIORITY_SETTINGS
            );
        }
    }

    get state() {
        return (
            this._current || {
                source: 'bundled-css',
                revision: 0,
                themeName: 'tokyo-night',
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

    dispose() {
        this._stopFade();
        if (this._nativeTheme && this._nativeChangedId) {
            this._nativeTheme.disconnect(this._nativeChangedId);
            this._nativeChangedId = 0;
        }
        if (this._coalesceId) {
            GLib.source_remove(this._coalesceId);
            this._coalesceId = 0;
        }
        if (this._hyprCancel) {
            this._hyprCancel.cancel();
            this._hyprCancel = null;
        }
        this._hyprStream = null;
        if (this._watchCancel) {
            this._watchCancel.cancel();
            this._watchCancel = null;
        }
        if (this._watchProc) {
            try {
                this._watchProc.force_exit();
            } catch {
                // Ignore exited process
            }
            this._watchProc = null;
        }
        for (const m of this._monitors) m.cancel();
        this._monitors = [];
        if (this._themeDirMonitor) {
            this._themeDirMonitor.cancel();
            this._themeDirMonitor = null;
        }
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

    _syncFromNative() {
        const t = this._nativeTheme;
        const fg = t.get_color('palette.foreground');
        const accent = t.get_color('palette.accent');
        const urgent = t.get_color('palette.urgent');
        const success = t.get_color('palette.success');
        const toHex = (rgba, fb) =>
            rgba
                ? rgbaHex({
                      r: rgba.red * 255,
                      g: rgba.green * 255,
                      b: rgba.blue * 255,
                      a: rgba.alpha,
                  })
                : fb;
        const family =
            typeof t.get_font_family === 'function'
                ? t.get_font_family()
                : null;
        const sp = (name, fb) =>
            typeof t.get_spacing === 'function'
                ? (t.get_spacing(name) || fb)
                : fb;
        const tr = (key, fb) =>
            typeof t.translate === 'function'
                ? (t.translate(key, fb) || fb)
                : fb;
        this._current = {
            source: 'libomarchy-gtk-1',
            revision: Number(t.revision || 0),
            themeName: t.theme_name || 'live',
            mode: t.dark ? 'dark' : 'light',
            radius: t.radius ?? 0,
            reduceMotion: Boolean(t.reduce_motion),
            fontFamily: family || 'monospace',
            foregroundHex: toHex(fg, '#cacccc'),
            accentHex: toHex(accent, '#cacccc'),
            urgentHex: toHex(urgent, '#a55555'),
            successHex: toHex(success, '#7f9f6f'),
            spacing: {
                xxs: sp('xxs', DEFAULT_SPACING.xxs),
                xs: sp('xs', DEFAULT_SPACING.xs),
                sm: sp('sm', DEFAULT_SPACING.sm),
                md: sp('md', DEFAULT_SPACING.md),
                lg: sp('lg', DEFAULT_SPACING.lg),
                labelGap: sp('labelGap', DEFAULT_SPACING.labelGap),
                controlGap: sp('controlGap', DEFAULT_SPACING.controlGap),
                rowGap: sp('rowGap', DEFAULT_SPACING.rowGap),
                rowPaddingX: sp('rowPaddingX', DEFAULT_SPACING.rowPaddingX),
                panelGap: sp('panelGap', DEFAULT_SPACING.panelGap),
                panelPadding: sp('panelPadding', DEFAULT_SPACING.panelPadding),
                popupPadding: sp('popupPadding', DEFAULT_SPACING.popupPadding),
            },
            strings: {
                'common.cancel': tr('common.cancel', DEFAULT_STRINGS['common.cancel']),
                'common.confirm': tr('common.confirm', DEFAULT_STRINGS['common.confirm']),
                'common.search': tr('common.search', DEFAULT_STRINGS['common.search']),
            },
        };
    }

    _initCanonical(binPath) {
        const initialRaw = runStdout([binPath, '--state']);
        if (!initialRaw) return false;
        try {
            const initialState = JSON.parse(initialRaw);
            this._applyState(initialState, 'omarchy-theme', false);
        } catch (e) {
            logError(e, 'Failed to parse initial omarchy-theme --state output');
            return false;
        }

        try {
            this._watchCancel = new Gio.Cancellable();
            this._watchProc = Gio.Subprocess.new(
                [binPath, '--watch', '--state'],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE
            );
            const stream = new Gio.DataInputStream({
                base_stream: this._watchProc.get_stdout_pipe(),
            });
            let first = true;
            const readNext = () => {
                stream.read_line_async(
                    GLib.PRIORITY_DEFAULT,
                    this._watchCancel,
                    (src, res) => {
                        try {
                            const [lineBytes] = src.read_line_finish_utf8(res);
                            if (lineBytes === null) return;
                            const trimmed = lineBytes.trim();
                            if (trimmed) {
                                if (first) {
                                    first = false;
                                } else {
                                    try {
                                        const nextState = JSON.parse(trimmed);
                                        this._applyState(nextState, 'omarchy-theme', true);
                                    } catch (err) {
                                        logError(err, 'Failed to parse omarchy-theme watch line');
                                    }
                                }
                            }
                            readNext();
                        } catch (err) {
                            if (!err.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED)) {
                                logError(err, 'omarchy-theme watch stream ended');
                            }
                        }
                    }
                );
            };
            readNext();
        } catch (e) {
            logError(e, 'Failed to start omarchy-theme --watch --state');
        }
        return true;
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
            iconTheme: state.iconTheme || '',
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
            try {
                this._structureProvider.load_from_string(structureCss);
            } catch (e) {
                logError(e, 'Failed to apply structure CSS');
            }
        }

        this._stopFade();
        const themeDuration = Number(tk.motion?.theme ?? 280);
        const reduceMotion = Boolean(tk.reduceMotion);
        const canFade = animate && hadInitial && !reduceMotion && themeDuration > 0 && onScreen;

        if (canFade) {
            this._fromState = onScreen;
            this._fadeStartUs = GLib.get_monotonic_time();
            const curve = tk.motion?.ease || [0.25, 0.1, 0.25, 1.0];
            this._fadeId = GLib.timeout_add(GLib.PRIORITY_HIGH_IDLE + 10, 16, () => {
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
            });
        } else {
            this._paintState = state;
            this._loadColorsCss(state);
        }

        this._current = snapshotFromState(state, source, this._revision);
        this._emit();
    }

    _loadColorsCss(state) {
        try {
            this._colorsProvider.load_from_string(buildColorsCss(state));
        } catch (e) {
            logError(e, 'Failed to apply colors CSS');
        }
    }

    _reloadFallback(animate) {
        const resolved = resolveFallbackState();
        if (!resolved) {
            Adw.StyleManager.get_default().set_color_scheme(
                Adw.ColorScheme.FORCE_DARK
            );
            this._current = null;
            this._emit();
            return;
        }
        const source = GLib.getenv('OMARCHY_UI_THEME_DIR') ? 'fixture' : 'live-toml';
        this._applyState(resolved, source, animate);
    }

    _armThemeDirWatch(scheduleReload) {
        if (this._themeDirMonitor) {
            this._themeDirMonitor.cancel();
            this._themeDirMonitor = null;
        }
        const home = GLib.get_home_dir();
        const themeDir =
            GLib.getenv('OMARCHY_UI_THEME_DIR') ||
            GLib.build_filenamev([home, '.local', 'state', 'omarchy', 'current', 'theme']);
        if (!GLib.file_test(themeDir, GLib.FileTest.IS_DIR)) return;
        try {
            this._themeDirMonitor = Gio.File.new_for_path(themeDir).monitor_directory(
                Gio.FileMonitorFlags.NONE,
                null
            );
            this._themeDirMonitor.connect('changed', () => scheduleReload());
        } catch {
            // Ignore unwatcheable optional directory
        }
    }

    _watchFallback() {
        const home = GLib.get_home_dir();
        const pinnedDir = GLib.getenv('OMARCHY_UI_THEME_DIR');
        const stateHome =
            GLib.getenv('XDG_STATE_HOME') ||
            GLib.build_filenamev([home, '.local', 'state']);
        const configHome =
            GLib.getenv('XDG_CONFIG_HOME') ||
            GLib.build_filenamev([home, '.config']);
        const watchDirs = pinnedDir
            ? [pinnedDir]
            : [
                  GLib.build_filenamev([stateHome, 'omarchy', 'current']),
                  GLib.build_filenamev([configHome, 'omarchy']),
                  GLib.build_filenamev([configHome, 'fontconfig']),
                  GLib.build_filenamev([configHome, 'hypr']),
                  GLib.build_filenamev([stateHome, 'omarchy', 'toggles', 'hypr']),
              ];

        const scheduleReload = (rearmTheme = false) => {
            if (this._coalesceId) GLib.source_remove(this._coalesceId);
            this._coalesceId = GLib.timeout_add(
                GLib.PRIORITY_DEFAULT,
                150,
                () => {
                    this._coalesceId = 0;
                    if (rearmTheme) this._armThemeDirWatch(() => scheduleReload(false));
                    this._reloadFallback(true);
                    return GLib.SOURCE_REMOVE;
                }
            );
        };

        for (const dir of watchDirs) {
            if (!GLib.file_test(dir, GLib.FileTest.IS_DIR)) continue;
            try {
                const isCurrent = !pinnedDir && dir.endsWith('/current');
                const monitor = Gio.File.new_for_path(dir).monitor_directory(
                    Gio.FileMonitorFlags.NONE,
                    null
                );
                monitor.connect('changed', () => scheduleReload(isCurrent));
                this._monitors.push(monitor);
            } catch {
                // Ignore unwatcheable optional directories
            }
        }
        if (!pinnedDir) {
            this._armThemeDirWatch(() => scheduleReload(false));
            const sock2 = hyprSocketPath('.socket2.sock');
            if (sock2) {
                try {
                    this._hyprCancel = new Gio.Cancellable();
                    const client = new Gio.SocketClient();
                    const conn = client.connect(
                        Gio.UnixSocketAddress.new(sock2),
                        this._hyprCancel
                    );
                    this._hyprStream = new Gio.DataInputStream({
                        base_stream: conn.get_input_stream(),
                    });
                    const readNext = () => {
                        this._hyprStream.read_line_async(
                            GLib.PRIORITY_DEFAULT,
                            this._hyprCancel,
                            (src, res) => {
                                try {
                                    const [lineBytes] = src.read_line_finish_utf8(res);
                                    if (lineBytes === null) return;
                                    if (lineBytes.startsWith('configreloaded>>')) {
                                        scheduleReload(false);
                                    }
                                    readNext();
                                } catch (err) {
                                    if (
                                        !err.matches?.(
                                            Gio.IOErrorEnum,
                                            Gio.IOErrorEnum.CANCELLED
                                        )
                                    ) {
                                        this._hyprStream = null;
                                    }
                                }
                            }
                        );
                    };
                    readNext();
                } catch {
                    this._hyprStream = null;
                }
            }
        }
    }
}

export const themeController = new ThemeController();
