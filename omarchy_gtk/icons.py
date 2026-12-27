"""Icon theme resolution and theme-colored Papirus/symbolic folder & drive syncing."""

from __future__ import annotations

import configparser
import json
import os
import re
import sys
from pathlib import Path

from omarchy_gtk.tokens import _env_opt, _xdg_dir, parse_hex_rgba

DEFAULT_ICON_THEME = "Papirus"
PAPIRUS_THEMES = ("Papirus", "Papirus-Dark", "Papirus-Light")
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
    "media-optical-cd": "media-optical",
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

PAPIRUS_FOLDER_COLORS: dict[str, tuple[int, int, int]] = {
    "adwaita": (0x3A, 0x87, 0xE5),
    "black": (0x4F, 0x4F, 0x4F),
    "blue": (0x52, 0x94, 0xE2),
    "bluegrey": (0x60, 0x7D, 0x8B),
    "breeze": (0x57, 0xB8, 0xEC),
    "brown": (0xAE, 0x8E, 0x6C),
    "carmine": (0xA3, 0x00, 0x02),
    "cyan": (0x00, 0xBC, 0xD4),
    "darkcyan": (0x45, 0xAB, 0xB7),
    "deeporange": (0xEB, 0x66, 0x37),
    "green": (0x87, 0xB1, 0x58),
    "grey": (0x8E, 0x8E, 0x8E),
    "indigo": (0x5C, 0x6B, 0xC0),
    "magenta": (0xCA, 0x71, 0xDF),
    "nordic": (0x81, 0xA1, 0xC1),
    "orange": (0xEE, 0x92, 0x3A),
    "palebrown": (0xD1, 0xBF, 0xAE),
    "paleorange": (0xEE, 0xCA, 0x8F),
    "pink": (0xF0, 0x62, 0x92),
    "red": (0xE2, 0x52, 0x52),
    "teal": (0x16, 0xA0, 0x85),
    "violet": (0x7E, 0x57, 0xC2),
    "white": (0xE4, 0xE4, 0xE4),
    "yaru": (0x97, 0x35, 0x52),
    "yellow": (0xF9, 0xBD, 0x30),
}


def icon_theme_installed(name: str) -> bool:
    data_home = _xdg_dir("XDG_DATA_HOME", ".local/share")
    roots = [data_home / "icons", Path.home() / ".icons", Path("/usr/share/icons"), Path("/usr/local/share/icons")]
    return any((root / name / "index.theme").is_file() for root in roots)


def resolve_icon_theme(theme_dir: Path) -> str:
    """Icon pack: always Papirus (light/dark variant picked by `desktop_settings`).

    Omarchy's `icons.theme` files are deliberately ignored. OMARCHY_GTK_ICON_THEME /
    OMARCHY_UI_ICON_THEME may only pin one Papirus variant; any other value is ignored.
    """
    pinned = _env_opt("ICON_THEME")
    if pinned in PAPIRUS_THEMES:
        return pinned
    if pinned:
        print(f"omarchy-gtk-apply: icon theme {pinned!r} ignored; only Papirus is supported.", file=sys.stderr)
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


_WARNED_FOREIGN: set[str] = set()


def _is_foreign_theme(theme_dir: Path) -> bool:
    """True for a real icon theme installed in the user's data dir (it has `index.theme`).

    The overlays this project writes never contain `index.theme`, so a directory that has one
    (e.g. Papirus installed per-user by its official script) belongs to the user: never write
    into it and never delete anything from it.
    """
    idx = theme_dir / "index.theme"
    if not (idx.exists() or idx.is_symlink()):
        return False
    if theme_dir.name not in _WARNED_FOREIGN:
        _WARNED_FOREIGN.add(theme_dir.name)
        print(
            f"omarchy-gtk-apply: {theme_dir} is an installed icon theme; leaving its icons untouched.",
            file=sys.stderr,
        )
    return True


