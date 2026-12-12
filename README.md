# Auroot

**Listen together. Your computer's sound, on several headphones at once, in time.**

Auroot is a Linux desktop app. Connect any mix of Bluetooth, USB-C and wired (3.5 mm)
headphones, tick the ones you want, press **Start Listening**, and everything you play comes
out of all of them, lined up. Press **Stop Listening** or close the window and your sound
goes back to normal.

```
Connect headphones  →  Select devices  →  Start listening
```

## Why
Linux plays sound on one output at a time. Workarounds (combine-sink, patchbays like
qpwgraph) need manual setup, break when a device reconnects, and ignore Bluetooth lag, so
headphones drift out of sync. Auroot does all of that for you.

## Features
| | |
|---|---|
| **Any headphones** | Bluetooth, USB / USB-C and the audio jack, any brand, any mix |
| **Simple flow** | Headphones appear on their own; tick them and press Start Listening |
| **Auto sync** | Reads each headphone's reported delay and holds faster ones back to match |
| **Auto sync switch** | Right next to Start Listening; turn it off to use your own delays |
| **Per-headphone volume** | On the main screen, before and during listening |
| **Honest status** | "Playing" only when audio is really reaching that headphone |
| **Self-repairing** | Reconnects, codec changes and broken links are repaired within seconds, without interrupting the others |
| **Remembers devices** | Disconnected headphones stay listed, with Connect for Bluetooth |
| **Settings** | Auto sync, per-headphone delay (0–500 ms), Restart audio, Disconnect, Light/Dark, diagnostics |
| **Safe** | Never uses laptop speakers or HDMI; restores your previous output when you stop |
| **No background process** | Nothing runs unless the window is open; nothing changes until you press Start |

## Install
```bash
git clone https://github.com/Krish0703-irl/Auroot.git
cd Auroot
./install.sh
```
Then open **Auroot** from the app menu, or run `auroot`. To remove it:
`./install.sh --uninstall` (your settings in `~/.config/auroot.json` are kept).

### Requirements
- Linux with **PipeWire** and **WirePlumber** (Ubuntu 22.10 or newer has both)
- **BlueZ** for Bluetooth headphones
- Python 3 with GTK 4 and Cairo:
  `sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0`
- Fonts are bundled (Manrope, DM Mono, SIL Open Font License); nothing is downloaded at run time.

## Using it
1. **Connect** headphones the usual way: Bluetooth settings, a USB port or the jack.
   They appear in Auroot automatically.
2. **Select** the ones you want (click the row or its box) and set each volume.
3. Press **Start Listening**. Auroot becomes the system output and plays on every
   selected headphone, in sync.
4. During listening you can change volumes, add or remove headphones, and see each one's
   status. Press **Stop Listening** to return sound to your computer.

Advanced controls live under **Settings** (the fader icon, top right).

## Troubleshooting
| Problem | What to do |
|---|---|
| A Bluetooth headphone shows Playing but is silent | Settings → Bluetooth → **Restart audio** |
| Sound breaks up on Bluetooth | Too much 2.4 GHz traffic (Wi-Fi + several headphones). Keep the laptop close, use 5 GHz Wi-Fi, or add a USB Bluetooth adapter |
| One headphone is early or late | Settings → Timing: leave Auto sync on, or drag that headphone's delay slider |
| Too quiet | Raise the volume on the headphones themselves; reconnecting can reset their own level |
| Something else | Settings → Diagnostics → Show technical details, then **Copy** |

## Development
```
bin/auroot            launcher (adds the project to sys.path)
auroot/pipewire.py    read-only view of the PipeWire graph + process helpers
auroot/engine.py      audio engine: sessions, routing, sync, repair, statuses
auroot/config.py      settings file (~/.config/auroot.json)
auroot/ui/theme.py    design tokens, stylesheet, bundled fonts
auroot/ui/icons.py    Cairo line icons
auroot/ui/widgets.py  reusable components (device row, delay row, banner, clamp)
auroot/ui/window.py   window, pages and application
assets/                 fonts (+ licences) and app icon
tests/                  unit tests (no audio hardware needed)
```
Run the tests:
```bash
python3 -m unittest discover -s tests
```
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for how it works,
[CHANGELOG.md](CHANGELOG.md) for what changed and [ROADMAP.md](ROADMAP.md) for what's next.

## Limits
- Linux with PipeWire only.
- Sync uses the delay each headphone reports; it is close, and the delay slider covers the rest.
- Several Bluetooth headphones share one radio, so busy Wi-Fi can still cause dropouts.
- A Bluetooth link that is "connected but silent" looks normal to the computer, so Auroot
  can't detect it; Restart audio fixes it.

## License
Auroot is released under the [MIT License](LICENSE). The bundled Manrope and DM Mono fonts
are under the SIL Open Font License; see `assets/fonts/`.
