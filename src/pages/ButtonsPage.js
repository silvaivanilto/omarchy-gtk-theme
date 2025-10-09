import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Adw from 'gi://Adw?version=1';
import Gio from 'gi://Gio';

/**
 * ButtonsPage - Showcases all button types and styles
 */
export const ButtonsPage = GObject.registerClass(
    class ButtonsPage extends Adw.Bin {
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

            // Standard Buttons
            mainBox.append(
                this._createSection('Standard Buttons', [
                    this._createButtonRow(
                        'Normal Button',
                        new Gtk.Button({
                            label: 'Normal Button',
                        })
                    ),
                    this._createButtonRow(
                        'Suggested Button',
                        new Gtk.Button({
                            label: 'Suggested Action',
                            css_classes: ['suggested-action'],
                        })
                    ),
                    this._createButtonRow(
                        'Destructive Button',
                        new Gtk.Button({
                            label: 'Destructive Action',
                            css_classes: ['destructive-action'],
                        })
                    ),
                    this._createButtonRow(
                        'Pill Button',
                        new Gtk.Button({
                            label: 'Pill Button',
                            css_classes: ['pill'],
                        })
                    ),
                ])
            );

            // Button Boxes
            const buttonBox = new Gtk.Box({
                orientation: Gtk.Orientation.HORIZONTAL,
                spacing: 12,
                halign: Gtk.Align.CENTER,
            });
            buttonBox.append(new Gtk.Button({label: 'First'}));
            buttonBox.append(new Gtk.Button({label: 'Second'}));
            buttonBox.append(new Gtk.Button({label: 'Third'}));

            mainBox.append(
                this._createSection('Button Groups', [
                    this._createButtonRow('Horizontal Box', buttonBox),
                ])
            );

            // Linked Buttons
            const linkedBox = new Gtk.Box({
                orientation: Gtk.Orientation.HORIZONTAL,
                css_classes: ['linked'],
                halign: Gtk.Align.CENTER,
            });
            linkedBox.append(new Gtk.Button({label: 'Left'}));
            linkedBox.append(new Gtk.Button({label: 'Middle'}));
            linkedBox.append(new Gtk.Button({label: 'Right'}));

            mainBox.append(
                this._createSection('Linked Buttons', [
                    this._createButtonRow('Linked Group', linkedBox),
                ])
            );

            // Toggle Buttons
            mainBox.append(
                this._createSection('Toggle Buttons', [
                    this._createButtonRow(
                        'Toggle Button',
                        new Gtk.ToggleButton({
                            label: 'Toggle Me',
                        })
                    ),
                    this._createButtonRow(
                        'Check Button',
                        new Gtk.CheckButton({
                            label: 'Check Me',
                        })
                    ),
                    this._createButtonRow(
                        'Switch',
                        new Gtk.Switch({
                            valign: Gtk.Align.CENTER,
                        })
                    ),
                ])
            );

            // Icon Buttons
            mainBox.append(
                this._createSection('Icon Buttons', [
                    this._createButtonRow(
                        'Icon Button',
                        new Gtk.Button({
                            icon_name: 'document-save-symbolic',
                        })
                    ),
                    this._createButtonRow(
                        'Circular Icon Button',
                        new Gtk.Button({
                            icon_name: 'list-add-symbolic',
                            css_classes: ['circular'],
                        })
                    ),
                    this._createButtonRow(
                        'Flat Icon Button',
                        new Gtk.Button({
                            icon_name: 'edit-delete-symbolic',
                            css_classes: ['flat'],
                        })
                    ),
                ])
            );

            // Adwaita Buttons
            const splitButton = new Adw.SplitButton({
                label: 'Split Button',
                menu_model: this._createSampleMenu(),
            });

            const buttonContent = new Adw.ButtonContent({
                label: 'Download',
                icon_name: 'folder-download-symbolic',
            });
            const buttonWithIcon = new Gtk.Button({
                child: buttonContent,
            });

            mainBox.append(
                this._createSection('Adwaita Buttons', [
                    this._createButtonRow('Split Button', splitButton),
                    this._createButtonRow(
                        'Button with Icon and Label',
                        buttonWithIcon
                    ),
                ])
            );

            // Menu Buttons
            const menuButton = new Gtk.MenuButton({
                label: 'Menu',
                menu_model: this._createSampleMenu(),
            });

            mainBox.append(
                this._createSection('Menu Buttons', [
                    this._createButtonRow('Menu Button', menuButton),
                ])
            );

            // Link Button
            mainBox.append(
                this._createSection('Other Buttons', [
                    this._createButtonRow(
                        'Link Button',
                        new Gtk.LinkButton({
                            label: 'Visit GNOME',
                            uri: 'https://www.gnome.org',
                        })
                    ),
                    this._createButtonRow('Lock Button', new Gtk.LockButton()),
                ])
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

            rows.forEach(row => group.add(row));

            return group;
        }

        _createButtonRow(title, widget) {
            const row = new Adw.ActionRow({
                title: title,
            });

            row.add_suffix(widget);
            widget.valign = Gtk.Align.CENTER;

            return row;
        }

        _createSampleMenu() {
            const menu = new Gio.Menu();
            menu.append('Option 1', null);
            menu.append('Option 2', null);
            menu.append('Option 3', null);
            return menu;
        }
    }
);
