#!/bin/sh
# Overpaws installer.
#
#   ./install.sh                 install the dependencies for your distribution, then the app for you (~/.local)
#   ./install.sh --system        install for every user (/usr/local, needs sudo)
#   ./install.sh --help          all options
#
# Plain POSIX sh on purpose: works on Debian/Ubuntu, Arch, Fedora, openSUSE, Void, Alpine, Gentoo...
set -eu

VERSION=1.0.0
SRC=$(cd "$(dirname "$0")" && pwd)

MODE=user          # user | system
PREFIX=""
DESTDIR=""
DEPS=1
APP=1
AUTOSTART=1
SYSTEMD=0
START=1
YES=0
DRY=0
PRINT_DEPS=0
INNER=0
OS_RELEASE=${OS_RELEASE:-/etc/os-release}

say()  { printf '%s\n' "$*"; }
info() { printf '\033[1;35m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mwarning:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }
run()  { if [ "$DRY" = 1 ]; then say "  would run: $*"; else "$@"; fi; }

usage() {
    cat <<EOF
Overpaws $VERSION installer

usage: ./install.sh [options]

  --user            install for the current user into ~/.local (default, no root needed for the app)
  --system          install for all users into /usr/local (uses sudo)
  --prefix DIR      install under DIR instead
  --destdir DIR     stage the files under DIR (for packagers)
  --no-deps         do not install system packages (you install them yourself)
  --deps-only       only install the system packages
  --print-deps      print the package command for this distribution and exit
  --no-autostart    do not start the pets automatically when you log in
  --systemd         also install a systemd user service (instead of XDG autostart)
  --no-start        do not start the pets after installing
  -y, --yes         do not ask before installing packages
  --dry-run         show what would be done, change nothing
  -h, --help        this help
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --user) MODE=user ;;
        --system) MODE=system ;;
        --prefix) [ $# -ge 2 ] || die "--prefix needs a folder"; PREFIX=$2; shift ;;
        --prefix=*) PREFIX=${1#*=} ;;
        --destdir) [ $# -ge 2 ] || die "--destdir needs a folder"; DESTDIR=$2; shift ;;
        --destdir=*) DESTDIR=${1#*=} ;;
        --no-deps) DEPS=0 ;;
        --deps-only) APP=0 ;;
        --print-deps) PRINT_DEPS=1 ;;
        --no-autostart) AUTOSTART=0 ;;
        --systemd) SYSTEMD=1 ;;
        --no-start) START=0 ;;
        -y|--yes) YES=1 ;;
        --dry-run) DRY=1 ;;
        --_inner) INNER=1 ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; die "unknown option: $1" ;;
    esac
    shift
done

# ----------------------------------------------------------------------------- root helper
as_root() {
    if [ "$(id -u)" = 0 ]; then run "$@"
    elif command -v sudo >/dev/null 2>&1; then run sudo "$@"
    elif command -v doas >/dev/null 2>&1; then run doas "$@"
    else die "need root to run: $* (install sudo or doas, or run that command as root yourself)"
    fi
}

confirm() {
    [ "$YES" = 1 ] && return 0
    [ "$DRY" = 1 ] && return 0
    if [ ! -t 0 ]; then return 0; fi
    printf '%s [Y/n] ' "$1"
    read -r ans || ans=y
    case "$ans" in n*|N*) return 1 ;; *) return 0 ;; esac
}

# ----------------------------------------------------------------------------- distribution
detect_family() {
    ids=""
    if [ -r "$OS_RELEASE" ]; then
        # shellcheck disable=SC1090
        ids=$( . "$OS_RELEASE"; printf '%s %s' "${ID:-}" "${ID_LIKE:-}" )
    fi
    for id in $ids; do
        case "$id" in
            debian|ubuntu|linuxmint|pop|elementary|zorin|kali|raspbian|neon|deepin|pureos|mx|devuan|tuxedo) echo apt; return ;;
            arch|archlinux|manjaro|endeavouros|cachyos|garuda|artix|arcolinux|steamos|rebornos|archcraft) echo pacman; return ;;
            fedora|rhel|centos|rocky|almalinux|nobara|ultramarine|ol|bazzite|amzn) echo dnf; return ;;
            opensuse*|suse|sles|sled) echo zypper; return ;;
            void) echo xbps; return ;;
            alpine|postmarketos) echo apk; return ;;
            gentoo|funtoo|calculate) echo emerge; return ;;
            nixos) echo nix; return ;;
            solus) echo eopkg; return ;;
        esac
    done
    for pm in apt-get:apt pacman:pacman dnf:dnf zypper:zypper xbps-install:xbps apk:apk emerge:emerge eopkg:eopkg; do
        if command -v "${pm%%:*}" >/dev/null 2>&1; then echo "${pm#*:}"; return; fi
    done
    echo unknown
}

