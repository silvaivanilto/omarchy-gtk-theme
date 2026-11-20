import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Adw from 'gi://Adw?version=1';

import {
    applyMargins,
    bindThemeSpacing,
    createPageScaffold,
    createPreferencesSection,
    createWidgetRow,
} from '../components/PageHelpers.js';
import {themeController} from '../theme.js';

/**
 * DialogsPage - Showcases dialogs, popovers, toasts, info bars, and banners.
 */
export const DialogsPage = GObject.registerClass(
    class DialogsPage extends Adw.Bin {
        constructor() {
            super();

            this._buildUI();
        }

        _presentToast(toast) {
            const win = this.get_root();
            if (win && typeof win.addToast === 'function') {
                win.addToast(toast);
            }
        }

        _showAlert(heading, body, responseId, responseLabel, appearance) {
            const dialog = new Adw.AlertDialog({
                heading,
                body,
            });
            dialog.add_response(
                'cancel',
                themeController.state.strings['common.cancel']
            );
            dialog.add_response(responseId, responseLabel);
            dialog.set_response_appearance(responseId, appearance);
            dialog.set_default_response(responseId);
            dialog.set_close_response('cancel');
            dialog.present(this.get_root());
        }

        _buildUI() {
            const {toolbarView, mainBox} = createPageScaffold();

            const messageDialogBtn = new Gtk.Button({
                label: 'Show Message Dialog',
            });
            messageDialogBtn.connect('clicked', () => {
                this._showAlert(
                    'Message Dialog',
                    'This is a message dialog with multiple responses.',
                    'ok',
                    'OK',
                    Adw.ResponseAppearance.SUGGESTED
                );
            });

            mainBox.append(
                createPreferencesSection('Message Dialogs', [
                    createWidgetRow('Message Dialog', messageDialogBtn),
                ])
            );

            const alertDialogBtn = new Gtk.Button({
                label: 'Show Alert Dialog',
                css_classes: ['destructive-action'],
            });
            alertDialogBtn.connect('clicked', () => {
                this._showAlert(
                    'Confirm Deletion',
                    'This action cannot be undone.',
                    'delete',
                    'Delete',
                    Adw.ResponseAppearance.DESTRUCTIVE
                );
            });

            mainBox.append(
                createPreferencesSection('Alert Dialogs', [
                    createWidgetRow('Destructive Alert', alertDialogBtn),
                ])
            );

            const popoverBtn = new Gtk.MenuButton({
                label: 'Show Popover',
            });

            const popoverBox = bindThemeSpacing(
                new Gtk.Box({
                    orientation: Gtk.Orientation.VERTICAL,
                }),
                (sp, w) => {
                    applyMargins(w, sp.rowPaddingX);
                    w.spacing = sp.md;
                }
            );
            popoverBox.append(new Gtk.Label({label: 'Popover Content'}));
            popoverBox.append(new Gtk.Button({label: 'Button in Popover'}));

            const popover = new Gtk.Popover({
                child: popoverBox,
            });
            popoverBtn.set_popover(popover);

            mainBox.append(
                createPreferencesSection('Popovers', [
                    createWidgetRow('Basic Popover', popoverBtn),
                ])
            );

            const toastBtn = new Gtk.Button({
                label: 'Show Toast',
            });
            toastBtn.connect('clicked', () => {
                this._presentToast(
                    new Adw.Toast({
                        title: 'This is a toast notification',
                        timeout: 3,
                    })
                );
            });

            const toastWithActionBtn = new Gtk.Button({
                label: 'Toast with Action',
            });
            toastWithActionBtn.connect('clicked', () => {
                const toast = new Adw.Toast({
                    title: 'File saved',
                    button_label: 'Undo',
                    timeout: 5,
                });
                toast.connect('button-clicked', () => {
                    this._presentToast(
                        new Adw.Toast({
                            title: 'Action undone',
                            timeout: 2,
                        })
                    );
                });
                this._presentToast(toast);
            });

            mainBox.append(
                createPreferencesSection('Toasts', [
                    createWidgetRow('Simple Toast', toastBtn),
                    createWidgetRow(
                        'Toast with Action',
                        toastWithActionBtn
                    ),
                ])
            );

            const aboutBtn = new Gtk.Button({
                label: 'Show About Dialog',
            });
            aboutBtn.connect('clicked', () => {
                const aboutDialog = new Adw.AboutDialog({
                    application_name: 'Omarchy GTK Theme Showcase',
                    application_icon: 'applications-utilities-symbolic',
                    developer_name: 'Omarchy Community',
                    version: '1.0.0',
                    website: 'https://omarchy.org',
                    issue_url: 'https://github.com/bjarneo/omarchy-gtk-theme/issues',
                    license_type: Gtk.License.MIT_X11,
                });
                aboutDialog.present(this.get_root());
            });

            mainBox.append(
                createPreferencesSection('About Dialog', [
                    createWidgetRow('About Dialog', aboutBtn),
                ])
            );

            const infoBar = new Gtk.InfoBar({
                message_type: Gtk.MessageType.INFO,
                revealed: true,
            });
            infoBar.add_child(
                new Gtk.Label({
                    label: 'This is an info bar with information',
                })
            );
            infoBar.add_button('Close', Gtk.ResponseType.CLOSE);
            infoBar.connect('response', () => {
                infoBar.set_revealed(false);
            });

            const warningBar = new Gtk.InfoBar({
                message_type: Gtk.MessageType.WARNING,
                revealed: true,
            });
            warningBar.add_child(
                new Gtk.Label({
                    label: 'This is a warning info bar',
                })
            );

            const errorBar = new Gtk.InfoBar({
                message_type: Gtk.MessageType.ERROR,
                revealed: true,
            });
            errorBar.add_child(
                new Gtk.Label({
                    label: 'This is an error info bar',
                })
            );

            mainBox.append(
                createPreferencesSection('Info Bars', [
                    infoBar,
                    warningBar,
                    errorBar,
                ])
            );

            const banner = new Adw.Banner({
                title: 'This is a banner notification',
                button_label: 'Action',
                revealed: true,
            });
            banner.connect('button-clicked', () => {
                this._presentToast(
                    new Adw.Toast({
                        title: 'Banner action triggered',
                        timeout: 2,
                    })
                );
            });

            mainBox.append(createPreferencesSection('Banner', [banner]));

            this.set_child(toolbarView);
        }
    }
);
