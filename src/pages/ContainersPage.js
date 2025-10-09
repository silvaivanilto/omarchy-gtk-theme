import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Adw from 'gi://Adw?version=1';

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

            // Box Container
            const hBox = new Gtk.Box({
                orientation: Gtk.Orientation.HORIZONTAL,
                spacing: 12,
                margin_start: 12,
                margin_end: 12,
                margin_top: 12,
                margin_bottom: 12,
            });
            hBox.append(new Gtk.Button({label: 'Button 1'}));
            hBox.append(new Gtk.Button({label: 'Button 2'}));
            hBox.append(new Gtk.Button({label: 'Button 3'}));

            mainBox.append(this._createFrameSection('Box (Horizontal)', hBox));

            // Frame
            const frame = new Gtk.Frame({
                margin_start: 12,
                margin_end: 12,
                margin_top: 12,
                margin_bottom: 12,
            });
            const frameLabel = new Gtk.Label({
                label: 'Content inside a frame',
                margin_start: 24,
                margin_end: 24,
                margin_top: 24,
                margin_bottom: 24,
            });
            frame.set_child(frameLabel);

            mainBox.append(this._createFrameSection('Frame', frame));

            // Paned
            const paned = new Gtk.Paned({
                orientation: Gtk.Orientation.HORIZONTAL,
                start_child: new Gtk.Label({
                    label: 'Left Pane',
                    margin_start: 12,
                    margin_end: 12,
                    margin_top: 12,
                    margin_bottom: 12,
                }),
                end_child: new Gtk.Label({
                    label: 'Right Pane',
                    margin_start: 12,
                    margin_end: 12,
                    margin_top: 12,
                    margin_bottom: 12,
                }),
                wide_handle: true,
                height_request: 100,
            });

            mainBox.append(this._createFrameSection('Paned', paned));

            // Notebook (Tabs)
            const notebook = new Gtk.Notebook();

            for (let i = 1; i <= 3; i++) {
                const label = new Gtk.Label({
                    label: `Content of Tab ${i}`,
                    margin_start: 24,
                    margin_end: 24,
                    margin_top: 24,
                    margin_bottom: 24,
                });
                const tabLabel = new Gtk.Label({label: `Tab ${i}`});
                notebook.append_page(label, tabLabel);
            }

            mainBox.append(
                this._createFrameSection('Notebook (Tabs)', notebook)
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
            });

            const stackBox = new Gtk.Box({
                orientation: Gtk.Orientation.HORIZONTAL,
                spacing: 12,
            });
            stackBox.append(stackSidebar);
            stackBox.append(
                new Gtk.Separator({
                    orientation: Gtk.Orientation.VERTICAL,
                })
            );
            stackBox.append(stack);
            stack.hexpand = true;

            mainBox.append(
                this._createFrameSection('Stack with Sidebar', stackBox)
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

            const switcherBox = new Gtk.Box({
                orientation: Gtk.Orientation.VERTICAL,
                spacing: 12,
                margin_start: 12,
                margin_end: 12,
                margin_top: 12,
                margin_bottom: 12,
            });
            switcherBox.append(stackSwitcher);
            switcherBox.append(new Gtk.Separator());
            switcherBox.append(stack2);

            mainBox.append(
                this._createFrameSection('Stack Switcher', switcherBox)
            );

            // Adwaita Carousel
            const carousel = new Adw.Carousel({
                height_request: 150,
            });

            for (let i = 1; i <= 3; i++) {
                const page = new Gtk.Box({
                    orientation: Gtk.Orientation.VERTICAL,
                    valign: Gtk.Align.CENTER,
                    halign: Gtk.Align.CENTER,
                });
                page.append(
                    new Gtk.Label({
                        label: `Carousel Page ${i}`,
                        css_classes: ['title-1'],
                    })
                );
                carousel.append(page);
            }

            const carouselIndicator = new Adw.CarouselIndicatorDots({
                carousel: carousel,
            });

            const carouselBox = new Gtk.Box({
                orientation: Gtk.Orientation.VERTICAL,
                spacing: 12,
            });
            carouselBox.append(carousel);
            carouselBox.append(carouselIndicator);

            mainBox.append(
                this._createFrameSection('Adwaita Carousel', carouselBox)
            );

            // Clamp
            const clampDemo = new Adw.Clamp({
                maximum_size: 400,
                child: new Gtk.Label({
                    label: 'This content is clamped to 400px maximum width',
                    wrap: true,
                    margin_start: 12,
                    margin_end: 12,
                    margin_top: 12,
                    margin_bottom: 12,
                }),
            });

            mainBox.append(
                this._createFrameSection('Adwaita Clamp', clampDemo)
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

            mainBox.append(this._createFrameSection('Adwaita Bin', binDemo));

            clamp.set_child(mainBox);
            scrolledWindow.set_child(clamp);
            toolbarView.set_content(scrolledWindow);

            // Set the toolbar view as the child of this Bin
            this.set_child(toolbarView);
        }

        _createFrameSection(title, widget) {
            const group = new Adw.PreferencesGroup({
                title: title,
            });

            const frame = new Gtk.Frame({
                child: widget,
            });

            const row = new Adw.PreferencesRow();
            row.set_child(frame);
            group.add(row);

            return group;
        }
    }
);