# required packages, then optional ones (layer-shell for Wayland desktops, libadwaita, emoji font)
packages() {
    case "$1" in
        apt)    REQ="python3 python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-4.0"
                OPT="gir1.2-gtk4layershell-1.0 libgtk4-layer-shell0 gir1.2-adw-1 fonts-noto-color-emoji" ;;
        pacman) REQ="python python-gobject python-cairo gtk4"
                OPT="gtk4-layer-shell libadwaita noto-fonts-emoji" ;;
        dnf)    REQ="python3 python3-gobject python3-cairo gtk4"
                OPT="gtk4-layer-shell libadwaita google-noto-color-emoji-fonts" ;;
        zypper) REQ="python3 python3-gobject python3-gobject-cairo python3-cairo typelib-1_0-Gtk-4_0"
                OPT="libgtk4-layer-shell0 typelib-1_0-Gtk4LayerShell-1_0 typelib-1_0-Adw-1 noto-coloremoji-fonts" ;;
        xbps)   REQ="python3 python3-gobject python3-cairo gtk4"
                OPT="gtk4-layer-shell libadwaita noto-fonts-emoji" ;;
        apk)    REQ="python3 py3-gobject3 py3-cairo gtk4.0"
                OPT="gtk4-layer-shell libadwaita font-noto-emoji" ;;
        emerge) REQ="dev-python/pygobject dev-python/pycairo gui-libs/gtk"
                OPT="gui-libs/gtk4-layer-shell gui-libs/libadwaita media-fonts/noto-emoji" ;;
        eopkg)  REQ="python3 python-gobject python-cairo libgtk-4"
                OPT="gtk4-layer-shell libadwaita font-noto-emoji" ;;
        *)      REQ=""; OPT="" ;;
    esac
}

available() {    # is package $2 known to package manager $1?
    case "$1" in
        apt)    apt-cache show "$2" >/dev/null 2>&1 ;;
        pacman) pacman -Si "$2" >/dev/null 2>&1 || pacman -Qi "$2" >/dev/null 2>&1 ;;
        dnf)    dnf -q info "$2" >/dev/null 2>&1 ;;
        zypper) zypper --non-interactive --quiet info "$2" 2>/dev/null | grep -q "^Name" ;;
        xbps)   xbps-query -R "$2" >/dev/null 2>&1 || xbps-query "$2" >/dev/null 2>&1 ;;
        apk)    apk search -e "$2" 2>/dev/null | grep -q . ;;
        emerge) emerge -p --quiet "$2" >/dev/null 2>&1 ;;
        eopkg)  eopkg info "$2" >/dev/null 2>&1 ;;
        *)      return 1 ;;
    esac
}

install_cmd() {
    case "$1" in
        apt)    echo "apt-get install -y" ;;
        pacman) echo "pacman -S --needed --noconfirm" ;;
        dnf)    echo "dnf install -y" ;;
        zypper) echo "zypper --non-interactive install" ;;
        xbps)   echo "xbps-install -Sy" ;;
        apk)    echo "apk add" ;;
        emerge) echo "emerge --noreplace" ;;
        eopkg)  echo "eopkg install -y" ;;
    esac
}

nix_help() {
    cat <<'EOF'
NixOS: add the dependencies to your configuration (or a nix-shell) instead:

  environment.systemPackages = with pkgs; [
    (python3.withPackages (ps: [ ps.pygobject3 ps.pycairo ]))
    gtk4 gtk4-layer-shell libadwaita gobject-introspection noto-fonts-color-emoji
  ];

then run:  ./install.sh --no-deps
(GI_TYPELIB_PATH must include gtk4, gtk4-layer-shell and libadwaita; a nix-shell sets it for you.)
EOF
}

