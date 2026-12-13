# Overpaws 🐾

*Tiny pixel pets that live **over** your apps.*

Little pixel-art pets that live on top of your apps on any Linux desktop.

- **Coco** is a German Shepherd who loves fetch and chases her tail in circles.
- **Mochi** is a ginger cat who does play bows and naps on Yuzu's back.
- **Yuzu** is a very chill capybara with a yuzu on her head who loves the hot spring.

![All the sprites](docs/sprites.png)

They follow your mouse and sit just below the cursor, facing you. They walk around, nap curled up, beg when they're hungry, visit each other, and play fetch. You can pet them, feed them, carry them around and brush them. They hide by themselves while you're gaming.

The whole thing is one small Python process: about 60 MB of RAM and 1–2 % of one CPU core with all three pets out. When no pet is switched on, it exits.

## Install

```sh
git clone https://github.com/TapasviMadhak/overpaws.git
cd overpaws
./install.sh
```

The installer finds your distribution and installs the few system packages the pets need (it asks before using `sudo`). It then installs Overpaws for your user into `~/.local`, adds it to the app menu and to autostart, and starts Coco.

| Option | What it does |
|---|---|
| `./install.sh --system` | Install for every user, into `/usr/local` |
| `./install.sh --no-deps` | Skip the packages (you install them yourself, see below) |
| `./install.sh --print-deps` | Only show which packages your distribution needs |
| `./install.sh --no-autostart` | Don't start the pets when you log in |
| `./install.sh --systemd` | Start the pets with a systemd user service instead of autostart |
| `./install.sh --dry-run` | Show what would happen without changing anything |

Afterwards, open **Overpaws** from your app menu, or run `overpaws settings`.

### Dependencies by distribution

If you'd rather install the packages yourself, here is what `install.sh` uses. Only the first line in each block is required; the rest are optional extras:

- **gtk4-layer-shell** is needed on Wayland desktops other than GNOME.
- **libadwaita** gives a nicer settings window.
- **An emoji font** shows the icons in the pet menu.

**Debian 13+, Ubuntu 24.10+, and distributions based on them**
```sh
sudo apt install python3 python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-4.0
sudo apt install gir1.2-gtk4layershell-1.0 libgtk4-layer-shell0 gir1.2-adw-1 fonts-noto-color-emoji
```

**Arch, Manjaro, EndeavourOS, CachyOS, Garuda**
```sh
sudo pacman -S --needed python python-gobject python-cairo gtk4
sudo pacman -S --needed gtk4-layer-shell libadwaita noto-fonts-emoji
```
Arch users can also build a real package: `cd packaging/arch && makepkg -si`.

**Fedora, Nobara, Bazzite, RHEL/Rocky/Alma (with EPEL)**
```sh
sudo dnf install python3 python3-gobject python3-cairo gtk4
sudo dnf install gtk4-layer-shell libadwaita google-noto-color-emoji-fonts
```

**openSUSE Tumbleweed / Leap**
```sh
sudo zypper install python3 python3-gobject python3-gobject-cairo python3-cairo typelib-1_0-Gtk-4_0
sudo zypper install libgtk4-layer-shell0 typelib-1_0-Gtk4LayerShell-1_0 typelib-1_0-Adw-1 noto-coloremoji-fonts
```

**Void**
```sh
sudo xbps-install python3 python3-gobject python3-cairo gtk4 gtk4-layer-shell libadwaita noto-fonts-emoji
```

**Alpine / postmarketOS**
```sh
doas apk add python3 py3-gobject3 py3-cairo gtk4.0 gtk4-layer-shell libadwaita font-noto-emoji
```

**Gentoo**
```sh
sudo emerge --noreplace dev-python/pygobject dev-python/pycairo gui-libs/gtk gui-libs/gtk4-layer-shell gui-libs/libadwaita
```

**NixOS:** add `(python3.withPackages (ps: [ ps.pygobject3 ps.pycairo ]))`, `gtk4`, `gtk4-layer-shell`, `libadwaita` and `gobject-introspection` to your configuration (or run inside a `nix-shell` with them), then run `./install.sh --no-deps`.

**Older releases (Debian 12, Ubuntu 22.04 and probably 24.04, Linux Mint 22)** may not package gtk4-layer-shell. The installer skips it if it's missing. The pets still work there: they use X11 or XWayland. Cursor following then only works in an X11 session.

## Which desktops work

