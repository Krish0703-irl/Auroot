#!/usr/bin/env bash
# Install Auroot for the current user: links the app into ~/.local/bin and adds a menu
# launcher and icon. Run again after moving the project folder.
# Uninstall with: ./install.sh --uninstall
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$HOME/.local/bin/auroot"
DESKTOP="$HOME/.local/share/applications/auroot.desktop"
ICON="$HOME/.local/share/icons/hicolor/scalable/apps/auroot.svg"

if [[ "${1:-}" == "--uninstall" ]]; then
    rm -f "$BIN" "$DESKTOP" "$ICON"
    rm -f "$HOME/.local/share/applications/bt-multi-audio.desktop"
    echo "Auroot removed (settings kept in ~/.config/auroot.json)."
    exit 0
fi

for cmd in pw-dump pw-loopback pw-cli pw-metadata pw-link wpctl bluetoothctl; do
    command -v "$cmd" >/dev/null || echo "warning: $cmd not found (Auroot needs PipeWire, WirePlumber and BlueZ)"
done
python3 -c 'import gi, cairo; gi.require_version("Gtk", "4.0"); from gi.repository import Gtk' 2>/dev/null \
    || echo "warning: GTK 4 for Python missing (sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0)"

mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")" "$(dirname "$ICON")"
chmod +x "$HERE/bin/auroot"
ln -sfn "$HERE/bin/auroot" "$BIN"
cp "$HERE/assets/auroot.svg" "$ICON"
# Launchers and links from earlier names of this app.
rm -f "$HOME/.local/share/applications/bt-multi-audio.desktop" \
      "$HOME/.local/share/applications/auditree.desktop" \
      "$HOME/.local/share/applications/audiroot.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/auditree.svg" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/audiroot.svg"
for old in auditree audiroot; do
    [[ -L "$HOME/.local/bin/$old" ]] && rm -f "$HOME/.local/bin/$old"
done
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=Auroot
Comment=Listen on several headphones at once, in sync (Bluetooth, USB-C, audio jack)
Exec=$BIN
Icon=auroot
Terminal=false
Categories=AudioVideo;Audio;
StartupNotify=true
EOF
update-desktop-database "$(dirname "$DESKTOP")" 2>/dev/null || true
gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
echo "Auroot installed. Open it from the app menu or run: auroot"
