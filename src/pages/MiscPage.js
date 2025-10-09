import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Adw from 'gi://Adw?version=1';
import GLib from 'gi://GLib';

/**
 * MiscPage - Showcases miscellaneous widgets
 */
export const MiscPage = GObject.registerClass(
    class MiscPage extends Adw.Bin {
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

            // Progress Bar
            const progressBar = new Gtk.ProgressBar({
                fraction: 0.6,
                show_text: true,
                hexpand: true,
            });

            const indeterminateProgress = new Gtk.ProgressBar({
                hexpand: true,
            });
            // Pulse the indeterminate progress bar
            GLib.timeout_add(GLib.PRIORITY_DEFAULT, 100, () => {
                indeterminateProgress.pulse();
                return true;
            });

            mainBox.append(
                this._createSection('Progress Bars', [
                    this._createWidgetRow('Progress Bar (60%)', progressBar),
                    this._createWidgetRow(
                        'Indeterminate Progress',
                        indeterminateProgress
                    ),
                ])
            );

            // Level Bar
            const levelBar = new Gtk.LevelBar({
                min_value: 0,
                max_value: 10,
                value: 7,
                hexpand: true,
            });

            mainBox.append(
                this._createSection('Level Bar', [
                    this._createWidgetRow('Level Bar', levelBar),
                ])
            );

            // Spinner
            const spinner = new Gtk.Spinner({
                spinning: true,
            });

            mainBox.append(
                this._createSection('Spinner', [
                    this._createWidgetRow('Active Spinner', spinner),
                ])
            );

            // Separator
            const hSeparator = new Gtk.Separator({
                orientation: Gtk.Orientation.HORIZONTAL,
            });

            mainBox.append(
                this._createSection('Separators', [
                    this._createWidgetRow('Horizontal Separator', hSeparator),
                ])
            );

            // Image
            const image = new Gtk.Image({
                icon_name: 'face-smile-symbolic',
                pixel_size: 64,
            });

            mainBox.append(
                this._createSection('Images', [
                    this._createWidgetRow('Icon Image', image),
                ])
            );

            // Picture
            const picture = new Gtk.Picture({
                content_fit: Gtk.ContentFit.CONTAIN,
                height_request: 100,
            });
            // Set a fallback paintable
            picture.set_paintable(
                Gtk.IconTheme.get_for_display(
                    picture.get_display()
                ).lookup_icon(
                    'image-missing',
                    null,
                    64,
                    1,
                    Gtk.TextDirection.NONE,
                    0
                )
            );

            mainBox.append(
                this._createSection('Picture', [
                    this._createWidgetRow('Picture Widget', picture),
                ])
            );

            // Calendar
            const calendar = new Gtk.Calendar();

            const calendarFrame = new Gtk.Frame({
                child: calendar,
            });

            const calendarGroup = new Adw.PreferencesGroup({
                title: 'Calendar',
            });
            const calendarRow = new Adw.PreferencesRow();
            calendarRow.set_child(calendarFrame);
            calendarGroup.add(calendarRow);

            mainBox.append(calendarGroup);

            // Status Page
            const statusPage = new Adw.StatusPage({
                icon_name: 'dialog-information-symbolic',
                title: 'Status Page',
                description:
                    'This is an Adwaita status page for empty states or errors',
                height_request: 200,
            });

            const statusGroup = new Adw.PreferencesGroup({
                title: 'Status Page',
            });
            const statusRow = new Adw.PreferencesRow();
            statusRow.set_child(statusPage);
            statusGroup.add(statusRow);

            mainBox.append(statusGroup);

            // Avatar
            const avatar = new Adw.Avatar({
                text: 'John Doe',
                size: 64,
                show_initials: true,
            });

            mainBox.append(
                this._createSection('Avatar', [
                    this._createWidgetRow('Adwaita Avatar', avatar),
                ])
            );

            // View Switcher with ViewStack
            const viewStack = new Adw.ViewStack();

            const page1 = viewStack.add_titled(
                new Gtk.Label({label: 'View 1 Content'}),
                'view1',
                'View 1'
            );

            const page2 = viewStack.add_titled(
                new Gtk.Label({label: 'View 2 Content'}),
                'view2',
                'View 2'
            );

            const page3 = viewStack.add_titled(
                new Gtk.Label({label: 'View 3 Content'}),
                'view3',
                'View 3'
            );

            const viewSwitcher = new Adw.ViewSwitcher({
                stack: viewStack,
                policy: Adw.ViewSwitcherPolicy.WIDE,
                halign: Gtk.Align.CENTER,
            });

            const viewBox = new Gtk.Box({
                orientation: Gtk.Orientation.VERTICAL,
                spacing: 12,
                margin_start: 12,
                margin_end: 12,
                margin_top: 12,
                margin_bottom: 12,
            });
            viewBox.append(viewSwitcher);
            viewBox.append(new Gtk.Separator());
            viewBox.append(viewStack);

            const viewFrame = new Gtk.Frame({
                child: viewBox,
            });

            const viewGroup = new Adw.PreferencesGroup({
                title: 'View Switcher',
            });
            const viewRow = new Adw.PreferencesRow();
            viewRow.set_child(viewFrame);
            viewGroup.add(viewRow);

            mainBox.append(viewGroup);

            // Button Content
            const buttonContent = new Adw.ButtonContent({
                icon_name: 'document-save-symbolic',
                label: 'Save File',
            });
            const buttonWithContent = new Gtk.Button({
                child: buttonContent,
                css_classes: ['suggested-action'],
            });

            mainBox.append(
                this._createSection('Button Content', [
                    this._createWidgetRow(
                        'Icon + Text Button',
                        buttonWithContent
                    ),
                ])
            );

            // Window Title
            const windowTitle = new Adw.WindowTitle({
                title: 'Window Title',
                subtitle: 'Subtitle goes here',
            });

            mainBox.append(
                this._createSection('Window Title', [
                    this._createWidgetRow('Adwaita WindowTitle', windowTitle),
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

        _createWidgetRow(title, widget) {
            const row = new Adw.ActionRow({
                title: title,
            });

            row.add_suffix(widget);
            widget.valign = Gtk.Align.CENTER;

            return row;
        }
    }
);
