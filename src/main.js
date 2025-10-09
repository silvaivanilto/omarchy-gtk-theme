#!/usr/bin/env -S gjs -m

import GObject from 'gi://GObject';
import Gio from 'gi://Gio';
import Gtk from 'gi://Gtk?version=4.0';
import Gdk from 'gi://Gdk?version=4.0';
import Adw from 'gi://Adw?version=1';
import System from 'system';
import GLib from 'gi://GLib';

import {MainWindow} from './components/MainWindow.js';

/**
 * Load custom CSS stylesheet
 */
function loadStylesheet() {
    const cssProvider = new Gtk.CssProvider();

    // Get the directory of the current script
    const scriptPath = import.meta.url.replace('file://', '');
    const scriptDir = GLib.path_get_dirname(scriptPath);
    const cssPath = GLib.build_filenamev([scriptDir, 'style.css']);

    try {
        cssProvider.load_from_path(cssPath);
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            cssProvider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        );
        print(`Loaded stylesheet from: ${cssPath}`);
    } catch (e) {
        logError(e, `Failed to load stylesheet from: ${cssPath}`);
    }
}

/**
 * GTK4/Adwaita Components Showcase Application
 * Demonstrates all available GTK4 and Adwaita widgets following GNOME HIG
 */
const ComponentsApp = GObject.registerClass(
    class ComponentsApp extends Adw.Application {
        constructor() {
            super({
                application_id: 'com.omarchy.ComponentsShowcase',
                flags: Gio.ApplicationFlags.DEFAULT_FLAGS,
            });
        }

        vfunc_startup() {
            super.vfunc_startup();

            // Load custom CSS
            loadStylesheet();
        }

        vfunc_activate() {
            // Get or create the main window
            let win = this.active_window;
            if (!win) {
                win = new MainWindow(this);
            }
            win.present();
        }
    }
);

// Create and run the application
const app = new ComponentsApp();
const exitCode = app.run([System.programInvocationName, ...System.programArgs]);

// Exit with the appropriate code
System.exit(exitCode);
