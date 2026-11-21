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
 * ContainersPage - Showcases container widgets
 */
export const ContainersPage = GObject.registerClass(
    class ContainersPage extends Adw.Bin {
        constructor() {
            super();

            this._buildUI();
        }

        _buildUI() {
            const {toolbarView, mainBox} = createPageScaffold();

            // Box Container
            const hBox = bindThemeSpacing(
                new Gtk.Box({
                    orientation: Gtk.Orientation.HORIZONTAL,
                }),
                (sp, w) => {
                    applyMargins(w, sp.rowPaddingX);
                    w.spacing = sp.rowPaddingX;
                }
            );
            hBox.append(new Gtk.Button({label: 'Button 1'}));
            hBox.append(new Gtk.Button({label: 'Button 2'}));
            hBox.append(new Gtk.Button({label: 'Button 3'}));

            mainBox.append(
                createPreferencesSection('Box (Horizontal)', [hBox])
            );

            // Frame
            const frame = new Gtk.Frame();
            const frameLabel = bindThemeSpacing(
                new Gtk.Label({
                    label: 'Content inside a frame',
                }),
                (sp, w) => applyMargins(w, sp.panelPadding)
            );
            frame.set_child(frameLabel);

            const frameBox = bindThemeSpacing(
                new Gtk.Box({
                    orientation: Gtk.Orientation.VERTICAL,
                }),
                (sp, w) => {
                    w.spacing = sp.rowPaddingX;
                }
            );
            frameBox.append(
                new Gtk.Label({
                    label: 'Frame',
                    halign: Gtk.Align.START,
                    css_classes: ['heading'],
                })
            );
            frameBox.append(frame);
            mainBox.append(frameBox);

            // Paned
            const startPaneLabel = bindThemeSpacing(
                new Gtk.Label({label: 'Left Pane'}),
                (sp, w) => applyMargins(w, sp.rowPaddingX)
            );
            const endPaneLabel = bindThemeSpacing(
                new Gtk.Label({label: 'Right Pane'}),
                (sp, w) => applyMargins(w, sp.rowPaddingX)
            );
            const paned = new Gtk.Paned({
                orientation: Gtk.Orientation.HORIZONTAL,
                start_child: startPaneLabel,
                end_child: endPaneLabel,
                wide_handle: true,
                height_request: 100,
            });

            mainBox.append(createPreferencesSection('Paned', [paned]));

            // Notebook (Tabs)
            const notebook = new Gtk.Notebook();

            for (let i = 1; i <= 3; i++) {
                const label = bindThemeSpacing(
                    new Gtk.Label({label: `Content of Tab ${i}`}),
                    (sp, w) => applyMargins(w, sp.panelPadding)
                );
                const tabLabel = new Gtk.Label({label: `Tab ${i}`});
                notebook.append_page(label, tabLabel);
            }

            mainBox.append(
                createPreferencesSection('Notebook (Tabs)', [notebook])
            );

            // Stack with Sidebar
            const stack = new Gtk.Stack({
                transition_type: Gtk.StackTransitionType.SLIDE_LEFT_RIGHT,
            });

            stack.add_titled(
                new Gtk.Label({label: 'First Page'}),
                'page1',
                'Page 1'
            );
            stack.add_titled(
                new Gtk.Label({label: 'Second Page'}),
                'page2',
                'Page 2'
            );
            stack.add_titled(
                new Gtk.Label({label: 'Third Page'}),
                'page3',
                'Page 3'
            );

            const stackSidebar = new Gtk.StackSidebar({
                stack: stack,
                vexpand: true,
            });

            const stackBox = bindThemeSpacing(
                new Gtk.Box({
                    orientation: Gtk.Orientation.HORIZONTAL,
                    height_request: 130,
                }),
                (sp, w) => {
                    w.spacing = sp.rowPaddingX;
                }
            );
            stackBox.append(stackSidebar);
            stackBox.append(stack);
            stack.hexpand = true;

            mainBox.append(
                createPreferencesSection('Stack with Sidebar', [stackBox])
            );

            // Stack Switcher
            const stack2 = new Gtk.Stack();
            stack2.add_titled(
                new Gtk.Label({label: 'View 1'}),
                'view1',
                'View 1'
            );
            stack2.add_titled(
                new Gtk.Label({label: 'View 2'}),
                'view2',
                'View 2'
            );

            const stackSwitcher = new Gtk.StackSwitcher({
                stack: stack2,
                halign: Gtk.Align.CENTER,
            });

            const switcherBox = bindThemeSpacing(
                new Gtk.Box({
                    orientation: Gtk.Orientation.VERTICAL,
                }),
                (sp, w) => {
                    applyMargins(w, sp.rowPaddingX);
                    w.spacing = sp.rowPaddingX;
                }
            );
            switcherBox.append(stackSwitcher);
            switcherBox.append(new Gtk.Separator());
            switcherBox.append(stack2);

            mainBox.append(
                createPreferencesSection('Stack Switcher', [switcherBox])
            );

            // Adwaita Carousel
            const carousel = new Adw.Carousel({
                height_request: 150,
                overflow: Gtk.Overflow.HIDDEN,
            });

            for (let i = 1; i <= 3; i++) {
                const page = new Gtk.Box({
                    orientation: Gtk.Orientation.VERTICAL,
                    valign: Gtk.Align.CENTER,
                    hexpand: true,
                    vexpand: true,
                });
                page.append(
                    new Gtk.Label({
                        label: `Carousel Page ${i}`,
                        halign: Gtk.Align.CENTER,
                        css_classes: ['title-1'],
                    })
                );
                carousel.append(page);
            }

            const carouselIndicator = new Adw.CarouselIndicatorDots({
                carousel: carousel,
            });

            const carouselBox = bindThemeSpacing(
                new Gtk.Box({
                    orientation: Gtk.Orientation.VERTICAL,
                }),
                (sp, w) => {
                    w.spacing = sp.rowPaddingX;
                }
            );
            carouselBox.append(carousel);
            carouselBox.append(carouselIndicator);

            mainBox.append(
                createPreferencesSection('Adwaita Carousel', [carouselBox])
            );

            // Clamp
            const clampLabel = bindThemeSpacing(
                new Gtk.Label({
                    label: 'This content is clamped to 400px maximum width',
                    wrap: true,
                }),
                (sp, w) => applyMargins(w, sp.rowPaddingX)
            );
            const clampDemo = new Adw.Clamp({
                maximum_size: 400,
                child: clampLabel,
            });

            mainBox.append(
                createPreferencesSection('Adwaita Clamp', [clampDemo])
            );

            // Bin
            const binDemo = new Adw.Bin({
                child: new Gtk.Button({
                    label: 'Button in Bin',
                    halign: Gtk.Align.CENTER,
                    valign: Gtk.Align.CENTER,
                }),
                height_request: 100,
            });

            mainBox.append(createPreferencesSection('Adwaita Bin', [binDemo]));

            this.set_child(toolbarView);
        }
    }
);
