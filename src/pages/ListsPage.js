import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Adw from 'gi://Adw?version=1';
import Gio from 'gi://Gio';

/**
 * ListsPage - Showcases list boxes, list views, and tree views
 */
export const ListsPage = GObject.registerClass(
    class ListsPage extends Adw.Bin {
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

            // Simple ListBox
            const listBox = new Gtk.ListBox({
                selection_mode: Gtk.SelectionMode.SINGLE,
            });

            for (let i = 1; i <= 3; i++) {
                const label = new Gtk.Label({
                    label: `List Item ${i}`,
                    xalign: 0,
                    margin_start: 12,
                    margin_end: 12,
                    margin_top: 12,
                    margin_bottom: 12,
                });
                listBox.append(label);
            }

            const listFrame = new Gtk.Frame({
                child: listBox,
            });

            const listGroup = new Adw.PreferencesGroup({
                title: 'Simple ListBox',
            });
            const listRow = new Adw.PreferencesRow();
            listRow.set_child(listFrame);
            listGroup.add(listRow);

            mainBox.append(listGroup);

            // Adwaita Action Rows
            const actionGroup = new Adw.PreferencesGroup({
                title: 'Action Rows',
            });

            const actionRow1 = new Adw.ActionRow({
                title: 'Action Row',
                subtitle: 'With a subtitle',
                activatable: true,
            });
            const icon1 = new Gtk.Image({
                icon_name: 'emblem-default-symbolic',
            });
            actionRow1.add_prefix(icon1);

            const actionRow2 = new Adw.ActionRow({
                title: 'Row with Switch',
                subtitle: 'Toggle me',
                activatable: true,
            });
            const switch2 = new Gtk.Switch({
                valign: Gtk.Align.CENTER,
            });
            actionRow2.add_suffix(switch2);
            actionRow2.set_activatable_widget(switch2);

            const actionRow3 = new Adw.ActionRow({
                title: 'Row with Arrow',
                subtitle: 'Click for more',
                activatable: true,
            });
            const arrow = new Gtk.Image({
                icon_name: 'go-next-symbolic',
            });
            actionRow3.add_suffix(arrow);

            actionGroup.add(actionRow1);
            actionGroup.add(actionRow2);
            actionGroup.add(actionRow3);

            mainBox.append(actionGroup);

            // Expander Rows
            const expanderGroup = new Adw.PreferencesGroup({
                title: 'Expander Rows',
            });

            const expanderRow = new Adw.ExpanderRow({
                title: 'Expandable Row',
                subtitle: 'Click to expand',
            });

            const subRow1 = new Adw.ActionRow({
                title: 'Sub-item 1',
            });
            const subRow2 = new Adw.ActionRow({
                title: 'Sub-item 2',
            });

            expanderRow.add_row(subRow1);
            expanderRow.add_row(subRow2);

            expanderGroup.add(expanderRow);

            mainBox.append(expanderGroup);

            // List with checkboxes
            const checkGroup = new Adw.PreferencesGroup({
                title: 'List with Checkboxes',
            });

            for (let i = 1; i <= 3; i++) {
                const row = new Adw.ActionRow({
                    title: `Checkbox Item ${i}`,
                });
                const check = new Gtk.CheckButton({
                    valign: Gtk.Align.CENTER,
                });
                row.add_prefix(check);
                row.set_activatable_widget(check);
                checkGroup.add(row);
            }

            mainBox.append(checkGroup);

            // Flow Box
            const flowBox = new Gtk.FlowBox({
                selection_mode: Gtk.SelectionMode.NONE,
                column_spacing: 12,
                row_spacing: 12,
                margin_start: 12,
                margin_end: 12,
                margin_top: 12,
                margin_bottom: 12,
            });

            for (let i = 1; i <= 6; i++) {
                const button = new Gtk.Button({
                    label: `Item ${i}`,
                    width_request: 80,
                    height_request: 60,
                });
                flowBox.append(button);
            }

            const flowFrame = new Gtk.Frame({
                child: flowBox,
            });

            const flowGroup = new Adw.PreferencesGroup({
                title: 'Flow Box',
            });
            const flowRow = new Adw.PreferencesRow();
            flowRow.set_child(flowFrame);
            flowGroup.add(flowRow);

            mainBox.append(flowGroup);

            clamp.set_child(mainBox);
            scrolledWindow.set_child(clamp);
            toolbarView.set_content(scrolledWindow);

            // Set the toolbar view as the child of this Bin
            this.set_child(toolbarView);
        }
    }
);
