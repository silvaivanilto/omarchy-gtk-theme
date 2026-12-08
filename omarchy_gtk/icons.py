"""Icon theme resolution and xapp-symbolic-icons overrides for folders, drives and actions."""

from __future__ import annotations

import configparser
import json
import os
import re
from pathlib import Path

from omarchy_gtk.tokens import _env_opt, _xdg_dir, parse_hex_rgba

DEFAULT_ICON_THEME = "Adwaita"
ICON_STAMP_NAME = ".omarchy-gtk-icons.json"

DRIVE_ICON_NAMES = (
    "computer",
    "drive-harddisk",
    "drive-harddisk-ieee1394",
    "drive-harddisk-solidstate",
    "drive-harddisk-system",
    "drive-harddisk-usb",
    "drive-multidisk",
    "drive-optical",
    "drive-removable-media",
    "drive-removable-media-pendrive",
    "drive-removable-media-usb",
    "drive-removable-media-usb-pendrive",
    "media-flash",
    "media-floppy",
    "media-optical",
    "media-optical-bd",
    "media-optical-cd",
    "media-optical-cd-audio",
    "media-optical-dvd",
    "media-removable",
    "media-tape",
    "media-zip",
    "network-server",
)

DRIVE_ICON_ALIASES: dict[str, str] = {
    "computer-laptop": "computer",
    "drive-harddisk-root": "drive-harddisk-system",
    "drive-virtual": "drive-harddisk",
    "media-cdrom": "media-optical",
    "media-optical-audio": "media-optical-cd-audio",
    "media-optical-blu-ray": "media-optical-bd",
    "media-optical-data": "media-optical",
    "media-optical-dvd-video": "media-optical-dvd",
    "media-optical-mixed-cd": "media-optical",
    "media-optical-recordable": "media-optical",
    "media-optical-video": "media-optical",
    "media-flash-memory-stick": "media-flash",
    "media-flash-sd-mmc": "media-flash",
    "media-flash-smart-media": "media-flash",
    "media-memory": "media-flash",
    "media-memory-sd": "media-flash",
    "media-floppy-3_5": "media-floppy",
    "gnome-dev-computer": "computer",
    "gnome-dev-harddisk-usb": "drive-harddisk-usb",
    "gnome-dev-removable": "drive-removable-media",
    "gnome-dev-removable-1394": "drive-removable-media",
    "gnome-dev-removable-usb": "drive-removable-media-usb",
    "gnome-dev-media-cf": "media-flash",
    "gnome-dev-media-ms": "media-flash",
    "gnome-dev-media-sdmmc": "media-flash",
    "gnome-dev-media-sm": "media-flash",
}

ALL_DRIVE_SVGS = (
    {f"{n}.svg" for n in DRIVE_ICON_NAMES}
    | {f"{n}-symbolic.svg" for n in DRIVE_ICON_NAMES}
    | {f"{n}.svg" for n in DRIVE_ICON_ALIASES}
)

XSI_PREFIX = "xsi-"


def _xsi_roots() -> list[Path]:
    data_home = _xdg_dir("XDG_DATA_HOME", ".local/share")
    return [data_home / "icons/hicolor", Path("/usr/local/share/icons/hicolor"), Path("/usr/share/icons/hicolor")]


def xsi_symbolic_dirs() -> list[Path]:
    """Directories holding xapp-symbolic-icons (`xsi-*-symbolic.svg`) in hicolor, most specific first."""
    dirs: list[Path] = []
    for root in _xsi_roots():
        scalable = root / "scalable"
        if not scalable.is_dir():
            continue
        for sub in sorted(scalable.iterdir()):
            if sub.is_dir() and any(sub.glob(f"{XSI_PREFIX}*-symbolic.svg")):
                dirs.append(sub)
    return dirs


# Adwaita names the XSI map leaves out, but which have a fitting XSI icon.
XSI_EXTRA_NAMES: dict[str, str] = {
    "drive-removable-media-pendrive": "usb-stick",
    "drive-removable-media-usb-pendrive": "usb-stick",
}

_XSI_MAP_CACHE: dict[str, str] | None = None


