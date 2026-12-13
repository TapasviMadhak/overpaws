"""Where things live, and the settings file.

Everything follows the XDG base directories, so nothing is written outside the user's own folders:
  settings  $XDG_CONFIG_HOME/overpaws/config.json   (~/.config/...)
  moods     $XDG_STATE_HOME/overpaws/state.json     (~/.local/state/...)
  log       $XDG_STATE_HOME/overpaws/daemon.log
  runtime   $XDG_RUNTIME_DIR/overpaws/              (pid file, pause flag)
"""
import copy
import json
import os


def _xdg(var, default):
    v = os.environ.get(var, "")
    return v if os.path.isabs(v) else os.path.expanduser(default)


CONFIG_DIR = os.path.join(_xdg("XDG_CONFIG_HOME", "~/.config"), "overpaws")
CONFIG = os.path.join(CONFIG_DIR, "config.json")
STATE_DIR = os.path.join(_xdg("XDG_STATE_HOME", "~/.local/state"), "overpaws")
STATE = os.path.join(STATE_DIR, "state.json")
LOG = os.path.join(STATE_DIR, "daemon.log")
RUNTIME_DIR = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp/overpaws-%d" % os.getuid(), "overpaws")
PIDFILE = os.path.join(RUNTIME_DIR, "daemon.pid")
PAUSE_FLAG = os.path.join(RUNTIME_DIR, "paused")

PETS = ("coco", "mochi", "yuzu")
NAMES = {"coco": "Coco", "mochi": "Mochi", "yuzu": "Yuzu"}
ABOUT = {"coco": "German Shepherd · fetch, and tail-chasing zoomies",
         "mochi": "Ginger cat · play bows, naps on Yuzu's back",
         "yuzu": "Capybara · very chill, loves the hot spring"}

# one art pixel = this many *screen* pixels, so the art always stays perfectly sharp
SIZES = {"small": 2, "medium": 3, "large": 4}
MOVES = ("follow", "roam", "bottom")

DEFAULTS = {
    "enabled": True,
    "size": "small",
    "move": "follow",
    "monitor": "",                       # connector name like "eDP-1"; empty = the focused / first one
    "hide_during_gamemode": True,        # Feral GameMode (gamemoderun) active
    "hide_on_fullscreen_games": True,    # a game-like window is fullscreen (Hyprland, X11)
    "pause_files": [],                   # extra flag files: while any exists, the pets hide
    "pets": {k: {"on": k == "coco", "name": NAMES[k]} for k in PETS},
}


def load():
    """settings merged over the defaults; bad or unknown values fall back to the default."""
    c = copy.deepcopy(DEFAULTS)
    try:
        with open(CONFIG) as f:
            user = json.load(f)
    except (OSError, ValueError):
        return c
    if not isinstance(user, dict):
        return c
    for k in ("enabled", "hide_during_gamemode", "hide_on_fullscreen_games"):
        if isinstance(user.get(k), bool):
            c[k] = user[k]
    if user.get("size") in SIZES:
        c["size"] = user["size"]
    if user.get("move") in MOVES:
        c["move"] = user["move"]
    if isinstance(user.get("monitor"), str):
        c["monitor"] = user["monitor"]
    if isinstance(user.get("pause_files"), list):
        c["pause_files"] = [p for p in user["pause_files"] if isinstance(p, str)]
    for k, v in (user.get("pets") or {}).items():
        if k in c["pets"] and isinstance(v, dict):
            if isinstance(v.get("on"), bool):
                c["pets"][k]["on"] = v["on"]
            if isinstance(v.get("name"), str) and v["name"].strip():
                c["pets"][k]["name"] = v["name"].strip()[:24]
    return c


def save(c):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = CONFIG + ".tmp"
    with open(tmp, "w") as f:
        json.dump(c, f, indent=2)
        f.write("\n")
    os.replace(tmp, CONFIG)


def active(c):
    """{key: name} of the pets that should be on screen."""
    if not c.get("enabled", True):
        return {}
    return {k: v["name"] for k, v in c["pets"].items() if v.get("on")}
