import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Adw from 'gi://Adw?version=1';
import Gio from 'gi://Gio';

import {
    bindThemeSpacing,
    createPageScaffold,
    createPreferencesSection,
    createWidgetRow,
} from '../components/PageHelpers.js';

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
            const {toolbarView, mainBox} = createPageScaffold();

            // Standard Buttons
            mainBox.append(
                createPreferencesSection('Standard Buttons', [
                    createWidgetRow(
                        'Normal Button',
                        new Gtk.Button({
                            label: 'Normal Button',
                        })
                    ),
                    createWidgetRow(
                        'Flat Button (.flat)',
                        new Gtk.Button({
                            label: 'Flat Button',
                            css_classes: ['flat'],
                        })
                    ),
                    createWidgetRow(
                        'Suggested Button',
                        new Gtk.Button({
                            label: 'Suggested Action',
                            css_classes: ['suggested-action'],
                        })
                    ),
                    createWidgetRow(
                        'Destructive Button',
                        new Gtk.Button({
                            label: 'Destructive Action',
                            css_classes: ['destructive-action'],
                        })
                    ),
                    createWidgetRow(
                        'Pill Class (.pill, uses Hyprland radius)',
                        new Gtk.Button({
                            label: 'Pill Class',
                            css_classes: ['pill'],
                        })
                    ),
                    createWidgetRow(
                        'Disabled Button',
                        new Gtk.Button({
                            label: 'Disabled',
                            sensitive: false,
                        })
                    ),
                    createWidgetRow(
                        'Disabled Flat Button',
                        new Gtk.Button({
                            label: 'Disabled Flat',
                            css_classes: ['flat'],
                            sensitive: false,
                        })
                    ),
                ])
            );

            // Button Boxes
            const buttonBox = bindThemeSpacing(
                new Gtk.Box({
                    orientation: Gtk.Orientation.HORIZONTAL,
                    halign: Gtk.Align.CENTER,
                }),
                (sp, w) => {
                    w.spacing = sp.rowPaddingX;
                }
            );
            buttonBox.append(new Gtk.Button({label: 'First'}));
            buttonBox.append(new Gtk.Button({label: 'Second'}));
            buttonBox.append(new Gtk.Button({label: 'Third'}));

            mainBox.append(
                createPreferencesSection('Button Groups', [
                    createWidgetRow('Horizontal Box', buttonBox),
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
                createPreferencesSection('Linked Buttons', [
                    createWidgetRow('Linked Group', linkedBox),
                ])
            );

            // Toggle Buttons
            mainBox.append(
                createPreferencesSection('Toggle Buttons', [
                    createWidgetRow(
                        'Toggle Button',
                        new Gtk.ToggleButton({
                            label: 'Toggle Me',
                        })
                    ),
                    createWidgetRow(
                        'Checked Toggle Button',
                        new Gtk.ToggleButton({
                            label: 'Active',
                            active: true,
                        })
                    ),
                    createWidgetRow(
                        'Check Button',
                        new Gtk.CheckButton({
                            label: 'Check Me',
                            active: true,
                        })
                    ),
                    createWidgetRow(
                        'Disabled Check Button',
                        new Gtk.CheckButton({
                            label: 'Disabled',
                            active: true,
                            sensitive: false,
                        })
                    ),
                    createWidgetRow(
                        'Switch (Off)',
                        new Gtk.Switch({
                            valign: Gtk.Align.CENTER,
                        })
                    ),
                    createWidgetRow(
                        'Switch (On)',
                        new Gtk.Switch({
                            valign: Gtk.Align.CENTER,
                            active: true,
                        })
                    ),
                    createWidgetRow(
                        'Disabled Switch',
                        new Gtk.Switch({
                            valign: Gtk.Align.CENTER,
                            active: true,
                            sensitive: false,
                        })
                    ),
                ])
            );

            // Icon Buttons
            mainBox.append(
                createPreferencesSection('Icon Buttons', [
                    createWidgetRow(
                        'Icon Button',
                        new Gtk.Button({
                            icon_name: 'document-save-symbolic',
                        })
                    ),
                    createWidgetRow(
                        'Circular Class (.circular, uses Hyprland radius)',
                        new Gtk.Button({
                            icon_name: 'list-add-symbolic',
                            css_classes: ['circular'],
                        })
                    ),
                    createWidgetRow(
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
                createPreferencesSection('Adwaita Buttons', [
                    createWidgetRow('Split Button', splitButton),
                    createWidgetRow(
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
                createPreferencesSection('Menu Buttons', [
                    createWidgetRow('Menu Button', menuButton),
                ])
            );

            // Link Button
            mainBox.append(
                createPreferencesSection('Other Buttons', [
                    createWidgetRow(
                        'Link Button',
                        new Gtk.LinkButton({
                            label: 'Visit GNOME',
                            uri: 'https://www.gnome.org',
                        })
                    ),
                    createWidgetRow('Lock Button', new Gtk.LockButton()),
                ])
            );

            this.set_child(toolbarView);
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
