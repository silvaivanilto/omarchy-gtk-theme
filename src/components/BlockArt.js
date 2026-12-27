import GObject from 'gi://GObject';
import Gdk from 'gi://Gdk?version=4.0';
import Graphene from 'gi://Graphene?version=1.0';
import Gsk from 'gi://Gsk?version=4.0';
import Gtk from 'gi://Gtk?version=4.0';

const CELL_WIDTH = 7;
const HALF_CELL_HEIGHT = 8;

/**
 * Merge block characters (█ ▀ ▄) into maximal rectangles, in cell units (each text row is 2 units tall).
 */
export function blockArtRects(art) {
    const lines = art.replace(/^\n+|\n+$/g, '').split('\n');
    const columns = Math.max(...lines.map(l => l.length));
    const rects = [];
    let open = new Map();
    for (let y = 0; y < lines.length * 2; y++) {
        const line = lines[y >> 1];
        const inked = y % 2 === 0 ? '█▀' : '█▄';
        const next = new Map();
        for (let x = 0; x < line.length; x++) {
            if (!inked.includes(line[x])) continue;
            const start = x;
            while (x + 1 < line.length && inked.includes(line[x + 1])) x++;
            const key = `${start}:${x}`;
            // Extend the same run from the row above instead of stacking a new rectangle.
            let rect = open.get(key);
            if (rect) {
                rect.h += 1;
            } else {
                rect = {x: start, y, w: x - start + 1, h: 1};
                rects.push(rect);
            }
            next.set(key, rect);
        }
        open = next;
    }
    return {columns, rows: lines.length * 2, rects};
}

/**
 * Draws block-character art as geometry snapped to device pixels. As text, every glyph is
 * antialiased on its own, which leaves seams between cells and gaps between lines.
 */
export const BlockArt = GObject.registerClass(
    class BlockArt extends Gtk.Widget {
        constructor(art, props = {}) {
            super({accessible_role: Gtk.AccessibleRole.IMG, ...props});
            this._art = blockArtRects(art);
            this._color = new Gdk.RGBA({red: 1, green: 1, blue: 1, alpha: 1});
            this._surface = null;
            this._scaleId = 0;
        }

        setColor(css) {
            const color = new Gdk.RGBA();
            if (!color.parse(css)) return;
            this._color = color;
            this.queue_draw();
        }

        // Cell size in logical pixels that covers a whole number of device pixels: the full size,
        // or the largest one that fits `width`.
        _cell(width = -1) {
            const scale = this._surface?.get_scale() || 1;
            const full = Math.max(1, Math.round(CELL_WIDTH * scale));
            const fitting =
                width < 0 ? full : Math.floor((width * scale) / this._art.columns);
            const cw = Math.min(full, Math.max(1, fitting));
            const ch = Math.max(1, Math.round((cw * HALF_CELL_HEIGHT) / CELL_WIDTH));
            return [cw / scale, ch / scale];
        }

        vfunc_realize() {
            super.vfunc_realize();
            this._surface = this.get_native().get_surface();
            this._scaleId = this._surface.connect('notify::scale', () =>
                this.queue_resize()
            );
            this.queue_resize();
        }

        vfunc_unrealize() {
            this._surface?.disconnect(this._scaleId);
            this._surface = null;
            super.vfunc_unrealize();
        }

        vfunc_get_request_mode() {
            return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH;
        }

        vfunc_measure(orientation, forSize) {
            const {columns, rows} = this._art;
            if (orientation === Gtk.Orientation.HORIZONTAL) {
                const min = Math.ceil(columns * this._cell(0)[0]);
                return [min, Math.ceil(columns * this._cell()[0]), -1, -1];
            }
            const height = width => Math.ceil(rows * this._cell(width)[1]);
            // Without a width, the minimum is the height at the narrowest one.
            return [height(Math.max(0, forSize)), height(forSize), -1, -1];
        }

        vfunc_snapshot(snapshot) {
            const [cw, ch] = this._cell(this.get_width());
            // Center what rounding down to whole pixels leaves over.
            const x0 = Math.max(0, (this.get_width() - this._art.columns * cw) / 2);
            // GTK >= 4.24: keep edges on the device grid at any scroll offset.
            snapshot.set_snap?.(Gsk.RECT_SNAP_ROUND);
            for (const {x, y, w, h} of this._art.rects) {
                const rect = new Graphene.Rect();
                rect.init(x0 + x * cw, y * ch, w * cw, h * ch);
                snapshot.append_color(this._color, rect);
            }
        }
    }
);
