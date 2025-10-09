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

/**
 * Main application window using Adw.ApplicationWindow
 * Features a navigation view with sidebar for component categories
 */
export const MainWindow = GObject.registerClass(
    class MainWindow extends Adw.ApplicationWindow {
        constructor(application) {
            super({
                application,
                title: 'GTK4/Adwaita Components Showcase',
                default_width: 1000,
                default_height: 700,
            });

            this._buildUI();
        }

        _buildUI() {
            // Create the main breakpoint bin for responsive layout
            const breakpointBin = new Adw.BreakpointBin();

            // Create navigation split view
            this._navigationView = new Adw.NavigationSplitView({
                sidebar_width_fraction: 0.25,
                min_sidebar_width: 200,
                max_sidebar_width: 300,
            });

            // Create sidebar with list of component categories
            const sidebarPage = this._createSidebar();
            this._navigationView.set_sidebar(sidebarPage);

            // Create initial content page
            const contentPage = this._createContentPage();
            this._navigationView.set_content(contentPage);

            breakpointBin.set_child(this._navigationView);
            this.set_content(breakpointBin);
        }

        _createSidebar() {
            const sidebarPage = new Adw.NavigationPage({
                title: 'Components',
                tag: 'sidebar',
            });

            const toolbarView = new Adw.ToolbarView();

            // Header bar for sidebar
            const headerBar = new Adw.HeaderBar();
            toolbarView.add_top_bar(headerBar);

            // Create list box with component categories
            const listBox = new Gtk.ListBox({
                selection_mode: Gtk.SelectionMode.SINGLE,
                css_classes: ['navigation-sidebar'],
            });

            const categories = [
                {title: 'Welcome', icon: 'go-home-symbolic', page: 'welcome'},
                {
                    title: 'Buttons',
                    icon: 'input-touchpad-symbolic',
                    page: 'buttons',
                },
                {title: 'Text Inputs', icon: 'edit-symbolic', page: 'inputs'},
                {
                    title: 'Lists &amp; Trees',
                    icon: 'view-list-symbolic',
                    page: 'lists',
                },
                {
                    title: 'Containers',
                    icon: 'view-grid-symbolic',
                    page: 'containers',
                },
                {
                    title: 'Dialogs &amp; Popovers',
                    icon: 'dialog-information-symbolic',
                    page: 'dialogs',
                },
                {
                    title: 'Misc Widgets',
                    icon: 'applications-utilities-symbolic',
                    page: 'misc',
                },
            ];

            categories.forEach(category => {
                const row = new Adw.ActionRow({
                    title: category.title,
                    activatable: true,
                });

                const icon = new Gtk.Image({
                    icon_name: category.icon,
                    pixel_size: 16,
                });
                row.add_prefix(icon);

                listBox.append(row);
            });

            // Handle row activation
            listBox.connect('row-activated', (listBox, row) => {
                const index = row.get_index();
                this._showPage(categories[index].page);
            });

            const scrolledWindow = new Gtk.ScrolledWindow({
                vexpand: true,
                child: listBox,
            });

            toolbarView.set_content(scrolledWindow);
            sidebarPage.set_child(toolbarView);

            // Select first item by default
            listBox.select_row(listBox.get_row_at_index(0));

            return sidebarPage;
        }

        _createContentPage() {
            this._contentPage = new Adw.NavigationPage({
                title: 'Welcome',
                tag: 'content',
            });

            // Start with welcome page
            this._currentPageWidget = new WelcomePage();
            this._contentPage.set_child(this._currentPageWidget);

            return this._contentPage;
        }

        _showPage(pageId) {
            let newPage;

            switch (pageId) {
                case 'welcome':
                    newPage = new WelcomePage();
                    this._contentPage.set_title('Welcome');
                    break;
                case 'buttons':
                    newPage = new ButtonsPage();
                    this._contentPage.set_title('Buttons');
                    break;
                case 'inputs':
                    newPage = new InputsPage();
                    this._contentPage.set_title('Text Inputs');
                    break;
                case 'lists':
                    newPage = new ListsPage();
                    this._contentPage.set_title('Lists &amp; Trees');
                    break;
                case 'containers':
                    newPage = new ContainersPage();
                    this._contentPage.set_title('Containers');
                    break;
                case 'dialogs':
                    newPage = new DialogsPage();
                    this._contentPage.set_title('Dialogs &amp; Popovers');
                    break;
                case 'misc':
                    newPage = new MiscPage();
                    this._contentPage.set_title('Misc Widgets');
                    break;
                default:
                    return;
            }

            this._contentPage.set_child(newPage);
            this._currentPageWidget = newPage;
        }
    }
);
