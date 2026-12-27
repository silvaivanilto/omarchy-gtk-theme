#!/usr/bin/env -S gjs -m

import GObject from 'gi://GObject';
import Gio from 'gi://Gio';
import Adw from 'gi://Adw?version=1';
import System from 'system';
import GLib from 'gi://GLib';
import Gdk from 'gi://Gdk?version=4.0';
import Gtk from 'gi://Gtk?version=4.0';
import Gsk from 'gi://Gsk?version=4.0';
import Graphene from 'gi://Graphene?version=1.0';

import {MainWindow} from './components/MainWindow.js';
import {themeController} from './theme.js';

function getFallbackCssPath() {
    const scriptPath = import.meta.url.replace('file://', '');
    const scriptDir = GLib.path_get_dirname(scriptPath);
    return GLib.build_filenamev([scriptDir, 'style.css']);
}

function renderWindowToPng(win, paintable, outPath, scale) {
    const w = win.get_width();
    const h = win.get_height();
    const snap = Gtk.Snapshot.new();
    snap.scale(scale, scale);
    paintable.snapshot(snap, w, h);
    let node = snap.to_node();
    const renderer = Gsk.CairoRenderer.new();
    if (!renderer.realize_for_display(win.get_display())) {
        throw new Error('Failed to realize GskCairoRenderer');
    }
    try {
        const viewport = new Graphene.Rect();
        viewport.init(0, 0, w * scale, h * scale);
        if (!node) {
            const transparent = new Gdk.RGBA({red: 0, green: 0, blue: 0, alpha: 0});
            node = Gsk.ColorNode.new(transparent, viewport);
        }
        const texture = renderer.render_texture(node, viewport);
        texture.save_to_png(outPath);
    } finally {
        renderer.unrealize();
    }
}

function installSnapIfRequested(app, win) {
    const outPath = GLib.getenv('OMARCHY_GTK_SNAP');
    if (!outPath || !outPath.trim()) return;

    const page = GLib.getenv('OMARCHY_GTK_SNAP_PAGE');
    if (page && page.trim()) {
        win.showPage(page.trim());
    }

    const scaleRaw = Number(GLib.getenv('OMARCHY_GTK_SNAP_SCALE') || '1');
    const scale =
        Number.isFinite(scaleRaw) && scaleRaw > 0
            ? Math.min(4, Math.max(0.5, scaleRaw))
            : 1;
    // Same as the desktop sync: `automatic` cuts off glyph tops on fractional scales.
    if (!Number.isInteger(scale) && Gtk.FontRendering)
        Gtk.Settings.get_default().gtk_font_rendering = Gtk.FontRendering.MANUAL;
    const paintable = Gtk.WidgetPaintable.new(win);
    const started = GLib.get_monotonic_time();
    let mappedAt = 0;

    GLib.timeout_add(GLib.PRIORITY_DEFAULT_IDLE, 25, () => {
        if (GLib.get_monotonic_time() - started > 20 * 1_000_000) {
            printerr('OMARCHY_GTK_SNAP: window did not map within 20s\n');
            app.quit();
            return GLib.SOURCE_REMOVE;
        }
        if (!win.get_mapped() || win.get_width() <= 0) {
            mappedAt = 0;
            return GLib.SOURCE_CONTINUE;
        }
        if (!mappedAt) {
            win.set_focus(null);
            win.queue_draw();
            mappedAt = GLib.get_monotonic_time();
            return GLib.SOURCE_CONTINUE;
        }
        if (GLib.get_monotonic_time() - mappedAt < 250_000) {
            return GLib.SOURCE_CONTINUE;
        }
        try {
            renderWindowToPng(win, paintable, outPath.trim(), scale);
        } catch (e) {
            logError(e, 'OMARCHY_GTK_SNAP failed');
        }
        app.quit();
        return GLib.SOURCE_REMOVE;
    });
}

/**
 * GTK4/Adwaita Components Showcase Application
 * Omarchy styling (Tokyo Night, foreground glass, monospace, Hyprland rounding).
 */
const ComponentsApp = GObject.registerClass(
    class ComponentsApp extends Adw.Application {
        constructor() {
            super({
                application_id: 'com.omarchy.ComponentsShowcase',
                // Snapshots must not be redirected to an already running instance.
                flags: GLib.getenv('OMARCHY_GTK_SNAP')
                    ? Gio.ApplicationFlags.NON_UNIQUE
                    : Gio.ApplicationFlags.DEFAULT_FLAGS,
            });
            this._themeInitialized = false;
            this.connect('shutdown', () => themeController.dispose());
        }

        vfunc_activate() {
            // Initialize theme after a display exists (gdk_display_get_default() is non-null).
            if (!this._themeInitialized) {
                this._themeInitialized = true;
                themeController.init(getFallbackCssPath());
            }

            let win = this.active_window;
            if (!win) {
                win = new MainWindow(this);
            }
            win.present();
            installSnapIfRequested(this, win);
        }
    }
);

const app = new ComponentsApp();
const exitCode = app.run([System.programInvocationName, ...System.programArgs]);
System.exit(exitCode);
