# Omarchy GTK Theme

A self-contained GTK 3 / GTK 4 / libadwaita theme and component showcase for Omarchy. It has no dependency on `omarchy-ui`, its libraries or its binaries.

It follows the live Omarchy theme (colors, Hyprland rounding, fontconfig `monospace`, reduced motion) and ships a standalone Tokyo Night baseline in [`src/style.css`](src/style.css).

https://github.com/user-attachments/assets/8e303c25-ec9b-4026-ac5c-f580e9f0c865

## Features

- **Desktop theming**: `bin/omarchy-gtk-apply` generates `omarchy.css` for GTK 3 and GTK 4 and keeps it in sync with the active Omarchy theme.
- **Showcase application**: a GJS app that demonstrates the main GTK 4 and libadwaita widgets, grouped by category (buttons, inputs, lists, containers, dialogs, miscellaneous).
- **Full desktop sync**: the Omarchy `theme-set` and `font-set` hooks regenerate the CSS and mirror the theme's font, icon theme (`icons.theme`), light/dark mode and Hyprland's animations toggle to GTK `settings.ini` and GNOME settings.
- **Language-agnostic CSS**: `src/style.css` has no dependencies and loads from any GTK 4 binding.
- **Built-in token resolver**: reads `colors.toml`, `shell.toml`, Hyprland options and fontconfig directly, so a single installation is enough.
- **Hyprland corners**: follows `decoration:rounding` (default `0px`), using `min(4, radius)` on small parts.

## Requirements

| Use            | Requirements                      |
| -------------- | --------------------------------- |
| Showcase       | GJS, GTK 4, libadwaita 1          |
| Desktop CSS    | Python 3.10+                      |
| Development    | Node.js and npm (formatting only) |
| Standalone CSS | None                              |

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
```

### Desktop GTK 3 / GTK 4 theme

```bash
bin/omarchy-gtk-apply                  # generate ~/.config/gtk-{3,4}.0/omarchy.css
bin/omarchy-gtk-apply --enable-watch   # keep it in sync with a systemd user watcher (recommended)
bin/omarchy-gtk-apply --install-hooks  # or re-apply only on Omarchy theme-set / font-set
bin/omarchy-gtk-apply --status         # show what is installed
bin/omarchy-gtk-apply --uninstall      # remove overrides, hooks, watcher and icon overlay
```

The watcher and the hooks do the same job, so installing one removes the other. The watcher also follows Hyprland rounding, fontconfig and `shell.toml` changes; the hooks need no running process.

Run `bin/omarchy-gtk-apply --help` for every option (`--watch`, `--theme-dir`, `--rounding`, `--dump-tokens`, `--sync-baseline`, `--print-gtk3`, `--print-gtk4`, ...).

Each run also syncs, from the active Omarchy theme:

| What          | Source                                                                 | Written to                                                                                                                 |
| ------------- | ---------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Colors, shape | `colors.toml`, `shell.toml`, Hyprland rounding                         | `~/.config/gtk-{3,4}.0/omarchy.css`                                                                                        |
| Font          | fontconfig `monospace` and the token font size                         | CSS, `gtk-font-name`, GNOME `font-name` (the monospace family becomes the interface font)                                  |
| Icon theme    | `~/.config/omarchy/icons.theme` or `icons.theme` (defaults to Papirus) | `gtk-icon-theme-name`, GNOME `icon-theme`, `-gtk-icon-style: symbolic` + Papirus symbolic drives/folders                   |
| Light / dark  | `mode` in `colors.toml`                                                | `gtk-application-prefer-dark-theme`, GNOME `color-scheme`                                                                  |
| Motion        | Hyprland `animations:enabled` (`omarchy toggle animations`)            | `gtk-enable-animations`, GNOME `enable-animations`; CSS state transitions at `motion.fast` (120 ms, `easeOut`), 0 when off |
| LibreOffice   | `background` / `foreground` in `colors.toml`                           | Start Center thumbnail colors in `~/.config/libreoffice/4/user/registrymodifications.xcu`                                  |

Use `--no-settings` to skip the `settings.ini` and GNOME settings. `--uninstall` removes the keys it wrote from `settings.ini`. `OMARCHY_GTK_ICON_THEME` pins the icon theme.

- **Text size**: the CSS uses px from `[font] base-size`, which GTK does not scale. `gtk-font-name` stays anchored at the default size (12px → 9pt), because `omarchy display text size` already scales GTK's pt fonts through `text-scaling-factor`.
- **Symlinked config**: a `gtk.css` or `settings.ini` symlinked by a dotfile manager is written through and stays a symlink.
- **LibreOffice Start Center**: GTK CSS cannot color its thumbnail area, so the two profile keys `StartCenterThumbnails{Background,Text}Color` are set instead, only while LibreOffice is closed (it rewrites the file on exit; the watcher catches up when it closes). The first write keeps `registrymodifications.xcu.omarchy-gtk.bak`, and `--uninstall` removes the keys if they still hold the values it wrote.
- **Icon overlay**: the themed folder/drive icons go to `~/.local/share/icons/<theme>/` directories without an `index.theme`. Every file is recorded in `~/.local/share/icons/.omarchy-gtk-icons.json`, and only those files are ever replaced or removed. Icon themes you installed yourself (with an `index.theme`) are never touched. System themes are looked up through `XDG_DATA_DIRS`.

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
npm test                # parity, Adwaita color-leak (GTK 3) and theme tests (GJS)
npm run format          # format with Prettier
npm run format:check    # verify formatting
bin/omarchy-gtk-apply --sync-baseline                  # regenerate src/style.css
bin/omarchy-gtk-snap [--rounding 8] out.png lists      # headless PNG snapshot via gtk4-broadwayd
```

Modular CSS templates live under `css/` (`gtk4/`, `gtk3/`, `apps/`, plus `gtk4-adwaita-vars.css` for the libadwaita color mapping), shared by the `omarchy_gtk/` Python package (`tokens.py`, `css.py`, `icons.py`, `desktop.py`, `fsutil.py`, `watch.py`, `cli.py`, invoked by `bin/omarchy-gtk-apply`) and `src/theme.js`. Test fixtures (themes and reference token snapshots) live in `tests/fixtures/`.

The showcase uses ES modules; each page lives in `src/pages/` and shared helpers in `src/components/`.

## Resources

- [GTK documentation](https://docs.gtk.org/)
- [libadwaita documentation](https://gnome.pages.gitlab.gnome.org/libadwaita/doc/)
- [GNOME Human Interface Guidelines](https://developer.gnome.org/hig/)
- [GJS guide](https://gjs.guide/)

## Author

Created by [@iamdothash](https://x.com/iamdothash).

## License

ISC
