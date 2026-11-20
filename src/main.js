#!/usr/bin/env -S gjs -m

import GObject from 'gi://GObject';
import Gio from 'gi://Gio';
import Adw from 'gi://Adw?version=1';
import System from 'system';
import GLib from 'gi://GLib';

import {MainWindow} from './components/MainWindow.js';
import {themeController} from './theme.js';

let nativeOmarchy = null;
try {
    nativeOmarchy = (await import('gi://Omarchy?version=1')).default;
} catch {
    // Optional: libomarchy-gtk-1 (from omarchy-ui) is not installed; standalone theme resolver will be used.
}

function getFallbackCssPath() {
    const scriptPath = import.meta.url.replace('file://', '');
    const scriptDir = GLib.path_get_dirname(scriptPath);
    return GLib.build_filenamev([scriptDir, 'style.css']);
}

/**
 * GTK4/Adwaita Components Showcase Application
 * Styled after omarchy-ui (Tokyo Night, foreground glass, monospace, Hyprland rounding).
 */
const ComponentsApp = GObject.registerClass(
    class ComponentsApp extends Adw.Application {
        constructor() {
            super({
                application_id: 'com.omarchy.ComponentsShowcase',
                flags: Gio.ApplicationFlags.DEFAULT_FLAGS,
            });
            this._themeInitialized = false;
            this.connect('shutdown', () => themeController.dispose());
        }

        vfunc_activate() {
            // Initialize theme after a display exists (gdk_display_get_default() is non-null).
            if (!this._themeInitialized) {
                this._themeInitialized = true;
                themeController.init(getFallbackCssPath(), nativeOmarchy);
            }

            let win = this.active_window;
            if (!win) {
                win = new MainWindow(this);
            }
            win.present();
        }
    }
);

const app = new ComponentsApp();
const exitCode = app.run([System.programInvocationName, ...System.programArgs]);
System.exit(exitCode);
