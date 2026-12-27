import GObject from 'gi://GObject';
import Gtk from 'gi://Gtk?version=4.0';
import Adw from 'gi://Adw?version=1';
import GLib from 'gi://GLib';

import {BlockArt} from '../components/BlockArt.js';
import {createPageScaffold} from '../components/PageHelpers.js';
import {recolorSvgTexture, themeController} from '../theme.js';

const SVG_ICON_SIZE = 24;

const LOGO_ART = `
                 ▄▄▄
 ▄█████▄    ▄███████████▄    ▄███████   ▄███████   ▄███████   ▄█   █▄    ▄█   █▄
███   ███  ███   ███   ███  ███   ███  ███   ███  ███   ███  ███   ███  ███   ███
███   ███  ███   ███   ███  ███   ███  ███   ███  ███   █▀   ███   ███  ███   ███
███   ███  ███   ███   ███ ▄███▄▄▄███ ▄███▄▄▄██▀  ███       ▄███▄▄▄███▄ ███▄▄▄███
███   ███  ███   ███   ███ ▀███▀▀▀███ ▀███▀▀▀▀    ███      ▀▀███▀▀▀███  ▀▀▀▀▀▀███
███   ███  ███   ███   ███  ███   ███ ██████████  ███   █▄   ███   ███  ▄██   ███
███   ███  ███   ███   ███  ███   ███  ███   ███  ███   ███  ███   ███  ███   ███
 ▀█████▀    ▀█   ███   █▀   ███   █▀   ███   ███  ███████▀   ███   █▀    ▀█████▀
                                       ███   █▀`;

/**
 * WelcomePage - Welcome screen with Omarchy logo, active theme info, and links.
 */
