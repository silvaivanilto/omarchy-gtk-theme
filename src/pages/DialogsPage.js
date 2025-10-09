import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Adw from 'gi://Adw?version=1';

/**
 * DialogsPage - Showcases dialogs, popovers, and message dialogs
 */
export const DialogsPage = GObject.registerClass(
    class DialogsPage extends Adw.Bin {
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

            // Message Dialog
            const messageDialogBtn = new Gtk.Button({
                label: 'Show Message Dialog',
            });
            messageDialogBtn.connect('clicked', () => {
                const dialog = new Adw.MessageDialog({
                    heading: 'Message Dialog',
                    body: 'This is a message dialog with multiple responses.',
                    modal: true,
                    transient_for: this.get_root(),
                });
                dialog.add_response('cancel', 'Cancel');
                dialog.add_response('ok', 'OK');
                dialog.set_response_appearance(
                    'ok',
                    Adw.ResponseAppearance.SUGGESTED
                );
                dialog.present();
            });

            mainBox.append(
                this._createSection('Message Dialogs', [
                    this._createButtonRow('Message Dialog', messageDialogBtn),
                ])
            );

            // Alert Dialog
            const alertDialogBtn = new Gtk.Button({
                label: 'Show Alert Dialog',
            });
            alertDialogBtn.connect('clicked', () => {
                const dialog = new Adw.MessageDialog({
                    heading: 'Alert!',
                    body: 'This is an important alert message.',
                    modal: true,
                    transient_for: this.get_root(),
                });
                dialog.add_response('close', 'Close');
                dialog.set_response_appearance(
                    'close',
                    Adw.ResponseAppearance.DESTRUCTIVE
                );
                dialog.present();
            });

            mainBox.append(
                this._createSection('Alert Dialogs', [
                    this._createButtonRow('Alert Dialog', alertDialogBtn),
                ])
            );

            // Popover
            const popoverBtn = new Gtk.MenuButton({
                label: 'Show Popover',
            });

            const popoverBox = new Gtk.Box({
                orientation: Gtk.Orientation.VERTICAL,
                spacing: 6,
                margin_start: 12,
                margin_end: 12,
                margin_top: 12,
                margin_bottom: 12,
            });
            popoverBox.append(new Gtk.Label({label: 'Popover Content'}));
            popoverBox.append(new Gtk.Button({label: 'Button in Popover'}));

            const popover = new Gtk.Popover({
                child: popoverBox,
            });
            popoverBtn.set_popover(popover);

            mainBox.append(
                this._createSection('Popovers', [
                    this._createButtonRow('Basic Popover', popoverBtn),
                ])
            );

            // Toast
            const toastBtn = new Gtk.Button({
                label: 'Show Toast',
            });
            toastBtn.connect('clicked', () => {
                const toast = new Adw.Toast({
                    title: 'This is a toast notification',
                    timeout: 3,
                });

                // Get the ToastOverlay from the window
                const window = this.get_root();
                if (window && window._toastOverlay) {
                    window._toastOverlay.add_toast(toast);
                }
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

                const window = this.get_root();
                if (window && window._toastOverlay) {
                    window._toastOverlay.add_toast(toast);
                }
            });

            mainBox.append(
                this._createSection('Toasts', [
                    this._createButtonRow('Simple Toast', toastBtn),
                    this._createButtonRow(
                        'Toast with Action',
                        toastWithActionBtn
                    ),
                ])
            );

            // About Dialog
            const aboutBtn = new Gtk.Button({
                label: 'Show About Dialog',
            });
            aboutBtn.connect('clicked', () => {
                const aboutDialog = new Adw.AboutWindow({
                    application_name: 'GTK Components Showcase',
                    application_icon: 'applications-utilities-symbolic',
                    developer_name: 'Your Name',
                    version: '1.0.0',
                    developers: ['Developer 1', 'Developer 2'],
                    copyright: '© 2024 Your Name',
                    license_type: Gtk.License.GPL_3_0,
                    website: 'https://example.com',
                    issue_url: 'https://example.com/issues',
                    modal: true,
                    transient_for: this.get_root(),
                });
                aboutDialog.present();
            });

            mainBox.append(
                this._createSection('About Dialog', [
                    this._createButtonRow('About Window', aboutBtn),
                ])
            );

            // Info Bar
            const infoBar = new Gtk.InfoBar({
                message_type: Gtk.MessageType.INFO,
                revealed: true,
            });
            const infoLabel = new Gtk.Label({
                label: 'This is an info bar with information',
            });
            infoBar.add_child(infoLabel);
            infoBar.add_button('Close', Gtk.ResponseType.CLOSE);
            infoBar.connect('response', () => {
                infoBar.set_revealed(false);
            });

            const warningBar = new Gtk.InfoBar({
                message_type: Gtk.MessageType.WARNING,
                revealed: true,
            });
            const warnLabel = new Gtk.Label({
                label: 'This is a warning info bar',
            });
            warningBar.add_child(warnLabel);

            const errorBar = new Gtk.InfoBar({
                message_type: Gtk.MessageType.ERROR,
                revealed: true,
            });
            const errorLabel = new Gtk.Label({
                label: 'This is an error info bar',
            });
            errorBar.add_child(errorLabel);

            const infoGroup = new Adw.PreferencesGroup({
                title: 'Info Bars',
            });

            const infoRow1 = new Adw.PreferencesRow();
            infoRow1.set_child(infoBar);
            infoGroup.add(infoRow1);

            const infoRow2 = new Adw.PreferencesRow();
            infoRow2.set_child(warningBar);
            infoGroup.add(infoRow2);

            const infoRow3 = new Adw.PreferencesRow();
            infoRow3.set_child(errorBar);
            infoGroup.add(infoRow3);

            mainBox.append(infoGroup);

            // Banner
            const banner = new Adw.Banner({
                title: 'This is a banner notification',
                button_label: 'Action',
                revealed: true,
            });

            const bannerGroup = new Adw.PreferencesGroup({
                title: 'Banner',
            });
            const bannerRow = new Adw.PreferencesRow();
            bannerRow.set_child(banner);
            bannerGroup.add(bannerRow);

            mainBox.append(bannerGroup);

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
    }
);
