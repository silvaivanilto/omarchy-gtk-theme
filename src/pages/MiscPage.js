import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Adw from 'gi://Adw?version=1';
import GLib from 'gi://GLib';

import {
    applyMargins,
    bindThemeSpacing,
    createPageScaffold,
    createPreferencesSection,
    createWidgetRow,
} from '../components/PageHelpers.js';
import {themeController} from '../theme.js';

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
            const {toolbarView, mainBox} = createPageScaffold();

            // Progress Bar
            const progressBar = new Gtk.ProgressBar({
                fraction: 0.6,
                show_text: true,
                hexpand: true,
            });

            const indeterminateProgress = new Gtk.ProgressBar({
                hexpand: true,
                pulse_step: 0.15,
            });
            indeterminateProgress.pulse();
            this._pulseSourceId = 0;
            const startPulse = () => {
                if (this._pulseSourceId || themeController.state.reduceMotion)
                    return;
                this._pulseSourceId = GLib.timeout_add(
                    GLib.PRIORITY_DEFAULT,
                    100,
                    () => {
                        indeterminateProgress.pulse();
                        return GLib.SOURCE_CONTINUE;
                    }
                );
            };
            const stopPulse = () => {
                if (!this._pulseSourceId) return;
                GLib.source_remove(this._pulseSourceId);
                this._pulseSourceId = 0;
            };
            const unsubMotion = themeController.subscribe(st => {
                if (st.reduceMotion) stopPulse();
                else if (this.get_mapped()) startPulse();
            });
            this.connect('map', startPulse);
            this.connect('unmap', stopPulse);
            this.connect('destroy', () => {
                stopPulse();
                unsubMotion();
            });

            const verticalProgress = new Gtk.ProgressBar({
                orientation: Gtk.Orientation.VERTICAL,
                inverted: true,
                fraction: 0.65,
                height_request: 96,
            });

            const verticalScale = new Gtk.Scale({
                orientation: Gtk.Orientation.VERTICAL,
                inverted: true,
                adjustment: new Gtk.Adjustment({
                    lower: 0,
                    upper: 100,
                    step_increment: 5,
                    value: 60,
                }),
                height_request: 96,
            });

            mainBox.append(
                createPreferencesSection('Progress Bars', [
                    createWidgetRow('Progress Bar (60%)', progressBar),
                    createWidgetRow(
                        'Indeterminate Progress',
                        indeterminateProgress
                    ),
                    createWidgetRow('Vertical Progress', verticalProgress),
                    createWidgetRow('Vertical Scale', verticalScale),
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
                createPreferencesSection('Level Bar', [
                    createWidgetRow('Level Bar', levelBar),
                ])
            );

            // Spinner
            const spinner = Adw.Spinner
                ? new Adw.Spinner()
                : new Gtk.Spinner({
                      spinning: true,
                  });

            mainBox.append(
                createPreferencesSection('Spinner', [
                    createWidgetRow('Active Spinner', spinner),
                ])
            );

            // Separator
            const hSeparator = new Gtk.Separator({
                orientation: Gtk.Orientation.HORIZONTAL,
                width_request: 180,
            });

            mainBox.append(
                createPreferencesSection('Separators', [
                    createWidgetRow('Horizontal Separator', hSeparator),
                ])
            );

            // Image
            const image = new Gtk.Image({
                icon_name: 'face-smile-symbolic',
                pixel_size: 64,
            });

            mainBox.append(
                createPreferencesSection('Images', [
                    createWidgetRow('Icon Image', image),
                ])
            );

            // Picture
            const picture = new Gtk.Picture({
                content_fit: Gtk.ContentFit.CONTAIN,
                height_request: 100,
            });
            // Set a fallback paintable.
            picture.set_paintable(
                Gtk.IconTheme.get_for_display(
                    picture.get_display()
                ).lookup_icon(
                    'image-x-generic-symbolic',
                    null,
                    100,
                    2,
                    Gtk.TextDirection.NONE,
                    0
                )
            );

            mainBox.append(
                createPreferencesSection('Picture', [
                    createWidgetRow('Picture Widget', picture),
                ])
            );

            // Calendar
            const calendar = new Gtk.Calendar({
                halign: Gtk.Align.CENTER,
            });

            const calendarGroup = new Adw.PreferencesGroup({
                title: 'Calendar',
            });
            calendarGroup.add(calendar);

            mainBox.append(calendarGroup);

            // Status Page
            const statusPage = new Adw.StatusPage({
                icon_name: 'dialog-information-symbolic',
                title: 'Status Page',
                description:
                    'This is an Adwaita status page for empty states or errors',
                height_request: 280,
            });

            mainBox.append(
                createPreferencesSection('Status Page', [statusPage])
            );

            // Avatar
            const avatar = new Adw.Avatar({
                text: 'John Doe',
                size: 64,
                show_initials: true,
            });

            mainBox.append(
                createPreferencesSection('Avatar', [
                    createWidgetRow('Adwaita Avatar', avatar),
                ])
            );

            // View Switcher with ViewStack
            const viewStack = new Adw.ViewStack();

            viewStack.add_titled_with_icon(
                new Gtk.Label({label: 'View 1 Content'}),
                'view1',
                'View 1',
                'go-home-symbolic'
            );

            viewStack.add_titled_with_icon(
                new Gtk.Label({label: 'View 2 Content'}),
                'view2',
                'View 2',
                'view-grid-symbolic'
            );

            viewStack.add_titled_with_icon(
                new Gtk.Label({label: 'View 3 Content'}),
                'view3',
                'View 3',
                'preferences-system-symbolic'
            );

            const viewSwitcher = new Adw.ViewSwitcher({
                stack: viewStack,
                policy: Adw.ViewSwitcherPolicy.WIDE,
                halign: Gtk.Align.CENTER,
            });

            const viewBox = bindThemeSpacing(
                new Gtk.Box({
                    orientation: Gtk.Orientation.VERTICAL,
                }),
                (sp, w) => {
                    applyMargins(w, sp.rowPaddingX);
                    w.spacing = sp.rowPaddingX;
                }
            );
            viewBox.append(viewSwitcher);
            viewBox.append(new Gtk.Separator());
            viewBox.append(viewStack);

            mainBox.append(
                createPreferencesSection('View Switcher', [viewBox])
            );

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
                createPreferencesSection('Button Content', [
                    createWidgetRow('Icon + Text Button', buttonWithContent),
                ])
            );

            // Window Title
            const windowTitle = new Adw.WindowTitle({
                title: 'Window Title',
                subtitle: 'Subtitle goes here',
            });

            mainBox.append(
                createPreferencesSection('Window Title', [
                    createWidgetRow('Adwaita WindowTitle', windowTitle),
                ])
            );

            this.set_child(toolbarView);
        }
    }
);
