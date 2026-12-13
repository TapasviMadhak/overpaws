"""X11 backend (also used through XWayland on GNOME Wayland).

Every pet is a small override-redirect window: the window manager leaves it alone (no border,
no taskbar entry, never takes focus) and it is moved with XMoveWindow. Clicks pass through
everywhere except on the pet itself (XShape input region, set by GTK).

Talks to libX11 directly through ctypes, so no extra Python packages are needed.
Transparency needs a compositor, which every modern desktop runs (picom for bare window managers).
"""
import ctypes
import ctypes.util
import os
import warnings
from ctypes import POINTER, byref, c_char_p, c_int, c_long, c_uint, c_ulong, c_void_p

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkX11", "4.0")
from gi.repository import Gdk, GdkX11, GLib, Gtk  # noqa: E402,F401

from .hyprland import GAME_HINTS  # noqa: E402

CW_OVERRIDE_REDIRECT = 1 << 9
XA_ATOM = 4
INPUT_HINT = 1


class XWMHints(ctypes.Structure):
    _fields_ = [("flags", c_long), ("input", c_int), ("initial_state", c_int), ("icon_pixmap", c_ulong),
                ("icon_window", c_ulong), ("icon_x", c_int), ("icon_y", c_int), ("icon_mask", c_ulong),
                ("window_group", c_ulong)]


class XSetWindowAttributes(ctypes.Structure):
    _fields_ = [("background_pixmap", c_ulong), ("background_pixel", c_ulong), ("border_pixmap", c_ulong),
                ("border_pixel", c_ulong), ("bit_gravity", c_int), ("win_gravity", c_int),
                ("backing_store", c_int), ("backing_planes", c_ulong), ("backing_pixel", c_ulong),
                ("save_under", c_int), ("event_mask", c_long), ("do_not_propagate_mask", c_long),
                ("override_redirect", c_int), ("colormap", c_ulong), ("cursor", c_ulong)]


ERROR_HANDLER = ctypes.CFUNCTYPE(c_int, c_void_p, c_void_p)


