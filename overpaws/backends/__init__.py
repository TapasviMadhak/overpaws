"""Picking how to put pets on screen.

  layershell  Wayland compositors with wlr-layer-shell: KDE Plasma, Hyprland, Sway, niri, COSMIC, Wayfire,
              river, labwc, Hyprland... Needs gtk4-layer-shell.
  x11         Xorg sessions (XFCE, Cinnamon, MATE, i3, GNOME/KDE on Xorg...) and, through XWayland,
              GNOME on Wayland (Mutter has no layer-shell).

Detection only reads environment variables and files: it is safe to call before GTK starts.
"""
import ctypes.util
import glob
import os
import subprocess

LIB_NAME = "libgtk4-layer-shell.so"


def session():
    desk = (os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or "").lower()
    return {
        "type": os.environ.get("XDG_SESSION_TYPE", "") or ("wayland" if os.environ.get("WAYLAND_DISPLAY") else
                                                          "x11" if os.environ.get("DISPLAY") else "tty"),
        "desktop": desk,
        "wayland": bool(os.environ.get("WAYLAND_DISPLAY")),
        "x11": bool(os.environ.get("DISPLAY")),
        "hyprland": bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")),
        "gnome": "gnome" in desk or "unity" in desk or "ubuntu" in desk or "pantheon" in desk,
    }


def find_layer_shell_lib():
    """full path of libgtk4-layer-shell.so.*, or None."""
    env = os.environ.get("OVERPAWS_LAYER_SHELL_LIB")
    if env and os.path.exists(env):
        return env
    try:
        out = subprocess.run(["ldconfig", "-p"], capture_output=True, text=True, timeout=3).stdout
        for line in out.splitlines():
            if LIB_NAME in line and "=>" in line:
                path = line.split("=>")[-1].strip()
                if os.path.exists(path):
                    return path
    except (OSError, subprocess.SubprocessError):
        pass
    pats = ["/usr/lib", "/usr/lib64", "/usr/lib/*-linux-gnu", "/usr/local/lib", "/usr/local/lib64", "/lib", "/lib64",
            "/run/current-system/sw/lib", os.path.expanduser("~/.nix-profile/lib")]
    for d in pats:
        for path in sorted(glob.glob(os.path.join(d, LIB_NAME + "*"))):
            return path
    name = ctypes.util.find_library("gtk4-layer-shell")
    return name


def layer_shell_typelib():
    try:
        import gi
        gi.require_version("Gtk4LayerShell", "1.0")
        return True
    except (ImportError, ValueError):
        return False


def choose(requested="auto"):
    """-> "layershell", "x11" or None (no usable display)."""
    s = session()
    if requested in ("layershell", "x11"):
        return requested
    ls_ok = s["wayland"] and layer_shell_typelib() and find_layer_shell_lib()
    if ls_ok and not s["gnome"]:           # GNOME (Mutter) does not support layer-shell
        return "layershell"
    if s["x11"]:
        return "x11"
    if ls_ok:
        return "layershell"
    return None


def load(name, conf):
    """create the backend object. Must be called after GTK has been imported."""
    if name == "layershell":
        from .layershell import LayerShell
        return LayerShell(conf)
    from .x11 import X11
    return X11(conf)
