import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Gdk from 'gi://Gdk?version=4.0';
import Adw from 'gi://Adw?version=1';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

/**
 * WelcomePage - Welcome screen with Omarchy logo and information
 */
export const WelcomePage = GObject.registerClass(
    class WelcomePage extends Adw.Bin {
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
                maximum_size: 900,
                margin_top: 24,
                margin_bottom: 24,
                margin_start: 12,
                margin_end: 12,
            });

            const mainBox = new Gtk.Box({
                orientation: Gtk.Orientation.VERTICAL,
                spacing: 24,
                halign: Gtk.Align.CENTER,
            });

            // ASCII Logo
            const logoLabel = new Gtk.Label({
                label: this._loadLogo(),
                use_markup: true,
                halign: Gtk.Align.CENTER,
                css_classes: ['monospace'],
            });

            mainBox.append(logoLabel);

            // Title
            const titleLabel = new Gtk.Label({
                label: '<span size="x-large" weight="bold">Omarchy GTK Theme Showcase</span>',
                use_markup: true,
                halign: Gtk.Align.CENTER,
                margin_top: 12,
            });
            mainBox.append(titleLabel);

            // Description
            const descLabel = new Gtk.Label({
                label: 'A comprehensive showcase of GTK4 and Adwaita components\nstyled with the Omarchy theme',
                halign: Gtk.Align.CENTER,
                justify: Gtk.Justification.CENTER,
                margin_top: 6,
            });
            mainBox.append(descLabel);

            // Features card
            const featuresGroup = new Adw.PreferencesGroup({
                title: 'Theme Features',
                margin_top: 24,
            });

            const tokyoNightRow = new Adw.ActionRow({
                title: 'Tokyo Night Color Palette',
                subtitle: 'Beautiful dark theme with vibrant colors',
            });
            const tokyoIcon = new Gtk.Image({
                icon_name: 'weather-clear-night-symbolic',
                pixel_size: 24,
            });
            tokyoNightRow.add_prefix(tokyoIcon);
            featuresGroup.add(tokyoNightRow);

            const sharpRow = new Adw.ActionRow({
                title: 'Sharp Corners',
                subtitle: 'Hyprland-inspired zero border-radius aesthetic',
            });
            const sharpIcon = new Gtk.Image({
                icon_name: 'view-grid-symbolic',
                pixel_size: 24,
            });
            sharpRow.add_prefix(sharpIcon);
            featuresGroup.add(sharpRow);

            const portableRow = new Adw.ActionRow({
                title: 'Universal GTK Theming',
                subtitle:
                    'The style.css file works with any GTK binding (Python, Rust, C, Vala, etc.), not just JavaScript',
            });
            const portableIcon = new Gtk.Image({
                icon_name: 'emblem-shared-symbolic',
                pixel_size: 24,
            });
            portableRow.add_prefix(portableIcon);
            featuresGroup.add(portableRow);

            mainBox.append(featuresGroup);

            // About card
            const aboutGroup = new Adw.PreferencesGroup({
                title: 'About',
                margin_top: 12,
            });

            const aboutRow = new Adw.ActionRow({
                title: 'What is this?',
                subtitle:
                    'This application demonstrates all GTK4/Adwaita widgets with the Omarchy theme applied. Use the sidebar to explore different component categories and see how the Tokyo Night theme with sharp corners affects the appearance of each widget.',
            });
            aboutRow.subtitle_lines = 0;
            aboutGroup.add(aboutRow);

            const usageRow = new Adw.ActionRow({
                title: 'Using the Theme',
                subtitle:
                    'Copy src/style.css to your own GTK4 application to apply the Omarchy theme. The CSS is framework-agnostic and will work with PyGObject, Rust GTK bindings, Vala, C, or any other GTK4 implementation.',
            });
            usageRow.subtitle_lines = 0;
            aboutGroup.add(usageRow);

            mainBox.append(aboutGroup);

            // Resources and community links
            const resourcesGroup = new Adw.PreferencesGroup({
                title: 'Resources &amp; Community',
                margin_top: 12,
            });

            const websiteRow = new Adw.ActionRow({
                title: 'Official Website',
                subtitle: 'omarchy.org',
                activatable: true,
            });
            const websiteIcon = new Gtk.Image({
                icon_name: 'web-browser-symbolic',
                pixel_size: 24,
            });
            websiteRow.add_prefix(websiteIcon);
            const websiteArrow = new Gtk.Image({
                icon_name: 'go-next-symbolic',
            });
            websiteRow.add_suffix(websiteArrow);
            websiteRow.connect('activated', () => {
                Gtk.show_uri(
                    this.get_root(),
                    'https://omarchy.org',
                    Gdk.CURRENT_TIME
                );
            });
            resourcesGroup.add(websiteRow);

            const youtubeRow = new Adw.ActionRow({
                title: 'YouTube Video',
                subtitle: 'Watch the Omarchy theme showcase',
                activatable: true,
            });
            const youtubeIcon = this._createSvgIcon('youtube.svg');
            youtubeRow.add_prefix(youtubeIcon);
            const youtubeArrow = new Gtk.Image({
                icon_name: 'go-next-symbolic',
            });
            youtubeRow.add_suffix(youtubeArrow);
            youtubeRow.connect('activated', () => {
                Gtk.show_uri(
                    this.get_root(),
                    'https://www.youtube.com/watch?v=TcHY0AEd2Uw',
                    Gdk.CURRENT_TIME
                );
            });
            resourcesGroup.add(youtubeRow);

            const manualRow = new Adw.ActionRow({
                title: 'The Omarchy Manual',
                subtitle: 'Complete documentation and guide',
                activatable: true,
            });
            const manualIcon = this._createSvgIcon('manual.svg');
            manualRow.add_prefix(manualIcon);
            const manualArrow = new Gtk.Image({
                icon_name: 'go-next-symbolic',
            });
            manualRow.add_suffix(manualArrow);
            manualRow.connect('activated', () => {
                Gtk.show_uri(
                    this.get_root(),
                    'https://learn.omacom.io/2/the-omarchy-manual',
                    Gdk.CURRENT_TIME
                );
            });
            resourcesGroup.add(manualRow);

            const githubRow = new Adw.ActionRow({
                title: 'GitHub Repository',
                subtitle: 'Source code and contributions',
                activatable: true,
            });
            const githubIcon = this._createSvgIcon('github.svg');
            githubRow.add_prefix(githubIcon);
            const githubArrow = new Gtk.Image({
                icon_name: 'go-next-symbolic',
            });
            githubRow.add_suffix(githubArrow);
            githubRow.connect('activated', () => {
                Gtk.show_uri(
                    this.get_root(),
                    'https://github.com/basecamp/omarchy',
                    Gdk.CURRENT_TIME
                );
            });
            resourcesGroup.add(githubRow);

            const discordRow = new Adw.ActionRow({
                title: 'Discord Community',
                subtitle: 'Join the discussion and get help',
                activatable: true,
            });
            const discordIcon = this._createSvgIcon('discord.svg');
            discordRow.add_prefix(discordIcon);
            const discordArrow = new Gtk.Image({
                icon_name: 'go-next-symbolic',
            });
            discordRow.add_suffix(discordArrow);
            discordRow.connect('activated', () => {
                Gtk.show_uri(
                    this.get_root(),
                    'https://discord.com/invite/tXFUdasqhY',
                    Gdk.CURRENT_TIME
                );
            });
            resourcesGroup.add(discordRow);

            mainBox.append(resourcesGroup);

            // Credits
            const creditsLabel = new Gtk.Label({
                label: '<span size="small">GTK4 • Adwaita • Tokyo Night • Hyprland-inspired</span>',
                use_markup: true,
                halign: Gtk.Align.CENTER,
                margin_top: 12,
                css_classes: ['dim-label'],
            });
            mainBox.append(creditsLabel);

            clamp.set_child(mainBox);
            scrolledWindow.set_child(clamp);
            toolbarView.set_content(scrolledWindow);

            // Set the toolbar view as the child of this Bin
            this.set_child(toolbarView);
        }

        _loadLogo() {
            const logoPath = GLib.build_filenamev([
                GLib.get_home_dir(),
                '.local',
                'share',
                'omarchy',
                'logo.txt',
            ]);

            try {
                const file = Gio.File.new_for_path(logoPath);
                const [success, contents] = file.load_contents(null);

                if (success) {
                    const decoder = new TextDecoder('utf-8');
                    const logoText = decoder.decode(contents);
                    // Wrap in green color using Tokyo Night green
                    return `<span foreground="#9ece6a" weight="bold">${GLib.markup_escape_text(logoText, -1)}</span>`;
                }
            } catch (e) {
                logError(e, 'Failed to load logo');
            }

            // Fallback logo if file doesn't exist
            return `<span foreground="#9ece6a" weight="bold">
 ██████╗ ███╗   ███╗ █████╗ ██████╗  ██████╗██╗  ██╗██╗   ██╗
██╔═══██╗████╗ ████║██╔══██╗██╔══██╗██╔════╝██║  ██║╚██╗ ██╔╝
██║   ██║██╔████╔██║███████║██████╔╝██║     ███████║ ╚████╔╝
██║   ██║██║╚██╔╝██║██╔══██║██╔══██╗██║     ██╔══██║  ╚██╔╝
╚██████╔╝██║ ╚═╝ ██║██║  ██║██║  ██║╚██████╗██║  ██║   ██║
 ╚═════╝ ╚═╝     ╚═╝╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝   ╚═╝
</span>`;
        }

        _createSvgIcon(filename) {
            // Get the path to the resources directory
            const scriptPath = import.meta.url.replace('file://', '');
            const scriptDir = GLib.path_get_dirname(scriptPath);
            const projectRoot = GLib.path_get_dirname(
                GLib.path_get_dirname(scriptDir)
            );
            const iconPath = GLib.build_filenamev([
                projectRoot,
                'resources',
                filename,
            ]);

            // Create an Image widget from the SVG file
            const image = new Gtk.Image({
                file: iconPath,
                pixel_size: 24,
                css_classes: ['svg-icon'],
            });

            return image;
        }
    }
);
