# Omarchy GTK Theme

A GTK 3 / GTK 4 / libadwaita theme and showcase aligned with [`omarchy-ui`](https://github.com/omacom/omarchy-ui) (`spec/tokens.md`, `spec/following.md`, and `gtk/src/omarchy-css.c`). It tracks the live Omarchy theme (colors, Hyprland rounding, fontconfig `monospace`, reduced motion) and includes a standalone Tokyo Night baseline in [`src/style.css`](src/style.css).

https://github.com/user-attachments/assets/8e303c25-ec9b-4026-ac5c-f580e9f0c865

## Universal Theme - Works with Any GTK Binding

**The `src/style.css` file is language-agnostic and works with ANY GTK4 binding**, not just JavaScript. You can use this theme in your projects regardless of your programming language:

### Python (PyGObject)

```python
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gdk

css_provider = Gtk.CssProvider()
css_provider.load_from_path('style.css')
Gtk.StyleContext.add_provider_for_display(
    Gdk.Display.get_default(),
    css_provider,
    Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
)
```

### Rust (gtk4-rs)

```rust
use gtk4::prelude::*;
use gtk4::{CssProvider, StyleContext};

let provider = CssProvider::new();
provider.load_from_path("style.css");
StyleContext::add_provider_for_display(
    &gdk4::Display::default().expect("display"),
    &provider,
    gtk4::STYLE_PROVIDER_PRIORITY_APPLICATION,
);
```

### C (GTK4)

```c
GtkCssProvider *provider = gtk_css_provider_new();
gtk_css_provider_load_from_path(provider, "style.css");
gtk_style_context_add_provider_for_display(
    gdk_display_get_default(),
    GTK_STYLE_PROVIDER(provider),
    GTK_STYLE_PROVIDER_PRIORITY_APPLICATION
);
```

### Vala

```vala
var provider = new Gtk.CssProvider();
provider.load_from_path("style.css");
Gtk.StyleContext.add_provider_for_display(
    Gdk.Display.get_default(),
    provider,
    Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
);
```

Simply copy `src/style.css` to your project and load it using the appropriate method for your language binding.

## Features

- **Complete Widget Coverage**: Showcases all major GTK4 and Adwaita components
- **Community Links**: Direct access to YouTube video, manual, GitHub, Discord, and website
- **Omarchy UI Parity**: Follows [`omarchy-ui`](https://github.com/omacom/omarchy-ui) tokens (`libomarchy-gtk-1` or `omarchy-theme`), with a standalone Tokyo Night baseline in `src/style.css`
- **Universal CSS**: Works with any GTK binding (Python, Rust, C, Vala, JavaScript, etc.)
- **Hyprland Corners**: Follows `decoration:rounding` (`0px` default) with `min(4, radius)` on small parts
- **Organized Categories**: Components grouped by type for easy browsing
    - Buttons (standard, toggle, icon, split buttons)
    - Text Inputs (entries, text views, search, password)
    - Lists & Trees (list boxes, flow boxes, action rows, expander rows)
    - Containers (boxes, frames, paned, notebook, stack, carousel)
    - Dialogs & Popovers (message dialogs, popovers, toasts, info bars)
    - Miscellaneous (progress bars, spinners, calendars, avatars)
- **Interactive Examples**: All components are functional and interactive
- **Modern Architecture**: Built with ES6 modules and GObject introspection

## Requirements

- GJS (GNOME JavaScript)
- GTK 4.0
- libadwaita 1.0
- Node.js and npm (for development)

**Note**: The CSS theme file (`src/style.css`) has no dependencies and works with any GTK4 binding.

## Installation

### Installing Dependencies (Ubuntu/Debian)

```bash
sudo apt install gjs libgtk-4-dev libadwaita-1-dev
```

### Installing Dependencies (Fedora)

```bash
sudo dnf install gjs gtk4-devel libadwaita-devel
```

### Installing Dependencies (Arch Linux)

```bash
sudo pacman -S gjs gtk4 libadwaita
```

## Running the Application

### Using npm

```bash
npm start
```

### Using GJS directly

```bash
gjs -m src/main.js
```

### Making it executable

```bash
chmod +x src/main.js
./src/main.js
```

## Theme Customization

`src/style.css` and `bin/omarchy-gtk-apply` match [`omarchy-ui`](https://github.com/omacom/omarchy-ui) (`spec/tokens.md` and `gtk/src/omarchy-css.c`), using the Tokyo Night palette as the standalone baseline:

- **Foreground glass controls**: controls use translucent foreground fills (`4%` normal, `8%` hover/focus, `18%` selected, `22%` pressed); standard `button` controls keep `normal` borders while `.flat` / headerbar / toolbar buttons stay borderless at rest; `accent` marks only chosen items and indicators, and `urgent` marks destructive actions.
- **Single monospace font**: `monospace` everywhere at the token scale (`12px` body, `10px` caption, `14px` title, `16px` heading, `24px` display).
- **Flat & Hyprland corners**: no box/text/icon shadows, `border-radius` from Hyprland's `decoration:rounding` (`0px` default), while preserving circular `radio` and `scale` slider knobs.
- **Live theme following in the showcase**: `src/theme.js` follows `omarchy-ui` in priority order: `libomarchy-gtk-1` (`gi://Omarchy?version=1`) when installed, otherwise `omarchy-theme --state` / `--watch --state` with a 280 ms `ease` color fade at `GTK_STYLE_PROVIDER_PRIORITY_SETTINGS` (falling back to `~/.local/state/omarchy/current/theme/` or `src/style.css`). Honors `OMARCHY_UI_DIR`, `OMARCHY_UI_THEME_DIR`, `OMARCHY_UI_ROUNDING`, `OMARCHY_UI_FONT_FAMILY`, and `OMARCHY_UI_REDUCE_MOTION`.
- **Desktop GTK3/GTK4 CSS generator**: `bin/omarchy-gtk-apply` generates `~/.config/gtk-4.0/omarchy.css` and `~/.config/gtk-3.0/omarchy.css` (supports `--install-hooks`, `--enable-watch`, `--disable-watch`, `--watch`, `--theme-dir DIR`, `--rounding N`, `--print-gtk4`, `--print-gtk3`, `--uninstall`), with `bin/omarchy-gtk-hook` for Omarchy `theme-set` / `font-set` hooks.

### Tokyo Night Token Baseline

```css
/* Palette */
--om-bg:      #1a1b26;
--om-fg:      #a9b1d6;
--om-accent:  #7aa2f7;
--om-urgent:  #f7768e;
--om-success: #9ece6a;
--om-warning: #e0af68;
--om-dim:     #565f89;
```

### Adwaita Mappings

- `--window-bg-color` / `--view-bg-color` / `--headerbar-bg-color` / `--sidebar-bg-color`: `--om-bg`
- `--headerbar-border-color` / `--sidebar-border-color`: `--om-track`
- `--border-color`: `--om-normal-border`
- `--card-bg-color`: `--om-normal-fill` (`rgba(169, 177, 214, 0.0392)`)
- `--accent-color` / `--accent-bg-color`: `--om-accent` (`#7aa2f7`)
- `--destructive-color` / `--error-color`: `--om-urgent` (`#f7768e`)
- `--success-color`: `--om-success` (`#9ece6a`)
- `--warning-color`: `--om-warning` (`#e0af68`)
- `--active-toggle-bg-color` / `--active-toggle-fg-color`: `--om-selected-fill` / `--om-selected-text`

## Development

This project uses ES6 modules with GJS. Each component is organized into separate files for maintainability.

## Components Demonstrated

### Buttons

- Standard buttons (normal, flat, suggested, destructive, pill class)
- Toggle buttons and check buttons
- Icon buttons (normal, circular class, flat)
- Split buttons
- Menu buttons
- Link buttons
- Switch widgets

### Text Inputs

- Entry widgets
- Password entries with peek icon
- Search entries
- Entry rows (Adwaita)
- Multi-line text views
- Editable labels
- Spin buttons
- Combo boxes and dropdowns

### Lists

- List boxes with selection
- Action rows with icons and suffixes
- Expander rows with sub-items
- Flow boxes for grid layouts
- List boxes with checkboxes

### Containers

- Boxes (horizontal and vertical)
- Frames
- Paned containers with resizable splits
- Notebooks with tabs
- Stacks with sidebar/switcher
- Carousels with indicators
- Clamps for responsive layouts
- Bins

### Dialogs & Overlays

- Message dialogs
- Alert dialogs
- Popovers
- Toast notifications
- About windows
- Info bars (info, warning, error)
- Banners

### Miscellaneous

- Progress bars (determinate and indeterminate)
- Level bars
- Spinners
- Separators
- Images and pictures
- Calendars
- Status pages
- Avatars
- View switchers
- Window titles
- Button content (icon + label)

## Use Cases

- **Universal Theme**: Copy `src/style.css` to any GTK4 application (Python, Rust, C, Vala, JavaScript)
- **Theme Development**: Test how your GTK theme looks with all widgets
- **Application Development**: Reference for implementing GTK/Adwaita components
- **Design**: Visual reference for GNOME HIG patterns
- **Learning**: Educational tool for GTK4 and Adwaita

## Resources

- [GTK Documentation](https://docs.gtk.org/)
- [Adwaita Documentation](https://gnome.pages.gitlab.gnome.org/libadwaita/doc/)
- [GNOME Human Interface Guidelines](https://developer.gnome.org/hig/)
- [GJS Guide](https://gjs.guide/)

## Author

Created by [@iamdothash](https://x.com/iamdothash)