install_deps() {
    fam=$(detect_family)
    packages "$fam"
    if [ "$fam" = nix ]; then nix_help; [ "$PRINT_DEPS" = 1 ] && exit 0; return 0; fi
    if [ -z "$REQ" ]; then
        warn "unknown distribution: install these yourself, then run ./install.sh --no-deps"
        say "  Python 3, PyGObject (gi) for GTK 4, pycairo + its GObject bridge, GTK 4,"
        say "  and optionally gtk4-layer-shell (Wayland desktops other than GNOME), libadwaita, an emoji font"
        [ "$PRINT_DEPS" = 1 ] && exit 0
        return 0
    fi
    if [ "$PRINT_DEPS" = 1 ]; then
        say "family: $fam"
        say "required: $REQ"
        say "optional: $OPT"
        say "command:  $(install_cmd "$fam") $REQ $OPT"
        exit 0
    fi
    info "Distribution family: $fam"
    if [ "$fam" = apt ] && [ "$DRY" = 0 ]; then
        as_root apt-get update -qq || warn "apt-get update failed; trying with the current package lists"
    fi
    if [ "$fam" = xbps ] && [ "$DRY" = 0 ]; then
        as_root xbps-install -S >/dev/null 2>&1 || true
    fi
    want="$REQ"
    missing=""
    for p in $OPT; do
        if available "$fam" "$p"; then want="$want $p"; else missing="$missing $p"; fi
    done
    [ -n "$missing" ] && warn "not available here (fine, it's optional):$missing"
    case " $missing " in *layer-shell*|*LayerShell*)
        warn "without gtk4-layer-shell, pets use XWayland on Wayland desktops: they work, but can't follow the cursor"
    ;; esac
    info "Packages: $want"
    if confirm "Install these packages now?"; then
        # shellcheck disable=SC2046
        as_root $(install_cmd "$fam") $want
    else
        warn "skipped. Install them yourself, then run ./install.sh --no-deps"
    fi
}

# ----------------------------------------------------------------------------- the app
check_python() {
    py=$(command -v python3 || command -v python || true)
    [ -n "$py" ] || { warn "python3 not found"; return 1; }
    if ! "$py" -c 'import gi; gi.require_version("Gtk", "4.0"); from gi.repository import Gtk; import cairo; gi.require_foreign("cairo")' 2>/dev/null; then
        warn "Python can't load GTK 4 + cairo yet. Install the dependencies (./install.sh without --no-deps)."
        return 1
    fi
}

subst() {    # copy a template, filling in paths
    sed -e "s|@BINDIR@|$BINDIR|g" -e "s|@APPDIR@|$APPDIR|g" "$1" > "$2.tmp" && mv "$2.tmp" "$2"
}

put() {      # put SRC DEST [mode]
    if [ "$DRY" = 1 ]; then say "  would install $2"; return; fi
    mkdir -p "$(dirname "$2")"
    cp "$1" "$2"
    chmod "${3:-644}" "$2"
    echo "${2#"$D"}" >> "$MANIFEST.new"
}

put_subst() {
    if [ "$DRY" = 1 ]; then say "  would install $2"; return; fi
    mkdir -p "$(dirname "$2")"
    subst "$1" "$2"
    chmod "${3:-644}" "$2"
    echo "${2#"$D"}" >> "$MANIFEST.new"
}