def _prune_empty_dirs(start: Path, stop_at: Path) -> None:
    d = start
    while d != stop_at and d != d.parent:
        try:
            d.rmdir()
            d = d.parent
        except OSError:
            break


MENU_ICON_FILES = {"open-menu.svg", "open-menu-symbolic.svg"}
MENU_ICON_SIZES = ("16x16", "22x22", "24x24")


def _prune_symbolic_overrides(icons_root: Path, filenames: set[str], keep: set[str] | None = None) -> bool:
    """Remove generated symbolic SVG overrides from icon themes not in `keep`, pruning empty dirs."""
    if not icons_root.is_dir():
        return False
    changed = False
    for theme_dir in icons_root.iterdir():
        if not theme_dir.is_dir() or theme_dir.name == "hicolor" or (keep and theme_dir.name in keep):
            continue
        if _is_foreign_theme(theme_dir):
            continue
        for kind in ("places", "mimetypes", "devices", "panel", "actions", "symbolic/actions", "symbolic-up-to-20/actions"):
            for sub in theme_dir.glob(f"*/{kind}"):
                for fname in filenames:
                    dst = sub / fname
                    if dst.is_file() or dst.is_symlink():
                        dst.unlink()
                        changed = True
                _prune_empty_dirs(sub, icons_root)
    return changed


_NEUTRAL_SVG_HEX_RE = re.compile(
    r"(?i)#(?:222222|222(?![0-9a-f])|2d3336|2e3434|2e3436|363636|444444|474747|808080|bebebe|dfdfdf)"
)
_SVG_SQUARE_SIZE_RE = re.compile(r'width="(\d+)"\s+height="\1"')


def _ensure_viewbox(svg: str) -> str:
    """Add the implicit viewBox so the SVG scales instead of being cropped or padded at other sizes."""
    if "viewBox=" in svg:
        return svg
    return _SVG_SQUARE_SIZE_RE.sub(r'width="\1" height="\1" viewBox="0 0 \1 \1"', svg, count=1)


def _recolor_symbolic_svg(raw: str, hex_col: str) -> str:
    """Recolor a symbolic SVG to `hex_col` and ensure a viewBox is present so it scales cleanly."""
    svg = _NEUTRAL_SVG_HEX_RE.sub(hex_col, raw)
    svg = (
        svg.replace('fill="gray"', f'fill="{hex_col}"')
        .replace('fill="currentColor"', f'fill="{hex_col}"')
        .replace("fill:currentColor", f"fill:{hex_col}")
    )
    return _ensure_viewbox(svg)


def nearest_papirus_folder_color(accent_hex: str) -> str:
    """Return the papirus-folders color name closest to `accent_hex` using redmean RGB distance."""
    r, g, b, _ = parse_hex_rgba(accent_hex, (0x52, 0x94, 0xE2, 1.0))

    def dist(rgb: tuple[int, int, int]) -> float:
        rm = (r + rgb[0]) / 2.0
        dr, dg, db = r - rgb[0], g - rgb[1], b - rgb[2]
        return (2.0 + rm / 256.0) * dr * dr + 4.0 * dg * dg + (2.0 + (255.0 - rm) / 256.0) * db * db

    return min(PAPIRUS_FOLDER_COLORS, key=lambda name: dist(PAPIRUS_FOLDER_COLORS[name]))


def _prune_papirus_folder_overrides(icons_root: Path, keep: set[str] | None = None) -> bool:
    if not icons_root.is_dir():
        return False
    changed = False
    for theme_dir in icons_root.iterdir():
        if not theme_dir.is_dir() or not theme_dir.name.startswith("Papirus"):
            continue
        if keep and theme_dir.name in keep:
            continue
        if _is_foreign_theme(theme_dir):
            continue
        for sub in theme_dir.glob("*/places"):
            for entry in list(sub.iterdir()):
                if entry.is_symlink() or entry.is_file():
                    entry.unlink()
                    changed = True
            _prune_empty_dirs(sub, icons_root)
    return changed


