"""Wayland backend: every pet is a tiny layer-shell surface on the OVERLAY layer, moved with its margins.

Surfaces use exclusive zone 0, so the compositor keeps them inside the usable area (panels and docks
are excluded) and margins count from that area's corner.
"""
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
from gi.repository import Gtk4LayerShell as LS  # noqa: E402

from .hyprland import Hyprland  # noqa: E402


def monitor_scale(m):
    try:
        return float(m.get_scale())            # fractional scale, GTK >= 4.14
    except AttributeError:
        return float(m.get_scale_factor())


def position_step(dscale):
    """smallest logical step that is a whole number of device pixels (1.25 -> 4, 1.5 -> 2, 1 -> 1)."""
    for n in range(1, 9):
        if abs(n * dscale - round(n * dscale)) < 1e-6:
            return n
    return 1


class LayerShell:
    name = "layershell"

    def __init__(self, conf):
        self.conf = conf
        self.hypr = Hyprland.connect()
        self.monitor = None
        self.SW, self.SH, self.dscale, self.step = 1280, 720, 1.0, 1
        self.origin = (0.0, 0.0)               # usable area's top-left in global (compositor) coordinates

    @staticmethod
    def supported():
        try:
            return bool(LS.is_supported())
        except AttributeError:                 # very old gtk4-layer-shell
            return True

    @property
    def cursor_source(self):
        return "Hyprland" if self.hypr else None

    # ------------------------------------------------------------------ setup
    def setup(self):
        disp = Gdk.Display.get_default()
        ml = disp.get_monitors()
        mons = [ml.get_item(i) for i in range(ml.get_n_items())]
        hmons = self.hypr.monitors() if self.hypr else []
        want = self.conf.get("monitor") or next((m.get("name") for m in hmons if m.get("focused")), "")
        self.monitor = next((m for m in mons if m.get_connector() == want), mons[0] if mons else None)
        if self.monitor is None:
            raise RuntimeError("no monitor found")
        geo = self.monitor.get_geometry()
        self.dscale = monitor_scale(self.monitor)
        self.step = position_step(self.dscale)
        self.SW, self.SH = geo.width, geo.height
        self.origin = (float(geo.x), float(geo.y))
        hm = next((m for m in hmons if m.get("name") == self.monitor.get_connector()), None)
        if hm:
            res = hm.get("reserved") or [0, 0, 0, 0]
            self.origin = (hm.get("x", 0) + res[0], hm.get("y", 0) + res[1])
        size = self.probe_usable_area()
        if size:
            self.SW, self.SH = size

    def probe_usable_area(self):
        """size of the screen minus panels: a surface anchored to all edges with exclusive zone 0
        gets exactly that size from the compositor."""
        win = Gtk.Window(title="overpaws probe", decorated=False)
        win.add_css_class("overpaws")
        LS.init_for_window(win)
        LS.set_namespace(win, "overpaws")
        LS.set_layer(win, LS.Layer.BACKGROUND)
        LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
        for e in (LS.Edge.TOP, LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT):
            LS.set_anchor(win, e, True)
        LS.set_exclusive_zone(win, 0)
        LS.set_monitor(win, self.monitor)
        win.present()
        ctx = GLib.MainContext.default()
        end = time.monotonic() + 1.5
        size = None
        while time.monotonic() < end:
            while ctx.pending():
                ctx.iteration(False)
            w, h = win.get_width(), win.get_height()
            if w > 50 and h > 50:
                size = (w, h)
                break
            time.sleep(0.01)
        win.destroy()
        return size

    # ------------------------------------------------------------------ windows
    def make_window(self, w, h):
        win = Gtk.Window(title="Desktop pet", decorated=False)
        win.add_css_class("overpaws")
        win.set_default_size(w, h)
        LS.init_for_window(win)
        LS.set_namespace(win, "overpaws")
        LS.set_layer(win, LS.Layer.OVERLAY)
        LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
        LS.set_anchor(win, LS.Edge.TOP, True)
        LS.set_anchor(win, LS.Edge.LEFT, True)
        LS.set_exclusive_zone(win, 0)
        LS.set_monitor(win, self.monitor)
        return win

    def place(self, win, x, y):
        LS.set_margin(win, LS.Edge.LEFT, int(x))
        LS.set_margin(win, LS.Edge.TOP, int(y))

    def show(self, win):
        win.present()

    def tick(self):
        pass

    # ------------------------------------------------------------------ cursor & fullscreen
    def cursor(self):
        if not self.hypr:
            return None
        c = self.hypr.cursor()
        if c is None:
            return None
        return c[0] - self.origin[0], c[1] - self.origin[1]

    def watch_fullscreen(self, callback):
        """callback(bool): a game-like window is fullscreen. Only Hyprland reports this."""
        if not self.hypr:
            return
        check = lambda: callback(self.hypr.fullscreen_game())   # noqa: E731
        self.hypr.watch(GLib, check)
        check()
