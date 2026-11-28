"""Small filesystem helpers shared by every module: atomic writes, symlinks, empty-dir pruning."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def _symlink_target(path: Path) -> Path | None:
    """Return the final target of a symlink, or None for a loop or unreadable link."""
    try:
        return path.resolve(strict=False)
    except (OSError, RuntimeError):
        return None


def write_if_changed(path: Path, content: str, follow_symlinks: bool = True) -> bool:
    """Atomically write `content` to `path` only if it differs from the current file.

    With `follow_symlinks` (the default, for user config such as `gtk.css` or
    `settings.ini` that a dotfile manager may symlink), the link is kept and its
    target is written. Without it (generated icon files), a symlink is replaced
    by a regular file.
    """
    if path.is_symlink():
        target = _symlink_target(path) if follow_symlinks else None
        if target is None:
            path.unlink()
        else:
            path = target
    mode = 0o644
    if path.is_file():
        try:
            if path.read_text(encoding="utf-8", errors="replace") == content:
                return False
            mode = path.stat().st_mode & 0o777
        except OSError:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as fh:
            fh.write(content)
            tmp_path = fh.name
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    return True


def remove_config_file(path: Path) -> bool:
    """Remove a config file we emptied; a symlink keeps its link and gets an empty target instead."""
    if path.is_symlink():
        return write_if_changed(path, "")
    if path.is_file():
        path.unlink()
        return True
    return False


def ensure_symlink(path: Path, target: str) -> bool:
    """Point `path` at `target`, replacing whatever is there; returns whether anything changed."""
    if path.is_symlink():
        try:
            if os.readlink(path) == target:
                return False
        except OSError:
            pass
        path.unlink()
    elif path.exists():
        path.unlink()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(target)
    return True


def prune_empty_dirs(start: Path, stop_at: Path) -> None:
    """Remove `start` and its parents while they are empty, never removing `stop_at`."""
    d = start
    while d != stop_at and d != d.parent and stop_at in d.parents:
        try:
            d.rmdir()
        except OSError:
            break
        d = d.parent
