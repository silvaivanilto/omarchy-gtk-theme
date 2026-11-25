import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Gdk from 'gi://Gdk?version=4.0';
import Adw from 'gi://Adw?version=1';

import {
    createPageScaffold,
    createPreferencesSection,
    createWidgetRow,
} from '../components/PageHelpers.js';
import {themeController} from '../theme.js';

function rgbaFromHex(hex) {
    const rgba = new Gdk.RGBA();
    if (!rgba.parse(hex || '#cacccc')) {
        rgba.parse('#cacccc');
    }
    return rgba;
}

/**
 * InputsPage - Showcases text inputs and entry widgets
 */
export const InputsPage = GObject.registerClass(
    class InputsPage extends Adw.Bin {
        constructor() {
            super();

            this._buildUI();
        }

        _buildUI() {
            const {toolbarView, mainBox} = createPageScaffold();

            const searchEntry = new Gtk.SearchEntry({
                placeholder_text:
                    themeController.state.strings['common.search'],
            });

            // Text Entries
            mainBox.append(
                createPreferencesSection('Text Entries', [
                    createWidgetRow(
                        'Normal Entry',
                        new Gtk.Entry({
                            placeholder_text: 'Enter text here...',
                        }),
                        {expand: true}
                    ),
                    createWidgetRow(
                        'Password Entry',
                        new Gtk.PasswordEntry({
                            placeholder_text: 'Enter password...',
                            show_peek_icon: true,
                        })
                    ),
                    createWidgetRow('Search Entry', searchEntry, {
                        expand: true,
                    }),
                    createWidgetRow(
                        'Disabled Entry',
                        new Gtk.Entry({
                            text: 'Read-only disabled value',
                            sensitive: false,
                        }),
                        {expand: true}
                    ),
                ])
            );

            // Adwaita Entry Row
            const entryRow = new Adw.EntryRow({
                title: 'Entry Row',
            });

            const passwordEntryRow = new Adw.PasswordEntryRow({
                title: 'Password Entry Row',
            });

            mainBox.append(
                createPreferencesSection('Adwaita Entry Rows', [
                    entryRow,
                    passwordEntryRow,
                ])
            );

            // Spin Buttons
            const spinButton = new Gtk.SpinButton({
                adjustment: new Gtk.Adjustment({
                    lower: 0,
                    upper: 100,
                    step_increment: 1,
                    page_increment: 10,
                    value: 50,
                }),
            });

            const verticalSpinButton = new Gtk.SpinButton({
                orientation: Gtk.Orientation.VERTICAL,
                adjustment: new Gtk.Adjustment({
                    lower: 0,
                    upper: 100,
                    step_increment: 1,
                    page_increment: 10,
                    value: 50,
                }),
            });

            mainBox.append(
                createPreferencesSection('Numeric Inputs', [
                    createWidgetRow('Spin Button', spinButton),
                    createWidgetRow('Vertical Spin Button', verticalSpinButton),
                ])
            );

            // Text View
            const textView = new Gtk.TextView({
                height_request: 150,
            });
            textView.buffer.text =
                'This is a multi-line text view.\nYou can type multiple lines here.';

            const scrolledText = new Gtk.ScrolledWindow({
                child: textView,
                height_request: 150,
            });

            mainBox.append(
                createPreferencesSection('Multi-line Text', [scrolledText])
            );

            // Editable Label
            const editableLabel = new Gtk.EditableLabel({
                text: 'Click to edit',
            });

            mainBox.append(
                createPreferencesSection('Editable Label', [
                    createWidgetRow('Editable Label', editableLabel),
                ])
            );

            // Scale (Slider)
            const scale = new Gtk.Scale({
                orientation: Gtk.Orientation.HORIZONTAL,
                adjustment: new Gtk.Adjustment({
                    lower: 0,
                    upper: 100,
                    step_increment: 1,
                    page_increment: 10,
                    value: 50,
                }),
                draw_value: true,
            });

            mainBox.append(
                createPreferencesSection('Sliders', [
                    createWidgetRow('Horizontal Scale', scale, {expand: true}),
                ])
            );

            // Color Button (bound to live theme accent token)
            const colorButton = new Gtk.ColorDialogButton({
                dialog: new Gtk.ColorDialog(),
                rgba: rgbaFromHex(themeController.state.accentHex),
            });

            const syncThemeTokens = state => {
                searchEntry.placeholder_text = state.strings['common.search'];
                colorButton.set_rgba(rgbaFromHex(state.accentHex));
            };
            const unsubscribe = themeController.subscribe(syncThemeTokens);
            this.connect('destroy', () => unsubscribe());

            // Font Button
            const fontButton = new Gtk.FontDialogButton({
                dialog: new Gtk.FontDialog(),
            });

            mainBox.append(
                createPreferencesSection('Special Inputs', [
                    createWidgetRow('Color Button', colorButton),
                    createWidgetRow('Font Button', fontButton),
                ])
            );

            // Combo Box
            const comboBoxText = new Gtk.ComboBoxText();
            comboBoxText.append_text('Option 1');
            comboBoxText.append_text('Option 2');
            comboBoxText.append_text('Option 3');
            comboBoxText.set_active(0);

            // Dropdown (GTK4)
            const stringList = new Gtk.StringList();
            stringList.append('First Choice');
            stringList.append('Second Choice');
            stringList.append('Third Choice');

            const dropdown = new Gtk.DropDown({
                model: stringList,
                selected: 0,
            });

            mainBox.append(
                createPreferencesSection('Dropdowns', [
                    createWidgetRow('ComboBoxText', comboBoxText),
                    createWidgetRow('DropDown', dropdown),
                ])
            );

            // Combo Row
            const comboRow = new Adw.ComboRow({
                title: 'Combo Row',
                model: stringList,
                selected: 0,
            });

            mainBox.append(
                createPreferencesSection('Adwaita Combo Row', [comboRow])
            );

            this.set_child(toolbarView);
        }
    }
);
