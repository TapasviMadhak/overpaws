"""overpaws command line. Run `overpaws help` for the list of commands."""
import fcntl
import json
import os
import signal
import subprocess
import sys
import time

from . import __version__, backends, config

HELP = """\
Overpaws %s: Coco, Mochi and Yuzu, little pixel friends on top of your apps.

usage: overpaws [command]

  start              start the pets in the background (the default command)
  stop | restart     stop / restart them
  status             is it running, and how (backend, cursor following, paused?)
  settings           open the settings window
  on [PET...]        switch pets on (coco, mochi, yuzu, all); without a name: show pets again
  off [PET...]       switch pets off; without a name: hide all pets
  size small|medium|large
  move follow|roam|bottom
  name PET NAME      rename a pet
  pause | resume     hide / show the pets for a while (scripts, hotkeys)
  toggle-pause
  doctor             check your system and explain what works where
  sheet FILE.png     draw every sprite into a picture (art preview)
  run [--backend auto|layershell|x11]   run in the foreground (for debugging)
  version

Settings file: %s
""" % (__version__, config.CONFIG)

PKG_PARENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def die(msg, code=1):
    print("overpaws: " + msg, file=sys.stderr)
    sys.exit(code)


def self_cmd(*args):
    return [sys.executable, "-m", "overpaws"] + list(args)


def child_env(extra=None):
    env = dict(os.environ)
    pp = env.get("PYTHONPATH", "")
    if PKG_PARENT not in pp.split(":"):
        env["PYTHONPATH"] = PKG_PARENT + (":" + pp if pp else "")
    env.update(extra or {})
    return env


# ---------------------------------------------------------------------------- daemon bookkeeping
def running_pid():
    """pid of the running pets, or None (the daemon holds a lock on its pid file)."""
    try:
        fd = os.open(config.PIDFILE, os.O_RDONLY)
    except OSError:
        return None
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
            return None                       # nobody holds it: stale file
        except OSError:
            pass
        data = os.read(fd, 32).decode().strip()
        return int(data) if data.isdigit() else None
    finally:
        os.close(fd)


