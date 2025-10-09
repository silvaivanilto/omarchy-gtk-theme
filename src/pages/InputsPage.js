import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Gdk from 'gi://Gdk?version=4.0';
import Adw from 'gi://Adw?version=1';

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
            // Create toolbar view
            const toolbarView = new Adw.ToolbarView();

            // Header bar
            const headerBar = new Adw.HeaderBar();
            toolbarView.add_top_bar(headerBar);

            // Main content
            const scrolledWindow = new Gtk.ScrolledWindow({
                vexpand: true,
            });

            const clamp = new Adw.Clamp({
                maximum_size: 800,
                margin_top: 24,
                margin_bottom: 24,
                margin_start: 12,
                margin_end: 12,
            });

            const mainBox = new Gtk.Box({
                orientation: Gtk.Orientation.VERTICAL,
                spacing: 24,
            });

            // Text Entries
            mainBox.append(
                this._createSection('Text Entries', [
                    this._createEntryRow(
                        'Normal Entry',
                        new Gtk.Entry({
                            placeholder_text: 'Enter text here...',
                        })
                    ),
                    this._createEntryRow(
                        'Password Entry',
                        new Gtk.PasswordEntry({
                            placeholder_text: 'Enter password...',
                            show_peek_icon: true,
                        })
                    ),
                    this._createEntryRow(
                        'Search Entry',
                        new Gtk.SearchEntry({
                            placeholder_text: 'Search...',
                        })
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
                this._createSection('Adwaita Entry Rows', [
                    entryRow,
                    passwordEntryRow,
                ])
            );

            // Spin Button
            const spinButton = new Gtk.SpinButton({
                adjustment: new Gtk.Adjustment({
                    lower: 0,
                    upper: 100,
                    step_increment: 1,
                    page_increment: 10,
                    value: 50,
                }),
            });

            mainBox.append(
                this._createSection('Numeric Inputs', [
                    this._createEntryRow('Spin Button', spinButton),
                ])
            );

            // Text View
            const textView = new Gtk.TextView({
                height_request: 150,
                margin_start: 12,
                margin_end: 12,
                margin_top: 12,
                margin_bottom: 12,
            });
            textView.buffer.text =
                'This is a multi-line text view.\nYou can type multiple lines here.';

            const scrolledText = new Gtk.ScrolledWindow({
                child: textView,
                height_request: 150,
            });

            const textFrame = new Gtk.Frame({
                child: scrolledText,
            });

            const textRow = new Adw.PreferencesRow();
            textRow.set_child(textFrame);

            mainBox.append(this._createSection('Multi-line Text', [textRow]));

            // Editable Label
            const editableLabel = new Gtk.EditableLabel({
                text: 'Click to edit',
            });

            mainBox.append(
                this._createSection('Editable Label', [
                    this._createEntryRow('Editable Label', editableLabel),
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
                hexpand: true,
            });

            mainBox.append(
                this._createSection('Sliders', [
                    this._createEntryRow('Horizontal Scale', scale),
                ])
            );

            // Color Button
            const colorButton = new Gtk.ColorButton({
                rgba: new Gdk.RGBA({
                    red: 0.5,
                    green: 0.5,
                    blue: 1.0,
                    alpha: 1.0,
                }),
            });

            // Font Button
            const fontButton = new Gtk.FontButton({
                font: 'Sans 12',
            });

            mainBox.append(
                this._createSection('Special Inputs', [
                    this._createEntryRow('Color Button', colorButton),
                    this._createEntryRow('Font Button', fontButton),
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
                this._createSection('Dropdowns', [
                    this._createEntryRow('ComboBoxText', comboBoxText),
                    this._createEntryRow('DropDown', dropdown),
                ])
            );

            // Combo Row
            const comboRow = new Adw.ComboRow({
                title: 'Combo Row',
                model: stringList,
                selected: 0,
            });

            mainBox.append(
                this._createSection('Adwaita Combo Row', [comboRow])
            );

            clamp.set_child(mainBox);
            scrolledWindow.set_child(clamp);
            toolbarView.set_content(scrolledWindow);

            // Set the toolbar view as the child of this Bin
            this.set_child(toolbarView);
        }

        _createSection(title, rows) {
            const group = new Adw.PreferencesGroup({
                title: title,
            });

            rows.forEach(row => {
                if (row instanceof Adw.PreferencesRow) {
                    group.add(row);
                } else {
                    group.add(row);
                }
            });

            return group;
        }

        _createEntryRow(title, widget) {
            const row = new Adw.ActionRow({
                title: title,
            });

            row.add_suffix(widget);
            widget.valign = Gtk.Align.CENTER;

            if (
                widget instanceof Gtk.Entry ||
                widget instanceof Gtk.SearchEntry ||
                widget instanceof Gtk.Scale
            ) {
                widget.hexpand = true;
            }

            return row;
        }
    }
);
