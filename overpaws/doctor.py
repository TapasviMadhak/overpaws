"""`overpaws doctor`: check the system and explain, in plain words, what works here and why."""
import json
import os
import shutil
import subprocess
import sys

from . import __version__, backends, config

OK, NO, MAYBE = "  ✔ ", "  ✘ ", "  • "


def distro():
    try:
        with open("/etc/os-release") as f:
            d = dict(line.rstrip("\n").split("=", 1) for line in f if "=" in line)
        return d.get("PRETTY_NAME", d.get("NAME", "Linux")).strip('"')
    except OSError:
        return "Linux"


def probe(backend=None):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + \
        (":" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    cmd = [sys.executable, "-m", "overpaws", "run", "--probe"] + (["--backend", backend] if backend else [])
    try:
        out = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError) as e:
        return None, str(e)
    for line in out.stdout.splitlines():
        if line.startswith("PROBE "):
            return json.loads(line[6:]), out.stderr.strip()
    return None, (out.stderr or out.stdout).strip()


def main():
    print("Overpaws %s on %s" % (__version__, distro()))
    problems = 0
    print("\nPython & libraries")
    print(OK + "Python %s" % sys.version.split()[0])
    try:
        import gi
        print(OK + "PyGObject %s" % gi.__version__)
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk
        print(OK + "GTK %d.%d" % (Gtk.get_major_version(), Gtk.get_minor_version()))
    except (ImportError, ValueError) as e:
        print(NO + "GTK 4 for Python is missing (%s). Run ./install.sh or see the README." % e)
        return 1
    try:
        import cairo
        print(OK + "pycairo %s" % cairo.version)
        gi.require_foreign("cairo")          # the GObject <-> pycairo bridge
    except ImportError as e:
        print(NO + "pycairo / its GObject bridge is missing (%s): install python3-gi-cairo (Debian/Ubuntu)"
              " or python-cairo (Arch)." % e)
        problems += 1
    lib = backends.find_layer_shell_lib()
    if backends.layer_shell_typelib() and lib:
        print(OK + "gtk4-layer-shell (%s)" % lib)
    else:
        print(MAYBE + "gtk4-layer-shell not installed: fine on X11 and GNOME; needed on KDE, Hyprland, Sway, niri...")
    try:
        gi.require_version("Adw", "1")
        print(OK + "libadwaita (nicer settings window)")
    except ValueError:
        print(MAYBE + "libadwaita not installed: the settings window uses plain GTK")
    if shutil.which("fc-list"):
        fonts = subprocess.run(["fc-list", ":charset=1f436", "family"], capture_output=True, text=True).stdout
        if fonts.strip():
            print(OK + "emoji font (menu icons)")
        else:
            print(MAYBE + "no colour emoji font: menu icons show as boxes (install Noto Color Emoji)")

    s = backends.session()
    print("\nYour session")
    print(OK + "%s session%s" % (s["type"], (", desktop: " + s["desktop"]) if s["desktop"] else ""))
    name = backends.choose(os.environ.get("OVERPAWS_BACKEND", "auto"))
    if not name:
        print(NO + "no display found: run this inside your desktop session, not over SSH or a TTY.")
        return 1
    info, err = probe()
    if not info:
        print(NO + "the pets cannot open a window here:\n      " + err.replace("\n", "\n      "))
        return 1
    print(OK + "display backend: %s%s" % (info["backend"], " through XWayland" if info.get("xwayland") else ""))
    print(OK + "usable screen area %dx%d at scale %g" % (info["area"][0], info["area"][1], info["scale"]))
    if info.get("composited") is False:
        print(NO + "no compositor is running, so pets get black boxes around them. Start one (e.g. picom).")
        problems += 1
    if info.get("cursor"):
        print(OK + "cursor following works (via %s)" % info["cursor"])
    else:
        hint = {True: "on GNOME Wayland, install the helper extension: see extras/gnome-shell-extension"}
        print(MAYBE + "cursor following isn't possible on this desktop, so pets roam the screen instead")
        if s["gnome"] and s["wayland"]:
            print("      " + hint[True])
        elif s["wayland"]:
            print("      (Wayland only lets apps see the cursor over their own windows; Hyprland and X11 share it)")
    gm = shutil.which("gamemoded")
    print((OK if gm else MAYBE) + ("Feral GameMode found: pets hide while it is active" if gm else
                                   "GameMode not installed: pets hide only for fullscreen games / pause files"))

    print("\nPets")
    c = config.load()
    print(MAYBE + "settings: " + config.CONFIG)
    print(MAYBE + "switched on: " + (", ".join(config.active(c).values()) or "none"))
    from .__main__ import running_pid
    pid = running_pid()
    print((OK + "running (pid %d)" % pid) if pid else (MAYBE + "not running: start with `overpaws start`"))
    print("\n" + ("All good! " if not problems else "%d problem(s) found. " % problems) +
          "Logs: " + config.LOG)
    return 1 if problems else 0
