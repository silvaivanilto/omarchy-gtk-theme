import Gtk from 'gi://Gtk?version=4.0';
import Adw from 'gi://Adw?version=1';

import {themeController} from '../theme.js';

/**
 * Applies equal or horizontal/vertical margins to a widget from spacing tokens.
 */
export function applyMargins(widget, padY, padX = padY) {
    widget.margin_top = padY;
    widget.margin_bottom = padY;
    widget.margin_start = padX;
    widget.margin_end = padX;
    return widget;
}

/**
 * Runs `applyFn(spacing, widget, state)` immediately and on every subsequent theme change
 * until `widget` is destroyed or garbage-collected.
 */
export function bindThemeSpacing(widget, applyFn) {
    const ref = new WeakRef(widget);
    applyFn(themeController.state.spacing, widget, themeController.state);
    let unsubscribe = null;
    unsubscribe = themeController.subscribe(state => {
        const w = ref.deref();
        if (!w) {
            if (unsubscribe) {
                unsubscribe();
                unsubscribe = null;
            }
            return;
        }
        applyFn(state.spacing, w, state);
    });
    widget.connect('destroy', () => {
        if (unsubscribe) {
            unsubscribe();
            unsubscribe = null;
        }
    });
    return widget;
}

/**
 * Builds the shared ToolbarView + HeaderBar + ScrolledWindow + Clamp + mainBox
 * scaffold used by every showcase page, reading spacing from active tokens.
 */
export function createPageScaffold({maxWidth = 800, mainBoxProps = {}} = {}) {
    const toolbarView = new Adw.ToolbarView();
    toolbarView.add_top_bar(new Adw.HeaderBar());

    const scrolledWindow = new Gtk.ScrolledWindow({vexpand: true});
    const clamp = new Adw.Clamp({maximum_size: maxWidth});
    const mainBox = new Gtk.Box({
        orientation: Gtk.Orientation.VERTICAL,
        ...mainBoxProps,
    });

    const syncSpacing = state => {
        const sp = state.spacing;
        applyMargins(clamp, sp.panelPadding, sp.rowPaddingX);
        mainBox.spacing = sp.panelGap;
    };

    syncSpacing(themeController.state);
    const unsubscribe = themeController.subscribe(syncSpacing);
    toolbarView.connect('destroy', () => unsubscribe());

    clamp.set_child(mainBox);
    scrolledWindow.set_child(clamp);
    toolbarView.set_content(scrolledWindow);

    return {toolbarView, mainBox};
}

/**
 * Wraps one or more rows or arbitrary widgets in an Adw.PreferencesGroup.
 */
export function createPreferencesSection(title, items) {
    const group = new Adw.PreferencesGroup({title});
    for (const item of items) {
        if (item instanceof Adw.PreferencesRow) {
            group.add(item);
        } else {
            const row = new Adw.PreferencesRow();
            row.set_child(item);
            group.add(row);
        }
    }
    return group;
}

/**
 * Creates an Adw.ActionRow with a vertically centered suffix widget.
 */
export function createWidgetRow(title, widget, {expand = false} = {}) {
    const row = new Adw.ActionRow({title});
    row.add_suffix(widget);
    widget.valign = Gtk.Align.CENTER;
    if (expand) widget.hexpand = true;
    return row;
}