def xsi_adwaita_map() -> dict[str, str]:
    """Adwaita icon name -> XSI name, from xapp-symbolic-icons' `xsi-adwaita-symbolic.info`."""
    global _XSI_MAP_CACHE
    if _XSI_MAP_CACHE is not None:
        return _XSI_MAP_CACHE
    mapping: dict[str, str] = {}
    data_home = _xdg_dir("XDG_DATA_HOME", ".local/share")
    for root in (Path("/usr/share/xapp"), Path("/usr/local/share/xapp"), data_home / "xapp"):
        try:
            lines = (root / "xsi-adwaita-symbolic.info").read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            parts = [part.strip() for part in line.split("#")]
            if len(parts) == 3 and parts[0] and parts[2]:
                mapping[parts[0]] = parts[2]
    _XSI_MAP_CACHE = mapping
    return mapping


def xsi_signature() -> str:
    """Changes whenever xapp-symbolic-icons is installed, removed or updated."""
    parts = []
    for path in [*xsi_symbolic_dirs(), *(root / "xsi-adwaita-symbolic.info" for root in (Path("/usr/share/xapp"), Path("/usr/local/share/xapp")))]:
        try:
            parts.append(f"{path}:{path.stat().st_mtime_ns}")
        except OSError:
            pass
    return "|".join(parts)


def xsi_symbolic_svg(name: str, dirs: list[Path] | None = None) -> Path | None:
    """Path of the xapp-symbolic-icons SVG standing in for the Adwaita icon `name`, if installed."""
    mapping = xsi_adwaita_map()
    xsi_names = list(dict.fromkeys(n for n in (mapping.get(name), XSI_EXTRA_NAMES.get(name), name) if n))
    search = xsi_symbolic_dirs() if dirs is None else dirs
    for xsi_name in xsi_names:
        for d in search:
            cand = d / f"{XSI_PREFIX}{xsi_name}-symbolic.svg"
            if cand.is_file():
                return cand
    return None


def _find_symbolic_svg(name: str, plain_dirs: list[Path], xsi_dirs: list[Path], adw_dirs: list[Path]) -> Path | None:
    """Resolve `<name>-symbolic.svg`: theme-specific dirs, then xapp-symbolic-icons, then Adwaita."""
    for d in plain_dirs:
        if (d / f"{name}-symbolic.svg").is_file():
            return d / f"{name}-symbolic.svg"
    xsi = xsi_symbolic_svg(name, xsi_dirs)
    if xsi is not None:
        return xsi
    for d in adw_dirs:
        if (d / f"{name}-symbolic.svg").is_file():
            return d / f"{name}-symbolic.svg"
    return None


def icon_theme_installed(name: str) -> bool:
    data_home = _xdg_dir("XDG_DATA_HOME", ".local/share")
    roots = [data_home / "icons", Path.home() / ".icons", Path("/usr/share/icons"), Path("/usr/local/share/icons")]
    return any((root / name / "index.theme").is_file() for root in roots)


def resolve_icon_theme(theme_dir: Path) -> str:
    """Icon theme from OMARCHY_GTK_ICON_THEME/OMARCHY_UI_ICON_THEME, ~/.config/omarchy/icons.theme, theme icons.theme, or default."""
    pinned = _env_opt("ICON_THEME")
    if pinned:
        return pinned
    candidates = [theme_dir / "icons.theme"]
    if not _env_opt("THEME_DIR"):
        candidates.insert(0, _xdg_dir("XDG_CONFIG_HOME", ".config") / "omarchy/icons.theme")
    for path in candidates:
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    return line.strip()
        except OSError:
            pass
    return DEFAULT_ICON_THEME