| Desktop | How the pets are shown | Follow the cursor | Hide for fullscreen games |
|---|---|---|---|
| **KDE Plasma 6** (Wayland) | layer-shell | no, they roam | GameMode / pause files |
| **Hyprland** | layer-shell | ✔ | ✔ |
| **Sway, niri, river, Wayfire, labwc, COSMIC** | layer-shell | no, they roam | GameMode / pause files |
| **GNOME** (Wayland) | XWayland | with the [helper extension](#gnome-on-wayland) | GameMode / pause files |
| **Any X11 session**: XFCE, Cinnamon, MATE, LXQt, Budgie, i3, Openbox, and GNOME or KDE on Xorg | X11 | ✔ | ✔ |

**Tested so far:** Hyprland (layer-shell), and the X11 backend running through XWayland, both on Arch/CachyOS. The other desktops use the same standard protocols, but no one has tried them yet. If something looks wrong on your desktop, please open an issue with the output of `overpaws doctor`.

**Why can't the pets follow the cursor everywhere?** On Wayland, an app only learns where the pointer is while it's over that app's own windows. That's a privacy feature. Hyprland and X11 share the pointer position. On GNOME, a tiny extension can share it. On the other Wayland desktops, "Follow my cursor" falls back to roaming the screen, and you can still drag the pets anywhere.

Run `overpaws doctor` to see exactly what works on your machine and why.

## Playing with them

| Do this | What happens |
|---|---|
| Move your mouse | They follow you and sit just below the cursor, facing you |
| Click a pet | Pet them: hearts and a happy hop |
| Double-click | Trick: Coco chases her tail (seen from above), Mochi does a play bow, Yuzu yawns |
| Right-click | Menu: feed, play ball, treat, nap or wake, zoomies or trick, hot spring (Yuzu), call everyone |
| Drag | Carry them anywhere |
| Scroll over a pet | Brush them: sparkles and purring |
| Click the ball | Kick it: everyone chases it, and Coco brings it back to you |

On their own, they also walk around, sleep curled up (move the cursor close and they wake up), beg for food when they're hungry, sniff each other, and Mochi climbs on Yuzu for a nap. They remember how happy and hungry they are between sessions.

## Command line

```
overpaws                  start the pets (same as `overpaws start`)
overpaws stop | restart | status
overpaws settings         open the settings window
overpaws on mochi yuzu    switch pets on ("all" works too)
overpaws off coco         switch a pet off; `overpaws off` hides them all
overpaws size small|medium|large
overpaws move follow|roam|bottom
overpaws name coco "Coco Bean"
overpaws pause | resume | toggle-pause
overpaws doctor           check your system
overpaws sheet out.png    draw every sprite into a picture
```

`toggle-pause` works well on a keyboard shortcut. Bind it in your desktop's keyboard settings.

### Starting with your desktop

The installer adds `~/.config/autostart/overpaws.desktop`. GNOME, KDE, XFCE, Cinnamon, MATE, LXQt and Budgie read that folder. The settings window has a **Start with my desktop** switch for it.

Tiling window managers usually don't read that folder, so add one line to your config:

```sh
# Hyprland (hyprland.conf)
exec-once = overpaws start
# Hyprland (Lua config)
hl.exec_cmd("overpaws start")
# Sway / i3
exec overpaws start
# niri
spawn-at-startup "overpaws" "start"
```

Alternatively, install with `./install.sh --systemd`. This uses a systemd user service tied to `graphical-session.target`, which works with uwsm and most full desktops.

## Settings

Everything in the settings window is stored in `~/.config/overpaws/config.json`. The running pets notice changes right away.

```json
{
  "enabled": true,
  "size": "small",
  "move": "follow",
  "monitor": "",
  "hide_during_gamemode": true,
  "hide_on_fullscreen_games": true,
  "pause_files": [],
  "pets": {
    "coco":  { "on": true,  "name": "Coco" },
    "mochi": { "on": false, "name": "Mochi" },
    "yuzu":  { "on": false, "name": "Yuzu" }
  }
}
```

- **`size`**: how many screen pixels make up one art pixel: small = 2, medium = 3, large = 4. Using a whole number of screen pixels keeps the art perfectly sharp, even with fractional scaling.
- **`monitor`**: the screen the pets live on, by connector name such as `"eDP-1"` or `"DP-2"`. Leave it empty for the focused or first screen.
- **`pause_files`**: the pets hide while any of these files exists. This lets you connect your own "gaming mode" or "focus mode" script, for example `["~/.cache/my-gaming-mode-on"]`. Changes are picked up instantly through inotify.
- **Hiding during games**: the pets also hide while [Feral GameMode](https://github.com/FeralInteractive/gamemode) is active (games started with `gamemoderun`, or with the GameMode option in Steam, Lutris or Heroic). On X11 and Hyprland, they also hide while a game-like window is fullscreen.

## GNOME on Wayland

GNOME has no layer-shell, so the pets run through XWayland, which every GNOME install has. That works fine, but GNOME doesn't tell apps where the cursor is. To let the pets follow it, install the small helper extension in `extras/gnome-shell-extension`. It is for GNOME 45 or newer, and **has not been tested yet**:

```sh
extras/gnome-shell-extension/install.sh
# log out and back in, then:
gnome-extensions enable overpaws-pointer@tapasvimadhak.github.io
overpaws restart
```

The extension exports one D-Bus method, `GetPointer`, on your session bus. Any app running in your session can read the pointer position through it. That's the same thing every app can do on X11 anyway, but it's worth knowing.

## Troubleshooting

- **`overpaws doctor` is the first stop.** It checks the libraries, the display backend, cursor following and GameMode, and explains anything that's missing.
- **The pets never show up.** Check `overpaws status`. If it says the pets are hiding, GameMode, a pause file or a fullscreen game is the reason. If you used `overpaws pause`, run `overpaws resume`. The log is at `~/.local/state/overpaws/daemon.log`.
- **Black or grey boxes around the pets (X11).** No compositor is running, so windows can't be transparent. Turn on compositing in your desktop's settings, or start one such as `picom`.
- **A shadow box around the pets (X11 with picom).** Add `"class_g = 'overpaws'"` to `shadow-exclude`.
- **Hyprland: the pets fade or slide when they appear.** Disable animations for their namespace. Older config: `layerrule = noanim, overpaws`. Lua config: `hl.layer_rule({ match = { namespace = "^overpaws$" }, no_anim = true })`. The rule syntax changes between Hyprland versions, so check the wiki for yours.
- **"gtk4-layer-shell not found".** Install it (see the dependency lists above), or ignore it: the pets fall back to XWayland but can't follow the cursor there.
- **Menu icons are empty boxes.** Install an emoji font (Noto Color Emoji).

## Uninstall

```sh
./uninstall.sh            # keeps your pets' names, settings and moods
./uninstall.sh --purge    # removes those too
```

If you installed with `--system`, add `--system`. Arch packages are removed with `pacman -R overpaws`.

## How it works

```
overpaws/
  __main__.py      command line, starting and stopping, picking a backend
  app.py           the windows, drawing and mouse handling (GTK 4)
  world.py         the simulation: moods, behaviour, movement, fetch (pure Python)
  pixelart.py      every sprite, drawn in code on a tiny grid
  props.py         hearts, sparkles, ball, bowl, hot spring
  pause.py         hiding for GameMode, fullscreen games and pause files
  config.py        settings file and XDG paths
  settings.py      the settings window
  doctor.py        the system check
  backends/
    layershell.py  Wayland: one small layer-shell surface per pet, moved with its margins
    x11.py         X11/XWayland: unmanaged windows moved with Xlib (through ctypes)
    hyprland.py    Hyprland IPC: cursor position and fullscreen events
    gnome.py       cursor position from the GNOME helper extension
```

- **Small windows instead of a full-screen overlay.** Each pet gets its own small transparent window, about 300×200, that moves around. That's far cheaper than repainting a transparent overlay the size of the screen.
- **Clicks pass through.** Only the pet itself catches clicks. The rest of its window is click-through, so you can keep using the apps underneath.
- **Low memory.** Rendering uses cairo, which takes about half the memory of GL for windows this small.
- **Nothing is busy-polled.** Settings, pause files, GameMode and Hyprland events are all watched, not checked over and over.
- **The update rate adapts.** The animation loop runs at 30 fps only while something is happening, and drops to 6–10 fps when the pets are just sitting.
- **Sharp pixel art.** The sprites are original pixel art, generated in code. Each sprite is built from simple shapes on a grid of about 30×30 cells, then gets an automatic outline and shading, and is cached as a small surface. Sprites are always drawn at a whole number of screen pixels per art pixel, so they stay sharp at any display scale.

Running from the source tree for development:

```sh
python3 -m overpaws run        # foreground, logs in the terminal
make test                          # unit tests, no display needed
make sheet                         # redraw docs/sprites.png after changing the art
```

## License

MIT, see [LICENSE](LICENSE). The art is original and is covered by the same license.