def sync_symbolic_drive_icons(state: dict, data_home: Path, uninstall: bool = False) -> bool:
    """Override colored drive/volume/media device icons with theme-colored symbolic SVGs."""
    from omarchy_gtk.desktop import desktop_settings, write_if_changed

    icons_root = data_home / "icons"
    if uninstall:
        return _prune_symbolic_overrides(icons_root, ALL_DRIVE_SVGS)

    active_theme = desktop_settings(state)["gtk-icon-theme-name"]
    if not active_theme.startswith("Papirus"):
        return _prune_symbolic_overrides(icons_root, ALL_DRIVE_SVGS)
    # Papirus symbolic SVGs only: the active variant first, then base Papirus.
    src_candidates: list[Path] = []
    for theme_cand in dict.fromkeys((active_theme, "Papirus")):
        for kind in ("devices", "places"):
            cand = Path(f"/usr/share/icons/{theme_cand}/16x16/symbolic/{kind}")
            if cand.is_dir():
                src_candidates.append(cand)
    if not src_candidates:
        return False

    themes = [active_theme]
    changed = _prune_symbolic_overrides(icons_root, ALL_DRIVE_SVGS, keep=set(themes))

    fg_c = parse_hex_rgba(state["tokens"]["palette"]["foreground"])
    hex_col = f"#{int(fg_c[0]):02x}{int(fg_c[1]):02x}{int(fg_c[2]):02x}"

    rendered: dict[str, str] = {}
    for name in DRIVE_ICON_NAMES:
        src = next((d / f"{name}-symbolic.svg" for d in src_candidates if (d / f"{name}-symbolic.svg").is_file()), None)
        if src is not None:
            svg = _recolor_symbolic_svg(src.read_text(encoding="utf-8", errors="replace"), hex_col)
            rendered[f"{name}.svg"] = svg

    for alias, base in DRIVE_ICON_ALIASES.items():
        if f"{base}.svg" in rendered:
            rendered[f"{alias}.svg"] = rendered[f"{base}.svg"]
        elif "drive-harddisk.svg" in rendered and alias.startswith(("drive-", "gnome-dev-harddisk")):
            rendered[f"{alias}.svg"] = rendered["drive-harddisk.svg"]

    if not rendered:
        return changed

    for theme_name in themes:
        if _is_foreign_theme(icons_root / theme_name):
            continue
        _, _, device_subs, panel_subs = _theme_icon_subdirs(theme_name)
        for sub in device_subs:
            tdir = icons_root / theme_name / sub
            tdir.mkdir(parents=True, exist_ok=True)
            for existing in list(tdir.iterdir()):
                if existing.name in ALL_DRIVE_SVGS and existing.name not in rendered and (existing.is_file() or existing.is_symlink()):
                    existing.unlink()
                    changed = True
            for fname, svg in rendered.items():
                if write_if_changed(tdir / fname, svg):
                    changed = True
        if "drive-harddisk.svg" in rendered:
            for sub in panel_subs:
                if (Path("/usr/share/icons") / theme_name / sub / "drive-harddisk.svg").exists():
                    pdir = icons_root / theme_name / sub
                    pdir.mkdir(parents=True, exist_ok=True)
                    if write_if_changed(pdir / "drive-harddisk.svg", rendered["drive-harddisk.svg"]):
                        changed = True
    return changed