def _theme_icon_subdirs(icon_theme: str) -> tuple[list[str], list[str], list[str], list[str]]:
    """Return non-symbolic `places`, `mimetypes`, `devices` and `panel` subdirs from `index.theme`."""
    data_home = _xdg_dir("XDG_DATA_HOME", ".local/share")
    roots = [data_home / "icons", Path.home() / ".icons", Path("/usr/share/icons"), Path("/usr/local/share/icons")]
    for root in roots:
        idx = root / icon_theme / "index.theme"
        if not idx.is_file():
            continue
        cp = configparser.RawConfigParser()
        cp.optionxform = str
        try:
            cp.read(idx, encoding="utf-8")
            raw_dirs = (
                cp.get("Icon Theme", "Directories", fallback="")
                + ","
                + cp.get("Icon Theme", "ScaledDirectories", fallback="")
            )
            dirs = list(dict.fromkeys(d.strip() for d in raw_dirs.split(",") if d.strip()))
            places = [d for d in dirs if d.endswith("/places") and "/symbolic" not in d]
            mimes = [d for d in dirs if d.endswith("/mimetypes") and "/symbolic" not in d]
            devices = [d for d in dirs if d.endswith("/devices") and "/symbolic" not in d]
            panels = [d for d in dirs if d.endswith("/panel") and "/symbolic" not in d]
            if places or mimes or devices:
                return places, mimes, devices, panels
        except Exception:
            pass
    return (
        ["16x16/places", "scalable/places"],
        ["16x16/mimetypes", "scalable/mimetypes"],
        ["16x16/devices", "scalable/devices"],
        [],
    )


def _prune_empty_dirs(start: Path, stop_at: Path) -> None:
    d = start
    while d != stop_at and d != d.parent:
        try:
            d.rmdir()
            d = d.parent
        except OSError:
            break


GENERATED_MARK = "<!-- omarchy-gtk-theme -->"


def _is_generated_icon(path: Path) -> bool:
    """True for an override this project wrote: a link to one of its icon sources, or a marked copy."""
    if path.is_symlink():
        try:
            target = os.readlink(path)
        except OSError:
            return False
        # Sources: XSI (`xsi-*-symbolic.svg`), Adwaita's and Yaru's own symbolic icons.
        return Path(target).name.startswith(XSI_PREFIX) or "/icons/Adwaita/symbolic/" in target or "/icons/Yaru/" in target
    if path.is_file():
        try:
            # The mark follows the <svg> tag, which Inkscape headers can push well past the first KiB.
            return GENERATED_MARK in path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
    return False


def _may_replace(dst: Path) -> bool:
    """Whether installing an override may replace what is at `dst` (the same rule cleanup follows).

    Our own links and marked copies always go. Under a theme dir without its own index.theme (an
    overlay of a system theme), files under our names are ours too, including unmarked copies from
    older releases. In a theme dir with an index.theme (e.g. a full Papirus copied into
    ~/.local/share/icons), anything else is the user's and is left alone.
    """
    if not (dst.exists() or dst.is_symlink()) or _is_generated_icon(dst):
        return True
    for parent in dst.parents:
        if (parent / "index.theme").is_file():
            return False
        if parent.parent.name == "icons":
            break
    return True


def _is_user_installed_theme(icons_root: Path, theme: str) -> bool:
    """A theme whose only copy lives in the user's icon dir: writing overrides there would edit the theme itself."""
    if not (icons_root / theme / "index.theme").is_file():
        return False
    return not any((root / theme / "index.theme").is_file() for root in (Path("/usr/share/icons"), Path("/usr/local/share/icons")))


def _overlay_themes(icons_root: Path, active_theme: str) -> list[str]:
    """Themes to write overrides into: Adwaita, plus the active theme unless it is installed only in `icons_root`."""
    if active_theme == "Adwaita" or _is_user_installed_theme(icons_root, active_theme):
        return ["Adwaita"]
    return ["Adwaita", active_theme]


def _prune_symbolic_overrides(icons_root: Path, filenames: set[str], keep: set[str] | None = None) -> bool:
    """Remove this project's overrides named in `filenames` from icon themes not in `keep`, pruning empty dirs."""
    if not icons_root.is_dir():
        return False
    changed = False
    for theme_dir in icons_root.iterdir():
        if not theme_dir.is_dir() or theme_dir.name == "hicolor" or (keep and theme_dir.name in keep):
            continue
        # A dir without its own index.theme only overlays a system theme, so files under our names
        # are ours (including unmarked copies from older releases). In a theme the user installed
        # here, only what we provably wrote goes.
        overlay = not (theme_dir / "index.theme").is_file()
        for kind in ("places", "mimetypes", "devices", "panel", "actions"):
            for sub in theme_dir.glob(f"*/{kind}"):
                for fname in filenames:
                    dst = sub / fname
                    if _is_generated_icon(dst) or (overlay and (dst.is_file() or dst.is_symlink())):
                        dst.unlink()
                        changed = True
                _prune_empty_dirs(sub, icons_root)
    return changed


