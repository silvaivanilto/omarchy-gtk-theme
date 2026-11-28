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


def _event_relevant(kind: str, filename: str | None) -> bool:
    if not filename:
        return True
    if kind == "pinned":
        return filename in _RELEVANT_THEME_FILES
    if kind == "current":
        return filename in _RELEVANT_CURRENT_ENTRIES
    if kind == "theme":
        return filename in _RELEVANT_THEME_FILES
    if kind == "config_omarchy":
        return filename in _RELEVANT_CONFIG_OMARCHY
    if kind == "fontconfig":
        return filename.endswith(".conf") or filename == "conf.d"
    if kind == "hypr":
        return filename.endswith((".conf", ".lua"))
    return True


def watch_loop(gtk4_dir: Path, gtk3_dir: Path, quiet: bool) -> int:
    try:
        from gi.repository import Gio, GLib
    except Exception:
        print("omarchy-gtk-apply: --watch requires PyGObject (gi).", file=sys.stderr)
        return 1

    loop = GLib.MainLoop()
    monitors: list[object] = []
    theme_monitor: list[object] = [None]
    coalesce_id: list[int] = [0]
    pending_rearm: list[bool] = [False]
    stopping: list[bool] = [False]
    sock_state: dict[str, object] = {"cancel": None, "conn": None, "stream": None, "retry_id": 0}

    state_home = _xdg_dir("XDG_STATE_HOME", ".local/state")
    config_home = _xdg_dir("XDG_CONFIG_HOME", ".config")
    pinned = _env_opt("THEME_DIR")
    watch_specs: list[tuple[Path, str]] = (
        [(Path(pinned), "pinned")]
        if pinned
        else [
            (state_home / "omarchy/current", "current"),
            (config_home / "omarchy", "config_omarchy"),
            (config_home / "fontconfig", "fontconfig"),
            (config_home / "fontconfig/conf.d", "fontconfig"),
            (config_home / "hypr", "hypr"),
            (state_home / "omarchy/toggles/hypr", "hypr"),
        ]
    )

    def _on_dir_event(kind: str, rearm: bool, _mon: object, gfile: object, other: object, _ev: object) -> None:
        names = [f.get_basename() for f in (gfile, other) if f is not None]
        if names and not any(_event_relevant(kind, n) for n in names):
            return
        schedule_reload(rearm)

    def arm_theme_dir() -> None:
        if theme_monitor[0] is not None:
            theme_monitor[0].cancel()
            theme_monitor[0] = None
        if pinned:
            return
        tdir = state_home / "omarchy/current/theme"
        if tdir.is_dir():
            try:
                mon = Gio.File.new_for_path(str(tdir)).monitor_directory(Gio.FileMonitorFlags.NONE, None)
                mon.connect("changed", lambda m, f, o, e: _on_dir_event("theme", False, m, f, o, e))
                theme_monitor[0] = mon
            except Exception:
                pass

    def schedule_reload(rearm_theme: bool = False) -> None:
        pending_rearm[0] = pending_rearm[0] or rearm_theme
        if coalesce_id[0]:
            GLib.source_remove(coalesce_id[0])

        def on_fire() -> bool:
            coalesce_id[0] = 0
            should_rearm = pending_rearm[0] or (not pinned and theme_monitor[0] is None)
            pending_rearm[0] = False
            if should_rearm:
                arm_theme_dir()
            # Avoid overwriting desktop CSS with fallback defaults mid-switch while `current/theme` is being swapped.
            if not pinned and not (state_home / "omarchy/current/theme/colors.toml").is_file():
                return GLib.SOURCE_REMOVE
            try:
                apply_state(resolve_state(), gtk4_dir, gtk3_dir, "live", quiet)
            except Exception as exc:
                if not quiet:
                    print(f"omarchy-gtk-apply: reload failed: {exc}", file=sys.stderr)
            return GLib.SOURCE_REMOVE

        coalesce_id[0] = GLib.timeout_add(150, on_fire)

    for d, kind in watch_specs:
        if not d.is_dir():
            continue
        is_current = kind == "current"
        try:
            mon = Gio.File.new_for_path(str(d)).monitor_directory(Gio.FileMonitorFlags.NONE, None)
            mon.connect("changed", lambda m, f, o, e, k=kind, flag=is_current: _on_dir_event(k, flag, m, f, o, e))
            monitors.append(mon)
        except Exception:
            pass
    arm_theme_dir()

    def close_hypr_socket() -> None:
        if sock_state["cancel"] is not None:
            sock_state["cancel"].cancel()
            sock_state["cancel"] = None
        if sock_state["conn"] is not None:
            try:
                sock_state["conn"].close(None)
            except Exception:
                pass
            sock_state["conn"] = None
        sock_state["stream"] = None

    def schedule_hypr_reconnect() -> None:
        if stopping[0] or pinned or sock_state["retry_id"]:
            return

        def on_retry() -> bool:
            sock_state["retry_id"] = 0
            connect_hypr_socket()
            return GLib.SOURCE_REMOVE

        sock_state["retry_id"] = GLib.timeout_add_seconds(2, on_retry)

    def connect_hypr_socket() -> None:
        if stopping[0] or pinned:
            return
        close_hypr_socket()
        sock2 = _hypr_socket_path(".socket2.sock")
        if not sock2:
            schedule_hypr_reconnect()
            return
        try:
            cancel = Gio.Cancellable()
            sock_state["cancel"] = cancel
            client = Gio.SocketClient()
            conn = client.connect(Gio.UnixSocketAddress.new(sock2), cancel)
            stream = Gio.DataInputStream.new(conn.get_input_stream())
            sock_state["conn"] = conn
            sock_state["stream"] = stream

            def read_next() -> None:
                def on_line(src, res) -> None:
                    try:
                        line_bytes, _ = src.read_line_finish_utf8(res)
                    except Exception:
                        if not stopping[0] and not cancel.is_cancelled():
                            close_hypr_socket()
                            schedule_hypr_reconnect()
                        return
                    if line_bytes is None:
                        if not stopping[0] and not cancel.is_cancelled():
                            close_hypr_socket()
                            schedule_hypr_reconnect()
                        return
                    if line_bytes.startswith("configreloaded>>"):
                        schedule_reload(False)
                    read_next()

                stream.read_line_async(GLib.PRIORITY_DEFAULT, cancel, on_line)

            read_next()
        except Exception:
            close_hypr_socket()
            schedule_hypr_reconnect()

    if not pinned:
        connect_hypr_socket()

    # Apply after monitors are armed so no change falls in between startup and watching.
    apply_state(resolve_state(), gtk4_dir, gtk3_dir, "live", quiet, always_log=True)

    sigterm_id: list[int] = [0]

    def _on_sigterm() -> bool:
        sigterm_id[0] = 0
        loop.quit()
        return GLib.SOURCE_REMOVE

    sigterm_id[0] = GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, _on_sigterm)
    try:
        loop.run()
    except KeyboardInterrupt:
        pass
    finally:
        stopping[0] = True
        if sigterm_id[0]:
            GLib.source_remove(sigterm_id[0])
        if coalesce_id[0]:
            GLib.source_remove(coalesce_id[0])
        if sock_state["retry_id"]:
            GLib.source_remove(sock_state["retry_id"])
            sock_state["retry_id"] = 0
        close_hypr_socket()
        if theme_monitor[0] is not None:
            theme_monitor[0].cancel()
        for mon in monitors:
            mon.cancel()
    return 0