def sync_papirus_folder_icons(state: dict, data_home: Path, uninstall: bool = False) -> bool:
    """Sync user-level Papirus places overrides in `data_home/icons`."""
    from omarchy_gtk.desktop import desktop_settings, write_if_changed

    icons_root = data_home / "icons"
    if uninstall:
        return _prune_papirus_folder_overrides(icons_root)

    active_theme = desktop_settings(state)["gtk-icon-theme-name"]
    if not active_theme.startswith("Papirus"):
        return _prune_papirus_folder_overrides(icons_root)

    color = nearest_papirus_folder_color(state["tokens"]["palette"]["accent"])
    fg_c = parse_hex_rgba(state["tokens"]["palette"]["foreground"])
    fg_hex = f"#{int(fg_c[0]):02x}{int(fg_c[1]):02x}{int(fg_c[2]):02x}"
    changed = _prune_papirus_folder_overrides(icons_root, keep={active_theme})
    if _is_foreign_theme(icons_root / active_theme):
        return changed
    sys_roots = [Path("/usr/share/icons"), Path("/usr/local/share/icons")]
    places_subs, _, _, _ = _theme_icon_subdirs(active_theme)
    sizes = [sub.split("/", 1)[0] for sub in places_subs] or ["16x16", "22x22", "24x24", "32x32", "48x48", "64x64"]

    palette_variants = set(PAPIRUS_FOLDER_COLORS) | {"obsidian"}
    sym_16_cache: tuple[dict[str, str], dict[str, str]] | None = None
    net_wg_svg: str | None = None
    for cand in (
        Path(f"/usr/share/icons/{active_theme}/16x16/symbolic/places/network-workgroup-symbolic.svg"),
        Path("/usr/share/icons/Papirus/16x16/symbolic/places/network-workgroup-symbolic.svg"),
    ):
        if cand.is_file():
            net_wg_svg = _recolor_symbolic_svg(cand.read_text(encoding="utf-8", errors="replace"), fg_hex)
            break

    for size in sizes:
        base_size = size.split("@", 1)[0]
        src_places = None
        for theme_cand in (active_theme, "Papirus"):
            for size_cand in (size, base_size):
                for root in sys_roots:
                    cand = root / theme_cand / size_cand / "places"
                    if cand.is_dir():
                        src_places = cand
                        break
                if src_places is not None:
                    break
            if src_places is not None:
                break
        if src_places is None:
            continue

        dst_places = icons_root / active_theme / size / "places"
        if base_size == "16x16":
            if sym_16_cache is None:
                files_16: dict[str, str] = {}
                raw_links: list[tuple[str, str]] = []
                for entry in sorted(src_places.glob("*.svg")):
                    parts = entry.stem.split("-")
                    if len(parts) == 2 and parts[0] == "folder" and parts[1] in palette_variants:
                        continue
                    if entry.is_symlink():
                        try:
                            target_name = Path(os.readlink(entry)).name
                        except OSError:
                            continue
                        if entry.name == "folder-root.svg":
                            raw_links.append((entry.name, "folder.svg"))
                        else:
                            raw_links.append((entry.name, target_name))
                    elif entry.is_file():
                        raw = entry.read_text(encoding="utf-8", errors="replace")
                        if "ColorScheme-Text" in raw:
                            files_16[entry.name] = _recolor_symbolic_svg(raw, fg_hex)
                links_16: dict[str, str] = {}
                known_16 = set(files_16)
                for _ in range(3):
                    added = False
                    for name, target_name in raw_links:
                        if name not in known_16 and target_name in known_16:
                            links_16[name] = target_name
                            known_16.add(name)
                            added = True
                    if not added:
                        break
                sym_16_cache = (files_16, links_16)

            files_16, links_16 = sym_16_cache
            if not files_16:
                continue
            dst_places.mkdir(parents=True, exist_ok=True)
            keep_names = set(files_16) | set(links_16)
            for existing in list(dst_places.iterdir()):
                if existing.name not in keep_names and (existing.is_symlink() or existing.is_file()):
                    existing.unlink()
                    changed = True
            for fname, svg in files_16.items():
                if write_if_changed(dst_places / fname, svg):
                    changed = True
            for link_name, target_name in links_16.items():
                dst = dst_places / link_name
                if dst.is_symlink():
                    try:
                        if os.readlink(dst) == target_name:
                            continue
                    except OSError:
                        pass
                    dst.unlink()
                elif dst.exists():
                    dst.unlink()
                dst.symlink_to(target_name)
                changed = True
            continue

        desired: dict[str, Path] = {}
        for prefix in (f"folder-{color}", f"user-{color}"):
            for src_file in sorted(src_places.glob(f"{prefix}*.svg")):
                if not src_file.is_file():
                    continue
                if src_file.name != f"{prefix}.svg" and not src_file.name.startswith(f"{prefix}-"):
                    continue
                link_name = src_file.name.replace(f"-{color}", "", 1)
                desired[link_name] = src_file.resolve()

        if not desired:
            continue
        if "folder.svg" in desired and "folder-open.svg" not in desired:
            desired["folder-open.svg"] = desired["folder.svg"]

        aliases: list[tuple[str, str]] = []
        for entry in sorted(src_places.iterdir()):
            if entry.name in desired or not entry.is_symlink():
                continue
            try:
                target_name = Path(os.readlink(entry)).name
            except OSError:
                continue
            aliases.append((entry.name, target_name))
        for _ in range(3):
            added = False
            for name, target_name in aliases:
                if name not in desired and target_name in desired:
                    desired[name] = desired[target_name]
                    added = True
            if not added:
                break

        extra_files: dict[str, str] = {}
        if net_wg_svg is not None:
            extra_files["network-workgroup.svg"] = net_wg_svg
            desired.pop("network-workgroup.svg", None)

        dst_places.mkdir(parents=True, exist_ok=True)
        keep_names = set(desired) | set(extra_files)
        for existing in list(dst_places.iterdir()):
            if existing.name not in keep_names and (existing.is_symlink() or existing.is_file()):
                existing.unlink()
                changed = True
        for link_name, target in desired.items():
            dst = dst_places / link_name
            if dst.is_symlink():
                try:
                    if os.readlink(dst) == str(target):
                        continue
                except OSError:
                    pass
                dst.unlink()
            elif dst.exists():
                dst.unlink()
            dst.symlink_to(target)
            changed = True
        for fname, svg in extra_files.items():
            if write_if_changed(dst_places / fname, svg):
                changed = True
    return changed