_NEUTRAL_SVG_HEX_RE = re.compile(
    r"(?i)#(?:000000|000(?![0-9a-f])|222222|222(?![0-9a-f])|2d3336|2e3434|2e3436|33363f|363636|444444|474747|808080|bebebe|dfdfdf)"
)


def _recolor_symbolic_svg(raw: str, hex_col: str) -> str:
    """Recolor a symbolic SVG to `hex_col` and ensure a viewBox is present so it scales cleanly."""
    svg = _NEUTRAL_SVG_HEX_RE.sub(hex_col, raw)
    svg = (
        svg.replace('fill="gray"', f'fill="{hex_col}"')
        .replace('fill="currentColor"', f'fill="{hex_col}"')
        .replace("fill:currentColor", f"fill:{hex_col}")
    )
    if "viewBox=" not in svg and 'width="16"' in svg and 'height="16"' in svg:
        svg = svg.replace('width="16" height="16"', 'width="16" height="16" viewBox="0 0 16 16"', 1)
    # Shapes with no fill of their own default to black; give the root the color so they inherit it.
    svg = re.sub(r"<svg\b(?![^>]*\sfill=)", f'<svg fill="{hex_col}"', svg, count=1)
    # Mark the copy as ours so cleanup never removes a file a user or icon theme put there.
    return re.sub(r"(<svg\b[^>]*>)", rf"\1{GENERATED_MARK}", svg, count=1)


def _icon_fg_hex(state: dict) -> str:
    """Theme foreground as #rrggbb, the color non-symbolic icon copies are painted in."""
    fg = parse_hex_rgba(state["tokens"]["palette"]["foreground"])
    return f"#{int(fg[0]):02x}{int(fg[1]):02x}{int(fg[2]):02x}"


def _place_icon(dst: Path, src: Path, fg_hex: str) -> bool:
    """Install the symbolic SVG `src` as `dst`.

    `*-symbolic.svg` names are symlinks: GTK recolors those itself. Plain names (`folder.svg`,
    `drive-harddisk.svg`, ...) are loaded as full-color icons — e.g. by the GTK 3 file chooser's
    list — so they get a copy painted in the theme foreground; a link would show the SVG's dark gray.
    """
    if dst.name.endswith("-symbolic.svg"):
        return _link_if_changed(dst, src)
    if not _may_replace(dst):
        return False
    try:
        svg = _recolor_symbolic_svg(src.read_text(encoding="utf-8", errors="replace"), fg_hex)
    except OSError:
        return False
    if dst.is_symlink():
        dst.unlink()
    elif dst.is_file():
        try:
            if dst.read_text(encoding="utf-8") == svg:
                return False
        except OSError:
            pass
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.tmp")
    tmp.write_text(svg, encoding="utf-8")
    os.replace(tmp, dst)
    return True


def _link_if_changed(dst: Path, target: Path) -> bool:
    """Point `dst` at the installed icon `target` (symlink), replacing a stale file or link."""
    target_str = str(target)
    if not _may_replace(dst):
        return False
    if dst.is_symlink():
        try:
            if os.readlink(dst) == target_str:
                return False
        except OSError:
            pass
        dst.unlink()
    elif dst.exists():
        dst.unlink()
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.symlink_to(target_str)
    return True


def _drop_stale_overrides(tdir: Path, owned: set[str], wanted: set[str]) -> bool:
    """Remove our overrides in `tdir` named in `owned` that this run no longer writes.

    E.g. an xapp-symbolic-icons update drops an icon: its old link would dangle, and GTK loads a
    dangling name as a broken image instead of falling back to the icon theme's own icon.
    """
    if not tdir.is_dir():
        return False
    changed = False
    for existing in list(tdir.iterdir()):
        if existing.name in owned and existing.name not in wanted and _is_generated_icon(existing):
            existing.unlink()
            changed = True
    return changed


def _overrides_intact(icons_root: Path) -> bool:
    """Spot-check that the Adwaita overrides from the last run are still on disk and not dangling."""
    adw = icons_root / "Adwaita/16x16/places"
    return (adw / "folder.svg").is_file() and (adw / "folder-symbolic.svg").is_file()


