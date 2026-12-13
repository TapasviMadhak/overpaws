"""`overpaws settings`: a small GTK 4 window to switch pets on or off, rename them and pick how they move.

Uses libadwaita for styling (light/dark) when it is installed, plain GTK otherwise.
Every change is saved straight away; the running pets pick it up on their own.
"""
import json
import os
import shutil
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw  # noqa: E402
except (ValueError, ImportError):
    Adw = None

from . import config, pixelart  # noqa: E402
from .__main__ import cmd_start, read_status, running_pid  # noqa: E402

APP_ID = "io.github.TapasviMadhak.Overpaws"
AUTOSTART = os.path.join(os.path.dirname(config.CONFIG_DIR), "autostart", "overpaws.desktop")
MOVES = [("follow", "Follow my cursor"), ("roam", "Roam the whole screen"), ("bottom", "Stay at the bottom")]
SIZES = [("small", "Small"), ("medium", "Medium"), ("large", "Large")]
HOW = [("Move your mouse", "They follow you and sit just below the cursor, facing you"),
       ("Click", "Pet them: hearts and a happy hop"),
       ("Double-click", "Trick: Coco chases her tail, Mochi does a play bow, Yuzu yawns"),
       ("Right-click", "Menu: feed, play, treat, nap, zoomies or trick, hot spring, call everyone"),
       ("Drag", "Carry them anywhere on the screen"),
       ("Scroll over a pet", "Brush them: sparkles and purring"),
       ("Click the ball", "Kick it again: everyone chases it"),
       ("On their own", "They nap, beg when hungry, visit each other, and Mochi naps on Yuzu")]


def autostart_on():
    try:
        with open(AUTOSTART) as f:
            text = f.read()
        return "Hidden=true" not in text
    except OSError:
        return os.path.exists("/etc/xdg/autostart/overpaws.desktop")


def set_autostart(on):
    exe = shutil.which("overpaws") or "overpaws"
    os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
    with open(AUTOSTART, "w") as f:
        f.write("[Desktop Entry]\nType=Application\nName=Overpaws\nComment=Little pixel pets on your desktop\n"
                "Exec=%s start\nIcon=overpaws\nTerminal=false\nNoDisplay=true\n"
                "X-GNOME-Autostart-enabled=%s\n%s" % (exe, "true" if on else "false", "" if on else "Hidden=true\n"))


def stats_text(key):
    try:
        with open(config.STATE) as f:
            st = json.load(f).get(key)
    except (OSError, ValueError):
        st = None
    if not st:
        return ""
    return "Happy %d%% · Hunger %d%% · petted %d× · fed %d× · played %d×" % (
        st.get("happy", 0), st.get("hunger", 0), st.get("pets", 0), st.get("fed", 0), st.get("played", 0))


