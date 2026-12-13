"""Cursor position on GNOME Wayland, through the optional helper extension in extras/gnome-shell-extension.

GNOME does not let normal apps read the pointer position on Wayland, so a tiny Shell extension shares it
over D-Bus. Without the extension, pets just roam instead of following the cursor.
"""
BUS = "io.github.TapasviMadhak.Overpaws.Pointer"
PATH = "/io/github/TapasviMadhak/Overpaws/Pointer"


class GnomePointer:
    def __init__(self):
        from gi.repository import Gio, GLib
        self.Gio, self.GLib = Gio, GLib
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.reply = GLib.VariantType.new("(ii)")

    def get(self):
        try:
            v = self.bus.call_sync(BUS, PATH, BUS, "GetPointer", None, self.reply,
                                   self.Gio.DBusCallFlags.NO_AUTO_START, 100, None)
            x, y = v.unpack()
            return float(x), float(y)
        except Exception:      # extension missing or disabled: GLib.Error
            return None

    @classmethod
    def connect(cls):
        try:
            p = cls()
        except Exception:
            return None
        return p if p.get() is not None else None
