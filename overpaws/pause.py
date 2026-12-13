"""When the pets should hide.

  - `overpaws pause` (a flag file in $XDG_RUNTIME_DIR/overpaws/) or any file listed in
    "pause_files" in the settings exists (hook your own gaming / focus mode in here)
  - Feral GameMode is active (games started with `gamemoderun`, Steam/Lutris/Heroic option)
  - a game-like window is fullscreen (reported by the backend: Hyprland or X11)

Flag files are watched with inotify, and GameMode through D-Bus signals: nothing is busy-polled.
Set OVERPAWS_IGNORE_PAUSE=1 to ignore all of this (testing).
"""
import os

from gi.repository import Gio, GLib

from . import config

GM_NAME = "com.feralinteractive.GameMode"
GM_PATH = "/com/feralinteractive/GameMode"


class Pause:
    def __init__(self, on_change):
        self.on_change = on_change
        self.ignore = os.environ.get("OVERPAWS_IGNORE_PAUSE") == "1"
        self.files = []
        self.monitors = []
        self.flags = False
        self.gamemode = False
        self.fullscreen = False
        self.use_gamemode = True
        self.use_fullscreen = True
        self.proxy = None
        self._last = None
        GLib.timeout_add_seconds(3, self._poll)      # safety net for files in folders that did not exist yet

    @property
    def paused(self):
        if self.ignore:
            return False
        return self.flags or (self.use_gamemode and self.gamemode) or (self.use_fullscreen and self.fullscreen)

    def reason(self):
        if self.flags:
            return "paused"
        if self.use_gamemode and self.gamemode:
            return "GameMode is on"
        if self.use_fullscreen and self.fullscreen:
            return "a game is fullscreen"
        return ""

    def _changed(self):
        now = self.paused
        if now != self._last:
            self._last = now
            self.on_change(now)

    # ------------------------------------------------------------------ settings
    def configure(self, conf):
        self.use_gamemode = conf.get("hide_during_gamemode", True)
        self.use_fullscreen = conf.get("hide_on_fullscreen_games", True)
        files = [config.PAUSE_FLAG] + [os.path.expanduser(p) for p in conf.get("pause_files", [])]
        if files != self.files:
            self.files = files
            self.monitors = []
            for f in files:
                try:
                    m = Gio.File.new_for_path(f).monitor_file(Gio.FileMonitorFlags.NONE, None)
                    m.connect("changed", lambda *_: self._check_files())
                    self.monitors.append(m)
                except GLib.Error:
                    pass
        if self.use_gamemode and self.proxy is None:
            self._watch_gamemode()
        self._check_files()

    # ------------------------------------------------------------------ sources
    def _check_files(self):
        self.flags = any(os.path.exists(f) for f in self.files)
        self._changed()

    def _poll(self):
        self._check_files()
        return True

    def set_fullscreen(self, on):
        self.fullscreen = bool(on)
        self._changed()

    def _watch_gamemode(self):
        try:
            self.proxy = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_AUTO_START, None,
                GM_NAME, GM_PATH, GM_NAME, None)
        except GLib.Error:
            self.proxy = False
            return
        self.proxy.connect("g-properties-changed", lambda *_: self._read_gamemode())
        self.proxy.connect("notify::g-name-owner", lambda *_: self._read_gamemode())
        self._read_gamemode()

    def _read_gamemode(self):
        v = self.proxy.get_cached_property("ClientCount") if self.proxy else None
        self.gamemode = bool(self.proxy.get_name_owner()) and bool(v and v.unpack() > 0)
        self._changed()