def _prune_legacy_papirus_overrides(icons_root: Path) -> bool:
    """Remove the Papirus folder-color links and 16x16 places that older releases generated."""
    if not icons_root.is_dir():
        return False
    changed = False
    for theme_dir in icons_root.iterdir():
        if not theme_dir.is_dir() or not theme_dir.name.startswith("Papirus"):
            continue
        for sub in theme_dir.glob("*/places"):
            for entry in list(sub.iterdir()):
                # Old releases only ever made symlinks here; real files belong to a user-installed Papirus.
                if entry.is_symlink():
                    entry.unlink()
                    changed = True
            _prune_empty_dirs(sub, icons_root)
    return changed


def sync_symbolic_drive_icons(state: dict, data_home: Path, uninstall: bool = False) -> bool:
    """Override colored drive/volume/media device icons with theme-colored symbolic SVGs."""
    from omarchy_gtk.desktop import desktop_settings

    icons_root = data_home / "icons"
    if uninstall:
        return _prune_symbolic_overrides(icons_root, ALL_DRIVE_SVGS)

    active_theme = desktop_settings(state)["gtk-icon-theme-name"]
    fg_hex = _icon_fg_hex(state)
    # xapp-symbolic-icons (`xsi-*`) first, Adwaita symbolic only for names XSI lacks
    # (e.g. drive-removable-media-pendrive). Yaru keeps its own devices.
    plain_dirs: list[Path] = []
    if active_theme.startswith("Yaru"):
        yaru_dev = Path("/usr/share/icons/Yaru/scalable/devices")
        if yaru_dev.is_dir():
            plain_dirs.append(yaru_dev)
    xsi_dirs = xsi_symbolic_dirs()
    adw_dirs = [d for d in (Path("/usr/share/icons/Adwaita/symbolic/devices"), Path("/usr/share/icons/Adwaita/symbolic/places")) if d.is_dir()]
    if not (plain_dirs or xsi_dirs or adw_dirs):
        return False

    themes = _overlay_themes(icons_root, active_theme)
    changed = _prune_symbolic_overrides(icons_root, ALL_DRIVE_SVGS, keep=set(themes))

    rendered: dict[str, Path] = {}
    for name in DRIVE_ICON_NAMES:
        src = _find_symbolic_svg(name, plain_dirs, xsi_dirs, adw_dirs)
        if src is not None:
            rendered[f"{name}.svg"] = src
            # -gtk-icon-style: symbolic makes apps ask for the -symbolic name first.
            rendered[f"{name}-symbolic.svg"] = src

    for alias, base in DRIVE_ICON_ALIASES.items():
        if f"{base}.svg" in rendered:
            rendered[f"{alias}.svg"] = rendered[f"{base}.svg"]
        elif "drive-harddisk.svg" in rendered and alias.startswith(("drive-", "gnome-dev-harddisk")):
            rendered[f"{alias}.svg"] = rendered["drive-harddisk.svg"]

    if not rendered:
        return changed

    for theme_name in themes:
        _, _, device_subs, panel_subs = (
            ([], [], ["16x16/devices", "scalable/devices"], [])
            if theme_name == "Adwaita"
            else _theme_icon_subdirs(theme_name)
        )
        for sub in device_subs:
            tdir = icons_root / theme_name / sub
            tdir.mkdir(parents=True, exist_ok=True)
            for existing in list(tdir.iterdir()):
                if existing.name in ALL_DRIVE_SVGS and existing.name not in rendered and _is_generated_icon(existing):
                    existing.unlink()
                    changed = True
            for fname, src in rendered.items():
                if _place_icon(tdir / fname, src, fg_hex):
                    changed = True
        if "drive-harddisk.svg" in rendered:
            for sub in panel_subs:
                if (Path("/usr/share/icons") / theme_name / sub / "drive-harddisk.svg").exists():
                    pdir = icons_root / theme_name / sub
                    pdir.mkdir(parents=True, exist_ok=True)
                    if _place_icon(pdir / "drive-harddisk.svg", rendered["drive-harddisk.svg"], fg_hex):
                        changed = True
    return changed