def take_lock():
    os.makedirs(config.RUNTIME_DIR, mode=0o700, exist_ok=True)
    fd = os.open(config.PIDFILE, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    os.ftruncate(fd, 0)
    os.write(fd, str(os.getpid()).encode())
    return fd


def read_status():
    try:
        with open(os.path.join(config.RUNTIME_DIR, "status.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------------------- commands
def cmd_start(quiet=False):
    pid = running_pid()
    if pid:
        if not quiet:
            print("Pets are already running (pid %d)." % pid)
        return 0
    if not config.active(config.load()):
        if not quiet:
            print("No pet is switched on. Turn one on with:  overpaws on coco")
        return 0
    if not backends.choose(os.environ.get("OVERPAWS_BACKEND", "auto")):
        if quiet:
            return 0          # settings were saved; the pets start with the next desktop session
        die("no graphical session found (neither WAYLAND_DISPLAY nor DISPLAY is set).")
    os.makedirs(config.STATE_DIR, exist_ok=True)
    try:
        if os.path.getsize(config.LOG) > 512 * 1024:
            os.replace(config.LOG, config.LOG + ".old")
    except OSError:
        pass
    log = open(config.LOG, "a")
    log.write("\n--- %s start\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
    log.flush()
    proc = subprocess.Popen(self_cmd("run"), env=child_env(), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                            start_new_session=True, cwd=os.path.expanduser("~"))
    for _ in range(40):
        time.sleep(0.1)
        if proc.poll() is not None:
            break
        if running_pid():
            break
    if proc.poll() not in (None, 0):
        die("the pets could not start. Details: %s  (try: overpaws doctor)" % config.LOG)
    if not quiet:
        print("Pets started. Settings: overpaws settings")
    return 0


def cmd_stop(quiet=False):
    pid = running_pid()
    if not pid:
        if not quiet:
            print("Pets are not running.")
        return 0
    os.kill(pid, signal.SIGTERM)
    for _ in range(50):
        time.sleep(0.05)
        if not running_pid():
            break
    else:
        os.kill(pid, signal.SIGKILL)
    if not quiet:
        print("Pets stopped.")
    return 0


def cmd_status():
    pid = running_pid()
    c = config.load()
    pets = ", ".join(config.active(c).values()) or "none"
    if not pid:
        print("Not running.  Pets switched on: %s" % pets)
        return 3
    st = read_status()
    print("Running (pid %d) with %s" % (pid, pets))
    if st:
        print("  backend:   %s" % st.get("backend"))
        print("  cursor:    %s" % ("followed via " + st["cursor"] if st.get("cursor") else
                                   "not available here, so pets roam instead of following"))
        print("  screen:    %s" % st.get("area"))
        if st.get("paused"):
            print("  hidden:    %s" % st["paused"])
    return 0


def edit(fn):
    c = config.load()
    fn(c)
    config.save(c)
    if config.active(c):
        cmd_start(quiet=True)       # a running daemon picks the change up by itself
    return 0


def pet_keys(args):
    keys = []
    for a in args:
        a = a.lower()
        if a == "all":
            keys += list(config.PETS)
        elif a in config.PETS:
            keys.append(a)
        else:
            found = [k for k, v in config.load()["pets"].items() if v["name"].lower() == a]
            if not found:
                die("unknown pet %r (pets: coco, mochi, yuzu, all)" % a)
            keys += found
    return keys


def cmd_on_off(on, args):
    keys = pet_keys(args)

    def fn(c):
        if not keys:
            c["enabled"] = on
            if on and not config.active(c):
                c["pets"]["coco"]["on"] = True
        for k in keys:
            c["pets"][k]["on"] = on
            if on:
                c["enabled"] = True
    return edit(fn)


def cmd_pause(mode):
    os.makedirs(config.RUNTIME_DIR, mode=0o700, exist_ok=True)
    paused = os.path.exists(config.PAUSE_FLAG)
    want = {"pause": True, "resume": False, "toggle-pause": not paused}[mode]
    if want:
        open(config.PAUSE_FLAG, "w").close()
    elif paused:
        os.remove(config.PAUSE_FLAG)
    print("Pets are hiding." if want else "Pets are back.")
    return 0


def cmd_run(argv):
    want = os.environ.get("OVERPAWS_BACKEND", "auto")
    if "--backend" in argv:
        i = argv.index("--backend")
        want = argv[i + 1] if i + 1 < len(argv) else "auto"
    probe = "--probe" in argv          # used by `doctor`: report what would happen, then exit
    extra = ["--probe"] if probe else []
    name = backends.choose(want)
    if not name:
        die("no graphical session found (neither WAYLAND_DISPLAY nor DISPLAY is set).")
    if not probe and not config.active(config.load()):
        print("No pet is switched on: nothing to do.")
        return 0
    if name == "layershell":
        lib = backends.find_layer_shell_lib()
        if not lib:
            if os.environ.get("DISPLAY"):
                print("gtk4-layer-shell not found: using X11 (XWayland) instead.", file=sys.stderr)
                name = "x11"
            else:
                die("gtk4-layer-shell is not installed. See the README for your distribution.")
        elif "gtk4-layer-shell" not in os.environ.get("LD_PRELOAD", ""):
            # gtk4-layer-shell must be loaded before libwayland-client: restart ourselves with it preloaded
            pre = (lib + " " + os.environ.get("LD_PRELOAD", "")).strip()
            os.execve(sys.executable, self_cmd("run", "--backend", "layershell", *extra),
                      child_env({"LD_PRELOAD": pre}))
    os.environ["GDK_BACKEND"] = "wayland" if name == "layershell" else "x11"
    os.environ.setdefault("GSK_RENDERER", "cairo")     # software rendering: about half the memory of GL

    lock = os.open("/dev/null", os.O_RDONLY) if probe else take_lock()
    if lock is None:
        print("Pets are already running.")
        return 0
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk, GLib, Gtk
        GLib.set_prgname("overpaws")          # X11 WM_CLASS, for compositor rules
        GLib.set_application_name("Overpaws")
        Gtk.init_check() if hasattr(Gtk, "init_check") else None
        if Gdk.Display.get_default() is None:
            die("cannot connect to the display.")
        try:
            b = backends.load(name, config.load())
        except (ValueError, ImportError, OSError, RuntimeError) as e:
            die("cannot use the %s backend: %s" % (name, e))
        if not b.supported():
            if name == "layershell" and os.environ.get("DISPLAY"):
                print("This compositor has no layer-shell: using X11 (XWayland) instead.", file=sys.stderr)
                os.close(lock)
                env = child_env()
                env.pop("LD_PRELOAD", None)
                env.pop("GDK_BACKEND", None)
                os.execve(sys.executable, self_cmd("run", "--backend", "x11", *extra), env)
            die("this desktop does not support layer-shell, and there is no X11/XWayland to fall back to.")
        if probe:
            b.setup()
            info = {"backend": b.name, "xwayland": getattr(b, "xwayland", False), "cursor": b.cursor_source,
                    "area": [b.SW, b.SH], "scale": b.dscale}
            if b.name == "x11":
                info["composited"] = b.x.composited()
            print("PROBE " + json.dumps(info))
            return 0
        from .app import run
        return run(b, on_status=status_writer(b))
    finally:
        if not probe:
            try:
                os.remove(os.path.join(config.RUNTIME_DIR, "status.json"))
            except OSError:
                pass
        os.close(lock)


def status_writer(b):
    def write(paused=""):
        st = {"pid": os.getpid(), "backend": b.name + (" (XWayland)" if getattr(b, "xwayland", False) else ""),
              "cursor": b.cursor_source, "area": "%dx%d" % (b.SW, b.SH), "paused": paused}
        tmp = os.path.join(config.RUNTIME_DIR, "status.json.tmp")
        with open(tmp, "w") as f:
            json.dump(st, f)
        os.replace(tmp, os.path.join(config.RUNTIME_DIR, "status.json"))
    return write


def cmd_doctor():
    from . import doctor
    return doctor.main()


def cmd_settings():
    from . import settings
    return settings.main()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv.pop(0) if argv else "start"
    if cmd in ("help", "-h", "--help"):
        print(HELP)
        return 0
    if cmd in ("version", "--version", "-V"):
        print("overpaws " + __version__)
        return 0
    if cmd == "start":
        return cmd_start()
    if cmd == "stop":
        return cmd_stop()
    if cmd == "restart":
        cmd_stop(quiet=True)
        return cmd_start()
    if cmd == "status":
        return cmd_status()
    if cmd == "run":
        return cmd_run(argv)
    if cmd == "settings":
        return cmd_settings()
    if cmd == "doctor":
        return cmd_doctor()
    if cmd in ("on", "off"):
        return cmd_on_off(cmd == "on", argv)
    if cmd in ("pause", "resume", "toggle-pause"):
        return cmd_pause(cmd)
    if cmd == "size":
        if not argv or argv[0] not in config.SIZES:
            die("size must be one of: small, medium, large")
        return edit(lambda c: c.update(size=argv[0]))
    if cmd == "move":
        if not argv or argv[0] not in config.MOVES:
            die("move must be one of: follow, roam, bottom")
        return edit(lambda c: c.update(move=argv[0]))
    if cmd == "name":
        if len(argv) < 2:
            die("usage: overpaws name PET NEW-NAME")
        keys = pet_keys(argv[:1])
        new = " ".join(argv[1:]).strip()[:24]
        return edit(lambda c: c["pets"][keys[0]].update(name=new))
    if cmd == "sheet":
        from . import pixelart
        out = argv[0] if argv else "pets-sheet.png"
        pixelart.sheet(out)
        print("Wrote " + out)
        return 0
    die("unknown command %r. Try: overpaws help" % cmd)


if __name__ == "__main__":
    sys.exit(main())
