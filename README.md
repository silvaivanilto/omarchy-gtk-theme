# Omarchy GTK Theme

A self-contained GTK 3 / GTK 4 / libadwaita theme and component showcase for Omarchy. It has no dependency on `omarchy-ui`, its libraries or its binaries.

It follows the live Omarchy theme (colors, Hyprland rounding, fontconfig `monospace`, reduced motion: with Hyprland `animations:enabled = false` the desktop CSS turns GTK transitions off) and ships a standalone Tokyo Night baseline in [`src/style.css`](src/style.css).

https://github.com/user-attachments/assets/8e303c25-ec9b-4026-ac5c-f580e9f0c865

## Features

- **Desktop theming**: `bin/omarchy-gtk-apply` generates `omarchy.css` for GTK 3 and GTK 4 and keeps it in sync with the active Omarchy theme.
- **Showcase application**: a GJS app that demonstrates the main GTK 4 and libadwaita widgets, grouped by category (buttons, inputs, lists, containers, dialogs, miscellaneous).
- **Full desktop sync**: the Omarchy `theme-set` and `font-set` hooks regenerate the CSS and mirror the theme's font, the Papirus icon pack and light/dark mode to GTK `settings.ini` and GNOME settings.
- **Language-agnostic CSS**: `src/style.css` has no dependencies and loads from any GTK 4 binding.
- **Built-in token resolver**: reads `colors.toml`, `shell.toml`, Hyprland options and fontconfig directly, so a single installation is enough.
- **Hyprland corners**: follows `decoration:rounding` (default `0px`), using `min(4, radius)` on small parts.

## Requirements

| Use            | Requirements                                                                    |
| -------------- | ------------------------------------------------------------------------------- |
| Showcase       | GJS, GTK 4, libadwaita 1                                                        |
| Desktop CSS    | Python 3.10+, Papirus icon theme, fontconfig, GLib (`gsettings`)                |
| Live watcher   | PyGObject (`--watch` / `--enable-watch`)                                        |
| Development    | Node.js and npm (formatting only)                                               |
| Standalone CSS | None                                                                            |

### On Omarchy

Install everything the desktop theme, the live watcher and the showcase need in one go (`omarchy pkg add` only installs what is missing):

```bash
omarchy pkg add python python-gobject python-cairo papirus-icon-theme \
  gtk3 gtk4 libadwaita gjs glib2 fontconfig xdg-desktop-portal-gtk rsync
```

| Package                  | Why                                                                                   |
| ------------------------ | ------------------------------------------------------------------------------------- |
| `python`                 | Runs `bin/omarchy-gtk-apply`                                                          |
| `python-gobject`         | Event-driven watcher (`--watch`, `omarchy-gtk-watch.service`)                         |
| `python-cairo`           | Exact font line height when the font file cannot be read directly (optional)          |
| `papirus-icon-theme`     | The only supported icon pack (`Papirus-Dark` / `Papirus-Light`)                      |
| `gtk3`, `gtk4`           | The toolkits being themed                                                             |
| `libadwaita`, `gjs`      | Showcase application                                                                  |
| `glib2`                  | `gsettings` sync of font, icon theme and color scheme                                 |
| `fontconfig`             | Resolves the `monospace` font (`fc-match`)                                            |
| `xdg-desktop-portal-gtk` | File chooser themed by `omarchy-xdg-portal.css`                                   |
| `rsync`                  | Installing / updating the user copy below                                             |

Then install a fixed copy (independent of your git checkout) and enable the watcher. It already follows theme, font, rounding and monitor changes; use `--install-hooks` instead if you prefer no background service (one of them is enough):

```bash
DEST=~/.local/share/omarchy-gtk-theme
mkdir -p "$DEST" ~/.local/bin
rsync -a --delete --exclude '__pycache__' {bin,omarchy_gtk,css,src,resources,LICENSE,README.md} "$DEST/"
ln -sfn "$DEST/bin/omarchy-gtk-apply" ~/.local/bin/omarchy-gtk-apply
omarchy-gtk-apply --enable-watch
```

Run the `rsync` line again (and `systemctl --user restart omarchy-gtk-watch.service`) after pulling updates. `omarchy-gtk-apply --uninstall` removes the CSS, hooks, watcher and generated icons; delete `$DEST` and the `~/.local/bin` link by hand.

