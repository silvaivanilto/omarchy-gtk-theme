// Fallback palette defaults when no colors.toml keys are present.
export const DEFAULTS = {
    foreground: {r: 0xca, g: 0xcc, b: 0xcc, a: 1},
    background: {r: 0x10, g: 0x13, b: 0x15, a: 1},
    urgent: {r: 0xa5, g: 0x55, b: 0x55, a: 1},
    success: {r: 0x7f, g: 0x9f, b: 0x6f, a: 1},
    warning: {r: 0xc0, g: 0xa0, b: 0x60, a: 1},
};

export function clamp(v, min, max) {
    return Math.min(max, Math.max(min, v));
}

export function rgbaCss(c, alphaOverride = null) {
    const a = clamp(alphaOverride === null ? c.a : alphaOverride, 0, 1);
    return `rgba(${Math.round(c.r)}, ${Math.round(c.g)}, ${Math.round(c.b)}, ${a.toFixed(4)})`;
}

export function rgbaHex(c) {
    const h = n => clamp(Math.round(n), 0, 255).toString(16).padStart(2, '0');
    return `#${h(c.r)}${h(c.g)}${h(c.b)}`;
}

export function hexRgba(c) {
    const h = n => clamp(Math.round(n), 0, 255).toString(16).padStart(2, '0');
    return `#${h(c.r)}${h(c.g)}${h(c.b)}${h(clamp(c.a, 0, 1) * 255)}`;
}

export function withAlpha(c, a) {
    return {r: c.r, g: c.g, b: c.b, a: clamp(a, 0, 1)};
}

export function mixColor(a, b, t) {
    const f = clamp(t, 0, 1);
    return {
        r: Math.round(a.r + (b.r - a.r) * f),
        g: Math.round(a.g + (b.g - a.g) * f),
        b: Math.round(a.b + (b.b - a.b) * f),
        a: (a.a ?? 1) + ((b.a ?? 1) - (a.a ?? 1)) * f,
    };
}

export function relativeLuminance(c) {
    const lin = ch => {
        const v = clamp(ch / 255, 0, 1);
        return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
    };
    return 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
}

export function contrastRatio(a, b) {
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

export function lerpRgbaHex(hexA, hexB, f) {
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

export function cubicBezier(p, x) {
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

// Qt-compatible QColor::darker(round(factor * 100)) for dark theme roles.
export function darkerColor(c, factor) {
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
        /^rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*((?:\d+(?:\.\d+)?|\.\d+))\s*\)$/i
    );
    if (rgba) {
        return {
            r: clamp(Number(rgba[1]), 0, 255),
            g: clamp(Number(rgba[2]), 0, 255),
            b: clamp(Number(rgba[3]), 0, 255),
            a: clamp(Number(rgba[4]), 0, 1),
        };
    }
    return null;
}
