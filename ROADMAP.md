# Auroot roadmap

Goal: the best way on Windows and Linux to listen on several headphones at once: any brand, wireless
or wired, in sync, with no setup.

Status legend: ✅ done · 🔜 next · 💡 planned

## Done in 1.0 ✅
- One sound on many headphones: Bluetooth, USB / USB-C and 3.5 mm jack, any mix
- Connect → Select → Start Listening flow; nothing changes until Start
- Auto sync from reported latency; per-headphone delay; Auto sync switch on the home screen
- Per-headphone volume, Restart audio, Disconnect, Connect for remembered Bluetooth headphones
- Live listening screen with honest per-headphone status and plain-language notices
- Self-repair on reconnect / codec change; stray app streams moved to every headphone
- Never plays on speakers or HDMI; restores your output; nothing runs in the background
- Light and dark themes, bundled Manrope + DM Mono, line icons, responsive layout
- Engine / interface split, unit tests, architecture docs

## Done in 1.1 ✅
- Windows 10/11 version (VB-CABLE capture, per-headphone WASAPI outputs, drift correction)
- App icon set and proper app ID, so the dock and app switcher show Auroot's icon

## 1. Sync quality — the core advantage
- 🔜 **Mic-based sync calibration**: play a click per headphone, hold it to the laptop mic, measure the real delay
- 💡 **Tap-to-sync**: tap along to a beat on each headphone when there is no usable mic
- 💡 **Delay presets per device and codec**: switching SBC ↔ aptX keeps sync
- 💡 **Drift watch**: re-check sync during long sessions and correct slowly

## 2. Reliability
- 🔜 **Automatic stalled-link detection**: find "connected but silent" Bluetooth links and restart them
- 🔜 **Codec picker**: SBC / AAC / aptX / aptX HD per device, with a "safe mode" that drops to SBC when the signal is bad
- 💡 **Bluetooth load warning**: warn when too many devices share one radio
- 💡 **Multiple Bluetooth adapters**: spread headphones across adapters

## 3. Everyday use
- 💡 **Per-app routing**: e.g. the movie to everyone, notifications only to you
- 💡 **Mono / balance per device**: for hearing differences or shared earbuds
- 💡 **Tray icon and global hotkey**: still only while Auroot is running
- 💡 **Connection-quality meter** per device
- 💡 **Saved device groups / profiles** (deliberately left out of 1.0)

## 4. Power features (later releases)
- 💡 **Shared mic / talk-over**: a mini intercom between listeners
- 💡 **Room speakers as an option**, with their own sync offset
- 💡 **Network listeners / Listening Rooms**: phones or other PCs join over Wi-Fi
- 💡 **Per-person EQ**
- 💡 **Auracast / LE Audio** when Linux and headphones support it

## 5. Getting it to people
- 💡 **Packaging**: Flatpak (Flathub), .deb or Snap
- 💡 **First-run guide**
- 💡 **Open source on GitHub** with a demo video
- 💡 **Wider support**: macOS, PulseAudio-only Linux systems, ARM Windows

## Suggested order
1. Mic-based sync calibration
2. Automatic stalled-link detection
3. Codec picker with safe mode
4. Flatpak packaging
5. Per-app routing
