import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Adw from 'gi://Adw?version=1';

import {
    applyMargins,
    bindThemeSpacing,
    createPageScaffold,
    createPreferencesSection,
} from '../components/PageHelpers.js';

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
            const {toolbarView, mainBox} = createPageScaffold();

            // Simple ListBox
            const listBox = new Gtk.ListBox({
                selection_mode: Gtk.SelectionMode.SINGLE,
            });

            for (let i = 1; i <= 3; i++) {
                const label = bindThemeSpacing(
                    new Gtk.Label({
                        label: `List Item ${i}`,
                        xalign: 0,
                    }),
                    (sp, w) => applyMargins(w, sp.rowPaddingX)
                );
                listBox.append(label);
            }

            mainBox.append(createPreferencesSection('Simple ListBox', [listBox]));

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
                icon_name: 'object-select-symbolic',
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
            const flowBox = bindThemeSpacing(
                new Gtk.FlowBox({
                    selection_mode: Gtk.SelectionMode.NONE,
                }),
                (sp, w) => {
                    applyMargins(w, sp.rowPaddingX);
                    w.column_spacing = sp.rowPaddingX;
                    w.row_spacing = sp.rowPaddingX;
                }
            );

            for (let i = 1; i <= 6; i++) {
                const button = new Gtk.Button({
                    label: `Item ${i}`,
                    width_request: 80,
                    height_request: 60,
                });
                flowBox.append(button);
            }

            mainBox.append(createPreferencesSection('Flow Box', [flowBox]));

            this.set_child(toolbarView);
        }
    }
);