# `-symbolic` action names linked to XSI: search magnifiers (GTK 4 asks for `system-search`,
# GTK 3 entries for `edit-find`), the entry clear button and the places-sidebar eject button.
ACTION_ICON_NAMES = ("system-search", "edit-find", "edit-clear", "media-eject")
# Names old GTK 3 apps reach through stock items (`Gtk.STOCK_FIND`, `Gtk.STOCK_CLEAR`, e.g. in
# system-config-printer's filter entry). Stock icons skip `-gtk-icon-style: symbolic` and would load
# AdwaitaLegacy's full-color PNGs, so these plain names also get theme-colored copies.
STOCK_ACTION_ICON_NAMES = (
    "system-search", "edit-find", "edit-find-replace", "edit-clear", "edit-clear-all",
    "edit-copy", "edit-cut", "edit-paste", "edit-delete", "edit-undo", "edit-redo", "edit-select-all",
    "document-new", "document-open", "document-save", "document-save-as", "document-revert",
    "document-print", "document-print-preview", "document-properties",
    "list-add", "list-remove", "view-refresh", "view-fullscreen", "view-restore",
    "view-sort-ascending", "view-sort-descending", "window-close", "process-stop", "application-exit",
    "go-up", "go-down", "go-previous", "go-next", "go-first", "go-last", "go-top", "go-bottom", "go-home", "go-jump",
    "media-playback-start", "media-playback-pause", "media-playback-stop", "media-record",
    "media-seek-forward", "media-seek-backward", "media-skip-forward", "media-skip-backward",
    "zoom-in", "zoom-out", "zoom-fit-best", "zoom-original", "help-about", "help-browser",
    "format-text-bold", "format-text-italic", "format-text-underline", "format-text-strikethrough",
    "format-justify-left", "format-justify-center", "format-justify-right", "format-justify-fill",
    "format-indent-more", "format-indent-less", "insert-image", "mail-send", "tools-check-spelling",
)
# GTK ships these `gtk-*` stock icons inside libgtk (/org/gtk/libgtk/icons) in full color; a same-named
# file in the icon theme wins over that built-in fallback.
STOCK_ICON_ALIASES: dict[str, str] = {
    "gtk-ok": "object-select",
    "gtk-apply": "object-select",
    "gtk-yes": "object-select",
    "gtk-cancel": "process-stop",
    "gtk-no": "process-stop",
    "gtk-edit": "document-edit",
    "gtk-preferences": "preferences-system",
}
# 16x16 for menus and entries; scalable for the 24px LARGE_TOOLBAR lookups.
STOCK_ACTION_SUBDIRS = ("16x16/actions", "scalable/actions")
ALL_ACTION_SVGS = (
    {f"{n}-symbolic.svg" for n in ACTION_ICON_NAMES}
    | {f"{n}.svg" for n in STOCK_ACTION_ICON_NAMES}
    | {f"{n}.svg" for n in STOCK_ICON_ALIASES}
)


def _theme_symbolic_action_subdirs(icon_theme: str) -> list[str]:
    """Symbolic `actions` subdirs an icon theme's `index.theme` declares."""
    if icon_theme == "Adwaita":
        return ["symbolic/actions"]
    data_home = _xdg_dir("XDG_DATA_HOME", ".local/share")
    for root in (data_home / "icons", Path.home() / ".icons", Path("/usr/share/icons"), Path("/usr/local/share/icons")):
        idx = root / icon_theme / "index.theme"
        if not idx.is_file():
            continue
        cp = configparser.RawConfigParser(strict=False)
        cp.optionxform = str
        try:
            cp.read(idx, encoding="utf-8")
        except configparser.Error:
            return []
        raw = cp.get("Icon Theme", "Directories", fallback="") + "," + cp.get("Icon Theme", "ScaledDirectories", fallback="")
        dirs = [d.strip() for d in raw.split(",") if d.strip()]
        return list(dict.fromkeys(d for d in dirs if d.endswith("/actions") and "symbolic" in d))
    return []


