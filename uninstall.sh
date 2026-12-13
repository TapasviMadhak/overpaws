#!/bin/sh
# Overpaws uninstaller.
#   ./uninstall.sh            remove the app (your pets' names, settings and moods are kept)
#   ./uninstall.sh --purge    also remove settings and saved moods
#   ./uninstall.sh --system   remove an install made with ./install.sh --system
set -eu
PURGE=0
MODE=user
PREFIX=""
for a in "$@"; do
    case "$a" in
        --purge) PURGE=1 ;;
        --system) MODE=system ;;
        --prefix=*) PREFIX=${a#*=} ;;
        -h|--help) sed -n '2,5p' "$0"; exit 0 ;;
        *) echo "unknown option: $a" >&2; exit 1 ;;
    esac
done
if [ -z "$PREFIX" ]; then
    if [ "$MODE" = system ]; then PREFIX=/usr/local; else PREFIX=$HOME/.local; fi
fi
MANIFEST=$PREFIX/share/overpaws/installed-files.txt
# the folder this script lives in may itself be the installed copy
[ -f "$MANIFEST" ] || MANIFEST=$(cd "$(dirname "$0")" && pwd)/installed-files.txt
[ -f "$MANIFEST" ] || { echo "Overpaws is not installed under $PREFIX (no $MANIFEST)." >&2; exit 1; }

ROOT=""
if [ ! -w "$(dirname "$MANIFEST")" ]; then
    if command -v sudo >/dev/null 2>&1; then ROOT=sudo; elif command -v doas >/dev/null 2>&1; then ROOT=doas; fi
fi

if [ -x "$PREFIX/bin/overpaws" ]; then "$PREFIX/bin/overpaws" stop >/dev/null 2>&1 || true; fi
if command -v systemctl >/dev/null 2>&1 && grep -q "overpaws.service" "$MANIFEST"; then
    systemctl --user disable --now overpaws.service >/dev/null 2>&1 || true
fi

APPDIR=$(dirname "$MANIFEST")
while IFS= read -r f; do
    case "$f" in
        */overpaws*|*/overpaws/*) $ROOT rm -f "$f" ;;
        *) echo "skipping unexpected path in manifest: $f" >&2 ;;
    esac
done < "$MANIFEST"
$ROOT rm -rf "$APPDIR/overpaws"
$ROOT rmdir "$APPDIR" 2>/dev/null || true
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/overpaws.desktop"   # written by the settings window

if [ "$PURGE" = 1 ]; then
    rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/overpaws" "${XDG_STATE_HOME:-$HOME/.local/state}/overpaws"
    echo "Overpaws removed, including settings and saved moods."
else
    echo "Overpaws removed. Settings kept in ${XDG_CONFIG_HOME:-$HOME/.config}/overpaws (use --purge to delete)."
fi
