#!/usr/bin/env bash
# Install Auroot for the current user: links the app into ~/.local/bin and adds a menu
# launcher and icons. Run again after moving the project folder.
# Uninstall with: ./install.sh --uninstall
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ID="io.github.krish0703_irl.Auroot"   # must match APP_ID in auroot/__init__.py
BIN="$HOME/.local/bin/auroot"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor"
DESKTOP="$APPS/$APP_ID.desktop"

remove_old() {
    # Launchers, icons and links from earlier names of this app.
    rm -f "$APPS/bt-multi-audio.desktop" "$APPS/auditree.desktop" \
          "$APPS/audiroot.desktop" "$APPS/auroot.desktop"
    rm -f "$ICONS"/scalable/apps/{auditree,audiroot,auroot}.svg
    for old in auditree audiroot; do
        if [[ -L "$HOME/.local/bin/$old" ]]; then rm -f "$HOME/.local/bin/$old"; fi
    done
}

refresh_caches() {
    update-desktop-database "$APPS" 2>/dev/null || true
    gtk-update-icon-cache -q -t "$ICONS" 2>/dev/null || true
}

if [[ "${1:-}" == "--uninstall" ]]; then
    rm -f "$BIN" "$DESKTOP"
    find "$ICONS" -name "$APP_ID.*" -delete 2>/dev/null || true
    remove_old
    refresh_caches
    echo "Auroot removed (settings kept in ~/.config/auroot.json)."
    exit 0
fi

for cmd in pw-dump pw-loopback pw-cli pw-metadata pw-link wpctl bluetoothctl; do
    command -v "$cmd" >/dev/null || echo "warning: $cmd not found (Auroot needs PipeWire, WirePlumber and BlueZ)"
done
python3 -c 'import gi, cairo; gi.require_version("Gtk", "4.0"); from gi.repository import Gtk' 2>/dev/null \
    || echo "warning: GTK 4 for Python missing (sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0)"

mkdir -p "$(dirname "$BIN")" "$APPS" "$ICONS"
chmod +x "$HERE/bin/auroot"
ln -sfn "$HERE/bin/auroot" "$BIN"
cp -r "$HERE/assets/icons/hicolor/." "$ICONS/"
remove_old
# The file name matches the app ID so the dock and app switcher show Auroot's icon.
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=Auroot
Comment=Listen on several headphones at once, in sync (Bluetooth, USB-C, audio jack)
Exec=$BIN
Icon=$APP_ID
Terminal=false
Categories=AudioVideo;Audio;
Keywords=headphones;bluetooth;audio;sync;share;
StartupNotify=true
StartupWMClass=$APP_ID
EOF
refresh_caches
echo "Auroot installed. Open it from the app menu or run: auroot"