def sync_symbolic_action_icons(state: dict, data_home: Path, uninstall: bool = False) -> bool:
    """Use xapp-symbolic-icons for search, clear and eject actions, including stock (plain-name) lookups."""
    from omarchy_gtk.desktop import desktop_settings

    icons_root = data_home / "icons"
    if uninstall:
        return _prune_symbolic_overrides(icons_root, ALL_ACTION_SVGS)

    active_theme = desktop_settings(state)["gtk-icon-theme-name"]
    themes = _overlay_themes(icons_root, active_theme)
    changed = _prune_symbolic_overrides(icons_root, ALL_ACTION_SVGS, keep=set(themes))

    xsi_dirs = xsi_symbolic_dirs()
    rendered: dict[str, Path] = {}
    for name in ACTION_ICON_NAMES:
        src = xsi_symbolic_svg(name, xsi_dirs)
        if src is not None:
            rendered[f"{name}-symbolic.svg"] = src
    if not rendered:
        # Without XSI, drop earlier overrides so the icon theme's own magnifier shows.
        return _prune_symbolic_overrides(icons_root, ALL_ACTION_SVGS) or changed

    symbolic_owned = {f"{n}-symbolic.svg" for n in ACTION_ICON_NAMES}
    for theme_name in themes:
        for sub in _theme_symbolic_action_subdirs(theme_name):
            tdir = icons_root / theme_name / sub
            tdir.mkdir(parents=True, exist_ok=True)
            changed = _drop_stale_overrides(tdir, symbolic_owned, set(rendered)) or changed
            for fname, src in rendered.items():
                if _link_if_changed(tdir / fname, src):
                    changed = True
    # Plain names only in Adwaita, ahead of its AdwaitaLegacy fallback; painted copies, see `_place_icon`.
    fg_hex = _icon_fg_hex(state)
    stock = {**{n: n for n in STOCK_ACTION_ICON_NAMES}, **STOCK_ICON_ALIASES}
    stock_src = {f"{name}.svg": xsi_symbolic_svg(xsi_for, xsi_dirs) for name, xsi_for in stock.items()}
    stock_src = {fname: src for fname, src in stock_src.items() if src is not None}
    for sub in STOCK_ACTION_SUBDIRS:
        tdir = icons_root / "Adwaita" / sub
        changed = _drop_stale_overrides(tdir, {f"{n}.svg" for n in stock}, set(stock_src)) or changed
        for fname, src in stock_src.items():
            if _place_icon(tdir / fname, src, fg_hex):
                changed = True
    return changed


