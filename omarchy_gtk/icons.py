"""Icon theme resolution and the theme-colored user icon overlay (Papirus folders, symbolic places and drives).

The overlay lives in `$XDG_DATA_HOME/icons/<theme>/...` directories without an
`index.theme`, so GTK merges them over the system theme of the same name.
"""

from __future__ import annotations

import configparser
import json
import os
import re
from pathlib import Path

from omarchy_gtk.fsutil import ensure_symlink, prune_empty_dirs, write_if_changed
from omarchy_gtk.tokens import _env_opt, _xdg_dir, parse_hex_rgba

DEFAULT_ICON_THEME = "Papirus"
ICON_STAMP_NAME = ".omarchy-gtk-icons.json"
ICON_STAMP_VERSION = 5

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


# A plan maps a path relative to `$XDG_DATA_HOME/icons` to ("file", svg text) or ("link", target).
Plan = dict[str, tuple[str, str]]

_PLACE_ICON_NAMES = (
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
)
_ICON_KINDS = ("places", "mimetypes", "devices", "panel")


# ---------------------------------------------------------------------------
# Icon theme lookup
# ---------------------------------------------------------------------------


def _system_icon_roots() -> list[Path]:
    """`icons` directories under XDG_DATA_DIRS (read-only system themes)."""
    raw = os.environ.get("XDG_DATA_DIRS", "").strip() or "/usr/local/share:/usr/share"
    roots = [Path(d) / "icons" for d in raw.split(":") if d.strip()]
    return list(dict.fromkeys(roots))


def icon_search_roots() -> list[Path]:
    """Every icon theme root, in GTK's lookup order."""
    return [_xdg_dir("XDG_DATA_HOME", ".local/share") / "icons", Path.home() / ".icons", *_system_icon_roots()]


def icon_theme_installed(name: str) -> bool:
    return any((root / name / "index.theme").is_file() for root in icon_search_roots())


def _system_icon_dir(theme: str, sub: str) -> Path | None:
    return next((d for d in (root / theme / sub for root in _system_icon_roots()) if d.is_dir()), None)


def _system_icon_file(theme: str, rel: str) -> Path | None:
    return next((f for f in (root / theme / rel for root in _system_icon_roots()) if f.is_file()), None)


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


def active_icon_theme(state: dict) -> str:
    """The installed icon theme to use: the requested one, matched to light/dark mode, with fallbacks."""
    is_dark = state["tokens"]["mode"] != "light"
    icons = state.get("iconTheme") or DEFAULT_ICON_THEME
    if not _env_opt("ICON_THEME"):
        if icons in ("Papirus", "Papirus-Dark", "Papirus-Light"):
            cand = "Papirus-Dark" if is_dark else "Papirus-Light"
            icons = cand if icon_theme_installed(cand) else "Papirus"
        elif is_dark and not icons.endswith("-dark") and icon_theme_installed(f"{icons}-dark"):
            icons = f"{icons}-dark"
        elif not is_dark and icons.endswith("-dark") and icon_theme_installed(icons[:-5]):
            icons = icons[:-5]
    if icon_theme_installed(icons):
        return icons
    for fallback in ("Papirus-Dark" if is_dark else "Papirus-Light", "Papirus", "Adwaita"):
        if icon_theme_installed(fallback):
            return fallback
    return "Adwaita"


def _theme_icon_subdirs(icon_theme: str) -> tuple[list[str], list[str], list[str], list[str]]:
    """Return non-symbolic `places`, `mimetypes`, `devices` and `panel` subdirs from `index.theme`."""
    for root in icon_search_roots():
        idx = root / icon_theme / "index.theme"
        if not idx.is_file():
            continue
        cp = configparser.RawConfigParser(strict=False)
        cp.optionxform = str
        try:
            cp.read(idx, encoding="utf-8")
        except (OSError, configparser.Error):
            continue
        raw_dirs = cp.get("Icon Theme", "Directories", fallback="") + "," + cp.get("Icon Theme", "ScaledDirectories", fallback="")
        dirs = list(dict.fromkeys(d.strip() for d in raw_dirs.split(",") if d.strip()))
        plain = [d for d in dirs if not any(seg.startswith("symbolic") for seg in d.split("/"))]
        places, mimes, devices, panels = ([d for d in plain if d.endswith(f"/{kind}")] for kind in _ICON_KINDS)
        if places or mimes or devices:
            return places, mimes, devices, panels
    return (
        ["16x16/places", "scalable/places"],
        ["16x16/mimetypes", "scalable/mimetypes"],
        ["16x16/devices", "scalable/devices"],
        [],
    )