class Settings:
    def __init__(self, app):
        self.c = config.load()
        self.name_timer = 0
        win = (Adw.ApplicationWindow if Adw else Gtk.ApplicationWindow)(application=app)
        win.set_title("Overpaws")
        win.set_default_size(560, 760)
        self.win = win
        header = (Adw.HeaderBar if Adw else Gtk.HeaderBar)()
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=18, margin_bottom=24,
                       margin_start=18, margin_end=18)
        clamp = Adw.Clamp(maximum_size=600, child=body) if Adw else body
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, child=clamp)
        if Adw:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            box.append(header)
            box.append(scroll)
            win.set_content(box)
        else:
            win.set_titlebar(header)
            win.set_child(scroll)

        self.status = Gtk.Label(xalign=0, wrap=True)
        self.status.add_css_class("dim-label")
        body.append(self.status)

        # ---- master switch
        lst = self.listbox(body, None)
        self.master = Gtk.Switch(active=self.c["enabled"], valign=Gtk.Align.CENTER)
        self.master.connect("notify::active", lambda s, _: self.set("enabled", s.get_active()))
        lst.append(self.row("Show pets", "Turn this off to hide every pet at once", self.master))

        # ---- pets
        lst = self.listbox(body, "Pets")
        for key in config.PETS:
            lst.append(self.pet_row(key))

        # ---- behaviour
        lst = self.listbox(body, "Behaviour")
        lst.append(self.row("Movement", None, self.dropdown(MOVES, "move")))
        self.move_note = Gtk.Label(xalign=0, wrap=True, visible=False, margin_start=12, margin_end=12)
        self.move_note.add_css_class("dim-label")
        self.move_note.set_text("This desktop doesn't tell apps where the cursor is, so the pets roam instead "
                                "of following it. (GNOME on Wayland: install the helper extension, see README.)")
        body.append(self.move_note)
        lst.append(self.row("Size", None, self.dropdown(SIZES, "size")))
        for key, title, sub in (("hide_during_gamemode", "Hide while GameMode is on",
                                 "Games started with gamemoderun (Steam, Lutris, Heroic option)"),
                                ("hide_on_fullscreen_games", "Hide when a game is fullscreen",
                                 "Detected on X11 desktops and Hyprland")):
            sw = Gtk.Switch(active=self.c[key], valign=Gtk.Align.CENTER)
            sw.connect("notify::active", lambda s, _, k=key: self.set(k, s.get_active()))
            lst.append(self.row(title, sub, sw))
        auto = Gtk.Switch(active=autostart_on(), valign=Gtk.Align.CENTER)
        auto.connect("notify::active", lambda s, _: set_autostart(s.get_active()))
        lst.append(self.row("Start with my desktop", "Pets come out every time you log in", auto))

        # ---- how to play
        lst = self.listbox(body, "How to play")
        for t, sub in HOW:
            lst.append(self.row(t, sub, None))

        self.refresh_status()
        GLib.timeout_add_seconds(2, self.refresh_status)
        win.present()

    # ------------------------------------------------------------------ widgets
    def listbox(self, parent, title):
        if title:
            lab = Gtk.Label(label=title, xalign=0, margin_top=6)
            lab.add_css_class("heading")
            parent.append(lab)
        lst = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        lst.add_css_class("boxed-list")
        lst.add_css_class("frame") if not Adw else None
        parent.append(lst)
        return lst

    def row(self, title, subtitle, widget, prefix=None):
        box = Gtk.Box(spacing=12, margin_top=10, margin_bottom=10, margin_start=12, margin_end=12)
        if prefix:
            box.append(prefix)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
        if isinstance(title, Gtk.Widget):
            text.append(title)
        else:
            text.append(Gtk.Label(label=title, xalign=0, wrap=True))
        if subtitle:
            sub = Gtk.Label(label=subtitle, xalign=0, wrap=True)
            sub.add_css_class("dim-label")
            sub.add_css_class("caption")
            text.append(sub)
        box.append(text)
        if widget:
            box.append(widget)
        r = Gtk.ListBoxRow(activatable=False, child=box)
        return r

    def dropdown(self, options, key):
        dd = Gtk.DropDown.new_from_strings([label for _, label in options])
        keys = [k for k, _ in options]
        dd.set_selected(keys.index(self.c[key]) if self.c[key] in keys else 0)
        dd.set_valign(Gtk.Align.CENTER)
        dd.connect("notify::selected", lambda d, _: self.set(key, keys[d.get_selected()]))
        return dd

    def pet_row(self, key):
        prev = Gtk.DrawingArea(content_width=56, content_height=56, valign=Gtk.Align.CENTER)
        prev.set_draw_func(lambda a, cr, w, h: self.draw_preview(a, cr, w, h, key))
        name = Gtk.Entry(text=self.c["pets"][key]["name"], max_length=24, hexpand=True)
        name.connect("changed", lambda e: self.rename(key, e.get_text()))
        title = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        title.append(name)
        about = Gtk.Label(label=config.ABOUT[key], xalign=0, wrap=True)
        about.add_css_class("dim-label")
        about.add_css_class("caption")
        title.append(about)
        st = stats_text(key)
        if st:
            lab = Gtk.Label(label=st, xalign=0, wrap=True)
            lab.add_css_class("dim-label")
            lab.add_css_class("caption")
            title.append(lab)
        sw = Gtk.Switch(active=self.c["pets"][key]["on"], valign=Gtk.Align.CENTER)
        sw.connect("notify::active", lambda s, _: self.set_pet(key, s.get_active()))
        return self.row(title, None, sw, prefix=prev)

    def draw_preview(self, area, cr, w, h, key):
        native = area.get_native()
        surf = native.get_surface() if native else None
        try:
            sc = float(surf.get_scale()) if surf else 1.0
        except AttributeError:
            sc = float(surf.get_scale_factor()) if surf else 1.0
        pixelart.draw(cr, key, "front", "sit", 0, 1, w / 2, h - 2, round(2 * sc) / sc, dscale=sc)

    # ------------------------------------------------------------------ saving
    def save(self):
        config.save(self.c)
        if config.active(self.c):
            cmd_start(quiet=True)
        GLib.timeout_add(1200, lambda: (self.refresh_status(), False)[1])

    def set(self, key, value):
        self.c[key] = value
        self.save()

    def set_pet(self, key, on):
        self.c["pets"][key]["on"] = on
        if on and not self.c["enabled"]:
            self.c["enabled"] = True
            self.master.set_active(True)
        self.save()

    def rename(self, key, text):
        text = text.strip()
        if not text:
            return
        self.c["pets"][key]["name"] = text[:24]
        if self.name_timer:
            GLib.source_remove(self.name_timer)

        def go():
            self.name_timer = 0
            self.save()
            return False
        self.name_timer = GLib.timeout_add(600, go)

    def refresh_status(self):
        pid = running_pid()
        st = read_status() if pid else {}
        if not config.active(self.c):
            text = "No pets out right now. Switch one on below."
        elif not pid:
            text = "Not running."
        else:
            text = "Pets are out"
            if st.get("backend"):
                text += " · " + st["backend"]
            if st.get("paused"):
                text = "Pets are hiding because " + st["paused"] + "."
        self.status.set_text(text)
        self.move_note.set_visible(bool(pid and st and not st.get("cursor") and self.c["move"] == "follow"))
        return True


def main():
    app = (Adw.Application if Adw else Gtk.Application)(application_id=APP_ID)
    app.connect("activate", lambda a: (a.get_active_window() or Settings(a).win).present())
    return app.run([sys.argv[0]])
