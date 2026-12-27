import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Adw from 'gi://Adw?version=1';

import {WelcomePage} from '../pages/WelcomePage.js';
import {ButtonsPage} from '../pages/ButtonsPage.js';
import {InputsPage} from '../pages/InputsPage.js';
import {ListsPage} from '../pages/ListsPage.js';
import {ContainersPage} from '../pages/ContainersPage.js';
import {DialogsPage} from '../pages/DialogsPage.js';
import {MiscPage} from '../pages/MiscPage.js';

const PAGE_FACTORIES = {
    welcome: () => new WelcomePage(),
    buttons: () => new ButtonsPage(),
    inputs: () => new InputsPage(),
    lists: () => new ListsPage(),
    containers: () => new ContainersPage(),
    dialogs: () => new DialogsPage(),
    misc: () => new MiscPage(),
};

/**
 * Main application window using Adw.ApplicationWindow
 * Features a ToastOverlay and a NavigationSplitView for component categories.
 */
export const MainWindow = GObject.registerClass(
    class MainWindow extends Adw.ApplicationWindow {
        constructor(application) {
            super({
                application,
                title: 'Omarchy GTK Theme Showcase',
                default_width: 1000,
                default_height: 700,
                width_request: 360,
                height_request: 294,
            });

            this._buildUI();
            this.connect('destroy', () => {
                for (const page of Object.values(this._pages || {})) {
                    if (page && page !== this._currentPageWidget) {
                        page.run_dispose();
                    }
                }
                this._pages = {};
            });
        }

        addToast(toast) {
            this._toastOverlay.add_toast(toast);
        }

        _buildUI() {
            this._toastOverlay = new Adw.ToastOverlay();

            this._navigationView = new Adw.NavigationSplitView({
                sidebar_width_fraction: 0.25,
                min_sidebar_width: 200,
                max_sidebar_width: 300,
                show_content: true,
            });
            // Tiled into a narrow slot, show the sidebar and the page one at a time.
            const narrow = new Adw.Breakpoint({
                condition: Adw.BreakpointCondition.parse('max-width: 600px'),
            });
            narrow.add_setter(this._navigationView, 'collapsed', true);
            this.add_breakpoint(narrow);

            const sidebarPage = this._createSidebar();
            this._navigationView.set_sidebar(sidebarPage);

            const contentPage = this._createContentPage();
            this._navigationView.set_content(contentPage);

            this._toastOverlay.set_child(this._navigationView);
            this.set_content(this._toastOverlay);
        }

        _createSidebar() {
            const sidebarPage = new Adw.NavigationPage({
                title: 'Components',
                tag: 'sidebar',
            });

            const toolbarView = new Adw.ToolbarView();
            const headerBar = new Adw.HeaderBar();
            toolbarView.add_top_bar(headerBar);

            const listBox = new Gtk.ListBox({
                selection_mode: Gtk.SelectionMode.SINGLE,
                css_classes: ['navigation-sidebar'],
            });

            this._categories = [
                {
                    rowTitle: 'Welcome',
                    pageTitle: 'Welcome',
                    icon: 'go-home-symbolic',
                    page: 'welcome',
                },
                {
                    rowTitle: 'Buttons',
                    pageTitle: 'Buttons',
                    icon: 'input-touchpad-symbolic',
                    page: 'buttons',
                },
                {
                    rowTitle: 'Text Inputs',
                    pageTitle: 'Text Inputs',
                    icon: 'document-edit-symbolic',
                    page: 'inputs',
                },
                {
                    rowTitle: 'Lists &amp; Trees',
                    pageTitle: 'Lists & Trees',
                    icon: 'view-list-symbolic',
                    page: 'lists',
                },
                {
                    rowTitle: 'Containers',
                    pageTitle: 'Containers',
                    icon: 'view-grid-symbolic',
                    page: 'containers',
                },
                {
                    rowTitle: 'Dialogs &amp; Popovers',
                    pageTitle: 'Dialogs & Popovers',
                    icon: 'dialog-information-symbolic',
                    page: 'dialogs',
                },
                {
                    rowTitle: 'Misc Widgets',
                    pageTitle: 'Misc Widgets',
                    icon: 'applications-utilities-symbolic',
                    page: 'misc',
                },
            ];

            this._categories.forEach(category => {
                const row = new Adw.ActionRow({
                    title: category.rowTitle,
                    activatable: true,
                });

                const icon = new Gtk.Image({
                    icon_name: category.icon,
                    pixel_size: 16,
                });
                row.add_prefix(icon);

                listBox.append(row);
            });

            listBox.connect('row-activated', (_listBox, row) => {
                const category = this._categories[row.get_index()];
                if (category) {
                    this._showPage(category.page, category.pageTitle);
                }
            });
            this._sidebarList = listBox;

            const scrolledWindow = new Gtk.ScrolledWindow({
                vexpand: true,
                child: listBox,
            });

            toolbarView.set_content(scrolledWindow);
            sidebarPage.set_child(toolbarView);

            listBox.select_row(listBox.get_row_at_index(0));

            return sidebarPage;
        }

        _createContentPage() {
            this._contentPage = new Adw.NavigationPage({
                title: 'Welcome',
                tag: 'content',
            });

            this._pages = {
                welcome: new WelcomePage(),
            };
            this._currentPageWidget = this._pages.welcome;
            this._contentPage.set_child(this._currentPageWidget);

            return this._contentPage;
        }

        showPage(pageId) {
            const idx = this._categories.findIndex(c => c.page === pageId);
            if (idx < 0) return false;
            const cat = this._categories[idx];
            this._sidebarList.select_row(
                this._sidebarList.get_row_at_index(idx)
            );
            this._showPage(cat.page, cat.pageTitle);
            return true;
        }

        _showPage(pageId, pageTitle) {
            const factory = PAGE_FACTORIES[pageId];
            if (!factory) return;

            if (!this._pages[pageId]) {
                this._pages[pageId] = factory();
            }
            const nextPage = this._pages[pageId];
            this._contentPage.set_title(pageTitle);
            this._contentPage.set_child(nextPage);
            this._currentPageWidget = nextPage;
            this._navigationView.show_content = true;
        }
    }
);