# ---------------------------------------------------------------------------
# SVG helpers
# ---------------------------------------------------------------------------

_NEUTRAL_SVG_HEX_RE = re.compile(
    r"(?i)#(?:222222|222(?![0-9a-f])|2d3336|2e3434|2e3436|363636|444444|474747|808080|bebebe|dfdfdf)"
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
    return svg


def _read_recolored(path: Path, hex_col: str) -> str:
    return _recolor_symbolic_svg(path.read_text(encoding="utf-8", errors="replace"), hex_col)


def _opaque_hex(raw: str) -> str:
    c = parse_hex_rgba(raw)
    return f"#{int(c[0]):02x}{int(c[1]):02x}{int(c[2]):02x}"


def nearest_papirus_folder_color(accent_hex: str) -> str:
    """Return the papirus-folders color name closest to `accent_hex` using redmean RGB distance."""
    r, g, b, _ = parse_hex_rgba(accent_hex, (0x52, 0x94, 0xE2, 1.0))

    def dist(rgb: tuple[int, int, int]) -> float:
        rm = (r + rgb[0]) / 2.0
        dr, dg, db = r - rgb[0], g - rgb[1], b - rgb[2]
        return (2.0 + rm / 256.0) * dr * dr + 4.0 * dg * dg + (2.0 + (255.0 - rm) / 256.0) * db * db

    return min(PAPIRUS_FOLDER_COLORS, key=lambda name: dist(PAPIRUS_FOLDER_COLORS[name]))


def _link_closure(entries: list[tuple[str, str]], known: set[str] | dict[str, str]) -> dict[str, str]:
    """Symlinks (`name -> target name`) that reach a `known` name in up to three hops, mapped to their direct target."""
    out: dict[str, str] = {}
    for _ in range(3):
        added = False
        for name, target_name in entries:
            if name not in known and name not in out and (target_name in known or target_name in out):
                out[name] = target_name
                added = True
        if not added:
            break
    return out


def _link_aliases(entries: list[tuple[str, str]], known: dict[str, str]) -> dict[str, str]:
    """Like `_link_closure`, but each alias maps to the value of the `known` name it finally reaches."""
    closure = _link_closure(entries, known)

    def final(name: str) -> str:
        while name in closure:
            name = closure[name]
        return known[name]

    return {name: final(name) for name in closure}


def _symlink_entries(directory: Path, skip: set[str]) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    for entry in sorted(directory.iterdir()):
        if entry.name in skip or not entry.is_symlink():
            continue
        try:
            entries.append((entry.name, Path(os.readlink(entry)).name))
        except OSError:
            continue
    return entries


# ---------------------------------------------------------------------------
# Planners: what the overlay should contain (pure; nothing is written here)
# ---------------------------------------------------------------------------


def _plan_drive_icons(active_theme: str, fg_hex: str) -> Plan:
    """Theme-colored symbolic SVGs replacing the colored drive/volume/media device icons."""
    # Prefer Papirus symbolic SVGs (the Omarchy default icon theme), falling back to
    # Adwaita only for icons Papirus does not ship (e.g. media-optical-cd).
    src_dirs: list[Path] = []
    candidates: list[tuple[str, str]] = []
    if active_theme.startswith("Yaru"):
        candidates.append(("Yaru", "scalable/devices"))
    if active_theme.startswith("Papirus"):
        candidates += [(active_theme, "16x16/symbolic/devices"), (active_theme, "16x16/symbolic/places")]
    candidates += [
        ("Papirus", "16x16/symbolic/devices"),
        ("Papirus", "16x16/symbolic/places"),
        ("Adwaita", "symbolic/devices"),
        ("Adwaita", "symbolic/places"),
    ]
    for theme, sub in candidates:
        d = _system_icon_dir(theme, sub)
        if d is not None and d not in src_dirs:
            src_dirs.append(d)

    rendered: dict[str, str] = {}
    for name in DRIVE_ICON_NAMES:
        src = next((d / f"{name}-symbolic.svg" for d in src_dirs if (d / f"{name}-symbolic.svg").is_file()), None)
        if src is not None:
            rendered[f"{name}.svg"] = _read_recolored(src, fg_hex)
    for alias, base in DRIVE_ICON_ALIASES.items():
        if f"{base}.svg" in rendered:
            rendered[f"{alias}.svg"] = rendered[f"{base}.svg"]
        elif "drive-harddisk.svg" in rendered and alias.startswith(("drive-", "gnome-dev-harddisk")):
            rendered[f"{alias}.svg"] = rendered["drive-harddisk.svg"]
    if not rendered:
        return {}

    plan: Plan = {}
    themes = [active_theme] if active_theme.startswith("Papirus") else (["Adwaita"] if active_theme == "Adwaita" else ["Adwaita", active_theme])
    for theme in themes:
        if theme == "Adwaita":
            device_subs, panel_subs = ["16x16/devices", "scalable/devices"], []
        else:
            _, _, device_subs, panel_subs = _theme_icon_subdirs(theme)
        for sub in device_subs:
            for fname, svg in rendered.items():
                plan[f"{theme}/{sub}/{fname}"] = ("file", svg)
        if "drive-harddisk.svg" in rendered:
            for sub in panel_subs:
                if _system_icon_file(theme, f"{sub}/drive-harddisk.svg") is not None:
                    plan[f"{theme}/{sub}/drive-harddisk.svg"] = ("file", rendered["drive-harddisk.svg"])
    return plan


def _plan_papirus_places(active_theme: str, fg_hex: str, color: str) -> Plan:
    """Papirus places: symbolic, theme-colored 16px icons and accent-colored folders at larger sizes."""
    places_subs, _, _, _ = _theme_icon_subdirs(active_theme)
    sizes = [sub.split("/", 1)[0] for sub in places_subs] or ["16x16", "22x22", "24x24", "32x32", "48x48", "64x64"]
    palette_variants = set(PAPIRUS_FOLDER_COLORS) | {"obsidian"}

    net_wg_src = next(
        (
            f
            for f in (
                _system_icon_file(active_theme, "16x16/symbolic/places/network-workgroup-symbolic.svg"),
                _system_icon_file("Papirus", "16x16/symbolic/places/network-workgroup-symbolic.svg"),
                _system_icon_file("Adwaita", "symbolic/places/network-workgroup-symbolic.svg"),
            )
            if f is not None
        ),
        None,
    )
    net_wg_svg = _read_recolored(net_wg_src, fg_hex) if net_wg_src is not None else None

    plan: Plan = {}
    small: tuple[dict[str, str], dict[str, str]] | None = None
    for size in sizes:
        base_size = size.split("@", 1)[0]
        src_places = next(
            (
                d
                for d in (_system_icon_dir(t, f"{s}/places") for t in (active_theme, "Papirus") for s in (size, base_size))
                if d is not None
            ),
            None,
        )
        if src_places is None:
            continue
        prefix = f"{active_theme}/{size}/places"

        if base_size == "16x16":
            if small is None:
                files: dict[str, str] = {}
                links: list[tuple[str, str]] = []
                for entry in sorted(src_places.glob("*.svg")):
                    parts = entry.stem.split("-")
                    if len(parts) == 2 and parts[0] == "folder" and parts[1] in palette_variants:
                        continue
                    if entry.is_symlink():
                        try:
                            target = "folder.svg" if entry.name == "folder-root.svg" else Path(os.readlink(entry)).name
                        except OSError:
                            continue
                        links.append((entry.name, target))
                    elif entry.is_file():
                        raw = entry.read_text(encoding="utf-8", errors="replace")
                        if "ColorScheme-Text" in raw:
                            files[entry.name] = _recolor_symbolic_svg(raw, fg_hex)
                small = (files, _link_closure(links, files))
            files, link_names = small
            for fname, svg in files.items():
                plan[f"{prefix}/{fname}"] = ("file", svg)
            if files:
                for name, target in link_names.items():
                    plan[f"{prefix}/{name}"] = ("link", target)
            continue

        desired: dict[str, str] = {}
        for stem in (f"folder-{color}", f"user-{color}"):
            for src_file in sorted(src_places.glob(f"{stem}*.svg")):
                if src_file.is_file() and (src_file.name == f"{stem}.svg" or src_file.name.startswith(f"{stem}-")):
                    desired[src_file.name.replace(f"-{color}", "", 1)] = str(src_file.resolve())
        if not desired:
            continue
        if "folder.svg" in desired and "folder-open.svg" not in desired:
            desired["folder-open.svg"] = desired["folder.svg"]
        desired.update(_link_aliases(_symlink_entries(src_places, set(desired)), desired))
        if net_wg_svg is not None:
            desired.pop("network-workgroup.svg", None)
            plan[f"{prefix}/network-workgroup.svg"] = ("file", net_wg_svg)
        for name, target in desired.items():
            plan[f"{prefix}/{name}"] = ("link", target)
    return plan


def _plan_symbolic_places(active_theme: str, fg_hex: str) -> Plan:
    """Non-Papirus themes: theme-colored symbolic place/folder icons in Adwaita and the active theme."""
    yaru_dir = _system_icon_dir("Yaru", "scalable/places")
    use_yaru = active_theme.startswith("Yaru") and yaru_dir is not None
    place_dirs = [
        d
        for d in (yaru_dir if use_yaru else None, _system_icon_dir("Papirus", "16x16/symbolic/places"), _system_icon_dir("Adwaita", "symbolic/places"))
        if d is not None
    ]
    if not place_dirs:
        return {}

    rendered: dict[str, str] = {}
    for name in _PLACE_ICON_NAMES:
        src = next((d / f"{name}-symbolic.svg" for d in place_dirs if (d / f"{name}-symbolic.svg").is_file()), None)
        if src is not None:
            svg = _read_recolored(src, fg_hex)
            rendered[f"{name}.svg"] = svg
            rendered[f"{name}-symbolic.svg"] = svg
    if "folder-drag-accept.svg" in rendered and not use_yaru:
        rendered["folder-open.svg"] = rendered["folder-drag-accept.svg"]
    elif "folder.svg" in rendered:
        rendered["folder-open.svg"] = rendered["folder.svg"]
        if use_yaru:
            rendered["folder-drag-accept.svg"] = rendered["folder.svg"]

    if use_yaru and "folder.svg" in rendered:
        mime_svg: str | None = rendered["folder.svg"]
    else:
        mime_src = _system_icon_file("Papirus", "16x16/symbolic/mimetypes/inode-directory-symbolic.svg") or _system_icon_file(
            "Adwaita", "symbolic/mimetypes/inode-directory-symbolic.svg"
        )
        mime_svg = _read_recolored(mime_src, fg_hex) if mime_src is not None else None

    plan: Plan = {}
    for theme in ["Adwaita"] if active_theme == "Adwaita" else ["Adwaita", active_theme]:
        if theme == "Adwaita":
            places_subs, mimes_subs = ["16x16/places", "scalable/places"], ["16x16/mimetypes", "scalable/mimetypes"]
        else:
            places_subs, mimes_subs, _, _ = _theme_icon_subdirs(theme)
        for sub in places_subs:
            for fname, svg in rendered.items():
                plan[f"{theme}/{sub}/{fname}"] = ("file", svg)
            if mime_svg is not None:
                plan[f"{theme}/{sub}/inode-directory.svg"] = ("file", mime_svg)
        if mime_svg is not None:
            for sub in mimes_subs:
                plan[f"{theme}/{sub}/inode-directory.svg"] = ("file", mime_svg)
    return plan


def plan_icon_overlay(state: dict) -> Plan:
    active_theme = active_icon_theme(state)
    palette = state["tokens"]["palette"]
    fg_hex = _opaque_hex(palette["foreground"])
    if active_theme.startswith("Papirus"):
        plan = _plan_papirus_places(active_theme, fg_hex, nearest_papirus_folder_color(_opaque_hex(palette["accent"])))
    else:
        plan = _plan_symbolic_places(active_theme, fg_hex)
    plan.update(_plan_drive_icons(active_theme, fg_hex))
    return plan


# ---------------------------------------------------------------------------
# Reconciliation: write the plan, remove only what we created before
# ---------------------------------------------------------------------------


def _is_user_theme(icons_root: Path, theme: str) -> bool:
    """A theme dir with its own index.theme is a real, user-installed theme: never write into it."""
    return (icons_root / theme / "index.theme").is_file()


def _read_stamp(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _remove_entries(icons_root: Path, rels: set[str]) -> bool:
    changed = False
    for rel in sorted(rels):
        if _is_user_theme(icons_root, rel.split("/", 1)[0]):
            continue
        path = icons_root / rel
        if path.is_symlink() or path.is_file():
            path.unlink()
            changed = True
        prune_empty_dirs(path.parent, icons_root)
    return changed


def _legacy_cleanup(icons_root: Path) -> bool:
    """One-time removal of overlays written before the manifest existed (stamp v4 and older).

    Restricted to overlay dirs (no index.theme), so a real user-installed theme is never touched.
    """
    names = (
        ALL_DRIVE_SVGS
        | {f"{n}.svg" for n in _PLACE_ICON_NAMES}
        | {f"{n}-symbolic.svg" for n in _PLACE_ICON_NAMES}
        | {"folder-open.svg", "inode-directory.svg"}
    )
    changed = False
    if not icons_root.is_dir():
        return False
    for theme_dir in icons_root.iterdir():
        if not theme_dir.is_dir() or theme_dir.name == "hicolor" or _is_user_theme(icons_root, theme_dir.name):
            continue
        papirus = theme_dir.name.startswith("Papirus")
        for kind in _ICON_KINDS:
            for sub in theme_dir.glob(f"*/{kind}"):
                for entry in list(sub.iterdir()):
                    if (entry.is_symlink() or entry.is_file()) and (entry.name in names or (papirus and kind == "places")):
                        entry.unlink()
                        changed = True
                prune_empty_dirs(sub, icons_root)
    return changed


def _stamp_key(state: dict) -> dict:
    active_theme = active_icon_theme(state)
    palette = state["tokens"]["palette"]
    accent = _opaque_hex(palette["accent"])
    return {
        "iconTheme": active_theme,
        "fg": _opaque_hex(palette["foreground"]),
        "accent": accent,
        "papirusColor": nearest_papirus_folder_color(accent) if active_theme.startswith("Papirus") else "",
    }


def sync_symbolic_folder_icons(state: dict, data_home: Path, uninstall: bool = False) -> bool:
    """Keep the user icon overlay (`data_home/icons`) in sync with the theme; returns whether anything changed.

    Every file written is recorded in a manifest, so later runs and `--uninstall`
    only ever remove files this tool created.
    """
    icons_root = data_home / "icons"
    stamp_path = icons_root / ICON_STAMP_NAME
    stamp = _read_stamp(stamp_path)
    current = stamp is not None and stamp.get("v") == ICON_STAMP_VERSION
    legacy = stamp_path.exists() and not current
    old_files = set(stamp.get("files", [])) if current else set()

    if uninstall:
        changed = _remove_entries(icons_root, old_files)
        if legacy:
            changed = _legacy_cleanup(icons_root) or changed
        if stamp_path.is_file() or stamp_path.is_symlink():
            stamp_path.unlink()
            changed = True
        return changed

    key = _stamp_key(state)
    # `exists` (not `lexists`) so a link left dangling by an icon package update forces a resync.
    if current and stamp.get("key") == key and all(os.path.exists(icons_root / rel) for rel in old_files):
        return False

    plan = {rel: entry for rel, entry in plan_icon_overlay(state).items() if not _is_user_theme(icons_root, rel.split("/", 1)[0])}
    changed = _legacy_cleanup(icons_root) if legacy else False
    changed = _remove_entries(icons_root, old_files - set(plan)) or changed
    for rel, (kind, value) in plan.items():
        path = icons_root / rel
        if kind == "link":
            changed = ensure_symlink(path, value) or changed
        else:
            changed = write_if_changed(path, value, follow_symlinks=False) or changed
    icons_root.mkdir(parents=True, exist_ok=True)
    write_if_changed(stamp_path, json.dumps({"v": ICON_STAMP_VERSION, "key": key, "files": sorted(plan)}, sort_keys=True) + "\n")
    return changed