### Other distributions

Install the showcase dependencies:

```bash
# Arch Linux
sudo pacman -S gjs gtk4 libadwaita

# Debian / Ubuntu
sudo apt install gjs libgtk-4-dev libadwaita-1-dev

# Fedora
sudo dnf install gjs gtk4-devel libadwaita-devel
```

## Usage

### Showcase application

```bash
npm start              # or: gjs -m src/main.js
bin/omarchy-gtk-apply --install-launcher   # add "GTK Showcase" to the app launcher
```

The launcher icon is drawn by Omarchy in the theme's colors and follows the icon set in use (Papercraft, Arcade or Original). `--uninstall` removes it.

### Desktop GTK 3 / GTK 4 theme

```bash
bin/omarchy-gtk-apply                  # generate ~/.config/gtk-{3,4}.0/omarchy.css
bin/omarchy-gtk-apply --install-hooks  # re-apply on Omarchy theme-set / font-set
bin/omarchy-gtk-apply --enable-watch   # or use a systemd user watcher instead
bin/omarchy-gtk-apply --uninstall      # remove overrides, hooks and watcher
```

Run `bin/omarchy-gtk-apply --help` for every option (`--watch`, `--theme-dir`, `--rounding`, `--dump-tokens`, `--sync-baseline`, `--print-gtk3`, `--print-gtk4`, ...).

Each run also syncs, from the active Omarchy theme:

| What          | Source                                           | Written to                                                                 |
| ------------- | ------------------------------------------------ | -------------------------------------------------------------------------- |
| Colors, shape | `colors.toml`, `shell.toml`, Hyprland rounding   | `~/.config/gtk-{3,4}.0/omarchy.css`                                        |
| Font          | fontconfig `monospace` and the token font size   | CSS, `gtk-font-name`, GNOME `font-name`                                    |
| Icon theme    | Papirus only (`Papirus-Dark` / `Papirus-Light` by mode); Omarchy `icons.theme` is ignored | `gtk-icon-theme-name`, GNOME `icon-theme`, `-gtk-icon-style: symbolic` + Papirus symbolic drives/folders (no Adwaita sources) |
| Light / dark  | `mode` in `colors.toml`                          | `gtk-application-prefer-dark-theme`, GNOME `color-scheme`                  |
| Font rendering | Hyprland monitor scales                      | While any monitor uses a fractional scale: GNOME `font-antialiasing` `grayscale` (LCD subpixels turn into colored fringes when resampled) and `font-rendering` `manual` (GTK 4's `automatic` cuts off the top of some letters); your own values otherwise |

Use `--no-settings` to skip the `settings.ini` and GNOME settings; together with `--install-hooks` or `--enable-watch` the choice is remembered. Only the synced lines of `settings.ini` are edited. The values found before the first run are kept in `~/.config/omarchy-gtk-theme/state.json` and put back by `--uninstall` (installations older than this backup only have the keys removed from `settings.ini`). `OMARCHY_GTK_ICON_THEME` can only pin a Papirus variant (`Papirus`, `Papirus-Dark`, `Papirus-Light`). Requires `papirus-icon-theme`. Icon overrides are written only to overlay folders in `~/.local/share/icons`; an icon theme installed there (one with `index.theme`) is never modified. `gtk.css` and `settings.ini` that are symlinks (dotfiles) are updated in place and stay symlinks.

### Standalone CSS in your own application

Copy `src/style.css` into your project and load it as an application-level provider. For example, in Python:

```python
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gdk

provider = Gtk.CssProvider()
provider.load_from_path('style.css')
Gtk.StyleContext.add_provider_for_display(
    Gdk.Display.get_default(),
    provider,
    Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
)
```

The same `CssProvider` API is available in Rust (`gtk4-rs`), C, Vala and JavaScript.

## Design Tokens

`src/style.css` and `bin/omarchy-gtk-apply` follow the Omarchy design tokens, with Tokyo Night as the standalone baseline:

- **Foreground glass controls (Folio-aligned)**: translucent foreground fills (`4%` normal, `8%` hover/focus, `18%` selected, `22%` pressed). Buttons are borderless at rest (`normal` uses fill only, `flat`/headerbar/toolbar are transparent, `destructive-action` keeps its border, and inputs are bordered at rest). Switches and check/radio boxes stay neutral foreground glass; `accent` marks chosen items (lists, sidebars, menus, active tabs, check/radio glyphs) and primary `suggested-action` buttons (with WCAG luminance-checked foreground text), while `urgent` marks destructive actions.
- **Single monospace font**: `monospace` everywhere, at the token scale (`12px` body, `10px` caption, `14px` title, `16px` heading, `24px` display).
- **Flat and square**: no shadows, 1px hairline dividers (`--om-track`) on headerbars and split-view sidebars. `border-radius` comes from Hyprland's `decoration:rounding`, except for circular `radio` and `scale` knobs.

### Live theme following

`src/theme.js` resolves the theme from the active Omarchy theme directory (`~/.local/state/omarchy/current/theme/`), Hyprland options and fontconfig, then watches them and applies changes with a 280 ms color fade above user CSS (`GTK_STYLE_PROVIDER_PRIORITY_USER + 1`) so live previews, fixtures and `--rounding` always render accurately even when the desktop theme is installed. If nothing resolves, it loads `src/style.css`.

Supported overrides: `OMARCHY_GTK_THEME_DIR`, `OMARCHY_GTK_ROUNDING`, `OMARCHY_GTK_FONT_FAMILY`, `OMARCHY_GTK_ICON_THEME`, `OMARCHY_GTK_REDUCE_MOTION`, `OMARCHY_GTK_DEBUG_CSS`, and `OMARCHY_GTK_DUMP_CSS` (with `OMARCHY_UI_*` accepted as fallback for theme, rounding, font, icon theme and reduced motion). The showcase also follows `~/.config/omarchy/language`.

### Tokyo Night baseline

```css
--om-bg: #1a1b26;
--om-fg: #a9b1d6;
--om-accent: #7aa2f7;
--om-urgent: #f7768e;
--om-success: #9ece6a;
--om-warning: #e0af68;
--om-dim: #565f89;
```

### Adwaita mappings

| Adwaita variable                                                                     | Token                                      |
| ------------------------------------------------------------------------------------ | ------------------------------------------ |
| `--window-bg-color`, `--view-bg-color`, `--headerbar-bg-color`, `--sidebar-bg-color` | `--om-bg`                                  |
| `--headerbar-border-color`, `--sidebar-border-color`                                 | `--om-track`                               |
| `--border-color`                                                                     | `--om-normal-border`                       |
| `--card-bg-color`                                                                    | `--om-normal-fill`                         |
| `--accent-color`, `--accent-bg-color`                                                | `--om-accent`                              |
| `--destructive-color`, `--error-color`                                               | `--om-urgent`                              |
| `--success-color`                                                                    | `--om-success`                             |
| `--warning-color`                                                                    | `--om-warning`                             |
| `--active-toggle-bg-color`, `--active-toggle-fg-color`                               | `--om-selected-fill`, `--om-selected-text` |

## Development

```bash
npm test                # parity tests (Python) and theme tests (GJS)
npm run format          # format with Prettier
npm run format:check    # verify formatting
bin/omarchy-gtk-apply --sync-baseline                  # regenerate src/style.css
bin/omarchy-gtk-snap [--rounding 8] [--scale 1.25] out.png lists  # headless PNG snapshot via gtk4-broadwayd
```

Modular CSS templates live under `css/` (`gtk4/`, `gtk3/`, `apps/`), shared by the `omarchy_gtk/` Python package (`tokens.py`, `css.py`, `icons.py`, `desktop.py`, `watch.py`, `cli.py`, invoked by `bin/omarchy-gtk-apply`) and `src/theme.js`. Test fixtures (themes and reference token snapshots) live in `tests/fixtures/`.

The showcase uses ES modules; each page lives in `src/pages/` and shared helpers in `src/components/`; `src/theme/colors.js` holds the color math used by `src/theme.js`.

## Resources

- [GTK documentation](https://docs.gtk.org/)
- [libadwaita documentation](https://gnome.pages.gitlab.gnome.org/libadwaita/doc/)
- [GNOME Human Interface Guidelines](https://developer.gnome.org/hig/)
- [GJS guide](https://gjs.guide/)

## Author

Created by [@iamdothash](https://x.com/iamdothash).

## License

ISC