def _theme_action_subdirs(icon_theme: str) -> list[str]:
    """Return all `actions` subdirs (incl. `@2x`, `symbolic`, `symbolic-up-to-20`) from `index.theme`."""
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
            acts = [d for d in dirs if d.endswith("/actions")]
            if acts:
                return acts
        except Exception:
            pass
    return [f"{s}/{k}" for s in MENU_ICON_SIZES for k in ("actions", "symbolic/actions")] + [
        "16x16/symbolic-up-to-20/actions",
        "16x16@2x/symbolic-up-to-20/actions",
    ]


def sync_menu_icons(state: dict, data_home: Path, uninstall: bool = False) -> bool:
    """Match Papirus `open-menu(-symbolic)` dot size to `view-more(-symbolic)` across all scales."""
    from omarchy_gtk.desktop import desktop_settings, write_if_changed

    icons_root = data_home / "icons"
    if uninstall:
        return _prune_symbolic_overrides(icons_root, MENU_ICON_FILES)

    active_theme = desktop_settings(state)["gtk-icon-theme-name"]
    if not active_theme.startswith("Papirus"):
        return _prune_symbolic_overrides(icons_root, MENU_ICON_FILES)

    changed = _prune_symbolic_overrides(icons_root, MENU_ICON_FILES, keep={active_theme})
    if _is_foreign_theme(icons_root / active_theme):
        return changed

    fg_c = parse_hex_rgba(state["tokens"]["palette"]["foreground"])
    fg_hex = f"#{int(fg_c[0]):02x}{int(fg_c[1]):02x}{int(fg_c[2]):02x}"
    sys_roots = [Path("/usr/share/icons"), Path("/usr/local/share/icons")]

    for sub in _theme_action_subdirs(active_theme):
        is_sym = "/symbolic" in sub
        src_name = "view-more-symbolic.svg" if is_sym else "view-more.svg"
        dst_name = "open-menu-symbolic.svg" if is_sym else "open-menu.svg"
        base_size = sub.split("/", 1)[0].split("@", 1)[0]
        src = next(
            (
                root / theme_cand / cand_sub / src_name
                for theme_cand in dict.fromkeys((active_theme, "Papirus"))
                for cand_sub in dict.fromkeys((sub, sub.replace("@2x", ""), f"{base_size}/symbolic/actions" if is_sym else f"{base_size}/actions"))
                for root in sys_roots
                if (root / theme_cand / cand_sub / src_name).is_file()
            ),
            None,
        )
        if src is None:
            continue
        raw = src.read_text(encoding="utf-8", errors="replace")
        # Keep currentColor on symbolic icons so GTK tints hover/disabled states dynamically.
        if is_sym:
            svg = _ensure_viewbox(raw)
        else:
            svg = _recolor_symbolic_svg(raw, fg_hex)
        dst_dir = icons_root / active_theme / sub
        dst_dir.mkdir(parents=True, exist_ok=True)
        if write_if_changed(dst_dir / dst_name, svg):
            changed = True
    return changed