install_app() {
    if [ -z "$PREFIX" ]; then
        if [ "$MODE" = system ]; then PREFIX=/usr/local; else PREFIX=$HOME/.local; fi
    fi
    BINDIR=$PREFIX/bin
    DATADIR=$PREFIX/share
    APPDIR=$DATADIR/overpaws
    if [ "$MODE" = system ]; then
        AUTODIR=/etc/xdg/autostart
        UNITDIR=$PREFIX/lib/systemd/user
        [ "$PREFIX" = /usr ] && UNITDIR=/usr/lib/systemd/user
    else
        AUTODIR=${XDG_CONFIG_HOME:-$HOME/.config}/autostart
        UNITDIR=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
    fi
    D=$DESTDIR
    if [ "$MODE" = system ] && [ -z "$D" ] && [ "$(id -u)" != 0 ] && [ "$DRY" = 0 ]; then
        info "Installing for all users needs root: re-running with sudo"
        set -- --system --no-deps --prefix "$PREFIX"
        [ "$AUTOSTART" = 0 ] && set -- "$@" --no-autostart
        [ "$SYSTEMD" = 1 ] && set -- "$@" --systemd
        as_root sh "$SRC/install.sh" "$@" --no-start --_inner
        APP_DONE_BY_ROOT=1
        return
    fi
    MANIFEST=$D$APPDIR/installed-files.txt
    info "Installing Overpaws $VERSION into $D$PREFIX"
    if [ "$DRY" = 0 ]; then
        mkdir -p "$D$APPDIR"
        rm -rf "$D$APPDIR/overpaws"
        : > "$MANIFEST.new"
    fi
    for f in "$SRC"/overpaws/*.py "$SRC"/overpaws/backends/*.py; do
        rel=${f#"$SRC"/}
        put "$f" "$D$APPDIR/$rel"
    done
    put "$SRC/LICENSE" "$D$APPDIR/LICENSE"
    put "$SRC/uninstall.sh" "$D$APPDIR/uninstall.sh" 755
    put_subst "$SRC/bin/overpaws" "$D$BINDIR/overpaws" 755
    put_subst "$SRC/data/overpaws.desktop" "$D$DATADIR/applications/overpaws.desktop"
    for s in 32 48 64 128 256; do
        put "$SRC/data/icons/overpaws-$s.png" "$D$DATADIR/icons/hicolor/${s}x$s/apps/overpaws.png"
    done
    if [ "$SYSTEMD" = 1 ]; then
        put_subst "$SRC/data/overpaws.service" "$D$UNITDIR/overpaws.service"
    elif [ "$AUTOSTART" = 1 ]; then
        put_subst "$SRC/data/overpaws-autostart.desktop" "$D$AUTODIR/overpaws.desktop"
    fi
    if [ "$DRY" = 0 ]; then
        echo "$APPDIR/installed-files.txt" >> "$MANIFEST.new"
        mv "$MANIFEST.new" "$MANIFEST"
        if [ -z "$D" ]; then
            # pre-compile so the first start is quick (packagers do this themselves)
            python3 -m compileall -q "$APPDIR/overpaws" >/dev/null 2>&1 || true
            command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q "$DATADIR/applications" 2>/dev/null || true
            command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t -f "$DATADIR/icons/hicolor" 2>/dev/null || true
        fi
    fi
    if [ "$SYSTEMD" = 1 ] && [ -z "$D" ] && [ "$MODE" = user ] && [ "$DRY" = 0 ]; then
        systemctl --user daemon-reload 2>/dev/null && systemctl --user enable overpaws.service 2>/dev/null || \
            warn "could not enable the systemd user service; run: systemctl --user enable --now overpaws"
    fi
}

after_install() {
    [ -n "$DESTDIR" ] && return 0
    [ "$INNER" = 1 ] && return 0
    [ "$DRY" = 1 ] && return 0
    EXE=$BINDIR/overpaws
    case ":$PATH:" in *":$BINDIR:"*) ;; *)
        warn "$BINDIR is not in your PATH. Add it (e.g. in ~/.profile):  export PATH=\"$BINDIR:\$PATH\""
        warn "until then, run the pets as: $EXE"
    ;; esac
    say ""
    if check_python; then
        "$EXE" doctor || true
        if [ "$START" = 1 ] && [ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ]; then
            "$EXE" start || true
        fi
    fi
    desk=$(printf '%s' "${XDG_CURRENT_DESKTOP:-}" | tr 'A-Z' 'a-z')
    say ""
    info "Done! Open \"Overpaws\" from your app menu, or run: overpaws settings"
    case "$desk" in
        *hyprland*|*sway*|*niri*|*river*|*wayfire*|*labwc*|*dwl*|*i3*|*bspwm*|*awesome*|*qtile*|*openbox*)
            if [ "$AUTOSTART" = 1 ] && [ "$SYSTEMD" = 0 ]; then
                say ""
                say "Your window manager may not read ~/.config/autostart. To start the pets when you log in, add:"
                say "  Hyprland:   exec-once = $EXE start      (hyprland.lua: hl.exec_cmd(\"$EXE start\"))"
                say "  Sway / i3:  exec $EXE start"
                say "  niri:       spawn-at-startup \"$EXE\" \"start\""
            fi ;;
    esac
}

# ----------------------------------------------------------------------------- main
[ -f "$SRC/overpaws/__main__.py" ] || die "run this from the overpaws source folder"
APP_DONE_BY_ROOT=0
if [ "$PRINT_DEPS" = 1 ]; then install_deps; fi
[ "$DEPS" = 1 ] && install_deps
if [ "$APP" = 1 ]; then
    install_app
    if [ "$APP_DONE_BY_ROOT" = 1 ]; then BINDIR=$PREFIX/bin; fi
    after_install
fi
