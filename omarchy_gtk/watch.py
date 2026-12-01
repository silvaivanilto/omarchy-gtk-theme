"""Event-driven GLib watcher for Omarchy theme, font and Hyprland config changes."""

from __future__ import annotations

import signal
import sys
from pathlib import Path

from omarchy_gtk.desktop import apply_state
from omarchy_gtk.tokens import _env_opt, _hypr_socket_path, _xdg_dir, resolve_state

_RELEVANT_CONFIG_OMARCHY = {"shell.toml", "icons.theme"}
_RELEVANT_THEME_FILES = {"colors.toml", "shell.toml", "icons.theme"}
_RELEVANT_CURRENT_ENTRIES = {"theme", "theme.name"}
_COALESCE_MS = 150
# Hyprland reloads its config itself and then emits `configreloaded`; a config file event waits
# long enough to merge with that event (and to read the reloaded options, not the stale ones).
_HYPR_FILE_COALESCE_MS = 600
_HYPR_RETRY_S = 2


def _event_relevant(kind: str, filename: str | None) -> bool:
    if not filename:
        return True
    if kind in ("pinned", "theme"):
        return filename in _RELEVANT_THEME_FILES
    if kind == "current":
        return filename in _RELEVANT_CURRENT_ENTRIES
    if kind == "config_omarchy":
        return filename in _RELEVANT_CONFIG_OMARCHY
    if kind == "fontconfig":
        return filename.endswith(".conf") or filename == "conf.d"
    if kind == "libreoffice":
        return filename == ".lock"  # LibreOffice exited: its profile can take the Start Center colors now
    if kind == "hypr":
        return filename.endswith((".conf", ".lua"))
    return True


