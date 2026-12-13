"""Hyprland IPC: cursor position (about 0.03 ms per request), monitors, and fullscreen events."""
import json
import os
import socket

GAME_HINTS = ("steam_app_", "gamescope", ".exe", "wine", "lutris-game", "heroic-game", "umu", "proton",
              "minecraft", "retroarch")


class Hyprland:
    def __init__(self, sig):
        base = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "hypr", sig)
        if not os.path.exists(os.path.join(base, ".socket.sock")):
            base = os.path.join("/tmp/hypr", sig)          # older Hyprland versions
        self.sock = os.path.join(base, ".socket.sock")
        self.events = os.path.join(base, ".socket2.sock")

    @classmethod
    def connect(cls):
        sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
        if not sig:
            return None
        h = cls(sig)
        return h if os.path.exists(h.sock) else None

    def request(self, cmd):
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(0.3)
            s.connect(self.sock)
            s.sendall(cmd.encode())
            out = b""
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                out += chunk
            s.close()
            return json.loads(out or b"null")
        except (OSError, ValueError):
            return None

    def cursor(self):
        c = self.request("j/cursorpos")
        if isinstance(c, dict) and "x" in c:
            return float(c["x"]), float(c["y"])
        return None

    def monitors(self):
        m = self.request("j/monitors")
        return m if isinstance(m, list) else []

    def fullscreen_game(self):
        w = self.request("j/activewindow")
        if not isinstance(w, dict):
            return False
        cls = ((w.get("class") or "") + " " + (w.get("initialClass") or "")).lower()
        return bool(w.get("fullscreen")) and any(g in cls for g in GAME_HINTS)

    def watch(self, GLib, callback):
        """call callback() (debounced) whenever focus or fullscreen changes."""
        try:
            ev = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            ev.connect(self.events)
            ev.setblocking(False)
        except OSError:
            return
        buf = [b""]
        pending = [0]
        self._ev = ev

        def fire():
            pending[0] = 0
            callback()
            return False

        def on_event(fd, cond):
            try:
                data = ev.recv(65536)
            except BlockingIOError:
                return True
            except OSError:
                return False
            if not data:
                return False
            buf[0] += data
            *lines, buf[0] = buf[0].split(b"\n")
            if any(ln.startswith((b"fullscreen>>", b"activewindowv2>>", b"closewindow>>")) for ln in lines):
                if not pending[0]:
                    pending[0] = GLib.timeout_add(150, fire)
            return True
        GLib.io_add_watch(ev.fileno(), GLib.PRIORITY_LOW, GLib.IO_IN | GLib.IO_HUP, on_event)