def sync_symbolic_folder_icons(state: dict, data_home: Path, uninstall: bool = False) -> bool:
    """Sync the Papirus overlay: theme-colored symbolic places/drives (16 px) and accent folders (larger)."""
    from omarchy_gtk.desktop import desktop_settings, write_if_changed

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
    all_svgs = {f"{n}.svg" for n in names} | {f"{n}-symbolic.svg" for n in names} | {"folder-open.svg", "inode-directory.svg"}
    icons_root = data_home / "icons"
    stamp_path = icons_root / ICON_STAMP_NAME

    if uninstall:
        c_sym = _prune_symbolic_overrides(icons_root, all_svgs)
        c_pap = sync_papirus_folder_icons(state, data_home, uninstall=True)
        c_drv = sync_symbolic_drive_icons(state, data_home, uninstall=True)
        c_mnu = sync_menu_icons(state, data_home, uninstall=True)
        if stamp_path.is_file() or stamp_path.is_symlink():
            stamp_path.unlink()
        return c_sym or c_pap or c_drv or c_mnu

    active_theme = desktop_settings(state)["gtk-icon-theme-name"]
    fg_c = parse_hex_rgba(state["tokens"]["palette"]["foreground"])
    fg_hex = f"#{int(fg_c[0]):02x}{int(fg_c[1]):02x}{int(fg_c[2]):02x}"
    ac_c = parse_hex_rgba(state["tokens"]["palette"]["accent"])
    ac_hex = f"#{int(ac_c[0]):02x}{int(ac_c[1]):02x}{int(ac_c[2]):02x}"
    desired_stamp = {
        "v": 8,
        "iconTheme": active_theme,
        "fg": fg_hex,
        "accent": ac_hex,
        "papirusColor": nearest_papirus_folder_color(ac_hex) if active_theme.startswith("Papirus") else "",
    }
    if stamp_path.is_file() and (icons_root / active_theme).is_dir():
        try:
            if json.loads(stamp_path.read_text(encoding="utf-8")) == desired_stamp:
                return False
        except Exception:
            pass

    if active_theme.startswith("Papirus"):
        c_sym = _prune_symbolic_overrides(icons_root, all_svgs)
        c_pap = sync_papirus_folder_icons(state, data_home, uninstall=False)
        c_drv = sync_symbolic_drive_icons(state, data_home, uninstall=False)
        c_mnu = sync_menu_icons(state, data_home, uninstall=False)
        icons_root.mkdir(parents=True, exist_ok=True)
        write_if_changed(stamp_path, json.dumps(desired_stamp, sort_keys=True) + "\n")
        return c_sym or c_pap or c_drv or c_mnu

    # Only Papirus is supported: remove every overlay this project wrote (incl. legacy Adwaita ones).
    c_sym = _prune_symbolic_overrides(icons_root, all_svgs | ALL_DRIVE_SVGS | MENU_ICON_FILES)
    c_pap = _prune_papirus_folder_overrides(icons_root)
    if stamp_path.is_file() or stamp_path.is_symlink():
        stamp_path.unlink()
    return c_sym or c_pap