class _Watcher:
    """Re-applies the theme on file changes and Hyprland `configreloaded` events, coalesced."""

    def __init__(self, Gio, GLib, gtk4_dir: Path, gtk3_dir: Path, quiet: bool) -> None:
        self.Gio, self.GLib = Gio, GLib
        self.gtk4_dir, self.gtk3_dir, self.quiet = gtk4_dir, gtk3_dir, quiet
        self.loop = GLib.MainLoop()
        self.state_home = _xdg_dir("XDG_STATE_HOME", ".local/state")
        self.config_home = _xdg_dir("XDG_CONFIG_HOME", ".config")
        self.pinned = _env_opt("THEME_DIR")
        self.monitors: list = []
        self.theme_monitor = None
        self.coalesce_id = 0
        self.pending_rearm = False
        self.stopping = False
        self.hypr_cancel = None
        self.hypr_conn = None
        self.hypr_retry_id = 0
        self.sigterm_id = 0

    # -- file monitors -------------------------------------------------------

    def _watch_specs(self) -> list[tuple[Path, str]]:
        if self.pinned:
            return [(Path(self.pinned), "pinned")]
        return [
            (self.state_home / "omarchy/current", "current"),
            (self.config_home / "omarchy", "config_omarchy"),
            (self.config_home / "fontconfig", "fontconfig"),
            (self.config_home / "fontconfig/conf.d", "fontconfig"),
            (self.config_home / "hypr", "hypr"),
            (self.state_home / "omarchy/toggles/hypr", "hypr"),
            (self.config_home / "libreoffice/4/user", "libreoffice"),
        ]

    def _monitor(self, directory: Path, kind: str, rearm: bool):
        """Watch `directory`; `rearm` re-targets the theme monitor (the `current/theme` link was swapped)."""
        mon = self.Gio.File.new_for_path(str(directory)).monitor_directory(self.Gio.FileMonitorFlags.NONE, None)

        def on_changed(_mon, gfile, other, _event) -> None:
            names = [f.get_basename() for f in (gfile, other) if f is not None]
            if not names or any(_event_relevant(kind, n) for n in names):
                self.schedule_reload(rearm, _HYPR_FILE_COALESCE_MS if kind == "hypr" else _COALESCE_MS)

        mon.connect("changed", on_changed)
        return mon

    def arm_theme_dir(self) -> None:
        if self.theme_monitor is not None:
            self.theme_monitor.cancel()
            self.theme_monitor = None
        theme_dir = self.state_home / "omarchy/current/theme"
        if self.pinned or not theme_dir.is_dir():
            return
        try:
            self.theme_monitor = self._monitor(theme_dir, "theme", rearm=False)
        except Exception:
            pass

    # -- reload --------------------------------------------------------------

    def schedule_reload(self, rearm_theme: bool = False, delay_ms: int = _COALESCE_MS) -> None:
        self.pending_rearm = self.pending_rearm or rearm_theme
        if self.coalesce_id:
            self.GLib.source_remove(self.coalesce_id)
        self.coalesce_id = self.GLib.timeout_add(delay_ms, self._on_reload)

    def _on_reload(self) -> bool:
        self.coalesce_id = 0
        if self.pending_rearm or (not self.pinned and self.theme_monitor is None):
            self.arm_theme_dir()
        self.pending_rearm = False
        # Do not overwrite the desktop CSS with fallback defaults while `current/theme` is being swapped.
        if not self.pinned and not (self.state_home / "omarchy/current/theme/colors.toml").is_file():
            return self.GLib.SOURCE_REMOVE
        self._apply(always_log=False)
        return self.GLib.SOURCE_REMOVE

    def _apply(self, always_log: bool) -> None:
        """Apply the resolved theme; a failure is logged and never stops the watcher (no restart loop)."""
        try:
            apply_state(resolve_state(), self.gtk4_dir, self.gtk3_dir, "live", self.quiet, always_log=always_log)
        except Exception as exc:
            print(f"omarchy-gtk-apply: apply failed: {exc!r}", file=sys.stderr, flush=True)

    # -- Hyprland event socket -----------------------------------------------

    def close_hypr_socket(self) -> None:
        if self.hypr_cancel is not None:
            self.hypr_cancel.cancel()
            self.hypr_cancel = None
        if self.hypr_conn is not None:
            try:
                self.hypr_conn.close(None)
            except Exception:
                pass
            self.hypr_conn = None

    def _schedule_hypr_reconnect(self) -> None:
        if self.stopping or self.pinned or self.hypr_retry_id:
            return

        def on_retry() -> bool:
            self.hypr_retry_id = 0
            self.connect_hypr_socket()
            return self.GLib.SOURCE_REMOVE

        self.hypr_retry_id = self.GLib.timeout_add_seconds(_HYPR_RETRY_S, on_retry)

    def _drop_hypr_socket(self, cancel) -> None:
        if not self.stopping and not cancel.is_cancelled():
            self.close_hypr_socket()
            self._schedule_hypr_reconnect()

    def connect_hypr_socket(self) -> None:
        if self.stopping or self.pinned:
            return
        self.close_hypr_socket()
        sock2 = _hypr_socket_path(".socket2.sock")
        if not sock2:
            self._schedule_hypr_reconnect()
            return
        Gio, GLib = self.Gio, self.GLib
        cancel = Gio.Cancellable()
        try:
            self.hypr_cancel = cancel
            self.hypr_conn = Gio.SocketClient().connect(Gio.UnixSocketAddress.new(sock2), cancel)
            stream = Gio.DataInputStream.new(self.hypr_conn.get_input_stream())
        except Exception:
            self.close_hypr_socket()
            self._schedule_hypr_reconnect()
            return

        def on_line(src, res) -> None:
            try:
                line, _ = src.read_line_finish_utf8(res)
            except Exception:
                line = None
            if line is None:
                self._drop_hypr_socket(cancel)
                return
            if line.startswith("configreloaded>>"):
                self.schedule_reload(False)
            stream.read_line_async(GLib.PRIORITY_DEFAULT, cancel, on_line)

        stream.read_line_async(GLib.PRIORITY_DEFAULT, cancel, on_line)

    # -- lifecycle -----------------------------------------------------------

    def run(self) -> int:
        GLib = self.GLib
        for directory, kind in self._watch_specs():
            if not directory.is_dir():
                continue
            try:
                self.monitors.append(self._monitor(directory, kind, rearm=kind == "current"))
            except Exception:
                pass
        self.arm_theme_dir()
        self.connect_hypr_socket()

        # Apply after the monitors are armed so no change falls between startup and watching.
        self._apply(always_log=True)

        def on_sigterm() -> bool:
            self.sigterm_id = 0
            self.loop.quit()
            return GLib.SOURCE_REMOVE

        self.sigterm_id = GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, on_sigterm)
        try:
            self.loop.run()
        except KeyboardInterrupt:
            pass
        finally:
            self.stopping = True
            for source_id in (self.sigterm_id, self.coalesce_id, self.hypr_retry_id):
                if source_id:
                    GLib.source_remove(source_id)
            self.close_hypr_socket()
            for mon in [self.theme_monitor, *self.monitors]:
                if mon is not None:
                    mon.cancel()
        return 0


def watch_loop(gtk4_dir: Path, gtk3_dir: Path, quiet: bool) -> int:
    try:
        from gi.repository import Gio, GLib
    except Exception:
        print("omarchy-gtk-apply: --watch requires PyGObject (gi).", file=sys.stderr)
        return 1
    return _Watcher(Gio, GLib, gtk4_dir, gtk3_dir, quiet).run()