class Xlib:
    """the handful of Xlib calls we need, on our own display connection."""

    def __init__(self):
        X = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        X.XOpenDisplay.restype = c_void_p
        X.XOpenDisplay.argtypes = [c_char_p]
        X.XDefaultRootWindow.restype = c_ulong
        X.XDefaultRootWindow.argtypes = [c_void_p]
        X.XDefaultScreen.argtypes = [c_void_p]
        X.XQueryPointer.argtypes = [c_void_p, c_ulong, POINTER(c_ulong), POINTER(c_ulong), POINTER(c_int),
                                    POINTER(c_int), POINTER(c_int), POINTER(c_int), POINTER(c_uint)]
        X.XMoveWindow.argtypes = [c_void_p, c_ulong, c_int, c_int]
        X.XRaiseWindow.argtypes = [c_void_p, c_ulong]
        X.XChangeWindowAttributes.argtypes = [c_void_p, c_ulong, c_ulong, POINTER(XSetWindowAttributes)]
        X.XFlush.argtypes = [c_void_p]
        X.XSync.argtypes = [c_void_p, c_int]
        X.XInternAtom.restype = c_ulong
        X.XInternAtom.argtypes = [c_void_p, c_char_p, c_int]
        X.XGetWindowProperty.argtypes = [c_void_p, c_ulong, c_ulong, c_long, c_long, c_int, c_ulong,
                                         POINTER(c_ulong), POINTER(c_int), POINTER(c_ulong), POINTER(c_ulong),
                                         POINTER(c_void_p)]
        X.XFree.argtypes = [c_void_p]
        X.XChangeProperty.argtypes = [c_void_p, c_ulong, c_ulong, c_ulong, c_int, c_int, c_void_p, c_int]
        X.XSetWMHints.argtypes = [c_void_p, c_ulong, POINTER(XWMHints)]
        X.XGetSelectionOwner.restype = c_ulong
        X.XGetSelectionOwner.argtypes = [c_void_p, c_ulong]
        X.XSetErrorHandler.argtypes = [ERROR_HANDLER]
        X.XSetErrorHandler.restype = c_void_p
        self.X = X
        # a window can vanish between two calls: ignore X errors instead of exiting (Xlib's default)
        self._handler = ERROR_HANDLER(lambda d, e: 0)
        X.XSetErrorHandler(self._handler)
        self.dpy = X.XOpenDisplay(None)
        if not self.dpy:
            raise RuntimeError("cannot open the X display (is DISPLAY set?)")
        self.root = X.XDefaultRootWindow(self.dpy)
        self._atoms = {}

    def atom(self, name):
        a = self._atoms.get(name)
        if a is None:
            a = self._atoms[name] = self.X.XInternAtom(self.dpy, name.encode(), 0)
        return a

    def pointer(self):
        r, c = c_ulong(), c_ulong()
        rx, ry, wx, wy, m = c_int(), c_int(), c_int(), c_int(), c_uint()
        if self.X.XQueryPointer(self.dpy, self.root, byref(r), byref(c), byref(rx), byref(ry),
                                byref(wx), byref(wy), byref(m)):
            return rx.value, ry.value
        return None

    def make_overlay(self, xid):
        """unmanaged (override-redirect), never focused, no keyboard input."""
        attrs = XSetWindowAttributes()
        attrs.override_redirect = 1
        self.X.XChangeWindowAttributes(self.dpy, xid, CW_OVERRIDE_REDIRECT, byref(attrs))
        # a window type that compositors never give focus to and (picom) draw no shadow for
        kind = (c_ulong * 1)(self.atom("_NET_WM_WINDOW_TYPE_DND"))
        self.X.XChangeProperty(self.dpy, xid, self.atom("_NET_WM_WINDOW_TYPE"), XA_ATOM, 32, 0, kind, 1)
        hints = XWMHints(flags=INPUT_HINT, input=0)
        self.X.XSetWMHints(self.dpy, xid, byref(hints))
        self.X.XSync(self.dpy, 0)

    def move(self, xid, x, y):
        self.X.XMoveWindow(self.dpy, xid, int(x), int(y))
        self.X.XFlush(self.dpy)

    def raise_(self, xids):
        for xid in xids:
            self.X.XRaiseWindow(self.dpy, xid)
        self.X.XFlush(self.dpy)

    def prop(self, win, name):
        t, fmt, n, after, data = c_ulong(), c_int(), c_ulong(), c_ulong(), c_void_p()
        ok = self.X.XGetWindowProperty(self.dpy, win, self.atom(name), 0, 1024, 0, 0, byref(t), byref(fmt),
                                       byref(n), byref(after), byref(data))
        if ok != 0 or not data.value:
            return None
        try:
            if fmt.value == 32:
                return list((c_ulong * n.value).from_address(data.value))
            if fmt.value == 8:
                return ctypes.string_at(data.value, n.value)
            return None
        finally:
            self.X.XFree(data)

    def composited(self):
        screen = self.X.XDefaultScreen(self.dpy)
        return self.X.XGetSelectionOwner(self.dpy, self.atom("_NET_WM_CM_S%d" % screen)) != 0

    def fullscreen_game(self):
        act = self.prop(self.root, "_NET_ACTIVE_WINDOW")
        w = act[0] if act else 0
        if not w:
            return False
        if self.atom("_NET_WM_STATE_FULLSCREEN") not in (self.prop(w, "_NET_WM_STATE") or []):
            return False
        cls = (self.prop(w, "WM_CLASS") or b"").replace(b"\0", b" ").decode("utf-8", "ignore").lower()
        return any(g in cls for g in GAME_HINTS)


