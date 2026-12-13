#!/bin/sh
# Install the Overpaws cursor helper for GNOME Shell (only needed on GNOME Wayland).
set -eu
UUID=overpaws-pointer@tapasvimadhak.github.io
DIR=${XDG_DATA_HOME:-$HOME/.local/share}/gnome-shell/extensions/$UUID
mkdir -p "$DIR"
cp "$(dirname "$0")/$UUID/metadata.json" "$(dirname "$0")/$UUID/extension.js" "$DIR/"
echo "Installed to $DIR"
echo "Log out and back in (GNOME Wayland can't reload extensions otherwise), then run:"
echo "  gnome-extensions enable $UUID && overpaws restart"