def sync_symbolic_folder_icons(state: dict, data_home: Path, uninstall: bool = False) -> bool:
    """Override colored place/folder icons in Adwaita and the active icon theme with symbolic SVGs."""
    from omarchy_gtk.desktop import desktop_settings, write_if_changed

    adw_dir = Path("/usr/share/icons/Adwaita/symbolic/places")
    adw_mime = Path("/usr/share/icons/Adwaita/symbolic/mimetypes/inode-directory-symbolic.svg")
    names = [
        "folder",
        "folder-documents",
        "folder-download",
        "folder-drag-accept",
        "folder-music",
        "folder-pictures",
        "folder-projects",
        "folder-publicshare",
        "folder-remote",
        "folder-saved-search",
        "folder-templates",
        "folder-videos",
        "network-server",
        "network-workgroup",
        "user-bookmarks",
        "user-desktop",
        "user-home",
        "user-trash",
    ]
    all_svgs = {f"{n}.svg" for n in names} | {f"{n}-symbolic.svg" for n in names} | {"folder-open.svg", "folder-open-symbolic.svg", "inode-directory.svg", "inode-directory-symbolic.svg"}
    icons_root = data_home / "icons"
    stamp_path = icons_root / ICON_STAMP_NAME

    if uninstall:
        c_sym = _prune_symbolic_overrides(icons_root, all_svgs)
        c_pap = _prune_legacy_papirus_overrides(icons_root)
        c_drv = sync_symbolic_drive_icons(state, data_home, uninstall=True)
        c_act = sync_symbolic_action_icons(state, data_home, uninstall=True)
        if stamp_path.is_file() or stamp_path.is_symlink():
            stamp_path.unlink()
        return c_sym or c_pap or c_drv or c_act

    active_theme = desktop_settings(state)["gtk-icon-theme-name"]
    fg_hex = _icon_fg_hex(state)
    desired_stamp = {
        "v": 16,
        "iconTheme": active_theme,
        "fg": fg_hex,
        "source": "xsi",
        "xsi": xsi_signature(),
    }
    old_stamp: dict = {}
    if stamp_path.is_file():
        try:
            old_stamp = json.loads(stamp_path.read_text(encoding="utf-8"))
        except Exception:
            old_stamp = {}
    # The fast path also checks the files themselves, so overrides deleted by hand come back.
    if old_stamp == desired_stamp and (icons_root / active_theme).is_dir() and _overrides_intact(icons_root):
        return False

    # Releases before v5 linked Papirus colored folders; clear them before writing XSI overrides.
    legacy = old_stamp.get("v", 0) < 5 and _prune_legacy_papirus_overrides(icons_root)
    yaru_dir = Path("/usr/share/icons/Yaru/scalable/places")
    use_yaru = active_theme.startswith("Yaru") and yaru_dir.is_dir()
    plain_dirs = [yaru_dir] if use_yaru else []
    xsi_dirs = xsi_symbolic_dirs()
    adw_dirs = [adw_dir] if adw_dir.is_dir() else []
    if not (plain_dirs or xsi_dirs or adw_dirs):
        res = sync_symbolic_drive_icons(state, data_home, uninstall=False)
        res = sync_symbolic_action_icons(state, data_home, uninstall=False) or res
        icons_root.mkdir(parents=True, exist_ok=True)
        write_if_changed(stamp_path, json.dumps(desired_stamp, sort_keys=True) + "\n")
        return res or legacy

    themes = _overlay_themes(icons_root, active_theme)
    changed = _prune_symbolic_overrides(icons_root, all_svgs, keep=set(themes)) or legacy

    rendered: dict[str, Path] = {}
    for name in names:
        src = _find_symbolic_svg(name, plain_dirs, xsi_dirs, adw_dirs)
        if src is not None:
            rendered[f"{name}.svg"] = src
            rendered[f"{name}-symbolic.svg"] = src
    xsi_open = None if use_yaru else xsi_symbolic_svg("folder-open", xsi_dirs)
    if xsi_open is not None:
        rendered["folder-open.svg"] = xsi_open
    elif "folder-drag-accept.svg" in rendered and not use_yaru:
        rendered["folder-open.svg"] = rendered["folder-drag-accept.svg"]
    elif "folder.svg" in rendered:
        rendered["folder-open.svg"] = rendered["folder.svg"]
        if use_yaru:
            rendered["folder-drag-accept.svg"] = rendered["folder.svg"]
    mime_src = _find_symbolic_svg("inode-directory", [], xsi_dirs, [adw_mime.parent] if adw_mime.is_file() else [])
    if "folder-open.svg" in rendered:
        rendered["folder-open-symbolic.svg"] = rendered["folder-open.svg"]
    mime_svg = rendered["folder.svg"] if (use_yaru and "folder.svg" in rendered) else mime_src

    for theme_name in themes:
        places_subs, mimes_subs, _, _ = (
            (["16x16/places", "scalable/places"], ["16x16/mimetypes", "scalable/mimetypes"], [], [])
            if theme_name == "Adwaita"
            else _theme_icon_subdirs(theme_name)
        )
        mime_names = {"inode-directory.svg", "inode-directory-symbolic.svg"}
        mime_wanted = mime_names if mime_svg is not None else set()
        for sub in places_subs:
            tdir = icons_root / theme_name / sub
            tdir.mkdir(parents=True, exist_ok=True)
            changed = _drop_stale_overrides(tdir, all_svgs, set(rendered) | mime_wanted) or changed
            for fname, src in rendered.items():
                if _place_icon(tdir / fname, src, fg_hex):
                    changed = True
            for mime_name in ("inode-directory.svg", "inode-directory-symbolic.svg"):
                if mime_svg is not None and _place_icon(tdir / mime_name, mime_svg, fg_hex):
                    changed = True
        for sub in mimes_subs:
            changed = _drop_stale_overrides(icons_root / theme_name / sub, mime_names, mime_wanted) or changed
            if mime_svg is None:
                continue
            mdir = icons_root / theme_name / sub
            mdir.mkdir(parents=True, exist_ok=True)
            for mime_name in ("inode-directory.svg", "inode-directory-symbolic.svg"):
                if _place_icon(mdir / mime_name, mime_svg, fg_hex):
                    changed = True
    c_drv = sync_symbolic_drive_icons(state, data_home, uninstall=False)
    c_act = sync_symbolic_action_icons(state, data_home, uninstall=False)
    icons_root.mkdir(parents=True, exist_ok=True)
    write_if_changed(stamp_path, json.dumps(desired_stamp, sort_keys=True) + "\n")
    return c_drv or c_act or changed