class X11:
    name = "x11"

    def __init__(self, conf):
        self.conf = conf
        self.x = Xlib()
        self.xids = {}           # Gtk.Window -> X window id
        self.pos = {}            # Gtk.Window -> wanted (x, y), logical, inside the work area
        self.scale = 1
        self.SW, self.SH, self.dscale, self.step = 1280, 720, 1.0, 1
        self.ox = self.oy = 0
        self.ticks = 0
        self.gnome = None
        s = os.environ.get("XDG_SESSION_TYPE", "")
        if s == "wayland" or os.environ.get("WAYLAND_DISPLAY"):
            # under XWayland the X pointer position only updates over X windows: ask GNOME instead
            from .gnome import GnomePointer
            self.gnome = GnomePointer.connect()
            self.xwayland = True
        else:
            self.xwayland = False

    @staticmethod
    def supported():
        return True

    @property
    def cursor_source(self):
        if self.gnome:
            return "GNOME extension"
        return None if self.xwayland else "X11"

    # ------------------------------------------------------------------ setup
    def setup(self):
        disp = Gdk.Display.get_default()
        ml = disp.get_monitors()
        mons = [ml.get_item(i) for i in range(ml.get_n_items())]
        if not mons:
            raise RuntimeError("no monitor found")
        want = self.conf.get("monitor")
        mon = next((m for m in mons if want and m.get_connector() == want), None)
        if mon is None:
            p = self.x.pointer()
            for m in mons:
                g, sc = m.get_geometry(), m.get_scale_factor()
                if p and g.x * sc <= p[0] < (g.x + g.width) * sc and g.y * sc <= p[1] < (g.y + g.height) * sc:
                    mon = m
                    break
        mon = mon or mons[0]
        self.scale = mon.get_scale_factor()
        self.dscale = float(self.scale)
        area = mon.get_geometry()
        try:
            wa = mon.get_workarea()          # GdkX11Monitor: screen minus panels (_NET_WORKAREA)
            if wa.width > 100 and wa.height > 100:
                area = wa
        except AttributeError:
            pass
        self.ox, self.oy, self.SW, self.SH = area.x, area.y, area.width, area.height

    # ------------------------------------------------------------------ windows
    def make_window(self, w, h):
        win = Gtk.Window(title="Desktop pet", decorated=False, resizable=False)
        win.add_css_class("overpaws")
        win.set_default_size(w, h)
        win.connect("realize", self._on_realize)
        win.connect("map", lambda w: GLib.idle_add(lambda: (self._apply(w), False)[1]))
        win.connect("destroy", self._forget)
        return win

    def _on_realize(self, win):
        with warnings.catch_warnings():          # GTK 4.18+ marks the X11 API deprecated; it still works
            warnings.simplefilter("ignore")
            xid = win.get_surface().get_xid()
        Gdk.Display.get_default().flush()     # the X window must exist on the server before we touch it
        self.x.make_overlay(xid)
        self.xids[win] = xid

    def _forget(self, win):
        self.xids.pop(win, None)
        self.pos.pop(win, None)

    def _apply(self, win):
        xid, p = self.xids.get(win), self.pos.get(win)
        if xid and p:
            self.x.move(xid, (self.ox + p[0]) * self.scale, (self.oy + p[1]) * self.scale)

    def place(self, win, x, y):
        self.pos[win] = (x, y)
        self._apply(win)

    def show(self, win):
        win.present()

    def tick(self):
        """called every frame: keep the pets above windows that open later (about once a second)."""
        self.ticks += 1
        if self.ticks % 30 == 0 and self.xids:
            self.x.raise_([x for w, x in self.xids.items() if w.get_visible()])

    # ------------------------------------------------------------------ cursor & fullscreen
    def cursor(self):
        if self.gnome:
            p = self.gnome.get()
        elif self.xwayland:
            return None
        else:
            p = self.x.pointer()
            p = p and (p[0] / self.scale, p[1] / self.scale)
        if not p:
            return None
        return p[0] - self.ox, p[1] - self.oy

    def watch_fullscreen(self, callback):
        if self.xwayland:
            return

        def check():
            callback(self.x.fullscreen_game())
            return True
        GLib.timeout_add_seconds(2, check)
        check()