export const WelcomePage = GObject.registerClass(
    class WelcomePage extends Adw.Bin {
        constructor() {
            super();

            this._svgIcons = [];
            this._buildUI();
            this._syncTheme(themeController.state);
            this._unsubscribe = themeController.subscribe(state =>
                this._syncTheme(state)
            );
            this.connect('destroy', () => {
                if (this._unsubscribe) {
                    this._unsubscribe();
                    this._unsubscribe = null;
                }
            });
        }

        _buildUI() {
            const {toolbarView, mainBox} = createPageScaffold({
                maxWidth: 900,
                mainBoxProps: {halign: Gtk.Align.FILL},
            });

            this._logo = new BlockArt(LOGO_ART, {
                halign: Gtk.Align.CENTER,
            });
            this._logo.update_property(
                [Gtk.AccessibleProperty.LABEL],
                ['Omarchy']
            );
            mainBox.append(this._logo);

            this._titleLabel = new Gtk.Label({
                label: 'Omarchy GTK Theme Showcase',
                halign: Gtk.Align.CENTER,
                justify: Gtk.Justification.CENTER,
                wrap: true,
                css_classes: ['title-1'],
            });
            mainBox.append(this._titleLabel);

            this._descLabel = new Gtk.Label({
                label: 'GTK4 and Adwaita components built for Omarchy\n(foreground glass, monospace type, flat surfaces, Hyprland rounding)',
                halign: Gtk.Align.CENTER,
                justify: Gtk.Justification.CENTER,
                wrap: true,
                css_classes: ['dim-label'],
            });
            mainBox.append(this._descLabel);

            this._featuresGroup = new Adw.PreferencesGroup({
                title: 'Theme Features',
            });
            const featuresGroup = this._featuresGroup;

            this._activeThemeRow = new Adw.ActionRow({
                title: 'Active Theme',
                subtitle: 'Loading…',
            });
            this._activeThemeRow.add_prefix(
                new Gtk.Image({
                    icon_name: 'weather-clear-night-symbolic',
                    pixel_size: 24,
                })
            );
            featuresGroup.add(this._activeThemeRow);

            const glassRow = new Adw.ActionRow({
                title: 'Foreground Glass &amp; Accent Discipline',
                subtitle:
                    'Controls use translucent foreground fills; accent marks only selection and active indicators',
            });
            glassRow.add_prefix(
                new Gtk.Image({
                    icon_name: 'applications-graphics-symbolic',
                    pixel_size: 24,
                })
            );
            featuresGroup.add(glassRow);

            const sharpRow = new Adw.ActionRow({
                title: 'Hyprland Corners &amp; Monospace',
                subtitle:
                    'Follows decoration:rounding (0px default), fontconfig monospace, and flat surfaces',
            });
            sharpRow.add_prefix(
                new Gtk.Image({
                    icon_name: 'view-grid-symbolic',
                    pixel_size: 24,
                })
            );
            featuresGroup.add(sharpRow);

            const portableRow = new Adw.ActionRow({
                title: 'Universal GTK4 CSS + Live Following',
                subtitle:
                    'Standalone src/style.css works in any GTK4 binding; follows the live Omarchy theme files when present',
            });
            portableRow.add_prefix(
                new Gtk.Image({
                    icon_name: 'preferences-system-symbolic',
                    pixel_size: 24,
                })
            );
            featuresGroup.add(portableRow);

            mainBox.append(featuresGroup);

            this._aboutGroup = new Adw.PreferencesGroup({
                title: 'About',
            });
            const aboutGroup = this._aboutGroup;

            const aboutRow = new Adw.ActionRow({
                title: 'Design Tokens',
                subtitle:
                    'Follows the Omarchy design tokens. Use the sidebar to inspect how each GTK4 and Adwaita widget renders.',
            });
            aboutRow.subtitle_lines = 0;
            aboutGroup.add(aboutRow);

            const usageRow = new Adw.ActionRow({
                title: 'Using the Theme',
                subtitle:
                    'Copy src/style.css to any GTK4 project (PyGObject, gtk4-rs, C, Vala, GJS), or run bin/omarchy-gtk-apply to theme every GTK application on the desktop.',
            });
            usageRow.subtitle_lines = 0;
            aboutGroup.add(usageRow);

            mainBox.append(aboutGroup);

            this._resourcesGroup = new Adw.PreferencesGroup({
                title: 'Resources &amp; Community',
            });
            const resourcesGroup = this._resourcesGroup;

            const links = [
                {
                    title: 'Official Website',
                    subtitle: 'omarchy.org',
                    uri: 'https://omarchy.org',
                    iconName: 'web-browser-symbolic',
                },
                {
                    title: 'YouTube Video',
                    subtitle: 'Watch the Omarchy theme showcase',
                    uri: 'https://www.youtube.com/watch?v=TcHY0AEd2Uw',
                    svg: 'youtube.svg',
                },
                {
                    title: 'The Omarchy Manual',
                    subtitle: 'Complete documentation and guide',
                    uri: 'https://learn.omacom.io/2/the-omarchy-manual',
                    svg: 'manual.svg',
                },
                {
                    title: 'GitHub Repository',
                    subtitle: 'Source code and contributions',
                    uri: 'https://github.com/basecamp/omarchy',
                    svg: 'github.svg',
                },
                {
                    title: 'Discord Community',
                    subtitle: 'Join the discussion and get help',
                    uri: 'https://discord.com/invite/tXFUdasqhY',
                    svg: 'discord.svg',
                },
            ];

            for (const link of links) {
                const row = new Adw.ActionRow({
                    title: link.title,
                    subtitle: link.subtitle,
                    activatable: true,
                });
                const icon = link.svg
                    ? this._createSvgIcon(link.svg)
                    : new Gtk.Image({
                          icon_name: link.iconName,
                          pixel_size: 24,
                      });
                row.add_prefix(icon);
                row.add_suffix(
                    new Gtk.Image({
                        icon_name: 'go-next-symbolic',
                    })
                );
                row.connect('activated', () => this._openUri(link.uri));
                resourcesGroup.add(row);
            }

            mainBox.append(resourcesGroup);

            this._creditsLabel = new Gtk.Label({
                label: 'GTK4 • Adwaita • Omarchy UI Reference • Hyprland-inspired',
                halign: Gtk.Align.CENTER,
                css_classes: ['caption', 'dim-label'],
            });
            mainBox.append(this._creditsLabel);

            this.set_child(toolbarView);
        }

        _syncTheme(state) {
            const sp = state.spacing;
            this._titleLabel.margin_top = sp.rowPaddingX;
            this._descLabel.margin_top = sp.md;
            this._featuresGroup.margin_top = sp.panelPadding;
            this._aboutGroup.margin_top = sp.rowPaddingX;
            this._resourcesGroup.margin_top = sp.rowPaddingX;
            this._creditsLabel.margin_top = sp.rowPaddingX;

            this._logo.setColor(state.successHex);
            this._activeThemeRow.set_subtitle(
                `${state.themeName} (${state.mode}, ${state.fontFamily}, radius ${state.radius}px, source: ${state.source}, rev ${state.revision ?? 0})`
            );
            this._syncSvgIcons();
        }

        _syncSvgIcons() {
            const scale = this._surface?.get_scale() || 1;
            for (const item of this._svgIcons) {
                const paintable = recolorSvgTexture(
                    item.path,
                    themeController.state.foregroundHex,
                    SVG_ICON_SIZE * scale
                );
                if (paintable) item.image.set_from_paintable(paintable);
            }
        }

        // Fractional scales are only known once there is a surface, and change across monitors.
        vfunc_realize() {
            super.vfunc_realize();
            this._surface = this.get_native().get_surface();
            this._scaleId = this._surface.connect('notify::scale', () =>
                this._syncSvgIcons()
            );
            this._syncSvgIcons();
        }

        vfunc_unrealize() {
            this._surface?.disconnect(this._scaleId);
            this._surface = null;
            super.vfunc_unrealize();
        }

        _openUri(uri) {
            const launcher = new Gtk.UriLauncher({uri});
            launcher.launch(this.get_root(), null, null);
        }

        _createSvgIcon(filename) {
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

            const image = new Gtk.Image({
                pixel_size: SVG_ICON_SIZE,
            });
            this._svgIcons.push({image, path: iconPath});
            return image;
        }
    }
);
